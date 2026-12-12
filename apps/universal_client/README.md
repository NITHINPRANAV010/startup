# Aster Flutter client

Cross-platform Flutter shell for the Aster personal AI assistant. The current workflow is a clearly labeled frontend demo; the FastAPI backend is not connected yet, and sample approvals or results do not execute external actions.

## Run the Web client

```powershell
flutter pub get
flutter run -d chrome
```

To configure the API base URL for future backend connectivity:

```powershell
flutter run -d chrome --dart-define=API_BASE_URL=http://localhost:8000
```

For Android emulator access to a backend running on the host, use `http://10.0.2.2:8000` as the API base URL.

## Checks

```powershell
dart format --output=none --set-exit-if-changed lib test
flutter analyze
flutter test --no-test-assets
```

The milestone's Web build can be produced with `flutter build web`. Native builds require their respective platform toolchains.
