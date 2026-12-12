# Universal Agentic AI

A cross-platform personal assistant that carries out authorized tasks across apps and devices. Its purpose is to turn a user’s intent into a planned, permission-checked, executed, and verified result—not just a chat response.

## Product architecture

- **Clients:** Flutter and Dart, with adaptive layouts for Android, Windows, and Web first.
- **Backend:** one Python FastAPI modular monolith for identity checks, agent planning, tool policies, approvals, execution, verification, and task history.
- **Data and identity:** Supabase Auth and PostgreSQL, with backend-enforced user isolation. External OAuth credentials stay encrypted on the server.
- **Cross-device behavior:** the backend is the source of truth; clients receive task and approval updates and can resynchronize from task snapshots.
- **Future devices:** iOS, macOS, Linux, and wearables remain architectural targets; wearable hardware is outside the current milestone.

## Current status

The architecture foundation is documented in `docs/`. No Flutter client or FastAPI backend code is being initialized in this architecture-review milestone. The first implementation slice, after architecture review, is a real Google Calendar event flow: command, plan, tool selection, approval, execution, and verification. Mock behavior must be labeled and cannot count as a completed real integration.

## Repository map

- `apps/universal_client/` — planned Flutter client, initialized after architecture review.
- `backend/` — planned FastAPI modular monolith, not yet implemented.
- `docs/` — concise architecture, design, platform, UI/UX, API, and roadmap decisions.

## Development

The Flutter SDK is installed on the development laptop, but the app project is intentionally not initialized until the architecture is reviewed. After approval and app-shell creation:

```powershell
cd apps/universal_client
flutter pub get
flutter run -d chrome
```

See `docs/CROSS_PLATFORM.md` for the current Windows ARM64, Android SDK, and build-tool status. Never place credentials or `.env` files in the repository; use local machine environment settings or a secrets manager.
