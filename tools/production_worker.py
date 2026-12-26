#!/usr/bin/env python3
"""CLI bridge for Stage 63 live production workers and durable recovery.

Usage:
  python3 tools/production_worker.py save-response <payload.json>
  python3 tools/production_worker.py abrupt-save-response <payload.json>
  python3 tools/production_worker.py recover <store_dir> [--out report.json]
  python3 tools/production_worker.py metrics <store_dir> [--out report.json]

`abrupt-save-response` persists durably and then terminates the process immediately
with os._exit(23), before printing any summary; it qualifies unexpected process
termination recovery from a fresh process.

The extension gateway performs the authenticated OpenCode Go request, then invokes
save-response with a 0600 temporary payload containing the untrusted model response
and task assignment.  This process validates and atomically persists it via
go_task_save before any summary is returned to Pi.  No credential is accepted in
this payload or written to the store.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import production_worker as pw


def _print(obj):
    print(json.dumps(obj, sort_keys=True, ensure_ascii=False))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        if argv[0] == "save-response" and len(argv) == 2:
            payload_path = Path(argv[1])
            if not payload_path.is_file():
                raise pw.ProductionWorkerError("payload file missing")
            if payload_path.stat().st_size > 2_000_000:
                raise pw.ProductionWorkerError("payload exceeds 2 MB bound")
            payload = json.loads(payload_path.read_text(encoding="utf-8"))
            store_dir = payload.get("store_dir")
            if not isinstance(store_dir, str) or not store_dir or ".." in Path(store_dir).parts:
                raise pw.ProductionWorkerError("store_dir must be a safe relative path")
            view = pw.save_response_payload(store_dir, payload)
            _print({"ok": True, "saved": True, "summary": view})
            return 0
        if argv[0] == "abrupt-save-response" and len(argv) == 2:
            payload_path = Path(argv[1])
            if not payload_path.is_file():
                raise pw.ProductionWorkerError("payload file missing")
            payload = json.loads(payload_path.read_text(encoding="utf-8"))
            store_dir = payload.get("store_dir")
            if not isinstance(store_dir, str) or not store_dir or ".." in Path(store_dir).parts:
                raise pw.ProductionWorkerError("store_dir must be a safe relative path")
            pw.save_response_payload(store_dir, payload)
            # Genuine abrupt termination after fsync+rename persistence, before summary output.
            os._exit(23)
        if argv[0] == "metrics" and len(argv) in (2, 4):
            store_dir = Path(argv[1])
            if ".." in store_dir.parts:
                raise pw.ProductionWorkerError("store_dir must not escape the workspace")
            report = pw.productivity_metrics(store_dir)
            if len(argv) == 4 and argv[2] == "--out":
                out = Path(argv[3])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            _print({"ok": True, **report})
            return 0
        if argv[0] == "recover" and len(argv) in (2, 4):
            store_dir = Path(argv[1])
            if ".." in store_dir.parts:
                raise pw.ProductionWorkerError("store_dir must not escape the workspace")
            report = pw.recover(store_dir)
            if len(argv) == 4 and argv[2] == "--out":
                out = Path(argv[3])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            _print({"ok": True, "recovered_count": report["recovered_count"],
                    "results": report["results"]})
            return 0
        print(__doc__, file=sys.stderr)
        return 2
    except Exception as e:
        _print({"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
