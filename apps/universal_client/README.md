# Flutter client

Adaptive Flutter client for the Aster personal assistant. Commands, task snapshots, approvals, cancellation, and activity come from the FastAPI backend. Google Calendar is a real backend integration when connected; Gmail controls and approval previews are implemented, with live use gated on local OAuth setup and synthetic-data policy settings.

## Run against the local backend

Start the backend using [backend setup](../../backend/README.md), then from this directory:

```powershell
flutter pub get
flutter run -d chrome --web-port=5217 --no-pub `
  --dart-define=API_BASE_URL=http://localhost:8000 `
  --dart-define=SUPABASE_URL=https://your-project.supabase.co `
  --dart-define=SUPABASE_PUBLISHABLE_KEY=your-public-publishable-key
```

The Supabase URL and publishable key enable email registration and sign-in; the SDK restores and refreshes its session. Gmail connection, separate access/content consent, connection status, and disconnect controls are in Integrations. Email sends display the full message before backend approval. The web port matches the example backend CORS configuration. For local mock testing before Supabase is configured, use the same development-only value for `API_AUTH_TOKEN` and backend `DEV_AUTH_TOKEN`. For Android emulators, set `API_BASE_URL=http://10.0.2.2:8000`.

## Checks

```powershell
dart format --output=none --set-exit-if-changed lib test
flutter analyze --no-pub
flutter test --no-pub
flutter build web --no-pub
```

Android, Windows, iOS, macOS, and Linux projects are included. Native builds require their target toolchains; see [platform status](../../docs/CROSS_PLATFORM.md). Gmail OAuth opens the system browser and returns to the client when the user switches back; refresh status if the platform does not resume automatically. See [Milestone 5A setup](../../docs/MILESTONE5A_SETUP.md) before connecting a test account.
