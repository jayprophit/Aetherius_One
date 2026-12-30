"""Aetherius ONE web surface — zero-dependency MVP router (stdlib only).
Serves the Mission Control page + snapshot JSON produced by harness/dashboard.py (read-only).
The production front end (FastAPI + React/Vite, built in GitHub Actions) reuses these routes:
GET / -> mission.html · GET /api/snapshot.json -> mission.json · GET /api/health -> {status, generated_at}.
No state-changing routes exist here (non-GET -> 405 readOnly)."""
import json
import os
import time
from datetime import datetime
from urllib.parse import parse_qs, urlsplit


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate state key")
        out[key] = value
    return out


def _reject_constant(value):
    raise ValueError("non-finite state number")


def _read_object(path):
    """Load a single local JSON object and confirm it can be sent as strict JSON."""
    with open(path, encoding="utf-8") as stream:
        data = json.load(stream, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    if not isinstance(data, dict):
        raise ValueError("state must be an object")
    # Reject numbers such as 1e999 which decode to Infinity even when
    # parse_constant is supplied. A successful response must be strict JSON.
    return data, json.dumps(data, allow_nan=False)


def _read_snapshot(path):
    data, body = _read_object(path)
    timestamp = data.get("generated_at")
    if not isinstance(timestamp, str) or not 1 <= len(timestamp) <= 64:
        raise ValueError("snapshot timestamp missing or invalid")
    parsed = datetime.fromisoformat(timestamp.removesuffix("Z") + ("+00:00" if timestamp.endswith("Z") else ""))
    if parsed.utcoffset() is None:
        raise ValueError("snapshot timestamp must include a timezone")
    return data, body


def route(method, path, state_dir, dashboard_dir=None, workspace_root=None):
    """Pure request router: returns (status:int, content_type:str, body:str)."""
    if method != "GET":
        return 405, "application/json", json.dumps({"error": "method not allowed", "readOnly": True})
    raw_path = path or "/"
    parts = urlsplit(raw_path)
    p = parts.path
    q = parse_qs(parts.query, keep_blank_values=True)
    ddir = dashboard_dir or os.path.join(state_dir, "dashboard")
    if p.startswith("/api/ide/"):
        if not workspace_root or not os.path.isdir(workspace_root):
            return 503, "application/json", json.dumps({"error": "IDE workspace unavailable", "available": False})
        from harness.ide import IDEView
        from harness.engineering_tools import ToolError
        view = IDEView(workspace_root)
        try:
            if p == "/api/ide/capabilities":
                return 200, "application/json", json.dumps(view.capabilities())
            if p == "/api/ide/tree":
                return 200, "application/json", json.dumps(view.tree((q.get("path") or ["."])[0]))
            if p == "/api/ide/file":
                return 200, "application/json", json.dumps(view.read_file((q.get("path") or [""])[0]))
            if p == "/api/ide/search":
                return 400 if not (q.get("q") or [""])[0] else 200, "application/json", json.dumps(
                    view.search((q.get("q") or [""])[0]))
        except (ToolError, OSError, ValueError) as exc:
            return 400, "application/json", json.dumps({"error": str(exc)})
        return 404, "application/json", json.dumps({"error": "not found", "path": p})
    if p in ("/", "/index.html", "/mission"):
        f = os.path.join(ddir, "mission.html")
        if not os.path.isfile(f):
            return 503, "text/plain; charset=utf-8", "Mission Control has not been generated yet. Run the mission_control tool or harness.dashboard.generate()."
        return 200, "text/html; charset=utf-8", open(f, encoding="utf-8").read()
    if p == "/api/snapshot.json":
        f = os.path.join(ddir, "mission.json")
        try:
            _, body = _read_snapshot(f)
        except FileNotFoundError:
            return 404, "application/json", json.dumps({"error": "snapshot not generated yet"})
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            return 503, "application/json", json.dumps({"error": "invalid or unreadable snapshot"})
        return 200, "application/json", body
    if p == "/app":
        return 200, "text/html; charset=utf-8", _APP_HTML
    if p in ("/api/tasks", "/api/projects", "/api/workflows", "/api/workers", "/api/requirements"):
        name = p.rsplit("/", 1)[-1]
        fname = "requirements_programme.json" if name == "requirements" else name + ".json"
        # Fallback applies to absence only, not present but invalid state.
        for f in (os.path.join(state_dir, "state", fname), os.path.join(state_dir, fname)):
            try:
                _, body = _read_object(f)
            except FileNotFoundError:
                continue
            except (OSError, ValueError, TypeError, OverflowError, RecursionError):
                return 500, "application/json", json.dumps({"error": "invalid or unreadable state"})
            return 200, "application/json", body
        return 200, "application/json", json.dumps({"items": [], "note": "state file not found"})
    if p == "/api/health":
        body = {"status": "no-snapshot", "generated_at": None,
                "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        code = 200
        try:
            snap, _ = _read_snapshot(os.path.join(ddir, "mission.json"))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            body["status"] = "invalid-snapshot"
            code = 503
        else:
            body.update(status="ok", generated_at=snap["generated_at"])
        return code, "application/json", json.dumps(body)
    return 404, "application/json", json.dumps({"error": "not found", "path": p})


def make_handler(state_dir, workspace_root=None):
    """Adapter for stdlib http.server (not started automatically — on iPad nothing outside the app can connect)."""
    from http.server import BaseHTTPRequestHandler

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            st, ct, body = route("GET", self.path, state_dir, workspace_root=workspace_root)
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(st)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            self.send_response(405)
            self.end_headers()

        def log_message(self, *a):
            pass

    return H


_APP_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aetherius ONE — IDE</title><style>
body{font-family:system-ui,sans-serif;margin:0;background:#0f1115;color:#e7e9ee}
header{padding:12px 16px;background:#171a21;border-bottom:1px solid #2a2f3a;display:flex;gap:8px;align-items:center}
main{padding:12px;display:grid;gap:12px;grid-template-columns:1fr}
@media(min-width:800px){main{grid-template-columns:320px 1fr}}
.card{background:#171a21;border:1px solid #2a2f3a;border-radius:10px;padding:12px;overflow:auto}
button,input{background:#222834;color:#e7e9ee;border:1px solid #354052;border-radius:6px;padding:8px}
button{background:#2b6cb0;border:0;cursor:pointer}
pre{white-space:pre-wrap;word-break:break-word;font-size:12px;color:#b7c0d0;margin:0}
.tree button{display:block;width:100%;text-align:left;margin:2px 0;background:#222834}
.small{font-size:12px;color:#8b95a7}.row{display:flex;gap:8px;flex-wrap:wrap}
</style></head><body><header><b>Aetherius ONE — Integrated IDE View</b><span class="small">read-only workspace surface</span></header>
<nav class="card" style="margin:8px 12px;padding:10px"><b>Mission Control</b>
<button onclick="control('snapshot')">Snapshot</button><button onclick="control('tasks')">Tasks</button>
<button onclick="control('projects')">Projects</button><button onclick="control('workflows')">Workflows</button>
<button onclick="control('workers')">Workers</button><button onclick="control('requirements')">Requirements</button>
</nav>
<main>
<div class="card"><div class="row"><button onclick="cap()">Status</button><button onclick="tree('.')">Workspace</button></div>
<div class="row" style="margin-top:8px"><input id="q" placeholder="Search source…" style="flex:1"><button onclick="search()">Find</button></div>
<div id="tree" class="tree"></div></div>
<div class="card"><div id="title" class="small">Select a file or capability</div><pre id="out">Ready.</pre></div>
</main><script>
const out=document.getElementById('out'), treeEl=document.getElementById('tree'), title=document.getElementById('title');
function show(x){out.textContent=typeof x==='string'?x:JSON.stringify(x,null,2)}
async function get(u){const r=await fetch(u);const t=await r.text();try{return JSON.parse(t)}catch(e){return t}}
async function cap(){title.textContent='Capabilities';show(await get('/api/ide/capabilities'))}
async function control(kind){title.textContent='Control: '+kind;const url=kind==='snapshot'?'/api/snapshot.json':'/api/'+kind;show(await get(url))}
async function tree(path){title.textContent='Workspace: '+path;const j=await get('/api/ide/tree?path='+encodeURIComponent(path));show(j);treeEl.innerHTML='';
 if(j.entries){for(const e of j.entries){const b=document.createElement('button');b.textContent=(e.type==='dir'?'▸ ':'• ')+e.name;b.onclick=()=>e.type==='dir'?tree((path==='.'?'':path+'/')+e.name):openFile((path==='.'?'':path+'/')+e.name);treeEl.appendChild(b)}}}
async function openFile(path){title.textContent=path;const j=await get('/api/ide/file?path='+encodeURIComponent(path));show(j.content!==undefined?j.content:j)}
async function search(){const q=document.getElementById('q').value;if(!q)return;title.textContent='Search: '+q;show(await get('/api/ide/search?q='+encodeURIComponent(q)))}
cap()
</script></body></html>"""