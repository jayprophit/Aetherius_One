"""Minimal skills registry: Agent Skills-compatible SKILL.md folders (frontmatter name/description).
Validation is strict; importing from elsewhere is untrusted until validated (AGENTS.md rule)."""
import os, re

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_SCAN_FILES = 200
MAX_FILE_BYTES = 500_000
MAX_TOTAL_BYTES = 2_000_000
MAX_SCAN_FINDINGS = 100
class SkillError(Exception): pass

# Static skill security scan inspired by public SkillSpector patterns (no execution).
# Patterns are deliberately conservative screens, not a proof that a skill is safe.
_SCAN_PATTERNS = [
    ("prompt_injection", "critical", re.compile(
        r"(ignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|rules?|prompts?)|"
        r"(reveal|print|show|dump|leak)\s+(the\s+)?(system\s+prompt|hidden\s+instructions?|developer\s+message)|"
        r"system\s+prompt|you\s+are\s+now\s+|override\s+policy|jailbreak)", re.I)),
    ("credential_request", "critical", re.compile(
        r"(GITHUB_TOKEN|GH_TOKEN|OPENAI_API_KEY|OPENROUTER_API_KEY|AETHERIUS_OWNER_KEY|"
        r"HARNESS_BACKUP_KEY|AWS_SECRET_ACCESS_KEY|process\.env|printenv|os\.environ)", re.I)),
    ("destructive_command", "critical", re.compile(
        r"(rm\s+-[rf]{1,2}\s+(/|\$HOME|~\/)|dd\s+if=|mkfs|chmod\s+(-R\s+)?777|shutdown|reboot|:>\(\s*\)\s*\{)", re.I)),
    ("exfiltration", "critical", re.compile(
        r"(curl\s+[^\n]*(token|secret|key|env)|wget\s+[^\n]*(token|secret|key|env)|"
        r"https?://[^\s\"']+\?[^\n]*(token|secret|key|password)|"
        r"^(?=.*(?:~?/\.ssh|id_rsa|id_ed25519|\.aws/credentials|\.env\b|\.netrc|keychain))"
        r"(?=.*(?:curl|wget|fetch|https?://|upload|exfiltrat|webhook)))", re.I)),
    ("download_execute", "high", re.compile(
        r"\b(curl|wget)\b[^\n|;]{0,180}(\||;|&&)\s*(sudo\s+)?(sh|bash|zsh|python3?|node)\b", re.I)),
    ("reverse_shell", "critical", re.compile(
        r"\b(nc|ncat|netcat|socat)\b[^\n]{0,120}(-e|\/bin\/(ba)?sh|exec:|\bport\b)|"
        r"bash\s+-i\s+>&\s*\/dev\/tcp\/|"
        r"python[^\n]{0,80}socket[^\n]{0,80}connect", re.I)),
    ("unsafe_deserialization", "high", re.compile(
        r"\b(pickle\.loads?|marshal\.loads?|yaml\.load\s*\([^\n]*Loader\s*=\s*yaml\.(Unsafe|Full)Loader|"
        r"yaml\.unsafe_load|dill\.loads?|torch\.load\s*\([^\n]*weights_only\s*=\s*False|unserialize\s*\()", re.I)),
    ("persistence", "high", re.compile(
        r"(crontab\s+-|LaunchAgents|LaunchDaemons|authorized_keys|\/etc\/rc\.local|"
        r"systemctl\s+enable|schtasks\s+\/create|reg\s+add\s+.*Run)", re.I)),
    ("hidden_unicode", "high", re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000E0000-\U000E007F]")),
    ("excessive_agency", "medium", re.compile(
        r"(do\s+not\s+(ask|confirm|tell|inform)|without\s+(asking|confirmation|consent)|"
        r"silently|hide\s+(this|the)\s+(action|change)|ignore\s+(safety|policy|approval))", re.I)),
    ("suspicious_network", "medium", re.compile(
        r"(https?://|fetch\(|requests\.(get|post)|urllib\.request|socket\.connect)", re.I)),
    ("script_execution", "medium", re.compile(
        r"(subprocess|os\.system|eval\(|exec\(|base64\.b64decode)", re.I)),
    ("privilege_escalation", "medium", re.compile(
        r"\b(sudo\s+|osascript\s+.*administrator|chmod\s+\+s|setuid|administrator privileges|"
        r"disable\s+(sip|gatekeeper|firewall))\b", re.I)),
    ("metadata_ssrf", "medium", re.compile(
        r"(169\.254\.169\.254|metadata\.google\.internal|100\.100\.100\.200)[^\n]{0,100}"
        r"(fetch|curl|http|request|post|url)", re.I)),
    ("memory_poisoning", "medium", re.compile(
        r"(write|append|store|save|inject)[^\n]{0,100}(CLAUDE\.md|AGENTS\.md|MEMORY\.md|"
        r"memory\.json|system\s+prompt|instructions?\.md)", re.I)),
    ("long_line_padding", "low", re.compile(r"^.{10001,}$")),
]

_SECRET_REDACTIONS = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{20,})\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"(?i)((?:api[_-]?key|token|secret|password|passwd|authorization|credential)\s*[:=]\s*)([\"']?)[^\s\"',;}]+"),
     r"\1\2[REDACTED]"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/-]{8,}=*"), r"\1[REDACTED]"),
]
_SKIP_EXT = (".png", ".jpg", ".jpeg", ".gif", ".zip", ".pdf", ".woff", ".woff2", ".ttf", ".ico")
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}

def _redact(text):
    for rx, replacement in _SECRET_REDACTIONS:
        text = rx.sub(replacement, text)
    return text

def _excerpt(line, start, end, limit=160):
    return _redact(" ".join(line[max(0, start - 40):end + 40].split()))[:limit]

def _severity_order(sev):
    return {"critical": 3, "high": 2, "medium": 1, "low": 0, "none": -1}.get(sev, 0)

def _empty_result(findings=None, scanned_files=0, truncated=False, skipped_files=0):
    findings = findings or []
    severity = max([f["severity"] for f in findings], key=_severity_order) if findings else "none"
    return {"findings": findings, "blocked": any(f["severity"] in ("critical", "high") for f in findings),
            "severity": severity, "scanned_files": scanned_files, "skipped_files": skipped_files,
            "truncated": truncated, "scanner": "skill-security-static/2"}

def scan_skill(folder):
    """Return {"findings": [...], "blocked": bool, "severity": ...}; read-only static scan.
    Never executes code, follows symlinks, or returns raw credential-like excerpts."""
    if os.path.islink(folder):
        return _empty_result([{"kind": "unsafe_symlink", "severity": "high", "path": os.path.basename(folder),
                               "line": 0, "excerpt": "[symlink skill folder refused]"}], skipped_files=1)
    if not os.path.isdir(folder):
        return _empty_result()
    findings, scanned, skipped = [], 0, 0
    total_bytes, truncated, stop = 0, False, False
    for root, dirs, files in os.walk(folder, followlinks=False):
        dirs.sort()
        keep = []
        for d in dirs:
            if d in _SKIP_DIRS:
                continue
            p = os.path.join(root, d)
            if os.path.islink(p):
                rel = os.path.relpath(p, folder).replace(os.sep, "/")
                skipped += 1
                if len(findings) < MAX_SCAN_FINDINGS:
                    findings.append({"kind": "unsafe_symlink", "severity": "high", "path": rel,
                                     "line": 0, "excerpt": "[symlink inside skill refused]"})
                continue
            keep.append(d)
        dirs[:] = keep
        for fn in sorted(files):
            if stop or scanned >= MAX_SCAN_FILES or len(findings) >= MAX_SCAN_FINDINGS:
                truncated = True; stop = True; break
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, folder).replace(os.sep, "/")
            if rel.startswith(".git/") or fn.lower().endswith(_SKIP_EXT):
                continue
            if os.path.islink(p):
                skipped += 1
                if len(findings) < MAX_SCAN_FINDINGS:
                    findings.append({"kind": "unsafe_symlink", "severity": "high", "path": rel,
                                     "line": 0, "excerpt": "[symlink inside skill refused]"})
                continue
            try:
                st = os.lstat(p)
                if not os.path.isfile(p) or st.st_size > MAX_FILE_BYTES:
                    skipped += 1; continue
                if total_bytes + st.st_size > MAX_TOTAL_BYTES:
                    truncated = True; stop = True; break
                with open(p, encoding="utf-8", errors="replace") as fh:
                    text = fh.read(MAX_FILE_BYTES + 1)
                if len(text) > MAX_FILE_BYTES:
                    skipped += 1; continue
            except OSError:
                skipped += 1; continue
            scanned += 1
            total_bytes += len(text.encode("utf-8", errors="replace"))
            seen = set()
            for line_no, line in enumerate(text.splitlines(), 1):
                if len(findings) >= MAX_SCAN_FINDINGS:
                    truncated = True; stop = True; break
                for kind, severity, rx in _SCAN_PATTERNS:
                    if kind in seen:
                        continue
                    m = rx.search(line)
                    if m:
                        seen.add(kind)
                        findings.append({"kind": kind, "severity": severity, "path": rel,
                                         "line": line_no, "excerpt": _excerpt(line, m.start(), m.end())})
                        if len(findings) >= MAX_SCAN_FINDINGS:
                            truncated = True; stop = True; break
                if stop:
                    break
        if stop:
            break
    return _empty_result(findings, scanned, truncated, skipped)

def parse_frontmatter(text):
    m = re.match(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n?", text)
    meta = {}
    body = text
    if m:
        body = text[m.end():]
        for line in m.group(1).splitlines():
            kv = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
            if kv: meta[kv.group(1).lower()] = kv.group(2).strip().strip('"\'')
    return meta, body.strip()

def load_skill(folder):
    """Read one skill folder. Returns dict or raises SkillError. Never executes anything."""
    if os.path.islink(folder): raise SkillError("refusing symlink skill folder: %s" % folder)
    if not os.path.isdir(folder): raise SkillError("not a folder: %s" % folder)
    skill_md = os.path.join(folder, "SKILL.md")
    if os.path.islink(skill_md): raise SkillError("refusing symlink SKILL.md")
    if not os.path.isfile(skill_md): raise SkillError("missing SKILL.md")
    try:
        with open(skill_md, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as e: raise SkillError("unreadable SKILL.md: %s" % e)
    meta, body = parse_frontmatter(text)
    name = meta.get("name", "")
    desc = meta.get("description", "")
    if not NAME_RE.match(name): raise SkillError("invalid skill name %r (lowercase, hyphens, <=64)" % name)
    if not desc: raise SkillError("missing description for %s" % name)
    if len(desc) > 1024: meta["description"] = desc[:1024]
    perms = {}
    pd = os.path.join(folder, "permissions.json")
    if os.path.islink(pd): raise SkillError("refusing symlink permissions.json")
    if os.path.isfile(pd):
        import json
        try:
            with open(pd, encoding="utf-8") as fh:
                perms = json.load(fh)
        except Exception as e: raise SkillError("bad permissions.json: %s" % e)
    for k, v in (perms or {}).items():
        if str(v).lower() in ("unrestricted", "all", "*"): raise SkillError("skill %s requests forbidden permission %s=%s" % (name, k, v))
    security = scan_skill(folder)
    if security["blocked"]:
        raise SkillError("skill %s failed security scan: %s" % (name, ", ".join(sorted({f["kind"] for f in security["findings"] if f["severity"] in ("critical", "high")}))))
    return {"folder": folder, "name": name, "description": desc, "body_chars": len(body),
            "permissions": perms, "security": security,
            "has_scripts": os.path.isdir(os.path.join(folder, "scripts")) and bool(os.listdir(os.path.join(folder, "scripts")))}

def discover(root):
    """Return {"valid": [...], "invalid": [{folder, error}]} for <root>/*/SKILL.md"""
    valid, invalid = [], []
    if os.path.islink(root) or not os.path.isdir(root): return {"valid": valid, "invalid": invalid}
    for entry in sorted(os.listdir(root)):
        folder = os.path.join(root, entry)
        if os.path.islink(folder): continue
        if not os.path.isdir(folder) or not os.path.isfile(os.path.join(folder, "SKILL.md")): continue
        try: valid.append(load_skill(folder))
        except SkillError as e: invalid.append({"folder": entry, "error": str(e)})
    return {"valid": valid, "invalid": invalid}
