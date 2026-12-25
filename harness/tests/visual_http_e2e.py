"""End-to-end HTTP qualification for Visual Studio endpoint (no browser)."""
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import visual_http as VH
from harness import visual_studio as V

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERIFIER = lambda actor, proof: proof == "proof:" + actor


def request(base, method, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    with tempfile.TemporaryDirectory() as root:
        ws = os.path.join(root, "workspace")
        os.makedirs(ws)
        def factory(actor):
            return V.VisualExecutionEngine(root, agent=actor, identity_verifier=VERIFIER,
                                           workspace=ws, budget_limit=0)
        server = VH.make_server(engine_factory=factory, identity_verifier=VERIFIER,
                                static_root=REPO, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:%d" % port
        try:
            status, body = request(base, "GET", "/visual-studio/")
            assert status == 200 and b"Aetherius Visual Studio" in body, (status, body[:100])
            status, body = request(base, "GET", "/visual-studio/block-manifest.json")
            assert status == 200 and b"core.math.add" in body
            g = {"schema": V.GRAPH_SCHEMA, "project": {"id": "p1"}, "mode": "no_code", "nodes": [
                {"id": "a", "block_id": "core.data.constant", "version": "1.0.0", "params": {"value": 4}, "position": {"x": 0, "y": 0}},
                {"id": "b", "block_id": "core.data.constant", "version": "1.0.0", "params": {"value": 5}, "position": {"x": 0, "y": 0}},
                {"id": "sum", "block_id": "core.math.add", "version": "1.0.0", "params": {}, "position": {"x": 0, "y": 0}},
            ], "edges": [
                {"id": "e1", "from": "a", "from_port": "value", "to": "sum", "to_port": "a", "connection_type": "data"},
                {"id": "e2", "from": "b", "from_port": "value", "to": "sum", "to_port": "b", "connection_type": "data"},
            ]}
            auth = {"X-Aetherius-Actor": "genesis", "X-Aetherius-Proof": "proof:genesis"}
            status, body = request(base, "POST", "/api/visual/validate", {"graph": g}, auth)
            out = json.loads(body)
            assert status == 200 and out["ok"] and out["order"][-1] == "sum", (status, out)
            status, body = request(base, "POST", "/api/visual/execute", {"graph": g}, auth)
            out = json.loads(body)
            assert status == 200 and out["ok"] and out["result"]["outputs"]["sum"]["value"] == 9.0, (status, out)
            status, body = request(base, "POST", "/api/visual/validate", {"graph": g})
            assert status == 401 and json.loads(body)["error"] in ("authentication_failed", "actor_required")
            status, body = request(base, "POST", "/api/visual/execute",
                                   {"graph": g, "resume": "false"}, auth)
            assert status == 400 and json.loads(body)["error"] == "resume_must_be_boolean"
            status, body = request(base, "GET", "/../package.json")
            assert status == 404
            print("PASS visual_http_e2e")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
