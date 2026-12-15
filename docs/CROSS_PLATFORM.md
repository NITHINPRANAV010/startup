# Cross-Platform Plan and Environment

**Priority targets:** Android, Windows, and Web. Preserve a shared Flutter codebase while checking iOS, macOS, and Linux compatibility before claiming support. Flutter’s current stable release supports Windows ARM64 as an app target, but SDK host architecture and build tools are separate constraints. [Flutter platform matrix](https://docs.flutter.dev/reference/supported-platforms)

## Verified development environment (2026-12-12)

- Host reports `PROCESSOR_ARCHITECTURE=ARM64` (the user identifies the CPU as Snapdragon X).
- Official Flutter stable 3.50.3 and Dart 3.14.3 are installed at `C:\Users\50235\develop\flutter-3.50.3\flutter`; Flutter's `bin` is in the user PATH. This already-running shell did not refresh that PATH, so invoke `flutter.bat` by full path here or open a new terminal.
- `flutter doctor -v` ran. Flutter, Windows, Chrome, Edge, and network checks passed. The SDK reports the Windows target as `windows-x64` on this ARM64 host; native ARM64 Windows build output has not been verified. The official release metadata bundles an x64 Dart SDK. [Flutter release metadata](https://storage.googleapis.com/flutter_infra_release/releases/releases_windows.json), [Flutter platform matrix](https://docs.flutter.dev/reference/supported-platforms)
- Android command-line SDK is at `C:\Users\50235\AppData\Local\Android\Sdk`; Android SDK environment variables and Flutter's SDK setting are configured. Java 17 is detected. Doctor reports unaccepted Android SDK licenses and duplicate ADB executables (SDK platform-tools and ASUS GlideX). No emulator or physical Android device is available. Run `flutter doctor --android-licenses` in a terminal and accept only after reviewing the license terms; remove the unintended ADB path from PATH if GlideX is not needed.
- Windows desktop builds are blocked until Visual Studio with the **Desktop development with C++** workload is installed. Android Studio is not installed; Google says Windows PCs with ARM CPUs are not supported. [Windows setup](https://docs.flutter.dev/platform-integration/windows/setup), [Android Studio requirements](https://developer.android.com/studio/install)
- `flutter doctor -v` reports issues in two categories: Android toolchain and Visual Studio. Doctor lists Windows x64, Chrome, and Edge as available devices. The Web shell builds; native Android and Windows builds remain unverified/blocked as noted below.

## Dependency policy

The controlled browser remains in FastAPI. Flutter receives the same authenticated task events and redacted image frames on Web, Android, Windows, iOS, macOS, and Linux; it does not start a local browser or implement platform-specific navigation logic. Native build toolchain limitations listed below are unchanged.

Resolved dependencies with Flutter 3.50.3 / Dart 3.14.3: `flutter_riverpod` 3.5.0, `go_router` 18.2.0, and `dio` 5.11.1. The package registries list these cross-platform packages; `flutter pub get`, analysis, tests, and Web compilation succeeded here. [Riverpod](https://pub.dev/packages/flutter_riverpod), [GoRouter](https://pub.dev/packages/go_router), [Dio](https://pub.dev/packages/dio)

The client uses a centralized Dio provider and hand-written typed models for commands, task snapshots, approvals, Calendar previews, and task events. Add auth, storage, voice, notification, or Bluetooth plugins only after checking each target's behavior. Keep platform capabilities behind interfaces and show a clear fallback when unavailable.

## Milestone 2 verification

- `dart format lib test`: passed.
- `flutter analyze`: passed with no issues.
- `flutter test --no-test-assets`: passed (8 unit and widget tests), including mobile navigation, desktop sidebar/context panel, theme switching, section navigation, and typed JSON contracts. The default test asset directory contained a read-only generated reparse point, so this suite disables unused asset bundling.
- `flutter build web --output=build/milestone2-web`: passed; `flutter run -d chrome --web-port=5217`: launched successfully and the assistant UI was visually inspected. The alternate output path avoids a read-only reparse point left in the default Web build folder.
- `flutter build windows`: attempted and blocked because Visual Studio with the Desktop development with C++ workload is unavailable.
- Android release and debug APK builds entered Gradle assembly but made no visible progress or output APK during the attempts; both were stopped. Android APK output remains unverified. Check Gradle/network diagnostics and Android SDK licenses before retrying. Doctor had reported unaccepted licenses and duplicate ADB paths.

The official Flutter CLI and `flutter doctor -v` are the environment gate. Record each detected toolchain issue; do not claim a target builds until its build has succeeded. Windows ARM64 target support is listed by Flutter, but this host currently exposes only a `windows-x64` device; verify native ARM64 output when a project and compatible build toolchain are available. iOS/macOS signing requires Apple tooling; Linux builds require a Linux environment.

## Milestone 3 verification from C:\Agentic-ai (2026-12-13)

- The relocated checkout is clear of the OneDrive generated-file and asset lock failures. Flutter formatting, analysis, and all 13 default asset tests pass. Production Web compilation passes after the Web request-ID fix.
- Flutter pub get resolved dependencies but returned an error when creating Windows plugin symlinks. Windows Developer Mode/symlink permission remains disabled. Analysis, tests, and Web builds ran from the generated package config with --no-pub.
- Random.secure() blocked Chrome command submission before an HTTP POST. The client now uses a Web-compatible idempotency ID. A focused Chrome test was attempted, but Flutter reported an iframe JavaScript execution stall before a result. The complete interactive UI flow remains for a later manual browser check.
- Backend Ruff checks and 19 pytest cases pass, including the shipped demo planner's simulated Calendar plan, approval, internally checked result, task history, and ordered events. Existing tests cover rejection, cancellation, tool failures, permissions, idempotency, and ticket-authenticated WebSocket replay. The documented CORS_ORIGINS example now starts correctly.
- Android debug APK is unverified. A detailed Gradle retry failed with CXX1101 because SDK NDK 28.2.13676358 lacks source.properties. The sdkmanager repair attempt did not complete. Flutter doctor also reports unaccepted SDK licenses and duplicate adb binaries; the SDK manager warns of an SDK XML version mismatch.
- Windows compilation is blocked first by Windows plugin symlink permission. Flutter doctor also reports missing Visual Studio with the Desktop development with C++ workload. Flutter exposes a windows-x64 target on this Windows ARM64 host; native ARM64 output is unverified.
- Native Windows ARM64 Python 3.12 could not install locked psycopg-binary because it has no win_arm64 wheel. Local backend dependencies were restored with Python 3.11 x64 under emulation.
- Real Gemini, Supabase, PostgreSQL, Google OAuth, and Google Calendar behavior remain unconfigured and unverified. All current action adapters are simulated.

See MILESTONE3_VERIFICATION.md for local preview and Milestone 4 credential setup.
