#!/usr/bin/env python3
"""Generate the Stage 78 bounded application from a natural-language idea."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.application_builder import generate_from_idea, ApplicationBuildError

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idea", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--type", default="project-research-manager")
    ap.add_argument("--name", default="Project Research Manager")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    try:
        result = generate_from_idea(args.idea, args.out, app_type=args.type, project_name=args.name, force=args.force)
    except ApplicationBuildError as exc:
        print(json.dumps({"ok": False, "error": str(exc)})); return 1
    print(json.dumps({"ok": True, "out_dir": result["out_dir"], "spec_schema": result["spec"]["schema"],
                      "files": sorted(result["manifest"]["files"]), "auth_included": False}, sort_keys=True))
    return 0
if __name__ == "__main__": raise SystemExit(main())
