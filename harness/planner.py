"""Round 9 global dependency graph planner: qualified IDs, controlled cycle/missing errors and
blocked-state propagation. Cancelled/failed/pending/unverified prerequisites never satisfy dependants."""
DONE={"done","completed","verified"}
BAD={"failed","cancelled","blocked"}
class PlanError(Exception): pass

def _priority(t):
    p=t.get("priority",9)
    return p if isinstance(p,int) else {"P0":0,"P1":1,"P2":2,"P3":3}.get(str(p),9)

def plan(tasks,all_projects=None,current_project=None):
    all_projects=all_projects or {}; current_project=current_project or "LOCAL"
    graph={}; records={}
    # Build ONE graph (no recursive planner calls).
    for pid,p in all_projects.items():
        for k,t in (p.get("tasks") or {}).items(): records[pid+":"+k]=t
    for k,t in tasks.items(): records[current_project+":"+k]=t
    def qualify(dep,pid): return dep if ":" in dep else pid+":"+dep
    missing=[]
    for q,t in records.items():
        pid=q.split(":",1)[0]; deps=[]
        for raw in dict.fromkeys(t.get("depends_on") or []):
            d=qualify(str(raw),pid); deps.append(d)
            if d not in records: missing.append({"task":q,"missing_dependency":str(raw),"qualified_dependency":d})
        graph[q]=deps
    color={}; order=[]; cycles=[]
    def visit(n,stack):
        if color.get(n)==2:return
        if color.get(n)==1:
            i=stack.index(n) if n in stack else 0; cycles.append(stack[i:]+[n]); return
        color[n]=1
        for d in graph.get(n,[]):
            if d in graph: visit(d,stack+[n])
        color[n]=2; order.append(n)
    for n in sorted(graph,key=lambda x:(_priority(records[x]),x)): visit(n,[])
    blocked={m["task"]:"missing dependency" for m in missing}
    for cyc in cycles:
        for n in cyc: blocked[n]="dependency cycle"
    changed=True
    while changed:
        changed=False
        for n,deps in graph.items():
            if n in blocked: continue
            for d in deps:
                if d in blocked or d not in records or records[d].get("status") in BAD:
                    blocked[n]="blocked prerequisite: "+d;changed=True;break
    ready=[]
    for n in order:
        if n in blocked or records[n].get("status") in DONE: continue
        deps=graph[n]
        if all(records.get(d,{}).get("status") in DONE for d in deps): ready.append(n)
    def local(q): return q.split(":",1)[1] if q.startswith(current_project+":") else q
    return {"ordered":[local(x) for x in order if x.startswith(current_project+":")],
            "qualified_order":order,"ready":[local(x) for x in sorted(ready,key=lambda x:(_priority(records[x]),x)) if x.startswith(current_project+":")],
            "blocked":[{"task":local(k),"qualified_task":k,"reason":v} for k,v in sorted(blocked.items()) if k.startswith(current_project+":")],
            "blocked_tasks":[local(k) for k in blocked if k.startswith(current_project+":")],"missing":missing,"cycles":cycles}
