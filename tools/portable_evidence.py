#!/usr/bin/env python3
"""Import: ARCHIVE FRESH_EVIDENCE_STORE TASK TRUSTED_ARCHIVE_DIGEST TRUSTED_OUTPUT_DIGEST.

Supply the archive passphrase via a private stdin pipe (one UTF-8 line).
Only digest/count metadata is printed. The explicitly selected fresh output
contains original evidence bytes, so treat it as sensitive local data.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.portable_evidence import import_execution_evidence, PortabilityError


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(argv) != 5 or sys.stdin.isatty():
            raise PortabilityError("fresh destination, task, prior receipts and private passphrase required")
        line = sys.stdin.buffer.readline(4099)
        if not line.endswith(b"\n"):
            raise PortabilityError("bounded passphrase line required")
        # Native Windows text pipes use CRLF; strip exactly the line
        # terminator, not ordinary whitespace from the passphrase.
        encoded = line[:-2] if line.endswith(b"\r\n") else line[:-1]
        if not 1 <= len(encoded) <= 4096:
            raise PortabilityError("bounded passphrase line required")
        phrase = encoded.decode("utf-8")
        report = import_execution_evidence(*argv, phrase)
        print(json.dumps({"ok": True, "import": report}, sort_keys=True))
        return 0
    except (PortabilityError, OSError, UnicodeError):
        print(json.dumps({"ok": False, "error": "portable execution evidence import unavailable or inconsistent"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
