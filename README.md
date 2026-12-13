# Universal Agentic AI

A cross-platform personal assistant that turns user intent into planned, permission-checked, executed, and verified tasks. It is an execution product, not just a chat interface.

## Architecture

- **Clients:** one adaptive Flutter/Dart application for Android, iOS, Windows, macOS, Linux, and Web.
- **Backend:** centralized FastAPI modular monolith owns agent planning, tool policy, approvals, execution, verification, and task history.
- **Provider:** Gemini function calling when configured, with a deterministic development planner for local work.
- **Identity and data:** optional Supabase Auth JWT verification and SQLAlchemy persistence (SQLite locally; PostgreSQL through `DATABASE_URL`).
- **Safety:** backend-owned permissions and approvals; typed registered tools; clients only render authoritative snapshots and events.

## Current implementation

Milestone 3 connects the Flutter client to the FastAPI backend and completes the first Calendar-shaped workflow with simulated adapters. Calendar availability, event creation, email drafts, reminders, and device actions are all clearly marked as simulated; no external service is modified. The Gemini and Supabase credential settings are optional and are not configured in this checkout.

The backend persists tasks, approvals, and ordered events; a simulated event proposal must match a persisted availability result and still requires approval. See [the API contract](docs/API.md), [architecture](docs/APP_ARCHITECTURE.md), and [roadmap](docs/APP_ROADMAP.md).

## Run locally

Start the backend by following [backend setup](backend/README.md). In another PowerShell window:

```powershell
cd apps/universal_client
flutter pub get
flutter run -d chrome --web-port=5217 --no-pub `
  --dart-define=API_BASE_URL=http://localhost:8000 `
  --dart-define=API_AUTH_TOKEN=your-local-development-token
```

Set `API_AUTH_TOKEN` to the same local-only `DEV_AUTH_TOKEN` configured for the backend. This token is for development and must not be used in production. For an Android emulator, use `http://10.0.2.2:8000` for the API URL.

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

For verified checks, native blockers, and Milestone 4 credential setup, see [Milestone 3 verification](docs/MILESTONE3_VERIFICATION.md).
