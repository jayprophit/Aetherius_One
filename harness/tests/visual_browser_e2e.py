"""Real browser-to-harness workflow test using Playwright (Chromium)."""
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import visual_http as VH
from harness import visual_studio as V

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERIFIER = lambda actor, proof: proof == "proof:" + actor


def main():
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        if os.environ.get("REQUIRE_PLAYWRIGHT") == "1":
            print("playwright unavailable:", type(e).__name__)
            return 2
        print("SKIP visual_browser_e2e: playwright unavailable")
        return 0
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
        try:
            candidates = [os.environ.get("CHROMIUM_PATH"), "/usr/bin/google-chrome",
                          "/usr/bin/google-chrome-stable", "/usr/bin/chromium",
                          "/usr/bin/chromium-browser"]
            exe = next((x for x in candidates if x and os.path.isfile(x) and os.access(x, os.X_OK)), None)
            if not exe:
                print("no system Chromium/Chrome executable found")
                return 2
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox"])
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto("http://127.0.0.1:%d/visual-studio/" % port, wait_until="load")
                page.wait_for_selector(".block-item")
                assert "Aetherius Visual Studio" in page.title()
                count = page.locator(".block-item").count()
                assert count >= 20, count
                # Add a block by clicking the library item (touch/click path).
                page.locator(".block-item").first.click()
                page.wait_for_selector(".node")
                assert page.locator(".node").count() == 1
                # Execute via a real browser fetch against the mounted HTTP endpoint.
                result = page.evaluate("""async () => {
                    const graph = {
                      schema: 'aetherius-visual-graph/v1',
                      project: {id: 'browser-demo'}, mode: 'no_code',
                      nodes: [
                        {id:'a', block_id:'core.data.constant', version:'1.0.0', params:{value:7}, position:{x:0,y:0}},
                        {id:'b', block_id:'core.data.constant', version:'1.0.0', params:{value:8}, position:{x:0,y:0}},
                        {id:'sum', block_id:'core.math.add', version:'1.0.0', params:{}, position:{x:0,y:0}}
                      ],
                      edges: [
                        {id:'e1', from:'a', from_port:'value', to:'sum', to_port:'a', connection_type:'data'},
                        {id:'e2', from:'b', from_port:'value', to:'sum', to_port:'b', connection_type:'data'}
                      ]
                    };
                    const r = await fetch('/api/visual/execute', {
                      method:'POST', headers:{'Content-Type':'application/json',
                        'X-Aetherius-Actor':'genesis','X-Aetherius-Proof':'proof:genesis'},
                      body: JSON.stringify({graph})
                    });
                    return {status:r.status, body: await r.json()};
                }""")
                assert result["status"] == 200 and result["body"]["ok"], result
                assert result["body"]["result"]["outputs"]["sum"]["value"] == 15.0, result
                assert not errors, errors
                browser.close()
            print("PASS visual_browser_e2e")
            return 0
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
