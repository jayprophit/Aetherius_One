#!/usr/bin/env python3
"""Boundary-aware secret scanner used by Aetherius ONE CI.

Patterns are assembled without literal credential-shaped values so scanning this file
does not require an allowlist. Actual token-shaped values remain detected; identifiers
such as task-completion-trend-card are not false positives.
"""
from __future__ import annotations
import os
import re
import sys

PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9_-])" + "s" + r"k-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?<![A-Za-z0-9_-])" + "g" + r"hp_[A-Za-z0-9]{20,}"),
    re.compile(r"(?<![A-Za-z0-9_-])" + "git" + r"hub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]
SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__"}
MAX_BYTES = 2_000_000


def scan_text(text: str) -> list[str]:
    rules = []
    for i, pat in enumerate(PATTERNS, 1):
        if pat.search(text):
            rules.append("rule%d" % i)
    return rules


def scan_root(root: str) -> list[tuple[str, str]]:
    findings = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            try:
                if os.path.getsize(p) > MAX_BYTES:
                    continue
                with open(p, encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
            except OSError:
                raise
            for rule in scan_text(text):
                findings.append((rel, rule))
    return findings


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 else "."
    findings = scan_root(root)
    if findings:
        for rel, rule in findings:
            print("possible secret (redacted) in", rel, rule)
        return 1
    print("secret scan clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
