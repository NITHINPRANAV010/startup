# FastAPI backend

Central API and agent boundary for the Flutter clients. The backend owns task state, permissions, approvals, tool selection, execution, verification, and persisted events. Google Calendar is connected when authorized. Gmail has a separate OAuth adapter; live account authorization requires local Google Cloud setup, while email-content transfer to Gemini remains off by default.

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

See [Milestone 4A setup](../docs/MILESTONE4A_SETUP.md) for Gemini/Supabase configuration and PostgreSQL RLS details. See [Milestone 5A setup](../docs/MILESTONE5A_SETUP.md) for the separate Gmail OAuth client, synthetic-message gates, approval-bound send flow, and Google policy requirements. Gmail message payloads are encrypted only while approval is pending or an uncertain send is being reconciled, then erased by a bounded cleanup worker.

## Tests and lint

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\ruff.exe format --check src tests
```

The WebSocket endpoint uses a short-lived ticket obtained over authenticated REST, then streams persisted events followed by live events. If the process restarts during execution, interrupted tasks are marked unknown/failed and are not automatically retried.

## Public read-only browser worker (Milestone 6E)

The optional public browser runs in a dedicated ARM64 Ubuntu WSL2 environment. FastAPI and Flutter remain on Windows. Keep `ENABLE_PUBLIC_BROWSER=false` until both the WSL worker health check and the Windows Hyper-V firewall check pass. The worker only permits HTTPS GET/HEAD navigation on reviewed `docs.python.org` versioned paths. It uses a new isolated namespace and profile for each task; it cannot reach Windows localhost, private networks, metadata endpoints or DNS directly. The backend gateway validates DNS answers, pins a public address, and revalidates each destination and redirect.

Install/update only the root-owned Linux worker files from a PowerShell window:

```powershell
& 'C:\Agentic-ai\scripts\install_wsl_browser_worker.ps1'
```

This does not edit Windows firewall policy. Public browsing remains disabled until an administrator reviews and runs `scripts/configure_wsl_browser_firewall.ps1`. Hyper-V firewall settings apply to all WSL distributions using the WSL VM creator ID. The policy blocks WSL inbound/outbound by default except the single gateway rule, disables guest-host localhost forwarding, and preserves the existing Windows host-policy merge setting. The script inventories WSL distributions, requires typed confirmation, validates and preserves only the four exact WSL Core ICMP/mDNS inbound rules, rejects other enabled allow rules and unowned Aster rule names, and saves a versioned rollback record. Windows Firewall defaults and normal Windows network adapters are unchanged. WSL-dependent development tools may be affected by the WSL-only network and localhost restrictions. Review [Milestone 6E status](../docs/MILESTONE6E_STATUS.md) for the exact UAC command, rollback command, and remaining acceptance checks. Do not enable the public browser flag before backend `/health` reports `ready`.

## Controlled browser workspace

Milestone 6A/6B uses a fresh Playwright Chromium context and serves only the synthetic pages in `tests/browser_fixture`. For local development, set `ENABLE_CONTROLLED_BROWSER=true` and `PLAYWRIGHT_BROWSERS_PATH` to `backend/data/playwright-browsers`; keep external destinations and general browsing disabled. The Assistant receives task-owned action and page events over its ticketed WebSocket. Redacted JPEG frames are sent during execution and are kept only in bounded backend memory for up to 15 minutes; PostgreSQL stores frame IDs and activity metadata, not image bytes. The frame route also requires the authenticated task owner. Stop and pause are cooperative: an in-flight Gemini or browser operation must return before the next check. See [Milestone 6B status](../docs/MILESTONE6B_STATUS.md) for scope and limits.
