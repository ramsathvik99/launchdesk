# MCP connection and test guide

1. Deploy the LaunchDesk service and copy its HTTPS base URL.
2. Confirm `/health` returns a healthy status.
3. In a Claude account/workspace that supports remote custom MCP connectors, open connector settings and add a custom remote connector.
4. Set the server URL to `https://YOUR-DOMAIN/mcp` and complete any authorization/approval prompts.
5. Open a new Claude chat and confirm the LaunchDesk tools are available.
6. Send this test request:

   Create a client named Northstar Studio, company Northstar Studio, email ops@northstar.example. Create a project called Brand Launch for this client, due 2027-01-15. Add tasks for kickoff meeting, collect brand assets, approve messaging, and deliver launch kit. Assign kickoff meeting and collect brand assets to Alex. Set deliver launch kit priority to High. Then list the workspace.

7. Open the LaunchDesk application URL and verify the client, project and tasks appear.
8. Mark one task complete in LaunchDesk, then ask Claude to list the workspace again. Confirm that the changed status is returned.

Tools exposed: `create_client`, `create_project`, `create_task`, `list_workspace`, `update_task`.

The precise Claude settings labels and remote MCP availability depend on the account/workspace. Confirm the connector works in the actual account before recording the submission video.
