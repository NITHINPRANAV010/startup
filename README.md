# Universal Agentic AI

A cross-platform personal assistant that turns user intent into planned, permission-checked, executed, and verified tasks. It is an execution product, not just a chat interface.

## Architecture

- **Clients:** one adaptive Flutter/Dart application for Android, iOS, Windows, macOS, Linux, and Web.
- **Backend:** centralized FastAPI modular monolith owns agent planning, tool policy, approvals, execution, verification, and task history.
- **Provider:** Gemini function calling when configured, with a deterministic development planner for local work.
- **Identity and data:** optional Supabase Auth JWT verification and SQLAlchemy persistence (SQLite locally; PostgreSQL through `DATABASE_URL`).
- **Safety:** backend-owned permissions and approvals; typed registered tools; clients only render authoritative snapshots and events.

## Current implementation

Milestone 4A established live Gemini planning, Supabase sign-in, PostgreSQL persistence, and a verified simulated Calendar workflow. Milestone 4B adds the backend-owned Google Calendar connection and real Calendar adapter. The configured account completed an approved event workflow, and the event was read back from Google and matched to persisted task history.

Milestone 5A implements a separate Gmail OAuth connection, encrypted server-side tokens, label/marker-restricted synthetic reading, Gemini consent gates, exact send previews, approval-bound sends, and no-resend reconciliation. Automated tests pass; live Gmail authorization and provider behavior still require local Google Cloud configuration and manual test-account authorization. Real email-content transfer to the current unpaid Gemini service remains disabled. See [Milestone 5A setup and verification](docs/MILESTONE5A_SETUP.md).

The backend persists tasks, approvals, ordered events, and encrypted Google tokens. Calendar writes require approval and Google readback verification. Gmail send proposals require approval and are verified through Gmail readback; message bodies are not written into task history. See [API contract](docs/API.md), [architecture](docs/APP_ARCHITECTURE.md), and [Google Calendar setup](docs/MILESTONE4B_SETUP.md).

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

## Milestone 7A Windows Notepad preview

On Windows, install the optional backend package with `uv sync --extra dev --extra windows-computer-use`. Add `ENABLE_WINDOWS_COMPUTER_USE=true` to the existing `backend/.env` without replacing other settings. Run FastAPI in a normal, non-elevated interactive session on the same laptop as Flutter. Sign in, open **Integrations**, connect **Windows Computer Use**, and review the local permission dialog. Then submit this exact request in **Assistant**.

> Open Notepad and write a short introduction about Aster. Let me review it.

Aster must display the exact text and target window for approval before entering it. Keep any existing Notepad windows open to verify that Aster uses only its own new window. Do not save the new document. Disconnect to take over, or use **Ctrl+Alt+F12** for the local emergency stop. Aster cannot interrupt a Windows UI Automation call already in progress.

Automated tests do not replace the manual device check. Milestone 7A stays incomplete until you observe the Aster workflow on the actual Windows desktop. See [the detailed Milestone 7 plan](docs/MILESTONE7_PLAN.md).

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

For prior milestone evidence see [Milestone 4B verification](docs/MILESTONE4B_VERIFICATION.md), [Milestone 4A setup](docs/MILESTONE4A_SETUP.md), and [Milestone 3 verification](docs/MILESTONE3_VERIFICATION.md). Gmail configuration and compliance boundaries are in [Milestone 5A setup](docs/MILESTONE5A_SETUP.md). The browser milestones are documented in [Milestone 6B status](docs/MILESTONE6B_STATUS.md) and [Milestone 6C status](docs/MILESTONE6C_STATUS.md). Milestone 6C is limited to an approved synthetic booking simulation; it does not make real bookings or payments.
