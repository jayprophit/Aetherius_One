# Aetherius ONE — iPad usage guide (no Android/desktop/laptop/subscription required)

## Open the app
1. In Pi, ensure the workspace is the session folder containing `repo/` and `.pi/`.
2. Run `/aetherius` in the message box, or open the session app **Aetherius ONE** from the dock.
3. The app shows the project selector, selected project status, shared task list, and a create-task form. Actions are sent to the authoritative Python JSON interface; nothing bypasses harness policy. It requires no live model keys and makes no network calls.

## JSON interface (also usable from a tool/command)
In the session workspace, run a JSON command:

```sh
python3 -W ignore -c "from harness.iface import main; main()" '{"op":"project.list","args":{}}' "$PWD"
```

Supported for the app: `project.list`, `project.select`, `task.list`, `task.create`, `task.start`, `task.cancel`. Full interface in `docs/IFACE.md` (registry, assessment, planning, budgets, validation-gated patch/handover, runtime receipt, `workflow.run`).

Examples:
- Select: `{"op":"project.select","args":{"id":"PROJ-PI-AGENT"}}`
- Current selection: `{"op":"project.selected","args":{}}`
- Create: `{"op":"task.create","args":{"title":"Review provider gate","acceptance":["mocked tests pass"]}}`
- Start: `{"op":"task.start","args":{"id":"TASK-0001"}}`
- Cancel: `{"op":"task.cancel","args":{"id":"TASK-0001","reason":"owner cancelled"}}`

## Limits (honest)
- The app is a presentation shell over local state; it does not make Aetherius autonomous, does not execute external repositories and does not enable model calls.
- Live provider transport is disabled in Round 9/10.
- Source stays on the iPad unless the owner explicitly exports through the approved atomic exporter.
