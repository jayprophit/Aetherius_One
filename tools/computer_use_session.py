#!/usr/bin/env python3
"""Run a real virtual-display desktop session from an action plan."""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.computer_use_adapter import VirtualDisplayAdapter, CLASSIFICATION  # noqa: E402


def _actions_digest(actions):
    return hashlib.sha256(json.dumps(actions, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_checkpoint(path, actions):
    """Return number of already-completed actions for an identical plan, or 0."""
    p = Path(path)
    if not p.is_file():
        return 0
    try:
        cp = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    if cp.get("schema") != "aetherius.computer-use-checkpoint/v1":
        return 0
    if cp.get("actions_digest") != _actions_digest(actions):
        raise ValueError("checkpoint action plan digest mismatch")
    done = cp.get("completed_actions", 0)
    if not isinstance(done, int) or done < 0 or done > len(actions):
        raise ValueError("invalid checkpoint completed_actions")
    return done


def save_checkpoint(path, actions, completed_actions, results):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"schema": "aetherius.computer-use-checkpoint/v1",
            "actions_digest": _actions_digest(actions),
            "completed_actions": completed_actions,
            "results": results,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (json.dumps(data, indent=1, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--actions-json", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--display", default=":99")
    ap.add_argument("--expect-count", type=int, default=None)
    ap.add_argument("--expect-text", default=None)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    actions = json.loads(Path(args.actions_json).read_text())
    if not isinstance(actions, list) or len(actions) > 60:
        raise SystemExit("actions must be a list of at most 60 actions")
    checkpoint_path = out / "checkpoint.json"
    completed_before = 0
    if args.resume:
        try:
            completed_before = load_checkpoint(checkpoint_path, actions)
        except ValueError as exc:
            raise SystemExit(str(exc))
    state_file = out / "gui-state.json"
    env = dict(os.environ, DISPLAY=args.display, CU_STATE_FILE=str(state_file))
    # Start a private Xvfb display for this qualification session.
    xvfb = subprocess.Popen(["Xvfb", args.display, "-screen", "0", "1024x768x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
    time.sleep(1.0)
    if xvfb.poll() is not None:
        print("Xvfb failed to start:", xvfb.stderr.read().decode()[:300])
        return 1
    app = None
    results = []
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        app = subprocess.Popen([sys.executable, str(ROOT / "tools/gui_fixture_app.py")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
        time.sleep(1.5)
        # Without a window manager, explicitly focus the fixture window for keyboard input.
        subprocess.run(["xdotool", "search", "--name", "Aetherius Desktop Qualification Fixture", "windowfocus"],
                       env=env, capture_output=True, text=True, timeout=10)
        time.sleep(0.3)
        adapter = VirtualDisplayAdapter(args.display, out / "computer-use-audit.jsonl")
        for idx, action in enumerate(actions):
            if args.resume and idx < completed_before:
                continue
            if isinstance(action, dict) and action.get("action") == "screenshot":
                p = Path(action.get("path", "screenshot.png"))
                if not p.is_absolute():
                    action = dict(action, path=str(out / p))
            results.append(adapter.execute(action))
            save_checkpoint(checkpoint_path, actions, idx + 1, results)
            time.sleep(float(action.get("after", 0.2)) if isinstance(action, dict) else 0.2)
        if not any(isinstance(a, dict) and a.get("action") == "screenshot" and a.get("path", "").endswith("final.png") for a in actions):
            results.append(adapter.execute({"action": "screenshot", "path": str(out / "final.png")}))
    finally:
        if app is not None:
            app.terminate()
            try:
                app.wait(timeout=3)
            except Exception:
                app.kill()
        xvfb.terminate()
        try:
            xvfb.wait(timeout=3)
        except Exception:
            xvfb.kill()
    state = json.loads(state_file.read_text()) if state_file.exists() else None
    checks = {"x11_session_ran": any(r.get("ok") for r in results),
              "screenshot_captured": (out / "final.png").exists() and (out / "final.png").stat().st_size > 1000}
    if args.expect_count is not None or args.expect_text is not None:
        checks["state_submitted"] = bool(state and state.get("submitted"))
        if args.expect_count is not None:
            checks["count_matches"] = bool(state and state.get("count") == args.expect_count)
        if args.expect_text is not None:
            checks["text_matches"] = bool(state and state.get("text") == args.expect_text)
    report = {"schema": "aetherius.computer-use-session/v1",
              "classification": CLASSIFICATION, "physical_hardware": False,
              "native_desktop_control": True, "browser_automation": False,
              "display": args.display, "started_at": started,
              "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "actions": results, "resumed_from": completed_before,
              "checkpoint": str(checkpoint_path.name), "state": state, "checks": checks,
              "ok": all(checks.values())}
    (out / "computer-use-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"ok": report["ok"], "classification": CLASSIFICATION, "checks": checks,
                      "state": state, "actions": len(results)}, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
