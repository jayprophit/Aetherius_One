"""Read-only dependency-aware planner over a programme task registry JSON."""
from __future__ import annotations
import argparse
import json
from .programme_control import ProgrammeControlStore


def plan_file(path: str, *, environment: str | None = None, limit: int | None = None) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    tasks = data.get("tasks") if isinstance(data, dict) else data
    if not isinstance(tasks, list):
        raise ValueError("task registry must contain a tasks list")
    # Use a throwaway state directory path only as a method receiver; no state is read/written when registry_tasks is given.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        store = ProgrammeControlStore(td)
        return store.scheduling_report(registry_tasks=tasks, environment=environment, limit=limit)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="schedule-registry")
    ap.add_argument("tasks")
    ap.add_argument("--environment", default=None)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    out = plan_file(args.tasks, environment=args.environment, limit=args.limit)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
