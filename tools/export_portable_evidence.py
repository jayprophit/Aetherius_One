#!/usr/bin/env python3
"""Export: EVIDENCE_STORE FRESH_ARCHIVE TASK TRUSTED_OUTPUT_DIGEST.

Pass the new archive passphrase via a private stdin pipe (LF or CRLF UTF-8
line). Only digest/count metadata is printed; the archive retains exact
potentially sensitive selected evidence bytes. Treat the passphrase as private.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.portable_export import export_execution_evidence, ExportError


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(argv) != 4 or sys.stdin.isatty():
            raise ExportError("selected task, prior receipt, fresh archive and private passphrase required")
        line = sys.stdin.buffer.readline(4099)
        if not line.endswith(b"\n"):
            raise ExportError("bounded passphrase line required")
        encoded = line[:-2] if line.endswith(b"\r\n") else line[:-1]
        if not 1 <= len(encoded) <= 4096:
            raise ExportError("bounded passphrase line required")
        report = export_execution_evidence(*argv, encoded.decode("utf-8"))
        print(json.dumps({"ok": True, "export": report}, sort_keys=True))
        return 0
    except (ExportError, OSError, UnicodeError):
        print(json.dumps({"ok": False, "error": "portable execution evidence export unavailable or inconsistent"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
