import os
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from mcp.server.fastmcp import FastMCP

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./launchdesk.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}, pool_pre_ping=True)
id_type = "SERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
SCHEMA = [
 f"CREATE TABLE IF NOT EXISTS clients (id {id_type}, name TEXT NOT NULL, company TEXT DEFAULT '', email TEXT DEFAULT '', status TEXT DEFAULT 'Active', created_at TEXT NOT NULL)",
 f"CREATE TABLE IF NOT EXISTS projects (id {id_type}, client_id INTEGER NOT NULL, name TEXT NOT NULL, description TEXT DEFAULT '', status TEXT DEFAULT 'Planning', due_date TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(client_id) REFERENCES clients(id))",
 f"CREATE TABLE IF NOT EXISTS tasks (id {id_type}, project_id INTEGER NOT NULL, title TEXT NOT NULL, description TEXT DEFAULT '', assignee TEXT DEFAULT '', due_date TEXT DEFAULT '', status TEXT DEFAULT 'To do', priority TEXT DEFAULT 'Medium', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id))"
]
with engine.begin() as conn:
    for stmt in SCHEMA: conn.execute(text(stmt))

def rows(sql, params=None):
    with engine.begin() as conn:
        return [dict(r) for r in conn.execute(text(sql), params or {}).mappings().all()]

def insert(sql, params):
    with engine.begin() as conn:
        return conn.execute(text(sql + " RETURNING id"), params).scalar_one()

def write(sql, params=None):
    with engine.begin() as conn: conn.execute(text(sql), params or {})

mcp = FastMCP("LaunchDesk MCP", stateless_http=True, json_response=True)

@mcp.tool()
def create_client(name: str, company: str = "", email: str = "") -> dict:
    """Create a client account in LaunchDesk."""
    if not name.strip(): raise ValueError("Client name is required")
    cid = insert("INSERT INTO clients(name,company,email,created_at) VALUES(:n,:c,:e,:t)", {"n":name.strip(),"c":company,"e":email,"t":datetime.utcnow().isoformat()})
    return rows("SELECT * FROM clients WHERE id=:id", {"id":cid})[0]

@mcp.tool()
def create_project(client_id: int, name: str, description: str = "", due_date: str = "") -> dict:
    """Create a project for an existing client. Date format: YYYY-MM-DD."""
    if not rows("SELECT id FROM clients WHERE id=:id", {"id":client_id}): raise ValueError("Client not found")
    pid = insert("INSERT INTO projects(client_id,name,description,due_date,created_at) VALUES(:cid,:n,:d,:due,:t)", {"cid":client_id,"n":name,"d":description,"due":due_date,"t":datetime.utcnow().isoformat()})
    return rows("SELECT * FROM projects WHERE id=:id", {"id":pid})[0]

@mcp.tool()
def create_task(project_id: int, title: str, description: str = "", assignee: str = "", due_date: str = "", priority: str = "Medium") -> dict:
    """Add a task to a project. Priority can be Low, Medium, High or Urgent."""
    if not rows("SELECT id FROM projects WHERE id=:id", {"id":project_id}): raise ValueError("Project not found")
    if priority not in ["Low","Medium","High","Urgent"]: raise ValueError("Invalid priority")
    tid = insert("INSERT INTO tasks(project_id,title,description,assignee,due_date,priority,created_at) VALUES(:pid,:title,:desc,:assignee,:due,:priority,:t)", {"pid":project_id,"title":title,"desc":description,"assignee":assignee,"due":due_date,"priority":priority,"t":datetime.utcnow().isoformat()})
    return rows("SELECT * FROM tasks WHERE id=:id", {"id":tid})[0]

@mcp.tool()
def list_workspace() -> dict:
    """List all clients, projects and tasks currently stored in LaunchDesk."""
    return {"clients":rows("SELECT * FROM clients ORDER BY id DESC"),"projects":rows("SELECT * FROM projects ORDER BY id DESC"),"tasks":rows("SELECT * FROM tasks ORDER BY id DESC")}

@mcp.tool()
def update_task(task_id: int, status: str, assignee: Optional[str] = None, due_date: Optional[str] = None) -> dict:
    """Update a task status, and optionally its assignee or due date. Status: To do, In progress, Done, Blocked."""
    if status not in ["To do","In progress","Done","Blocked"]: raise ValueError("Invalid status")
    if not rows("SELECT id FROM tasks WHERE id=:id", {"id":task_id}): raise ValueError("Task not found")
    write("UPDATE tasks SET status=:s,assignee=COALESCE(:a,assignee),due_date=COALESCE(:d,due_date) WHERE id=:id", {"s":status,"a":assignee,"d":due_date,"id":task_id})
    return rows("SELECT * FROM tasks WHERE id=:id", {"id":task_id})[0]

app = FastAPI(title="LaunchDesk", description="Client operations workspace powered by MCP.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/mcp", mcp.streamable_http_app())

class ClientIn(BaseModel):
    name: str
    company: str = ""
    email: str = ""
class ProjectIn(BaseModel):
    client_id: int
    name: str
    description: str = ""
    due_date: str = ""
class TaskIn(BaseModel):
    project_id: int
    title: str
    description: str = ""
    assignee: str = ""
    due_date: str = ""
    priority: str = "Medium"
class TaskUpdate(BaseModel):
    status: str
    assignee: Optional[str] = None
    due_date: Optional[str] = None

@app.get("/health")
def health():
    with engine.connect() as conn: conn.execute(text("SELECT 1"))
    return {"status":"ok","product":"LaunchDesk","mcp_endpoint":"/mcp"}
@app.get("/api/workspace")
def workspace(): return list_workspace()
@app.post("/api/clients")
def api_client(x: ClientIn):
    try: return create_client(x.name,x.company,x.email)
    except ValueError as e: raise HTTPException(400,str(e))
@app.post("/api/projects")
def api_project(x: ProjectIn):
    try: return create_project(x.client_id,x.name,x.description,x.due_date)
    except ValueError as e: raise HTTPException(400,str(e))
@app.post("/api/tasks")
def api_task(x: TaskIn):
    try: return create_task(x.project_id,x.title,x.description,x.assignee,x.due_date,x.priority)
    except ValueError as e: raise HTTPException(400,str(e))
@app.patch("/api/tasks/{task_id}")
def api_update(task_id: int,x: TaskUpdate):
    try: return update_task(task_id,x.status,x.assignee,x.due_date)
    except ValueError as e: raise HTTPException(400,str(e))

HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LaunchDesk | Client operations</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f6fa;color:#202236;font:15px Inter,system-ui,Arial}.layout{display:flex;min-height:100vh}.side{width:220px;background:#191a30;color:#fff;padding:28px 20px}.brand{font-size:23px;font-weight:800;margin-bottom:42px}.brand span{color:#a8a4ff}.nav{padding:12px;border-radius:8px;color:#c9c9dc;margin:6px 0}.active{background:#373752;color:white}.main{padding:34px;max-width:1400px;width:100%;margin:auto}.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:26px}.muted{color:#777b90;font-size:13px}h1{margin:4px 0;font-size:29px}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}.card,.panel{background:white;border:1px solid #e7e8ef;border-radius:13px;padding:20px}.num{font-size:28px;font-weight:750;margin-top:8px}.columns{display:grid;grid-template-columns:1.2fr .8fr;gap:16px}.head{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px}h3{margin:0}.btn{background:#5b55e7;color:white;border:0;border-radius:8px;padding:10px 13px;cursor:pointer;font-weight:650}.btn.alt{background:#efefff;color:#514bd3}.item{padding:13px 0;border-top:1px solid #eee}.pill{float:right;background:#efefff;color:#514bd3;border-radius:18px;padding:4px 9px;font-size:11px}.task{display:flex;gap:10px;align-items:center;padding:11px 0;border-top:1px solid #eee}.task span{flex:1}.modal{display:none;position:fixed;inset:0;background:#0008;align-items:center;justify-content:center;padding:18px}.modal.show{display:flex}.dialog{background:white;border-radius:14px;padding:24px;width:min(440px,100%)}label{display:block;font-size:12px;color:#777;margin:12px 0 5px}input,select,textarea{width:100%;padding:10px;border:1px solid #ddd;border-radius:7px;font:inherit}.actions{display:flex;justify-content:flex-end;gap:8px;margin-top:18px}.empty{padding:16px 0;color:#888}@media(max-width:850px){.side{width:68px;padding:20px 8px}.brand{font-size:0}.brand:after{content:'L';font-size:22px}.nav{font-size:0}.main{padding:20px}.columns{grid-template-columns:1fr}}@media(max-width:560px){.stats{grid-template-columns:repeat(2,1fr)}}
</style></head><body><div class="layout"><aside class="side"><div class="brand">launch<span>desk</span></div><div class="nav active">▦ Overview</div><div class="nav">◉ Clients</div><div class="nav">▤ Projects</div><div class="nav">✓ Tasks</div></aside><main class="main"><header class="top"><div><div class="muted">YOUR WORKSPACE</div><h1>Good work starts here.</h1><div class="muted">Your client delivery, all in one place.</div></div><button class="btn" onclick="openBox('client')">+ Add client</button></header>
<section class="stats"><div class="card"><div class="muted">Active clients</div><div class="num" id="nc">0</div></div><div class="card"><div class="muted">Projects</div><div class="num" id="np">0</div></div><div class="card"><div class="muted">Open tasks</div><div class="num" id="no">0</div></div><div class="card"><div class="muted">Completed</div><div class="num" id="nd">0</div></div></section>
<section class="columns"><div class="panel"><div class="head"><h3>Projects</h3><button class="btn" onclick="openBox('project')">+ Project</button></div><div id="projects" class="empty">No projects yet.</div></div><div class="panel"><div class="head"><h3>Tasks</h3><button class="btn alt" onclick="openBox('task')">+ Task</button></div><div id="tasks" class="empty">No tasks yet.</div></div></section>
<section class="panel" style="margin-top:16px"><div class="head"><h3>Clients</h3></div><div id="clients" class="empty">No clients yet. Add your first client or connect Claude through MCP.</div></section><p class="muted">LaunchDesk · Claude handles intelligence through MCP; LaunchDesk stores and manages your work.</p></main></div>
<div class="modal" id="client"><form class="dialog" id="cf"><h3>Add client</h3><label>Name *</label><input name="name" required><label>Company</label><input name="company"><label>Email</label><input name="email" type="email"><div class="actions"><button type="button" class="btn alt" onclick="closeBox()">Cancel</button><button class="btn">Save</button></div></form></div>
<div class="modal" id="project"><form class="dialog" id="pf"><h3>New project</h3><label>Client *</label><select name="client_id" id="pc" required></select><label>Project name *</label><input name="name" required><label>Description</label><textarea name="description"></textarea><label>Due date</label><input name="due_date" type="date"><div class="actions"><button type="button" class="btn alt" onclick="closeBox()">Cancel</button><button class="btn">Create</button></div></form></div>
<div class="modal" id="task"><form class="dialog" id="tf"><h3>New task</h3><label>Project *</label><select name="project_id" id="tp" required></select><label>Task *</label><input name="title" required><label>Assignee</label><input name="assignee"><label>Due date</label><input name="due_date" type="date"><label>Priority</label><select name="priority"><option>Medium</option><option>Low</option><option>High</option><option>Urgent</option></select><div class="actions"><button type="button" class="btn alt" onclick="closeBox()">Cancel</button><button class="btn">Add task</button></div></form></div>
<script>
let d={clients:[],projects:[],tasks:[]};const el=id=>document.getElementById(id);function openBox(id){el(id).classList.add('show')}function closeBox(){document.querySelectorAll('.modal').forEach(x=>x.classList.remove('show'))}function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function api(path,method='GET',body){let r=await fetch(path,{method,headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let j=await r.json();if(!r.ok)throw Error(j.detail||'Request failed');return j}
async function refresh(){d=await api('/api/workspace');el('nc').textContent=d.clients.length;el('np').textContent=d.projects.length;el('no').textContent=d.tasks.filter(x=>x.status!=='Done').length;el('nd').textContent=d.tasks.filter(x=>x.status==='Done').length;el('clients').innerHTML=d.clients.length?d.clients.map(c=>'<div class="item"><b>'+esc(c.name)+'</b><div class="muted">'+esc(c.company)+' · '+esc(c.email)+'</div></div>').join(''):'No clients yet.';el('projects').innerHTML=d.projects.length?d.projects.map(p=>{let c=d.clients.find(x=>x.id===p.client_id),ts=d.tasks.filter(x=>x.project_id===p.id);return '<div class="item"><b>'+esc(p.name)+'</b><span class="pill">'+esc(p.status)+'</span><div class="muted">'+esc(c?.company||c?.name)+' · '+ts.filter(x=>x.status==='Done').length+'/'+ts.length+' tasks · Due '+esc(p.due_date||'Not set')+'</div></div>'}).join(''):'No projects yet.';el('tasks').innerHTML=d.tasks.length?d.tasks.map(t=>'<div class="task"><input type="checkbox" '+(t.status==='Done'?'checked':'')+' onchange="toggleTask('+t.id+',this.checked)"><span>'+esc(t.title)+'<br><small class="muted">'+esc(t.assignee||'Unassigned')+' · '+esc(t.due_date||'No due date')+'</small></span><span class="pill">'+esc(t.priority)+'</span></div>').join(''):'No tasks yet.';el('pc').innerHTML=d.clients.map(c=>'<option value="'+c.id+'">'+esc(c.name)+'</option>').join('');el('tp').innerHTML=d.projects.map(p=>'<option value="'+p.id+'">'+esc(p.name)+'</option>').join('')}
async function toggleTask(id,done){await api('/api/tasks/'+id,'PATCH',{status:done?'Done':'To do'});await refresh()}
el('cf').onsubmit=async e=>{e.preventDefault();try{await api('/api/clients','POST',Object.fromEntries(new FormData(e.target)));e.target.reset();closeBox();await refresh()}catch(x){alert(x.message)}};
el('pf').onsubmit=async e=>{e.preventDefault();let v=Object.fromEntries(new FormData(e.target));v.client_id=Number(v.client_id);try{await api('/api/projects','POST',v);e.target.reset();closeBox();await refresh()}catch(x){alert(x.message)}};
el('tf').onsubmit=async e=>{e.preventDefault();let v=Object.fromEntries(new FormData(e.target));v.project_id=Number(v.project_id);try{await api('/api/tasks','POST',v);e.target.reset();closeBox();await refresh()}catch(x){alert(x.message)}};
refresh().catch(e=>alert(e.message));
</script></body></html>'''
@app.get("/", response_class=HTMLResponse)
def home():
    return HTML
