"""Stage 69 browser-automation contract and evidence recorder.

The app's WebKit browser tools are the qualified interactive browser backend on
this device; this module records browser actions/evidence and verifies complete,
exactly-once record extraction so browser qualification results are auditable and
replayable. It does not bypass platform permissions or automate authentication
credentials.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path


class BrowserEvidenceError(ValueError):
    pass


class BrowserEvidenceRecorder:
    def __init__(self, session_id: str, backend: str = "pi-app-webkit"):
        if not session_id:
            raise BrowserEvidenceError("session_id required")
        self.session_id = session_id
        self.backend = backend
        self.actions = []
        self.screenshots = []
        self.started = time.time()

    def record(self, action: str, *, url: str | None = None, target: str | None = None,
               result_digest: str | None = None, detail: dict | None = None) -> dict:
        entry = {
            "seq": len(self.actions) + 1,
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "action": action,
            "url": url,
            "target": target,
            "result_digest": result_digest,
            "detail": detail or {},
        }
        self.actions.append(entry)
        return entry

    def add_screenshot(self, label: str, sha256: str | None = None, url: str | None = None) -> dict:
        rec = {"label": label, "url": url, "sha256": sha256,
               "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self.screenshots.append(rec)
        return rec

    def export(self) -> dict:
        payload = {"schema": "aetherius.browser-evidence/v1", "session_id": self.session_id,
                   "backend": self.backend, "actions": self.actions, "screenshots": self.screenshots,
                   "action_count": len(self.actions)}
        payload["evidence_digest"] = "sha256:" + hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return payload


def verify_exactly_once(expected_ids: list, pages: list[dict], id_key: str = "id") -> dict:
    """Verify that all expected records were observed exactly once across pages.

    ``pages`` is a list of {url, records:[{id,...},...]} or records lists.
    """
    expected = [str(x) for x in expected_ids]
    if len(expected) != len(set(expected)):
        raise BrowserEvidenceError("expected_ids contains duplicates")
    seen = {}
    duplicates = []
    order = []
    for page_index, page in enumerate(pages, 1):
        records = page.get("records", []) if isinstance(page, dict) else page
        for rec in records:
            rid = rec.get(id_key) if isinstance(rec, dict) else rec
            rid = str(rid)
            if rid in seen:
                duplicates.append({"id": rid, "first_page": seen[rid]["page"], "repeat_page": page_index})
                continue
            seen[rid] = {"page": page_index,
                         "url": page.get("url") if isinstance(page, dict) else None}
            order.append(rid)
    missing = [x for x in expected if x not in seen]
    unexpected = [x for x in seen if x not in set(expected)]
    return {
        "schema": "aetherius.browser-exactly-once/v1",
        "expected": len(expected), "observed_unique": len(seen), "duplicates": duplicates,
        "missing": missing, "unexpected": unexpected,
        "complete": not missing and not duplicates and not unexpected,
        "order": order,
        "pages_visited": len(pages),
    }


def replay_log(evidence: dict) -> list:
    """Return a deterministic summary suitable for replay/manual verification."""
    if not isinstance(evidence, dict) or evidence.get("schema") != "aetherius.browser-evidence/v1":
        raise BrowserEvidenceError("invalid browser evidence document")
    return [{"seq": a["seq"], "action": a["action"], "url": a.get("url"), "target": a.get("target")}
            for a in evidence.get("actions", [])]
