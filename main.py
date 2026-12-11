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

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
id_type = "SERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"

SCHEMA = [
    f"CREATE TABLE IF NOT EXISTS clients (id {id_type}, name TEXT NOT NULL, company TEXT DEFAULT '', email TEXT DEFAULT '', status TEXT DEFAULT 'Active', created_at TEXT NOT NULL)",
    f"CREATE TABLE IF NOT EXISTS projects (id {id_type}, client_id INTEGER NOT NULL, name TEXT NOT NULL, description TEXT DEFAULT '', status TEXT DEFAULT 'Planning', due_date TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(client_id) REFERENCES clients(id))",
    f"CREATE TABLE IF NOT EXISTS tasks (id {id_type}, project_id INTEGER NOT NULL, title TEXT NOT NULL, description TEXT DEFAULT '', assignee TEXT DEFAULT '', due_date TEXT DEFAULT '', status TEXT DEFAULT 'To do', priority TEXT DEFAULT 'Medium', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id))",
]
with engine.begin() as conn:
    for statement in SCHEMA:
        conn.execute(text(statement))


def rows(sql, params=None):
    with engine.begin() as conn:
        return [dict(row) for row in conn.execute(text(sql), params or {}).mappings().all()]


def insert(sql, params):
    with engine.begin() as conn:
        result = conn.execute(text(sql + " RETURNING id"), params)
        return result.scalar_one()


def write(sql, params=None):
    with engine.begin() as conn:
        conn.execute(text(sql), params or {})


mcp = FastMCP("LaunchDesk MCP", stateless_http=True, json_response=True)


@mcp.tool()
def create_client(name: str, company: str = "", email: str = "") -> dict:
    """Create a client account in LaunchDesk."""
    if not name.strip():
        raise ValueError("Client name is required")
    client_id = insert(
        "INSERT INTO clients(name, company, email, created_at) VALUES(:name, :company, :email, :created_at)",
        {"name": name.strip(), "company": company, "email": email, "created_at": datetime.utcnow().isoformat()},
    )
    return rows("SELECT * FROM clients WHERE id=:id", {"id": client_id})[0]


@mcp.tool()
def create_project(client_id: int, name: str, description: str = "", due_date: str = "") -> dict:
    """Create a project for an existing client. Date format: YYYY-MM-DD."""
    if not name.strip():
        raise ValueError("Project name is required")
    if not rows("SELECT id FROM clients WHERE id=:id", {"id": client_id}):
        raise ValueError("Client not found")
    project_id = insert(
        "INSERT INTO projects(client_id, name, description, due_date, created_at) VALUES(:client_id, :name, :description, :due_date, :created_at)",
        {"client_id": client_id, "name": name.strip(), "description": description, "due_date": due_date, "created_at": datetime.utcnow().isoformat()},
    )
    return rows("SELECT * FROM projects WHERE id=:id", {"id": project_id})[0]


@mcp.tool()
def create_task(project_id: int, title: str, description: str = "", assignee: str = "", due_date: str = "", priority: str = "Medium") -> dict:
    """Add a task to a project. Priority can be Low, Medium, High or Urgent."""
    if not title.strip():
        raise ValueError("Task title is required")
    if not rows("SELECT id FROM projects WHERE id=:id", {"id": project_id}):
        raise ValueError("Project not found")
    if priority not in ["Low", "Medium", "High", "Urgent"]:
        raise ValueError("Invalid priority")
    task_id = insert(
        "INSERT INTO tasks(project_id, title, description, assignee, due_date, priority, created_at) VALUES(:project_id, :title, :description, :assignee, :due_date, :priority, :created_at)",
        {"project_id": project_id, "title": title.strip(), "description": description, "assignee": assignee, "due_date": due_date, "priority": priority, "created_at": datetime.utcnow().isoformat()},
    )
    return rows("SELECT * FROM tasks WHERE id=:id", {"id": task_id})[0]


@mcp.tool()
def list_workspace() -> dict:
    """List all clients, projects and tasks currently stored in LaunchDesk."""
    return {
        "clients": rows("SELECT * FROM clients ORDER BY id DESC"),
        "projects": rows("SELECT * FROM projects ORDER BY id DESC"),
        "tasks": rows("SELECT * FROM tasks ORDER BY id DESC"),
    }


@mcp.tool()
def update_task(task_id: int, status: str, assignee: Optional[str] = None, due_date: Optional[str] = None) -> dict:
    """Update a task status, and optionally its assignee or due date. Status: To do, In progress, Done, Blocked."""
    if status not in ["To do", "In progress", "Done", "Blocked"]:
        raise ValueError("Invalid status")
    if not rows("SELECT id FROM tasks WHERE id=:id", {"id": task_id}):
        raise ValueError("Task not found")
    write(
        "UPDATE tasks SET status=:status, assignee=COALESCE(:assignee, assignee), due_date=COALESCE(:due_date, due_date) WHERE id=:id",
        {"status": status, "assignee": assignee, "due_date": due_date, "id": task_id},
    )
    return rows("SELECT * FROM tasks WHERE id=:id", {"id": task_id})[0]


app = FastAPI(title="LaunchDesk", description="Client operations workspace powered by your own Claude plan through MCP.")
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
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "product": "LaunchDesk", "mcp_endpoint": "/mcp"}


@app.get("/api/workspace")
def workspace():
    return list_workspace()


@app.post("/api/clients")
def api_client(data: ClientIn):
    try:
        return create_client(data.name, data.company, data.email)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/projects")
def api_project(data: ProjectIn):
    try:
        return create_project(data.client_id, data.name, data.description, data.due_date)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/tasks")
def api_task(data: TaskIn):
    try:
        return create_task(data.project_id, data.title, data.description, data.assignee, data.due_date, data.priority)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.patch("/api/tasks/{task_id}")
def api_update(task_id: int, data: TaskUpdate):
    try:
        return update_task(task_id, data.status, data.assignee, data.due_date)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


HTML = r'''undefined


@app.get("/", response_class=HTMLResponse)
def home():
    return HTML
