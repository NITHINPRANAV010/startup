# Universal Agentic AI

A cross-platform personal assistant that turns user intent into planned, permission-checked, executed, and verified tasks. It is an execution product, not just a chat interface.

## Architecture

- **Clients:** one adaptive Flutter/Dart application for Android, iOS, Windows, macOS, Linux, and Web.
- **Backend:** centralized FastAPI modular monolith owns agent planning, tool policy, approvals, execution, verification, and task history.
- **Provider:** Gemini function calling when configured, with a deterministic development planner for local work.
- **Identity and data:** optional Supabase Auth JWT verification and SQLAlchemy persistence (SQLite locally; PostgreSQL through `DATABASE_URL`).
- **Safety:** backend-owned permissions and approvals; typed registered tools; clients only render authoritative snapshots and events.

## Current implementation

Milestone 3 established the simulated command and approval workflow. Milestone 4A adds live Gemini planning when configured, Supabase email authentication, token usage reporting, PostgreSQL migrations, user preferences, and database row policies. Live Gemini and Supabase credentials are configured only in ignored local environment files; Calendar availability and event execution remain simulated.

The backend persists tasks, approvals, and ordered events; a simulated event proposal must match a persisted availability result and still requires approval. Gemini and Supabase credentials are configured only in the ignored local `backend/.env`. The session-pooler endpoint now resolves, but PostgreSQL rejects the configured login; live persistence and RLS are not yet verified. Calendar availability and event execution remain simulated. See [the API contract](docs/API.md), [architecture](docs/APP_ARCHITECTURE.md), and [roadmap](docs/APP_ROADMAP.md).

## Run locally

Start the backend by following [backend setup](backend/README.md). In another PowerShell window:

```powershell
cd apps/universal_client
flutter pub get
flutter run -d chrome --web-port=5217 --no-pub `
  --dart-define=API_BASE_URL=http://localhost:8000 `
  --dart-define=SUPABASE_URL=https://your-project.supabase.co `
  --dart-define=SUPABASE_PUBLISHABLE_KEY=your-public-publishable-key
```

The Supabase URL and publishable key are public client configuration; never pass a Gemini key or database password to Flutter. For mock-only local testing before Supabase is configured, set `API_AUTH_TOKEN` to the backend's local-only `DEV_AUTH_TOKEN`. That token is accepted only in development/test. For an Android emulator, use `http://10.0.2.2:8000` for the API URL.

## Checks

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check src tests

cd ..\apps\universal_client
dart format --output=none --set-exit-if-changed lib test
flutter analyze --no-pub
flutter test --no-pub
flutter build web --no-pub
```

See [cross-platform status](docs/CROSS_PLATFORM.md) for native platform prerequisites and current blockers. Never commit `.env` files, tokens, provider keys, or OAuth credentials.

For Milestone 3 checks, see [Milestone 3 verification](docs/MILESTONE3_VERIFICATION.md). For Milestone 4A setup and credential instructions, see [Milestone 4A setup](docs/MILESTONE4A_SETUP.md).
