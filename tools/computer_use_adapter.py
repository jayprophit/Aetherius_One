#!/usr/bin/env python3
"""Native virtual-display computer-use adapter (Linux X11/Xvfb).

Executes real desktop interactions through xdotool and ImageMagick `import`.
This is native X11 virtual-display control, not browser automation and not a
simulation of clicks. It is explicitly classified VIRTUAL_DISPLAY_XVFB.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

CLASSIFICATION = "VIRTUAL_DISPLAY_XVFB"
KEY_RE = re.compile(r"^[A-Za-z0-9+_-]{1,32}$")


class ComputerUseError(RuntimeError):
    pass


class VirtualDisplayAdapter:
    def __init__(self, display, audit_path, runner=None):
        self.display = display
        if not self.display:
            raise ComputerUseError("DISPLAY is required")
        self.env = dict(os.environ, DISPLAY=display)
        self.audit_path = Path(audit_path)
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        self.runner = runner or self._run

    def _run(self, argv, timeout=20):
        return subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=timeout)

    def _require(self, binary):
        if self.runner is self._run and not shutil.which(binary):
            raise ComputerUseError("required binary missing: " + binary)

    def _audit(self, action, ok, detail=None):
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "action": action, "ok": bool(ok), "detail": detail or {},
                                 "classification": CLASSIFICATION}) + "\n")

    def execute(self, action: dict):
        name = str(action.get("action", "")).strip()
        try:
            if name == "screenshot":
                result = self.screenshot(action.get("path", "screenshot.png"))
            elif name == "move":
                result = self.move(int(action["x"]), int(action["y"]))
            elif name == "click":
                result = self.click(int(action["x"]), int(action["y"]), int(action.get("button", 1)))
            elif name == "type":
                result = self.type_text(str(action["text"]))
            elif name == "key":
                result = self.key(str(action["key"]))
            elif name == "scroll":
                result = self.scroll(int(action.get("steps", 1)), str(action.get("direction", "down")))
            elif name == "wait":
                time.sleep(min(max(float(action.get("seconds", 1)), 0.0), 10.0))
                result = {"waited": action.get("seconds", 1)}
            elif name == "windows":
                result = self.windows()
            else:
                raise ComputerUseError("unsupported action: " + name)
            self._audit(name, True, result)
            return {"ok": True, "action": name, **result}
        except Exception as exc:  # noqa: BLE001
            self._audit(name, False, {"error": str(exc)[:200]})
            return {"ok": False, "action": name, "error": str(exc)[:200]}

    def screenshot(self, path):
        self._require("import")
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        p = self.runner(["import", "-window", "root", str(out)])
        if getattr(p, "returncode", 1) != 0:
            raise ComputerUseError("screenshot failed: " + (getattr(p, "stderr", "") or "")[:120])
        return {"path": str(out), "bytes": out.stat().st_size if out.exists() else 0}

    def move(self, x, y):
        self._require("xdotool")
        p = self.runner(["xdotool", "mousemove", "--sync", str(x), str(y)])
        if p.returncode != 0:
            raise ComputerUseError("move failed")
        return {"x": x, "y": y}

    def click(self, x, y, button=1):
        if button not in (1, 2, 3):
            raise ComputerUseError("invalid mouse button")
        self.move(x, y)
        self._require("xdotool")
        p = self.runner(["xdotool", "click", str(button)])
        if p.returncode != 0:
            raise ComputerUseError("click failed")
        return {"x": x, "y": y, "button": button}

    def type_text(self, text):
        if not text or len(text) > 500 or any(ord(c) < 32 for c in text):
            raise ComputerUseError("text must be 1..500 printable characters")
        self._require("xdotool")
        p = self.runner(["xdotool", "type", "--clearmodifiers", "--delay", "15", text])
        if p.returncode != 0:
            raise ComputerUseError("type failed")
        return {"typed_chars": len(text)}

    def key(self, combo):
        if not KEY_RE.fullmatch(combo):
            raise ComputerUseError("invalid key combo")
        self._require("xdotool")
        p = self.runner(["xdotool", "key", "--clearmodifiers", combo])
        if p.returncode != 0:
            raise ComputerUseError("key failed")
        return {"key": combo}

    def scroll(self, steps, direction):
        if steps < 1 or steps > 20 or direction not in ("up", "down"):
            raise ComputerUseError("scroll steps 1..20 and direction up/down required")
        button = "4" if direction == "up" else "5"
        self._require("xdotool")
        for _ in range(steps):
            p = self.runner(["xdotool", "click", button])
            if p.returncode != 0:
                raise ComputerUseError("scroll failed")
        return {"steps": steps, "direction": direction}

    def windows(self):
        self._require("xdotool")
        p = self.runner(["xdotool", "search", "--name", ".*", "getwindowname", "%@"])
        names = [x for x in (getattr(p, "stdout", "") or "").splitlines() if x.strip()]
        return {"windows": names[:50]}
