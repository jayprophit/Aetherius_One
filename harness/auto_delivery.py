"""Automatic work-package generation from canonical crosswalk evidence and delegated elaborations."""
import json, os
from . import specification, bounded_delivery
from .requirements_engine import RequirementsEngine

SKIP = {"INF-064","INF-047","INF-049","INF-140","INF-296","INF-357","INF-018","INF-019","INF-067","INF-071","INF-081","INF-101","INF-118","INF-130","INF-185","INF-299"}

def generate_from_crosswalk(repo_root, state_root, limit=20):
    repo_root=os.path.abspath(repo_root); state_root=os.path.abspath(state_root)
    cw=json.load(open(os.path.join(repo_root,"registry/REQUIREMENT_CROSSWALK.json")))
    eng=RequirementsEngine(repo_root, state_root); eng.ingest()
    generated=[]; elaborations=[]
    for r in cw["requirements"]:
        if len(generated) >= int(limit): break
        rid=r.get("requirement_id"); impl=r.get("implementation_evidence") or []
        if rid in SKIP or rid not in eng._d["requirements"] or not impl: continue
        rec=eng._d["requirements"][rid]
        if rec["status"] in ("INDEPENDENT_REVIEW","COMPLETE","VERIFIED"): continue
        files=[]; symbols=[]
        for ip in impl:
            if ":" in ip:
                f,s=ip.split(":",1); files.append(f)
                pth=os.path.join(repo_root,f); txt=open(pth,encoding="utf-8").read() if os.path.isfile(pth) else ""
                last=s.split(".")[-1]
                if ("def %s(" % last) in txt: symbols.append((f,"def %s(" % last))
                elif ("class %s" % last) in txt: symbols.append((f,"class %s" % last))
                elif last in txt: symbols.append((f,last))
                else: symbols.append((f,s))
            else: files.append(ip)
        if not any(os.path.isfile(os.path.join(repo_root,f)) for f in files): continue
        tests=[]
        for te in r.get("test_evidence") or []:
            tp=te.get("path")
            if tp and os.path.isfile(os.path.join(repo_root,tp)): tests.append(tp)
        if not tests: continue
        title=r.get("name") or rid
        cap="Bounded deterministic validation of existing implementation evidence for %s (%s)." % (rid,title)
        el=specification.propose_elaboration(rid,title,"crosswalk implementation_evidence/test_evidence + existing repo files",
            cap,["Validate mapped files/symbols/test files for "+rid],["No execution of untrusted code; no live network/credentials"],
            ["Existing mapped evidence for "+rid],["Workspace/control boundaries retained"],
            ["deterministic file/symbol/test-digest validation via auto_delivery"],["Bounded deterministic checks pass and evidence digest registered"],
            ["file/symbol/test-file digest inspection"],["Evidence registered; independent review required; parent requirement incomplete"],
            ["Original registry title/status only; delegated elaboration not owner-authored"])
        eng.apply_delegated_elaboration(el); elaborations.append(el); generated.append(rid)
        bounded_delivery.BOUNDED_PACKAGES[rid]={"title":"Auto-validated: "+title,"files":files,"symbols":symbols,"tests":tests}
    eng.bounded_readiness()
    open(os.path.join(repo_root,"reports/delegated-elaborations-auto.json"),"w").write(json.dumps({"schema":"delegated-elaborations-auto/v1","authority":"owner-delegated-routine-engineering","elaborations":elaborations},indent=2,sort_keys=True)+"\n")
    return {"generated":len(generated),"requirement_ids":generated}
