# Flutter client

Adaptive Flutter client for the Aster personal assistant. Commands, task snapshots, approvals, cancellation, and activity come from the FastAPI backend. All registered external-action adapters are currently simulated and labeled in the UI.

## Run against the local backend

Start the backend using [backend setup](../../backend/README.md), then from this directory:

```powershell
flutter pub get
flutter run -d chrome --web-port=5217 --no-pub `
  --dart-define=API_BASE_URL=http://localhost:8000 `
  --dart-define=API_AUTH_TOKEN=your-local-development-token
```

Use the same value for `API_AUTH_TOKEN` and the backend’s local-only `DEV_AUTH_TOKEN`. The web port matches the example backend CORS configuration. For Android emulators, set `API_BASE_URL=http://10.0.2.2:8000`. Supabase sign-in can be enabled with `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` Dart defines and matching backend Auth settings.

## Checks

```powershell
dart format --output=none --set-exit-if-changed lib test
flutter analyze --no-pub
flutter test --no-pub
flutter build web --no-pub
```

Android, Windows, iOS, macOS, and Linux projects are included. Native builds require their target toolchains; see [platform status](../../docs/CROSS_PLATFORM.md).
