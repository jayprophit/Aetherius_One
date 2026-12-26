"""Stage 44 — fenced-content extraction and triage classification (atomic scope register v2).

Builds on harness/atomic_scope.py (v1: bullets, tables, obligation sentences). Adds:

  1. FENCED-BLOCK EXTRACTION — parses the content inside ``` fences that v1 deliberately
     skipped (681 lines across 41 sections): JSON documents (flattened key paths),
     YAML-like `key: value` lines, and generic code/diagram/text lines.
  2. SHORT-LINE RECOVERY — for sections that yielded zero atoms in v1, emits atoms from
     short enumeration lines (e.g. numbered lifecycle steps).
  3. TRIAGE CLASSIFICATION — assigns every atom a rule-based triage class
     (existing requirement / architecture / functional / non-functional / security /
     integration / research / duplicate-or-overlap / unresolved). This is a *candidate
     classification*, not semantic approval: unresolved atoms and every class remain
     subject to owner/reviewer triage.

v1 artifacts are left untouched (immutability); v2 files are new generations.
CLI:
    python3 -m harness.atomic_scope_ext --genesis-dir ../Genesis --a1-dir . \
        --out programme/reconciliation/atomic-scope
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from harness import atomic_scope as A

SCHEMA_V2 = "aetherius.atomic-scope-register/v2"
TRIAGE_SCHEMA = "aetherius.atomic-scope-triage/v1"
GAP_V2_SCHEMA = "aetherius.atomic-scope-gap-candidates/v2"

DECOR_RE = re.compile(r"^[\s\-=_*#|+\u2500-\u259f\u2190-\u21ff.]+$")
YAML_KV_RE = re.compile(r"^\s*([A-Za-z0-9_][\w.\-/ ]{0,60}?)\s*:\s*(.*)$")

TRIAGE_RULES = (
    ("non_functional_requirement_candidate",
     r"\b(performance|latency|throughput|scalab\w*|availab\w*|reliab\w*|usability|accessib\w*|"
     r"maintainab\w*|energy|power consumption|memory usage|benchmark\w*|uptime|sla\b)\b"),
    ("security_requirement_candidate",
     r"\b(encrypt\w*|decrypt\w*|authenticat\w*|authori[sz]\w*|permission\w*|sandbox\w*|security|"
     r"vulnerab\w*|threat|privacy|least privilege|audit log\w*|zero[- ]trust|key management|"
     r"secret\w*|attestation|signing)\b"),
    ("integration_requirement_candidate",
     r"\b(integrat\w*|interoperab\w*|api\b|apis\b|protocol\w*|connector\w*|bridge|webhook\w*|sync\w*|"
     r"third[- ]party|mcp\b|grpc\b|rest\b|graphql\b|external service\w*)\b"),
    ("research_requirement_candidate",
     r"\b(research\w*|experiment\w*|hypothes\w*|explor\w*|investigat\w*|quantum computing|"
     r"neuromorphic|photonic|biological computing)\b"),
    ("architecture_requirement_candidate",
     r"\b(kernel|microkernel|driver\w*|firmware|bootloader|uefi|bios|hal\b|hardware abstraction|"
     r"memory management|scheduler|file ?system\w*|virtuali[sz]\w*|hypervisor|namespace\w*|"
     r"syscall\w*|compositor|network stack|device model|page table\w*)\b"),
    ("functional_requirement_candidate",
     r"\b(must|shall|should|provides?|supports?|enables?|allows?|implements?|exposes?|offers?|"
     r"creates?|manages?|tracks?|handles?|stores?|renders?|displays?|routes?|validates?|"
     r"generates?|converts?|includes?|delivers?)\b"),
)
TRIAGE_COMPILED = tuple((n, re.compile(p, re.I)) for n, p in TRIAGE_RULES)


def meaningful(line: str) -> bool:
    t = line.strip()
    return bool(t) and not DECOR_RE.match(t)


def fenced_blocks(lines, start_line: int, end_line: int):
    """Return [(open_line_no, [(line_no, text), ...])] for ``` fenced blocks in the slice."""
    blocks, cur, in_f, open_ln = [], None, False, None
    for i, raw in enumerate(lines[start_line - 1:end_line]):
        ln = start_line + i
        t = raw.rstrip("\r\n")
        if A.FENCE_RE.match(t):
            if in_f:
                blocks.append((open_ln, cur))
                cur, in_f = None, False
            else:
                in_f, open_ln, cur = True, ln, []
            continue
        if in_f:
            cur.append((ln, t))
    return blocks


def _flatten_json(obj, prefix="", depth=0, out=None):
    out = [] if out is None else out
    if depth > 4 or len(out) > 400:
        return out
    if isinstance(obj, dict):
        for k, v in list(obj.items())[:60]:
            _flatten_json(v, f"{prefix}.{k}" if prefix else str(k), depth + 1, out)
    elif isinstance(obj, list):
        out.append(f"{prefix}: list[{len(obj)}]")
    else:
        s = str(obj)
        out.append(f"{prefix}: {s[:120] if s else '(empty)'}")
    return out


def _make_atom(source_id, section, ln, text, origin, fmt=None):
    text = A.strip_md(text)
    if len(text) < 3:
        return None
    clipped = text[:A.MAX_TEXT]
    atom = {
        "candidate_id": A.candidate_id(source_id, section["section"], ln, "ext|" + origin + "|" + clipped),
        "permanent_id_assigned": False,
        "candidate_kind": A.classify(text),
        "text": clipped,
        "text_truncated": len(text) > A.MAX_TEXT,
        "origin": origin,
        "owner_proposed": section.get("proposed_owner"),
        "section_subject_candidate_ids": section.get("candidate_requirement_ids", []),
        "span": {"source_id": source_id, "section": section["section"], "section_title": section["title"],
                 "line": ln, "end_line": ln, "subheading": "", "excerpt_sha256": A._excerpt_sha(text)},
        "status": "candidate_scope_unassessed",
        "independent_verified": False,
    }
    if fmt:
        atom["fenced_format"] = fmt
    return atom


def extract_fenced_atoms(source_id, section, lines) -> list:
    out = []
    for open_ln, block in fenced_blocks(lines, section["start_line"], section["end_line"]):
        items = [(ln, A.strip_md(t)) for ln, t in block if meaningful(t)]
        if not items:
            continue
        joined = "\n".join(t for _, t in items)
        parsed = None
        try:
            parsed = json.loads(joined)
        except Exception:
            parsed = None
        if parsed is not None:
            for kp in _flatten_json(parsed):
                a = _make_atom(source_id, section, open_ln, kp, "fenced_block", "json")
                if a:
                    out.append(a)
            continue
        kvs = [(ln, YAML_KV_RE.match(t)) for ln, t in items]
        kv_count = sum(1 for _, m in kvs if m and (m.group(2).strip() or m.group(1).strip()))
        if kv_count >= max(1, len(items) // 2):
            for ln, m in kvs:
                if not m:
                    continue
                txt = f"{m.group(1).strip()}: {m.group(2).strip()}".strip(": ")
                a = _make_atom(source_id, section, ln, txt, "fenced_block", "yaml_kv")
                if a:
                    out.append(a)
            continue
        for ln, t in items[:120]:
            a = _make_atom(source_id, section, ln, t, "fenced_block", "text")
            if a:
                out.append(a)
    return out


def extract_short_line_atoms(source_id, section, lines) -> list:
    """Recovery for sections with no atoms: short enumeration lines become atoms."""
    out = []
    for i, raw in enumerate(lines[section["start_line"] - 1:section["end_line"]]):
        ln = section["start_line"] + i
        t = A.strip_md(raw.rstrip("\r\n"))
        if not t or len(t) > 80:
            continue
        if A.FENCE_RE.match(raw) or A.HEADING_RE.match(raw) or t.startswith("|"):
            continue
        if meaningful(t):
            a = _make_atom(source_id, section, ln, t, "short_line_enumeration", None)
            if a:
                out.append(a)
    return out


def triage_class(atom) -> str:
    if atom.get("duplicate_group") and atom.get("disposition") == "unmatched_scope_candidate":
        return "duplicate_or_overlapping_candidate"
    d = atom.get("disposition")
    if d == "existing_requirement_candidate":
        return "existing_requirement_candidate"
    if d == "existing_architecture_candidate":
        return "architecture_requirement_candidate"
    text = atom.get("text", "")
    for name, rx in TRIAGE_COMPILED:
        if rx.search(text):
            return name
    return "unresolved_candidate"


def build_v2(genesis_dir: Path, a1_dir: Path):
    ledger, extra = A.build(genesis_dir, a1_dir)
    base_atoms = ledger["atoms"]
    loaded = extra["loaded"]
    by_section = {(c["source_id"], c["section"]): c for c in ledger["section_coverage"]}

    fenced_atoms, zero_atoms = [], []
    zero_sections = []
    for src in loaded["sources"]:
        for sec in src["sections"]:
            key = (src["source_id"], sec["section"])
            cov = by_section[key]
            fe = extract_fenced_atoms(src["source_id"], sec, src["lines"])
            fenced_atoms.extend(fe)
            if cov["atoms"] == 0 and not fe:
                zl = extract_short_line_atoms(src["source_id"], sec, src["lines"])
                zero_atoms.extend(zl)
                zero_sections.append({"anchor": f"{src['source_id']}:{sec['section']}", "title": sec["title"],
                                      "short_line_atoms": len(zl)})

    # reconcile new atoms against the typed registers, using the same rule set as v1
    inf_items = [{"id": r["requirement_id"], "name": r.get("name") or ""} for r in
                 json.loads((Path(a1_dir) / "registry/REQUIREMENT_CROSSWALK.json").read_text())["requirements"]]
    gmr = json.loads((Path(a1_dir) / "programme/registries/GMR_MASTER_ITEMS.json").read_text())["items"]
    aos = json.loads((Path(a1_dir) / "programme/registries/AOS_CAPABILITIES.38848.json").read_text())["blocks"]
    A.reconcile_atoms(fenced_atoms + zero_atoms, A.RegisterIndex(inf_items),
                      A.RegisterIndex([{"id": g["id"], "name": g.get("name", "")} for g in gmr]),
                      A.RegisterIndex([{"id": b["id"], "name": b.get("name", "")} for b in aos]))

    all_atoms = list(base_atoms) + fenced_atoms + zero_atoms
    seen = set()
    for a in all_atoms:  # ids must stay unique across generations
        cid, n = a["candidate_id"], 1
        while cid in seen:
            n += 1
            cid = f"{a['candidate_id']}-{n}"
        a["candidate_id"] = cid
        seen.add(cid)
        a["triage_class"] = triage_class(a)

    triage_counts = A._count(a["triage_class"] for a in all_atoms)
    by_origin = A._count(a["origin"] for a in all_atoms)
    v2 = {
        "schema": SCHEMA_V2,
        "task_id": "TASK-SCOPE-ATOMIC-TRIAGE",
        "supersedes_register": "programme/reconciliation/atomic-scope/ATOMIC_SCOPE_CANDIDATES.v1.json (unchanged)",
        "generated_by": "harness/atomic_scope_ext.py (deterministic, stdlib only)",
        "source": ledger["source"],
        "limits": list(ledger["limits"]) + [
            "Triage classes are rule-based candidates, not semantic approval; unresolved atoms require reviewer/owner triage.",
            "Fenced blocks are parsed mechanically (JSON flattening, key: value lines, raw text lines); formatting context is not interpreted.",
            "No new permanent IDs assigned; all candidate IDs remain register-local.",
        ],
        "counts": {
            "v1_atoms": len(base_atoms), "fenced_atoms": len(fenced_atoms), "short_line_atoms_for_zero_sections": len(zero_atoms),
            "atoms_total": len(all_atoms), "by_origin": by_origin, "triage_classes": triage_counts,
            "zero_atom_sections_in_v1": len([c for c in ledger["section_coverage"] if c["atoms"] == 0]),
            "zero_atom_sections_recovered": sum(1 for z in zero_sections if z["short_line_atoms"] > 0),
            "fenced_blocks_parsed": sum(1 for src in loaded["sources"] for sec in src["sections"]
                                        for _ in fenced_blocks(src["lines"], sec["start_line"], sec["end_line"])),
        },
        "zero_section_recovery": zero_sections,
        "atoms": all_atoms,
    }

    # triage register: class -> candidate ids (bounded lists with counts)
    triage = {"schema": TRIAGE_SCHEMA, "task_id": "TASK-SCOPE-ATOMIC-TRIAGE",
              "note": "Rule-based triage classes; unresolved and duplicate candidates need human/reviewer decisions.",
              "counts": triage_counts,
              "by_class": {c: [a["candidate_id"] for a in all_atoms if a["triage_class"] == c][:400] for c in triage_counts},
              "unresolved_total": triage_counts.get("unresolved_candidate", 0)}
    return v2, triage


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--genesis-dir", required=True)
    ap.add_argument("--a1-dir", default=".")
    ap.add_argument("--out", default="programme/reconciliation/atomic-scope")
    args = ap.parse_args(argv)
    out_dir = Path(args.a1_dir) / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    v2, triage = build_v2(Path(args.genesis_dir), Path(args.a1_dir))
    files = {}
    for name, obj in (("ATOMIC_SCOPE_CANDIDATES.v2.json", v2), ("ATOMIC_SCOPE_TRIAGE.v1.json", triage)):
        p = out_dir / name
        p.write_text(json.dumps(obj, indent=1) + "\n")
        files[name] = {"bytes": p.stat().st_size, "sha256": A.sha256_bytes(p.read_bytes())}
    md = ["# Atomic scope register v2 — fenced extraction and triage (TASK-SCOPE-ATOMIC-TRIAGE)\n",
          "v1 register is unchanged; this generation adds fenced-block content and triage classes.\n",
          "| Measure | Count |", "|---|---:|"]
    for k, v in v2["counts"].items():
        if isinstance(v, (int, str)):
            md.append(f"| {k} | {v} |")
    md.append("\n## Triage classes\n")
    md.append("| Class | Atoms |")
    md.append("|---|---:|")
    for k, v in v2["counts"]["triage_classes"].items():
        md.append(f"| {k} | {v} |")
    md.append("\n## Limits\n")
    for l in v2["limits"]:
        md.append(f"- {l}")
    p = out_dir / "ATOMIC_SCOPE_SUMMARY.v2.md"
    p.write_text("\n".join(md) + "\n")
    files[p.name] = {"bytes": p.stat().st_size, "sha256": A.sha256_bytes(p.read_bytes())}
    print(json.dumps({"counts": v2["counts"], "files": files}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
