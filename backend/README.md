# FastAPI backend

Central API and agent boundary for the Flutter clients. The backend owns task state, permissions, approvals, tool selection, execution, verification, and persisted events. Current tools are simulated; no external Calendar, email, reminder, or device service is connected.

## Local setup (Windows PowerShell)

From the repository root:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv
.\.venv\Scripts\uv.exe sync --extra dev
Copy-Item .env.example .env
```

Edit `.env` and replace `DEV_AUTH_TOKEN` with a private local development value. The default provider is `mock`; it is deterministic and does not understand natural language. To enable live planning, configure `LLM_PROVIDER=gemini` and `GEMINI_API_KEY`. This sends commands to Gemini; tool execution and approvals remain controlled by this API. Do not commit `.env` or provider credentials.

Start the API from the `backend` directory:

```powershell
.\.venv\Scripts\uvicorn.exe aster_backend.main:app --app-dir src --reload --host 127.0.0.1 --port 8000
```

The health endpoint is `http://localhost:8000/health`; OpenAPI is at `http://localhost:8000/docs`. SQLite data is written under `backend/data/` and ignored by Git. Set `DATABASE_URL` to a PostgreSQL connection string for a PostgreSQL deployment. Configure Supabase `SUPABASE_URL` and `SUPABASE_ANON_KEY` to validate Supabase access tokens; do not use the local development token outside development/test.

For the Flutter Web preview, keep the configured origin in `CORS_ORIGINS`; `.env.example` includes `http://localhost:5217`.

## Tests and lint

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\ruff.exe format --check src tests
```

The WebSocket endpoint uses a short-lived ticket obtained over authenticated REST, then streams persisted events followed by live events. If the process restarts during execution, interrupted tasks are marked unknown/failed and are not automatically retried.
