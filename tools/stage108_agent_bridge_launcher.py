#!/usr/bin/env python3
"""Stage 108 qualification helper: start Agent-Bridge with env-supplied ephemeral credentials.

The qualification token is passed to this process through its environment, never
on the OS command line, so it does not appear in process listings. The token is
handed to Agent-Bridge's main(argv) in memory only.
"""
import os
import sys


def main():
    ab_dir = os.environ["STAGE108_AB_DIR"]
    sys.path.insert(0, ab_dir)
    os.chdir(ab_dir)
    import service  # Agent-Bridge service module (checked out by the qualification workflow)
    argv = ["--host", "127.0.0.1", "--port", os.environ["STAGE108_AB_PORT"],
            "--root", os.environ["STAGE108_AB_ROOT"],
            "--token", os.environ["STAGE108_AB_TOKEN"],
            "--profile", "SAFE_EXPLORATION", "--network", "NO_NETWORK"]
    return service.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
