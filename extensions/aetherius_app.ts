// Aetherius ONE — minimal iPad project-selection and task-management app (Round 10).
// Presentation only: every action shells to the authoritative Python JSON interface (harness.iface).
// It does not claim autonomous execution, does not enable live providers and does not bypass policy.
import * as path from "node:path";

const PAGE = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aetherius ONE</title><style>
:root{color-scheme:light dark}body{font-family:-apple-system,system-ui,sans-serif;margin:0;padding:14px;background:#0f1115;color:#e8eaf0}
h1{font-size:19px;margin:0 0 2px}.sub{font-size:11px;opacity:.65;margin-bottom:12px}
.card{background:#171a21;border:1px solid #262b36;border-radius:14px;padding:12px;margin-bottom:10px}
label{font-size:11px;opacity:.7;display:block;margin:8px 0 4px}select,input{width:100%;box-sizing:border-box;padding:10px;border-radius:10px;border:1px solid #303746;background:#0f131a;color:inherit;font-size:14px}
button{padding:10px 12px;border-radius:10px;border:1px solid #39445a;background:#23304a;color:inherit;font-size:13px;margin-top:8px}
.row{display:flex;gap:8px}.row>*{flex:1}.task{border-top:1px solid #262b36;padding:9px 0;font-size:12px}
.badge{display:inline-block;padding:2px 7px;border-radius:999px;background:#24324a;font-size:10px;margin-left:6px}
.muted{opacity:.6;font-size:11px}pre{white-space:pre-wrap;font-size:11px;background:#121620;padding:8px;border-radius:10px}
</style></head><body>
<h1>Aetherius ONE</h1><div class="sub">Project selection & task management · local harness · read/write via authoritative interface · no autonomous execution</div>
<div class="card"><label>Project</label><select id="proj"></select><button id="refresh">Refresh projects</button><div id="pinfo" class="muted" style="margin-top:8px"></div></div>
<div class="card"><label>New task (project: selected)</label><input id="title" placeholder="Task title"><input id="acc" placeholder="Acceptance criterion (optional)" style="margin-top:6px"><button id="create">Create task</button></div>
<div class="card"><label>Tasks (shared authoritative board)</label><div id="tasks" class="muted">loading…</div></div>
<div class="card"><label>Interface reply</label><pre id="out">ready</pre></div>
<script>
const $=id=>document.getElementById(id);let state={projects:[]};
function post(op,args){$('out').textContent='calling '+op+'…';pi.post({op,args});}
pi.onMessage(m=>{if(!m||!m.kind)return;if(m.kind==='projects'){state.projects=m.projects||[];const s=$('proj');const cur=s.value;s.innerHTML=state.projects.map(p=>'<option value="'+p.id+'">'+p.name+' — '+p.status+'</option>').join('');if(cur)s.value=cur;renderSelected();}
if(m.kind==='selected'){if(m.project){const p=m.project;if($('proj').querySelector('option[value="'+p.id+'"]'))$('proj').value=p.id;$('pinfo').textContent=p.id+' · '+p.status+' · verify '+p.verification_level+' · next: '+(p.next_action||'—');}}
if(m.kind==='tasks'){const ts=m.tasks||[];$('tasks').innerHTML=ts.length?ts.map(t=>{const st=t.effective_status||t.status;return '<div class="task"><b>'+t.id+'</b> '+t.title+'<span class="badge">'+st+'</span><div class="muted">'+(t.verified_by?'reviewer '+t.verified_by:'unreviewed')+(t.verification_stale?' · stale verification':'')+'</div>'+(st==='queued'?'<button data-start="'+t.id+'">Start</button> ':'')+(st==='queued'||st==='in_progress'?'<button data-cancel="'+t.id+'">Cancel</button>':'')+'</div>';}).join(''):'no tasks yet';}
if(m.kind==='error'){$('out').textContent='ERROR: '+m.error;}
if(m.kind==='ok'){$('out').textContent=JSON.stringify(m.result,null,2).slice(0,2500);}
});
function renderSelected(){const p=state.projects.find(x=>x.id===$('proj').value);if(p)$('pinfo').textContent=p.id+' · '+p.status+' · next: '+(p.next_action||'—');}
$('proj').onchange=()=>post('project.select',{id:$('proj').value});
$('refresh').onclick=()=>{post('project.list',{});post('task.list',{});if($('proj').value)post('project.select',{id:$('proj').value});else post('project.selected',{});};
$('create').onclick=()=>{const title=$('title').value.trim();if(!title)return;$('title').value='';post('task.create',{title,acceptance:$('acc').value.trim()?[$('acc').value.trim()]:[]});setTimeout(()=>post('task.list',{}),300);};
$('tasks').onclick=e=>{const s=e.target.dataset&&e.target.dataset.start,c=e.target.dataset&&e.target.dataset.cancel;if(s)post('task.start',{id:s});if(c)post('task.cancel',{id:c,reason:'cancelled from Aetherius app'});setTimeout(()=>post('task.list',{}),300);};
post('project.list',{});post('task.list',{});post('project.selected',{});
</script></body></html>`;

export default function (pi: any) {
  async function callIface(cmd: any): Promise<any> {
    const ws = process.cwd();
    const code = [
      "import sys, json",
      "sys.path.insert(0, " + JSON.stringify(path.join(ws, "repo")) + ")",
      "from harness.iface import dispatch",
      "cmd = json.loads(sys.argv[1])",
      "print(json.dumps(dispatch(cmd, workspace=" + JSON.stringify(ws) + ")))",
    ].join("\n");
    const r: any = await pi.exec("python3", ["-W", "ignore", "-c", code, JSON.stringify(cmd)]);
    const out = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
    const lines = String(out).trim().split("\n").filter(Boolean);
    const parsed = JSON.parse(lines[lines.length - 1]);
    if (!parsed.ok) throw new Error(parsed.error || "interface refused operation");
    return parsed.result;
  }
  pi.registerApp({
    name: "aetherius",
    title: "Aetherius ONE",
    icon: "square.stack.3d.up",
    description: "Project selection and task management for the local Aetherius harness (no live providers, no autonomous execution).",
    render: () => PAGE,
    onMessage: async (data: any, app: any) => {
      try {
        const op = String(data && data.op || ""); const allowed = new Set(["project.list", "project.select", "project.selected", "task.list", "task.create", "task.start", "task.cancel"]);
        if (!allowed.has(op)) { app.post({ kind: "error", error: "operation not exposed by this UI: " + op }); return; }
        const result = await callIface({ op, args: (data && data.args) || {} });
        if (op === "project.list") app.post({ kind: "projects", projects: result.projects });
        else if (op === "project.select") { app.post({ kind: "selected", project: result.project }); app.post({ kind: "ok", result }); }
        else if (op === "project.selected") { app.post({ kind: "selected", project: result.project || null }); }
        else if (op === "task.list") app.post({ kind: "tasks", tasks: result.tasks });
        else { app.post({ kind: "ok", result }); }
      } catch (e: any) { app.post({ kind: "error", error: String(e && e.message || e).slice(0, 500) }); }
    },
  });
  try {
    pi.registerCommand("aetherius", { description: "Open the Aetherius ONE project & task app", handler: async () => { await pi.apps.open("aetherius"); } });
  } catch {}
}
