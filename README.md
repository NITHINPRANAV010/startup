# Universal Agentic AI

A cross-platform personal assistant that carries out authorized tasks across apps and devices. Its purpose is to turn a user’s intent into a planned, permission-checked, executed, and verified result—not just a chat response.

## Product architecture

- **Clients:** Flutter and Dart, with adaptive layouts for Android, Windows, and Web first.
- **Backend:** one Python FastAPI modular monolith for identity checks, agent planning, tool policies, approvals, execution, verification, and task history.
- **Data and identity:** Supabase Auth and PostgreSQL, with backend-enforced user isolation. External OAuth credentials stay encrypted on the server.
- **Cross-device behavior:** the backend is the source of truth; clients receive task and approval updates and can resynchronize from task snapshots.
- **Future devices:** iOS, macOS, Linux, and wearables remain architectural targets; wearable hardware is outside the current milestone.

## Current status

The architecture foundation is documented in `docs/`, and the first Flutter shell is in `apps/universal_client/`. The client currently uses clearly labeled sample data; no FastAPI backend or Google Calendar action is connected. The first real integration slice remains command, plan, tool selection, backend approval, execution, and verification.

## Repository map

- `apps/universal_client/` — Flutter client with adaptive navigation, assistant workflow preview, task/approval/integration/activity/settings pages, typed contracts, and centralized Dio setup.
- `backend/` — planned FastAPI modular monolith, not yet implemented.
- `docs/` — concise architecture, design, platform, UI/UX, API, and roadmap decisions.

## Development

The Flutter app is initialized for Android, iOS, Web, Windows, macOS, and Linux. Start the Web preview from the app directory:

```powershell
cd apps/universal_client
flutter run -d chrome
```

To point the client at a future FastAPI instance, pass `--dart-define=API_BASE_URL=https://your-api`. The default local URL is `http://localhost:8000`.

See `docs/CROSS_PLATFORM.md` for the current Windows ARM64, Android SDK, and build-tool status. Never place credentials or `.env` files in the repository; use local machine environment settings or a secrets manager.
