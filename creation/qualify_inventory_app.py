#!/usr/bin/env python3
"""Stage 79 qualification for generated Inventory & Equipment Manager."""
from __future__ import annotations
import argparse, json, os, socket, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

def free_port():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p

def request(base, method, path, body=None, timeout=5):
    data=json.dumps(body).encode() if body is not None else None
    req=urllib.request.Request(base+path,data=data,method=method,headers={"Content-Type":"application/json"} if data else {})
    try:
        with urllib.request.urlopen(req,timeout=timeout) as r:
            raw=r.read().decode("utf-8","replace")
            try: payload=json.loads(raw)
            except Exception: payload=raw
            return r.status,payload
    except urllib.error.HTTPError as e:
        raw=e.read().decode("utf-8","replace")
        try: payload=json.loads(raw)
        except Exception: payload=raw
        return e.code,payload

def start_server(app_dir,port):
    env=dict(os.environ,APP_DB=str(Path(app_dir)/"data"/"app.db"),PYTHONDONTWRITEBYTECODE="1")
    proc=subprocess.Popen([sys.executable,str(Path(app_dir)/"backend"/"server.py"),"--port",str(port)],cwd=str(app_dir),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    base=f"http://127.0.0.1:{port}"; deadline=time.time()+15
    while time.time()<deadline:
        if proc.poll() is not None: raise RuntimeError("server exited: "+(proc.stderr.read() or "")[:500])
        try:
            st,body=request(base,"GET","/api/health",timeout=1)
            if st==200 and body.get("ok"): return proc,base
        except Exception: pass
        time.sleep(0.15)
    proc.kill(); raise RuntimeError("server not healthy")

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--app-dir",required=True); ap.add_argument("--out",required=True); ap.add_argument("--screenshots",default="")
    args=ap.parse_args(); app=Path(args.app_dir).resolve(); checks={}; api_log=[]; shots=[]
    port=free_port(); proc,base=start_server(app,port); ids={}
    try:
        st,b=request(base,"GET","/api/health"); checks["health"]=st==200 and b.get("ok") is True
        st,b=request(base,"GET","/api/items"); checks["initial_items_empty"]=st==200 and b.get("items")==[]
        st,b=request(base,"POST","/api/categories",{"name":""}); checks["invalid_category_rejected"]=st==400
        st,b=request(base,"POST","/api/categories",{"name":"Sensors"}); api_log.append({"method":"POST","path":"/api/categories","status":st,"body":b}); checks["create_category_1"]=st==201; c1=b["category"]["id"]
        st,b=request(base,"POST","/api/categories",{"name":"Sensors"}); checks["duplicate_category_rejected"]=st==409
        st,b=request(base,"POST","/api/categories",{"name":"Cables"}); checks["create_category_2"]=st==201; c2=b["category"]["id"]
        st,b=request(base,"POST","/api/items",{"name":"Temperature sensor","sku":"SN-001","category_id":c1,"quantity":5,"low_stock_threshold":2,"unit":"units"})
        api_log.append({"method":"POST","path":"/api/items","status":st,"body":b}); checks["create_item"]=st==201; item=b["item"]["id"]; ids["item"]=item; checks["not_low_stock_initially"]=b["item"]["low_stock"] is False
        st,b=request(base,"POST","/api/items",{"name":"Dup sensor","sku":"sn-001","category_id":c1,"quantity":1}); checks["duplicate_sku_rejected"]=st==409
        st,b=request(base,"POST","/api/items",{"name":"Bad quantity","sku":"BAD-1","category_id":c1,"quantity":-1}); checks["negative_quantity_rejected"]=st==400
        st,b=request(base,"POST","/api/items",{"name":"USB cable","sku":"CB-010","category_id":c2,"quantity":20,"low_stock_threshold":5,"unit":"units"}); checks["create_second_item"]=st==201; item2=b["item"]["id"]; ids["item2"]=item2
        st,b=request(base,"POST",f"/api/items/{item}/movements",{"delta":3,"reason":"Purchase"}); api_log.append({"method":"POST","path":f"/api/items/{item}/movements","status":st,"body":b}); checks["stock_add"]=st==201 and b["item"]["quantity"]==8
        st,b=request(base,"POST",f"/api/items/{item}/movements",{"delta":-7,"reason":"Issue to lab"}); checks["stock_remove"]=st==201 and b["item"]["quantity"]==1 and b["item"]["low_stock"] is True
        st,b=request(base,"POST",f"/api/items/{item}/movements",{"delta":-5,"reason":"Too many"}); checks["negative_stock_rejected"]=st==400
        st,b=request(base,"POST",f"/api/items/{item}/movements",{"delta":0,"reason":"zero"}); checks["zero_movement_rejected"]=st==400
        st,b=request(base,"GET",f"/api/items/{item}"); checks["movement_not_applied_on_rejection"]=st==200 and b["item"]["quantity"]==1 and len(b["item"]["movements"])==2
        st,b=request(base,"GET","/api/items?q=sensor"); checks["search_filter"]=st==200 and len(b["items"])==1 and b["items"][0]["id"]==item
        st,b=request(base,"GET",f"/api/items?category_id={c2}"); checks["category_filter"]=st==200 and len(b["items"])==1 and b["items"][0]["id"]==item2
        st,b=request(base,"GET","/api/items?low_stock=true"); checks["low_stock_filter"]=st==200 and [x["id"] for x in b["items"]]==[item]
        st,b=request(base,"GET","/api/dashboard"); api_log.append({"method":"GET","path":"/api/dashboard","status":st,"body":b}); checks["dashboard_summary"]=(st==200 and b["summary"]["item_count"]==2 and b["summary"]["total_units"]==21 and b["summary"]["low_stock_count"]==1 and len(b["low_stock_items"])==1)
        st,b=request(base,"GET","/"); checks["frontend_served"]=st==200 and isinstance(b,str) and "Inventory dashboard" in b and "create-item" in b
        st,b=request(base,"GET","/../backend/server.py"); checks["path_traversal_refused"]=st==404
        st,b=request(base,"GET","/api/items/99999"); checks["unknown_item_404"]=st==404
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
    proc2,base2=start_server(app,port)
    try:
        st,b=request(base2,"GET",f"/api/items/{item}"); it=b.get("item",{}) if isinstance(b,dict) else {}
        checks["restart_persistence"]=st==200 and it.get("quantity")==1 and len(it.get("movements",[]))==2
        st,b=request(base2,"GET","/api/dashboard"); checks["restart_dashboard"]=st==200 and b["summary"]["total_units"]==21 and b["summary"]["low_stock_count"]==1
        if args.screenshots:
            try:
                from playwright.sync_api import sync_playwright
                sd=Path(args.screenshots); sd.mkdir(parents=True,exist_ok=True)
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True); page=browser.new_page(viewport={"width":1200,"height":900}); errs=[]
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.goto(base2, wait_until="networkidle")
                    page.wait_for_selector("text=Sensors")
                    page.screenshot(path=str(sd/"01-inventory-dashboard.png"), full_page=True)
                    page.fill("#category-name","Browser Category"); page.click("#create-category")
                    page.wait_for_selector("#category-msg:has-text('Category added.')")
                    page.fill("#item-name","Browser Multimeter"); page.fill("#item-sku","BR-900")
                    page.select_option("#item-category", label="Browser Category")
                    page.fill("#item-qty","1"); page.fill("#item-low","2"); page.fill("#item-unit","units")
                    page.click("#create-item"); page.wait_for_selector("text=Item registered: Browser Multimeter")
                    page.wait_for_selector("text=Browser Multimeter")
                    art=page.locator("article", has_text="Browser Multimeter").first
                    art.locator("button").click()
                    page.fill("#movement-delta","4"); page.fill("#movement-reason","Browser restock")
                    page.click("#record-movement"); page.wait_for_selector("#movement-msg:has-text('Movement recorded')")
                    page.screenshot(path=str(sd/"02-inventory-movement.png"), full_page=True)
                    shots=[str(sd/"01-inventory-dashboard.png"),str(sd/"02-inventory-movement.png")]
                    checks["browser_ui_interaction"]=len(errs)==0
                    browser.close()
            except Exception as exc:
                checks["browser_ui_interaction"]=False; api_log.append({"browser_error":type(exc).__name__+": "+str(exc)[:300]})
    finally:
        proc2.terminate()
        try: proc2.wait(timeout=5)
        except Exception: proc2.kill()
    report={"schema":"aetherius.inventory-creation-qualification/v1","classification":"LOCAL_REAL_PROCESS_HTTP_SQLITE_AND_BROWSER_UI","app_dir":str(app),"checks":checks,"ok":all(checks.values()),"api_evidence":api_log,"screenshots":shots,"auth_included":False,"public_deployment_allowed":False,"timestamp":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
    Path(args.out).parent.mkdir(parents=True,exist_ok=True); Path(args.out).write_text(json.dumps(report,indent=1,sort_keys=True)+"\n")
    print(json.dumps({"ok":report["ok"],"checks":checks},sort_keys=True)); return 0 if report["ok"] else 1
if __name__=="__main__": raise SystemExit(main())
