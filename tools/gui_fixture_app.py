#!/usr/bin/env python3
"""Controlled Tk graphical desktop qualification fixture (X11).

Exposes Increment and Submit controls used by the native virtual-display
computer-use qualification. Submission writes state.json evidence.
"""
import json, os, time
from pathlib import Path
import tkinter as tk

state_path = Path(os.environ.get("CU_STATE_FILE", "gui-state.json"))
state = {"count": 0, "text": "", "submitted": False}

root = tk.Tk()
root.title("Aetherius Desktop Qualification Fixture")
root.geometry("460x280+100+100")
root.configure(bg="#f4f1e8")
label = tk.Label(root, text="Count: 0", font=("TkDefaultFont", 18), bg="#f4f1e8")
label.place(x=30, y=20, width=300, height=36)
entry = tk.Entry(root, font=("TkDefaultFont", 14))
entry.place(x=30, y=70, width=300, height=34)

def increment():
    state["count"] += 1
    label.config(text="Count: %d" % state["count"])

def submit():
    state["text"] = entry.get()
    state["submitted"] = True
    state["submitted_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    label.config(text="Submitted: %s / %d" % (state["text"], state["count"]))
    state_path.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")

inc = tk.Button(root, text="Increment", command=increment, font=("TkDefaultFont", 14))
inc.place(x=30, y=130, width=150, height=44)
sub = tk.Button(root, text="Submit", command=submit, font=("TkDefaultFont", 14))
sub.place(x=210, y=130, width=150, height=44)
root.after(120000, root.destroy)
root.update_idletasks()
root.focus_force()
root.mainloop()
