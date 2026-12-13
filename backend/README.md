# FastAPI backend

Central API and agent boundary for the Flutter clients. The backend owns task state, permissions, approvals, tool selection, execution, verification, and persisted events. Current tools are simulated; no external Calendar, email, reminder, or device service is connected.

## Local setup (Windows PowerShell)

From the repository root:

```powershell
cd backend
uv sync --extra dev --python 3.11
Copy-Item .env.example .env
```

Edit `.env` and replace `DEV_AUTH_TOKEN` with a private local development value. The default provider is `mock`; it is deterministic and does not understand natural language. To enable live planning, configure `LLM_PROVIDER=gemini` and `GEMINI_API_KEY`. Startup validates the selected Gemini model and fails clearly if configuration is invalid; it never falls back to mock. This sends commands to Gemini; tool execution and approvals remain controlled by this API. Do not commit `.env` or provider credentials.

Start the API from the `backend` directory:

```powershell
.\.venv\Scripts\uvicorn.exe aster_backend.main:app --app-dir src --reload --host 127.0.0.1 --port 8000
```

The health endpoint is `http://localhost:8000/health`; OpenAPI is at `http://localhost:8000/docs`. SQLite data is written under `backend/data/` and ignored by Git. Alembic migrations run at startup. For PostgreSQL, set `DATABASE_URL` to a Supabase session-pooler connection with TLS and migration privileges. Configure `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` (legacy `SUPABASE_ANON_KEY` also works) to validate Supabase access tokens; do not use the local development token outside development/test.

For the Flutter Web preview, keep the configured origin in `CORS_ORIGINS`; `.env.example` includes `http://localhost:5217`.

See [Milestone 4A setup](../docs/MILESTONE4A_SETUP.md) for Gemini/Supabase configuration, token cost rate settings, and PostgreSQL RLS details.

## Tests and lint

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\ruff.exe format --check src tests
```

The WebSocket endpoint uses a short-lived ticket obtained over authenticated REST, then streams persisted events followed by live events. If the process restarts during execution, interrupted tasks are marked unknown/failed and are not automatically retried.
