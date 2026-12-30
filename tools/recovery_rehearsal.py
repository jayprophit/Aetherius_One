#!/usr/bin/env python3
"""Rehearse recovery: ARCHIVE TASK TRUSTED_ARCHIVE_DIGEST TRUSTED_OUTPUT_DIGEST.

Pass the archive passphrase through stdin (one UTF-8 line), never as argv.
Only digest/count evidence is printed; the temporary restore is removed.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.recovery_rehearsal import rehearse_execution_recovery, RecoveryError


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(argv) != 4:
            raise RecoveryError("archive, task, archive digest and output digest required")
        # Bound input and never put the passphrase in command-line args or
        # output. This operator CLI expects a private pipe (not terminal echo).
        if sys.stdin.isatty():
            raise RecoveryError("supply a passphrase through a private stdin pipe")
        line = sys.stdin.buffer.readline(4099)
        if not line.endswith(b"\n"):
            raise RecoveryError("bounded passphrase line required")
        # Native Windows text pipes use CRLF; strip exactly the line
        # terminator, not ordinary whitespace from the passphrase.
        encoded = line[:-2] if line.endswith(b"\r\n") else line[:-1]
        if not 1 <= len(encoded) <= 4096:
            raise RecoveryError("bounded passphrase line required")
        phrase = encoded.decode("utf-8")
        report = rehearse_execution_recovery(*argv, phrase)
        print(json.dumps({"ok": True, "rehearsal": report}, sort_keys=True))
        return 0
    except (RecoveryError, OSError, UnicodeError):
        print(json.dumps({"ok": False, "error": "execution recovery rehearsal unavailable or inconsistent"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
