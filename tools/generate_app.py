#!/usr/bin/env python3
"""Generate a bounded full-stack application from a natural-language idea."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.application_builder import generate_from_idea, ApplicationBuildError
from harness.inventory_builder import build_inventory_spec, generate_inventory_application

def detect_type(idea, requested):
    if requested != "auto": return requested
    low = idea.lower()
    if any(k in low for k in ("inventory", "equipment", "stock", "warehouse")): return "inventory-equipment-manager"
    return "project-research-manager"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idea", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--type", default="auto", choices=["auto", "project-research-manager", "inventory-equipment-manager"])
    ap.add_argument("--name", default=None); ap.add_argument("--force", action="store_true")
    args = ap.parse_args(); app_type = detect_type(args.idea, args.type)
    try:
        if app_type == "inventory-equipment-manager":
            spec = build_inventory_spec(args.idea, project_name=args.name or "Inventory Equipment Manager")
            manifest = generate_inventory_application(spec, args.out, force=args.force)
            result = {"spec": spec, "manifest": manifest, "out_dir": args.out}
        else:
            result = generate_from_idea(args.idea, args.out, app_type="project-research-manager", project_name=args.name, force=args.force)
    except (ApplicationBuildError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)})); return 1
    print(json.dumps({"ok": True, "app_type": result["spec"]["app_type"], "out_dir": result["out_dir"],
                      "spec_schema": result["spec"]["schema"], "files": sorted(result["manifest"]["files"]),
                      "auth_included": bool(result["spec"].get("authentication", {}).get("included"))}, sort_keys=True))
    return 0
if __name__ == "__main__": raise SystemExit(main())
