# LaunchDesk — Client Operations Workspace

LaunchDesk helps small agencies manage clients, projects and delivery tasks. Claude creates structured records through MCP; LaunchDesk stores, displays and lets people update them. There are no AI API calls or AI keys in this application.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://localhost:8000. Health check: `/health`. MCP endpoint: `/mcp` (Streamable HTTP).

## Claude connection

Deploy the service first. In Claude, add a custom remote MCP connector using:

`https://YOUR-DOMAIN/mcp`

The exact connector UI depends on the Claude plan/workspace. Approve the connection. Try:

> Create a client named Northstar Studio at Northstar Studio, email ops@northstar.example. Create a project called Brand Launch for that client, due 2027-01-15. Add tasks for kickoff meeting, collect brand assets, approve messaging, and deliver launch kit. Assign the first two tasks to Alex and mark the last one High priority. Then list the workspace.

The tools are `create_client`, `create_project`, `create_task`, `list_workspace`, and `update_task`.

## Deploy on Render

1. Push this folder to a GitHub repository.
2. In Render, choose **New → Blueprint** and connect the repository.
3. Render reads `render.yaml`, creates the web service and PostgreSQL database, and supplies `DATABASE_URL`.
4. Wait for deployment. Verify `https://YOUR-SERVICE.onrender.com/health` returns `{"status":"ok",...}`.
5. Open `https://YOUR-SERVICE.onrender.com` and add test data.
6. Add `https://YOUR-SERVICE.onrender.com/mcp` as the remote MCP server in Claude.

## Demo scenario

Create a client → create a project → add tasks → update a task to Done → refresh and show that the record persists. Then repeat the creation flow from Claude using MCP and show the same records in the LaunchDesk dashboard.

## Product economics (initial hypothesis)

Starter: ₹999/month per agency workspace. Initial target: independent digital/creative agencies with 2–15 staff. Core value: a persistent client-delivery workspace that turns plans into trackable work. Hosting/database cost is the primary infrastructure cost; Claude usage is paid directly by each customer under their own Claude plan. Validate willingness to pay before treating this pricing as proven.

## Important limitations for the assignment

- This is an MVP, not a production-hardened multi-tenant SaaS. It currently has no user authentication or workspace isolation. Do not put real client data in it.
- Use a dedicated test deployment and test data for evaluation.
- Claude remote MCP availability and custom connector controls depend on the Claude account/workspace plan. Verify the deployed endpoint in the target Claude account before recording the submission video.
- No AI provider SDKs, API keys, or model inference are used by LaunchDesk.
