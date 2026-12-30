"""Atomic scope extraction from the recovered Genesis historical handoffs.

Stage 40 — TASK-SCOPE-ATOMIC (Aetherius_One programme).

Reads the two owner handoff text files through a Genesis checkout (source of record:
jayprophit/Genesis commit 9ff0b2316be513303b1a02f58269b8c18c03c9a4), verifies their exact
SHA-256 bytes and the 145 indexed section digests, then emits atomic, provenance-tagged
scope candidates and reconciles them against the existing typed registers
(INF 620 requirements, GMR 3433 architecture entries, AOS 197 capability blocks).

Design limits (deliberate):
* No new permanent requirement / feature / gap IDs are assigned. Candidate identifiers are
  register-local ("ATOMIC-CAND-*", "GAPCAND-ATOMIC-*"), marked ``permanent_id_assigned: false``.
* Nothing here is implementation evidence, test evidence or independent acceptance.
* Extraction is deterministic and rule-based (no model inference); the rules are data in this
  module so they can be reviewed and tested.
* Exhaustive Genesis conversation-folder coverage is NOT achieved by consuming two files.

CLI (from the Aetherius_One repo root):

    python3 -m harness.atomic_scope --genesis-dir ../Genesis --out programme/reconciliation/atomic-scope
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

GENESIS_COMMIT = "9ff0b2316be513303b1a02f58269b8c18c03c9a4"
SOURCES = (
    ("master", "docs/historical/GENESIS_MASTER_HANDOFF_2026-12-25.txt",
     "a1ac243c60587d50099ec14b4b936e1f7f3bb397545f639bf36f31d1cbccc6e4", 107480),
    ("low-bit", "docs/historical/GENESIS_LOW_BIT_VIRTUAL_CLOUD_HANDOFF_2026-12-25.txt",
     "b80c4d7baf688afd6c317ef2d194ea9ddb1976c3dea0fdcefb4d902f22497a3b", 42964),
)
INDEX_PATH = "docs/historical/HANDOFF_SECTION_INDEX.v1.json"

SCHEMA = "aetherius.atomic-scope-register/v1"
UNMATCHED_SCHEMA = "aetherius.atomic-scope-unmatched/v1"
GAP_SCHEMA = "aetherius.atomic-scope-gap-candidates/v1"
SUMMARY_SCHEMA = "aetherius.atomic-scope-summary/v1"

MAX_TEXT = 400


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------- source loading
def load_verified_sources(genesis_dir: Path):
    """Verify file bytes and section digests against the Genesis index. Returns (sources, index, files)."""
    genesis_dir = Path(genesis_dir)
    index_raw = (genesis_dir / INDEX_PATH).read_bytes()
    index = json.loads(index_raw)
    if index.get("section_count") != 145:
        raise ValueError("unexpected section_count in index")
    files = {}
    loaded = []
    for source_id, rel, want_sha, want_size in SOURCES:
        raw = (genesis_dir / rel).read_bytes()
        if len(raw) != want_size or sha256_bytes(raw) != want_sha:
            raise ValueError(f"source integrity failure: {source_id}")
        files[source_id] = {"path": rel, "sha256": want_sha, "bytes": want_size, "raw": raw}
        idx_src = next(s for s in index["sources"] if s["source_id"] == source_id)
        byte_lines = raw.splitlines(keepends=True)
        for sec in idx_src["sections"]:
            if sha256_bytes(b"".join(byte_lines[sec["start_line"] - 1:sec["end_line"]])) != sec["sha256"]:
                raise ValueError(f"section digest failure: {source_id}:{sec['section']}")
        lines = raw.decode("utf-8").splitlines(keepends=True)
        if len(lines) != len(byte_lines):
            raise ValueError("line split mismatch between bytes and text decoding")
        loaded.append({"source_id": source_id, "lines": lines, "sections": idx_src["sections"],
                       "sha256": want_sha, "bytes": want_size, "path": rel})
    return {"sources": loaded, "index": index, "index_sha256": sha256_bytes(index_raw),
            "index_bytes": len(index_raw)}


# --------------------------------------------------------------------------- text rules
BULLET_RE = re.compile(r"^(\s*)(?:[-*+\u2022]|\d+[.)])\s+(.*)$")
HEADING_RE = re.compile(r"^\s*#{1,6}\s+(.*)$")
BOLD_ONLY_RE = re.compile(r"^\s*\*\*(.+?)\*\*\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}")
FENCE_RE = re.compile(r"^\s*```")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

OBLIGATION_RE = re.compile(
    r"\b(must|shall|should|required?|requires?|needs?|supports?|implements?|implemented|provides?|"
    r"enables?|ensures?|allows?|includes?|include|maintains?|preserves?|exposes?|integrates?|"
    r"routes?|validates?|persists?|renders?|stores?|exports?|imports?|detects?|recovers?|"
    r"tests?|verified|verify|handles?|tracks?|records?|enforces?|prevents?|rejects?|accepts?)\b",
    re.I)

KIND_RULES = (
    ("test_criterion", r"\b(test|tests|testing|verification|verified|acceptance|benchmark\w*|regression|assert\w*)\b"),
    ("driver", r"\b(driver|firmware|bootloader|uefi|bios|microcode|hal\b|hardware abstraction)\b"),
    ("hardware", r"\b(cpu|gpu|npu|tpu|qpu|fpga|asic|arm64|aarch64|riscv|risc-v|x86|sensor|actuator|"
                 r"battery|thermal|device|hardware|memory controller|nvme|usb|pcie|peripheral|physical)\b"),
    ("third_party", r"\b(fork|forks|external provider|openrouter|anthropic|openai|github|vercel|supabase|"
                    r"third[- ]party|licen[cs]e|upstream|vendor)\b"),
    ("dependency", r"\b(depend\w*|requires?|library|libraries|package|packages|import\w*|dependenc\w*)\b"),
    ("api", r"\b(api|apis|endpoint\w*|sdk|grpc|graphql|rest|webhook\w*|mcp\b|protocol\w*|interface\w*|schema\w*)\b"),
    ("ui", r"\b(ui\b|ux\b|screen\w*|editor|compositor|widget\w*|theme\w*|accessib\w*|keyboard|touch|voice|"
            r"layout|dashboard|panel\w*|button\w*|menu\w*|setting screen)\b"),
    ("plugin", r"\b(plugin\w*|extension\w*|add-on\w*|addon\w*)\b"),
    ("setting", r"\b(setting\w*|config\w*|preference\w*|toggle\w*|policy|policies)\b"),
    ("asset", r"\b(asset\w*|icon\w*|font\w*|image\w*|audio|midi|video|texture\w*|3d model\w*|sprite\w*)\b"),
    ("research", r"\b(research\w*|experiment\w*|hypothes\w*|explor\w*|investigat\w*|study|studies|science|scientific)\b"),
    ("mechanism", r"\b(mechanism\w*|loop|scheduler|pipeline\w*|engine\w*|sync\w*|encrypt\w*|compress\w*|"
                  r"rout\w*|lease\w*|queue\w*|cache\w*|index\w*|ledger|journal\w*|orchestrat\w*|dispatch\w*|"
                  r"arbitrat\w*|schedul\w*)\b"),
    ("component", r"\b(module\w*|component\w*|service\w*|subsystem\w*|kernel|runtime|server|client|bridge|"
                  r"store|registry|registries|harness|framework|platform|repository|repositories)\b"),
)
KIND_PATTERNS = tuple((k, re.compile(p, re.I)) for k, p in KIND_RULES)

STOPWORDS = frozenset("""
a an the and or of to in on for with by as at from that this these those it its is are was were be been
being have has had do does did will would can could should must may might shall not no nor but if then
than so such into over under about after before between during through via per each every any all some
more most other others own same very also just only both few many much new now old one two three
system systems project projects capability capabilities feature features ability able support supports
supported provide provides provided implement implemented implements implementation require requires
required requirement requirements use used using make makes made work works working allow allows
ensure ensures include includes including based within without across while where when which who whom
their there here they them his her our your you we us i me my mine ours theirs
""".split())


def tokens(text: str):
    return {w for w in re.findall(r"[a-z0-9][a-z0-9\-]{2,}", text.lower()) if len(w) >= 4 and w not in STOPWORDS}


def strip_md(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^\s*[-*+\u2022]\s+", "", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def classify(text: str) -> str:
    for kind, rx in KIND_PATTERNS:
        if rx.search(text):
            return kind
    return "scope_statement"


def candidate_id(source_id: str, section: int, line: int, text: str) -> str:
    norm = " ".join(text.strip().lower().split())
    basis = f"{source_id}|{section}|{line}|{norm}"
    return "ATOMIC-CAND-" + hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]


def _excerpt_sha(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def count_fenced_lines(lines, start_line: int, end_line: int) -> int:
    """Count lines inside ``` fences in the section slice (content deliberately not extracted)."""
    in_fence = False
    c = 0
    for raw in lines[start_line - 1:end_line]:
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            c += 1
    return c


# --------------------------------------------------------------------------- extraction
def extract_section_atoms(source_id: str, section: dict, lines) -> list:
    """Return atomic candidates for one indexed section slice (lines are full-file lines)."""
    start_line = section["start_line"]  # 1-based inclusive
    end_line = section["end_line"]
    slice_lines = [l.rstrip("\r\n") for l in lines[start_line - 1:end_line]]

    atoms = []
    subhead = ""
    in_fence = False
    i = 0
    n = len(slice_lines)

    def add(line_no: int, text: str, origin: str, end_line_no=None, table=None):
        text = strip_md(text)
        if len(text) < 8:
            return
        clipped = text[:MAX_TEXT]
        atom = {
            "candidate_id": candidate_id(source_id, section["section"], line_no, clipped),
            "permanent_id_assigned": False,
            "candidate_kind": classify(text),
            "text": clipped,
            "text_truncated": len(text) > MAX_TEXT,
            "origin": origin,
            "owner_proposed": section.get("proposed_owner"),
            "section_subject_candidate_ids": section.get("candidate_requirement_ids", []),
            "span": {
                "source_id": source_id,
                "section": section["section"],
                "section_title": section["title"],
                "line": line_no,
                "end_line": end_line_no if end_line_no is not None else line_no,
                "subheading": subhead,
                "excerpt_sha256": _excerpt_sha(text),
            },
            "status": "candidate_scope_unassessed",
            "independent_verified": False,
        }
        if table:
            atom["table"] = table
        atoms.append(atom)

    while i < n:
        raw = slice_lines[i]
        line_no = start_line + i
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        stripped = raw.strip()
        if not stripped:
            i += 1
            continue
        # headings / bold single-line subheads become context, not atoms
        m = HEADING_RE.match(raw)
        if m:
            subhead = strip_md(m.group(1))[:120]
            i += 1
            continue
        m = BOLD_ONLY_RE.match(raw)
        if m and len(strip_md(m.group(1))) <= 90 and not OBLIGATION_RE.search(m.group(1)):
            subhead = strip_md(m.group(1))[:120]
            i += 1
            continue
        # tables
        if stripped.startswith("|"):
            block = []
            while i < n and slice_lines[i].strip().startswith("|"):
                block.append((start_line + i, slice_lines[i].strip()))
                i += 1
            rows = []
            for ln, r in block:
                if TABLE_SEP_RE.match(r):
                    continue
                cells = [c.strip() for c in r.strip("|").split("|")]
                rows.append((ln, cells))
            if len(rows) >= 2:
                header = rows[0][1]
                for ln, cells in rows[1:]:
                    pairs = [f"{h or 'col'}: {c}" for h, c in zip(header, cells) if c]
                    txt = "; ".join(pairs) if pairs else "; ".join([c for c in cells if c])
                    add(ln, txt, "table_row", table={"header": header, "cells": cells})
            elif rows:
                ln, cells = rows[0]
                add(ln, "; ".join(c for c in cells if c), "table_row")
            continue
        # bullets / numbered items
        m = BULLET_RE.match(raw)
        if m:
            indent = len(m.group(1).replace("\t", "    "))
            text = m.group(2)
            origin = "nested_bullet" if indent >= 2 else "bullet"
            # continuation lines that are indented more than the bullet and not new bullets
            j = i + 1
            extra = []
            while j < n:
                nxt = slice_lines[j]
                if not nxt.strip():
                    break
                if BULLET_RE.match(nxt) or HEADING_RE.match(nxt) or nxt.strip().startswith("|") or FENCE_RE.match(nxt):
                    break
                if len(nxt) - len(nxt.lstrip()) > indent:
                    extra.append(nxt.strip())
                    j += 1
                else:
                    break
            full = " ".join([text] + extra)
            add(line_no, full, origin, end_line_no=start_line + (j - 1 if extra else i))
            i = j
            continue
        # paragraph block
        block = []
        j = i
        while j < n:
            nxt = slice_lines[j]
            if not nxt.strip() or BULLET_RE.match(nxt) or HEADING_RE.match(nxt) or nxt.strip().startswith("|") or FENCE_RE.match(nxt):
                break
            block.append((start_line + j, nxt.strip()))
            j += 1
        if block:
            para = " ".join(t for _, t in block)
            first_ln, last_ln = block[0][0], block[-1][0]
            for sent in SENTENCE_SPLIT.split(strip_md(para)):
                if len(sent) >= 25 and OBLIGATION_RE.search(sent):
                    add(first_ln, sent, "paragraph_sentence", end_line_no=last_ln)
            i = j
            continue
        i += 1

    # de-duplicate identical candidate ids inside a section (same line & text repeats)
    seen = set()
    uniq = []
    for a in atoms:
        if a["candidate_id"] in seen:
            continue
        seen.add(a["candidate_id"])
        uniq.append(a)
    return uniq


# --------------------------------------------------------------------------- reconciliation
class RegisterIndex:
    """Inverted token index over a typed register for deterministic candidate matching."""

    def __init__(self, items, id_key="id", name_key="name"):
        self.items = items
        self.by_id = {}
        self.tokens = {}
        self.inv = {}
        for it in items:
            rid = it[id_key]
            name = str(it.get(name_key) or "")
            self.by_id[rid] = it
            toks = tokens(name)
            self.tokens[rid] = toks
            for t in toks:
                self.inv.setdefault(t, []).append(rid)

    def match(self, text: str, min_overlap: int = 1, top: int = 5):
        toks = tokens(text)
        if not toks:
            return []
        counts = {}
        for t in toks:
            for rid in self.inv.get(t, ()):
                counts[rid] = counts.get(rid, 0) + 1
        scored = []
        for rid, shared in counts.items():
            if shared < min_overlap:
                continue
            rt = self.tokens[rid]
            union = len(toks | rt) or 1
            jac = shared / union
            containment = shared / len(rt) if rt else 0.0
            if jac >= 0.5 or (len(rt) >= 2 and containment >= 0.75) or (len(rt) == 1 and shared >= 1 and jac >= 0.34):
                scored.append({"id": rid, "jaccard": round(jac, 3), "containment": round(containment, 3),
                               "shared_tokens": shared})
        scored.sort(key=lambda s: (-s["jaccard"], -s["containment"], s["id"]))
        return scored[:top]


def reconcile_atoms(atoms, inf_index, gmr_index, aos_index):
    for a in atoms:
        text = a["text"]
        inf = inf_index.match(text, min_overlap=1, top=4)
        gmr = gmr_index.match(text, min_overlap=2, top=4) if len(tokens(text)) >= 2 else []
        aos = aos_index.match(text, min_overlap=1, top=4)
        a["matches"] = {"inf": inf, "gmr": gmr, "aos": aos}
        if inf:
            a["disposition"] = "existing_requirement_candidate"
        elif aos or gmr:
            a["disposition"] = "existing_architecture_candidate"
        else:
            a["disposition"] = "unmatched_scope_candidate"
    return atoms


# --------------------------------------------------------------------------- build
def build(genesis_dir: Path, a1_dir: Path, genesis_commit: str = GENESIS_COMMIT) -> dict:
    a1_dir = Path(a1_dir)
    loaded = load_verified_sources(genesis_dir)
    crosswalk = json.loads((a1_dir / "registry/REQUIREMENT_CROSSWALK.json").read_text())
    inf_items = [{"id": r["requirement_id"], "name": r.get("name") or ""} for r in crosswalk["requirements"]]
    gmr = json.loads((a1_dir / "programme/registries/GMR_MASTER_ITEMS.json").read_text())["items"]
    aos = json.loads((a1_dir / "programme/registries/AOS_CAPABILITIES.38848.json").read_text())["blocks"]
    tasks = json.loads((a1_dir / "programme/TASKS.json").read_text())["tasks"]
    inf_to_batch = {}
    for t in tasks:
        for ref in t.get("source_refs", []):
            if re.fullmatch(r"INF-\d{3}", ref):
                inf_to_batch.setdefault(ref, []).append(t["task_id"])

    inf_index = RegisterIndex(inf_items)
    gmr_index = RegisterIndex([{"id": g["id"], "name": g.get("name", "")} for g in gmr])
    aos_index = RegisterIndex([{"id": b["id"], "name": b.get("name", "")} for b in aos])

    all_atoms = []
    coverage = []
    for src in loaded["sources"]:
        for sec in src["sections"]:
            atoms = extract_section_atoms(src["source_id"], sec, src["lines"])
            reconcile_atoms(atoms, inf_index, gmr_index, aos_index)
            for a in atoms:
                linked = []
                for m in a["matches"]["inf"]:
                    linked.extend(inf_to_batch.get(m["id"], []))
                a["elaboration_batch_tasks"] = sorted(set(linked))
            all_atoms.extend(atoms)
            fenced = count_fenced_lines(src["lines"], sec["start_line"], sec["end_line"])
            coverage.append({
                "source_id": src["source_id"], "section": sec["section"], "title": sec["title"],
                "fenced_lines_skipped": fenced,
                "coverage_gap_flag": "zero_atoms_manual_review" if not atoms else None,
                "proposed_owner": sec.get("proposed_owner"),
                "start_line": sec["start_line"], "end_line": sec["end_line"],
                "section_sha256": sec["sha256"],
                "atoms": len(atoms),
                "kinds": _count(a["candidate_kind"] for a in atoms),
                "dispositions": _count(a["disposition"] for a in atoms),
            })

    # duplicate / repeated-content relationships (do not merge or delete; record relation only)
    dup_groups = {}
    for a in all_atoms:
        dup_groups.setdefault(" ".join(a["text"].lower().split()), []).append(a)
    dup_index = 0
    dup_atoms = 0
    for text, group in dup_groups.items():
        if len(group) < 2:
            continue
        dup_index += 1
        gid = f"DUP-ATOMIC-{dup_index:03d}"
        ids = [a["candidate_id"] for a in group]
        for a in group:
            a["duplicate_group"] = gid
            a["related_candidate_ids"] = [i for i in ids if i != a["candidate_id"]]
            a["relation"] = "repeated_content_same_text"
        dup_atoms += len(group)

    by_kind = _count(a["candidate_kind"] for a in all_atoms)
    by_disp = _count(a["disposition"] for a in all_atoms)
    inf_referenced = sorted({m["id"] for a in all_atoms for m in a["matches"]["inf"]})
    gmr_referenced = sorted({m["id"] for a in all_atoms for m in a["matches"]["gmr"]})
    aos_referenced = sorted({m["id"] for a in all_atoms for m in a["matches"]["aos"]})
    zero_atom_sections = [f"{c['source_id']}:{c['section']}" for c in coverage if c["atoms"] == 0]

    ledger = {
        "schema": SCHEMA,
        "task_id": "TASK-SCOPE-ATOMIC",
        "generated_by": "harness/atomic_scope.py (deterministic, stdlib only)",
        "source": {
            "repository": "jayprophit/Genesis",
            "commit": genesis_commit,
            "files": [{"source_id": s["source_id"], "path": s["path"], "sha256": s["sha256"], "bytes": s["bytes"]}
                      for s in loaded["sources"]],
            "section_index": {"path": INDEX_PATH, "sha256": loaded["index_sha256"], "bytes": loaded["index_bytes"]},
            "requirement_baseline": "registry/REQUIREMENT_CROSSWALK.json (620 INF, Aetherius_One main a19a4b9e741e)",
            "other_registers": ["programme/registries/GMR_MASTER_ITEMS.json (3433)",
                                "programme/registries/AOS_CAPABILITIES.38848.json (197)"],
        },
        "limits": [
            "Candidate identifiers are register-local and NOT permanent requirement/feature/gap IDs.",
            "Candidate scope is unassessed for implementation, testing and acceptance (all false/unverified).",
            "Matching is lexical (token overlap) and may miss semantic matches or produce false candidates.",
            "Only the two recovered handoff files are consumed; exhaustive Genesis conversation coverage is not claimed.",
            "No implementation, parity or acceptance claim is made for any atom.",
        ],
        "counts": {
            "sections": len(coverage),
            "atoms": len(all_atoms),
            "by_kind": by_kind,
            "by_disposition": by_disp,
            "distinct_inf_referenced": len(inf_referenced),
            "distinct_gmr_referenced": len(gmr_referenced),
            "distinct_aos_referenced": len(aos_referenced),
            "sections_with_zero_atoms": len(zero_atom_sections),
            "fenced_lines_skipped_total": sum(c["fenced_lines_skipped"] for c in coverage),
            "sections_with_fenced_content": sum(1 for c in coverage if c["fenced_lines_skipped"] > 0),
            "duplicate_text_groups": dup_index,
            "atoms_in_duplicate_groups": dup_atoms,
            "superseded_relations_identified": 0,
        },
        "section_coverage": coverage,
        "atoms": all_atoms,
    }
    return ledger, {"inf_referenced": inf_referenced, "gmr_referenced": gmr_referenced,
                    "aos_referenced": aos_referenced, "zero_atom_sections": zero_atom_sections,
                    "loaded": loaded}


def _count(it):
    out = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def build_unmatched(ledger) -> dict:
    rows = []
    for a in ledger["atoms"]:
        if a["disposition"] == "unmatched_scope_candidate":
            rows.append({"candidate_id": a["candidate_id"], "candidate_kind": a["candidate_kind"],
                         "owner_proposed": a["owner_proposed"], "text": a["text"], "span": a["span"]})
    return {"schema": UNMATCHED_SCHEMA, "task_id": "TASK-SCOPE-ATOMIC",
            "note": "Unmatched atoms have no existing INF/GMR/AOS record by lexical matching. They are gap CANDIDATES, not approved gaps or tasks.",
            "count": len(rows), "atoms": rows}


def build_gap_candidates(ledger) -> dict:
    """Tracked gap candidates: unmatched scope grouped by (owner_proposed, candidate_kind) with provenance."""
    groups = {}
    for a in ledger["atoms"]:
        if a["disposition"] != "unmatched_scope_candidate":
            continue
        key = (a["owner_proposed"] or "unassigned", a["candidate_kind"])
        g = groups.setdefault(key, {"owner_proposed": key[0], "candidate_kind": key[1], "count": 0,
                                    "sections": set(), "candidate_ids": []})
        g["count"] += 1
        g["sections"].add(f"{a['span']['source_id']}:{a['span']['section']}")
        g["candidate_ids"].append(a["candidate_id"])
    out = []
    for idx, g in enumerate(sorted(groups.values(), key=lambda x: (-x["count"], x["owner_proposed"], x["candidate_kind"])), 1):
        out.append({
            "gap_candidate_id": f"GAPCAND-ATOMIC-{idx:03d}",
            "permanent_id_assigned": False,
            "owner_proposed": g["owner_proposed"],
            "candidate_kind": g["candidate_kind"],
            "atom_count": g["count"],
            "source_sections": sorted(g["sections"]),
            "candidate_ids": g["candidate_ids"],
            "candidate_ids_truncated": False,
            "status": "candidate_gap_awaiting_owner_triage",
            "independent_verified": False,
        })
    return {"schema": GAP_SCHEMA, "task_id": "TASK-SCOPE-ATOMIC", "count": len(out), "gap_candidates": out}


def write_outputs(ledger, extra, out_dir: Path):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    unmatched = build_unmatched(ledger)
    gaps = build_gap_candidates(ledger)
    files = {}
    def w(name, obj):
        p = out_dir / name
        p.write_text(json.dumps(obj, indent=1, sort_keys=False) + "\n")
        files[name] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}
    w("ATOMIC_SCOPE_CANDIDATES.v1.json", ledger)
    w("ATOMIC_SCOPE_UNMATCHED.v1.json", unmatched)
    w("ATOMIC_SCOPE_GAP_CANDIDATES.v1.json", gaps)

    c = ledger["counts"]
    md = []
    md.append("# Atomic scope extraction — TASK-SCOPE-ATOMIC\n")
    md.append(f"Source: jayprophit/Genesis `{ledger['source']['commit']}` — two recovered handoff files, 145 indexed sections.\n")
    md.append("**Not permanent IDs. Not implementation evidence. Not acceptance.** Candidate IDs are register-local (`ATOMIC-CAND-*`, `GAPCAND-ATOMIC-*`).\n")
    md.append("## Counts\n")
    md.append("| Measure | Count |")
    md.append("|---|---:|")
    md.append(f"| Sections covered | {c['sections']} / 145 |")
    md.append(f"| Atomic candidate scope items | {c['atoms']} |")
    md.append(f"| Matched an existing INF requirement (lexical candidate) | {c['by_disposition'].get('existing_requirement_candidate', 0)} |")
    md.append(f"| Matched an existing GMR/AOS architecture record only | {c['by_disposition'].get('existing_architecture_candidate', 0)} |")
    md.append(f"| Unmatched scope candidates | {c['by_disposition'].get('unmatched_scope_candidate', 0)} |")
    md.append(f"| Distinct INF requirements referenced | {c['distinct_inf_referenced']} / 620 |")
    md.append(f"| Distinct GMR entries referenced | {c['distinct_gmr_referenced']} / 3433 |")
    md.append(f"| Distinct AOS capability blocks referenced | {c['distinct_aos_referenced']} / 197 |")
    md.append(f"| Sections yielding zero atoms (manual review flagged) | {c['sections_with_zero_atoms']} |")
    md.append(f"| Fenced code lines not extracted (coverage gap) | {c['fenced_lines_skipped_total']} in {c['sections_with_fenced_content']} sections |")
    md.append(f"| Repeated-text duplicate groups (relationship recorded, not merged) | {c['duplicate_text_groups']} groups / {c['atoms_in_duplicate_groups']} atoms |")
    md.append("\n## By candidate kind\n")
    md.append("| Kind | Atoms |")
    md.append("|---|---:|")
    for k, v in c["by_kind"].items():
        md.append(f"| {k} | {v} |")
    md.append("\n## By disposition\n")
    md.append("| Disposition | Atoms |")
    md.append("|---|---:|")
    for k, v in c["by_disposition"].items():
        md.append(f"| {k} | {v} |")
    md.append("\n## Gap candidates (per owner × kind, awaiting owner triage)\n")
    md.append("| Gap candidate | Owner | Kind | Atoms |")
    md.append("|---|---|---|---:|")
    for g in gaps["gap_candidates"]:
        md.append(f"| {g['gap_candidate_id']} | {g['owner_proposed']} | {g['candidate_kind']} | {g['atom_count']} |")
    md.append("\n## Deduplication decisions\n")
    md.append("- Repeated identical atom text is grouped under a `DUP-ATOMIC-NNN` group and cross-linked via `related_candidate_ids`; nothing is merged or deleted.")
    md.append("- Atoms matched to >1 existing register record keep every match with its score (no single forced match).")
    md.append("- No superseded relationships were inferred; the sources do not state any (count 0, none invented).")
    if extra["zero_atom_sections"]:
        md.append("\n## Sections yielding no atomic candidates (manual review needed)\n")
        md.append(", ".join(extra["zero_atom_sections"]))
    md.append("\n## Limits\n")
    for l in ledger["limits"]:
        md.append(f"- {l}")
    md.append("")
    p = out_dir / "ATOMIC_SCOPE_SUMMARY.md"
    p.write_text("\n".join(md) + "\n")
    files["ATOMIC_SCOPE_SUMMARY.md"] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}
    return files, unmatched, gaps


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--genesis-dir", required=True)
    ap.add_argument("--a1-dir", default=".")
    ap.add_argument("--out", default="programme/reconciliation/atomic-scope")
    args = ap.parse_args(argv)
    ledger, extra = build(Path(args.genesis_dir), Path(args.a1_dir))
    files, unmatched, gaps = write_outputs(ledger, extra, Path(args.a1_dir) / args.out)
    print(json.dumps({"counts": ledger["counts"], "files": files}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
