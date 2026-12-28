#!/usr/bin/env python3
"""Stage 108 qualification helper: run the real Hive Mind node_process.py with
env-supplied ephemeral credentials and handler-invocation instrumentation.

The script imports the Hive Mind repository's own ``federation.node`` module,
wraps ``FederationNode.register_handler`` so every real handler execution is
appended to an instrumentation log (used to measure duplicate suppression at the
execution layer rather than trusting a returned flag), and then runs the real
``federation/node_process.py`` via runpy.

Credentials arrive via environment variables, so they never appear in the OS
command line / process listing.
"""
import json
import os
import runpy
import sys


def main():
    hive_dir = os.environ["STAGE108_HIVE_DIR"]
    sys.path.insert(0, hive_dir)
    import federation.node as fnode  # Hive Mind's own federation node module
    inv_log = os.environ.get("STAGE108_INVOCATION_LOG", "")
    original = fnode.FederationNode.register_handler

    def instrumented_register_handler(self, capability, fn):
        def wrapped(payload, _fn=fn, _cap=capability):
            if inv_log:
                entry = {"capability": _cap, "node_id": getattr(self, "node_id", "")}
                with open(inv_log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, sort_keys=True) + "\n")
            return _fn(payload)
        wrapped.__name__ = getattr(fn, "__name__", "handler")
        return original(self, capability, wrapped)

    fnode.FederationNode.register_handler = instrumented_register_handler
    args = ["--node-id", os.environ["STAGE108_NODE_ID"],
            "--project", os.environ["STAGE108_NODE_PROJECT"],
            "--port", os.environ.get("STAGE108_NODE_PORT", "0"),
            "--state-file", os.environ["STAGE108_NODE_STATE"],
            "--token", os.environ["STAGE108_NODE_TOKEN"],
            "--capabilities", os.environ["STAGE108_NODE_CAPABILITIES"]]
    if os.environ.get("STAGE108_AB_URL"):
        args += ["--agent-bridge-url", os.environ["STAGE108_AB_URL"],
                 "--agent-bridge-token", os.environ.get("STAGE108_AB_TOKEN", ""),
                 "--agent-bridge-root", os.environ.get("STAGE108_AB_ROOT", "")]
    script = os.path.join(hive_dir, "federation", "node_process.py")
    sys.argv = [script] + args
    runpy.run_path(script, run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
