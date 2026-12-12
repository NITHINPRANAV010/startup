# Cross-Platform Plan and Environment

**Priority targets:** Android, Windows, and Web. Preserve a shared Flutter codebase while checking iOS, macOS, and Linux compatibility before claiming support. Flutter’s current stable release supports Windows ARM64 as an app target, but SDK host architecture and build tools are separate constraints. [Flutter platform matrix](https://docs.flutter.dev/reference/supported-platforms)

## Verified development environment (2026-12-12)

- Host reports `PROCESSOR_ARCHITECTURE=ARM64` (the user identifies the CPU as Snapdragon X).
- Official Flutter stable 3.50.3 and Dart 3.14.3 are installed at `C:\Users\50235\develop\flutter-3.50.3\flutter`; Flutter's `bin` is in the user PATH. This already-running shell did not refresh that PATH, so invoke `flutter.bat` by full path here or open a new terminal.
- `flutter doctor -v` ran. Flutter, Windows, Chrome, Edge, and network checks passed. The SDK reports the Windows target as `windows-x64` on this ARM64 host; native ARM64 Windows build output has not been verified. The official release metadata bundles an x64 Dart SDK. [Flutter release metadata](https://storage.googleapis.com/flutter_infra_release/releases/releases_windows.json), [Flutter platform matrix](https://docs.flutter.dev/reference/supported-platforms)
- Android command-line SDK is at `C:\Users\50235\AppData\Local\Android\Sdk`; Android SDK environment variables and Flutter's SDK setting are configured. Java 17 is detected. Doctor reports unaccepted Android SDK licenses and duplicate ADB executables (SDK platform-tools and ASUS GlideX). No emulator or physical Android device is available. Run `flutter doctor --android-licenses` in a terminal and accept only after reviewing the license terms; remove the unintended ADB path from PATH if GlideX is not needed.
- Windows desktop builds are blocked until Visual Studio with the **Desktop development with C++** workload is installed. Android Studio is not installed; Google says Windows PCs with ARM CPUs are not supported. [Windows setup](https://docs.flutter.dev/platform-integration/windows/setup), [Android Studio requirements](https://developer.android.com/studio/install)
- `flutter doctor -v` reports issues in two categories: Android toolchain and Visual Studio. Doctor lists Windows x64, Chrome, and Edge as available devices. No app build has been attempted because this milestone intentionally stops before initializing the Flutter project for architecture review.

## Dependency policy

Use Flutter/Dart plus Riverpod, GoRouter, Dio, and typed JSON models. Package metadata currently lists Android/Windows/Web for GoRouter and Dio; verify `flutter pub get`, static analysis, and builds on all three targets before locking versions. Add auth, storage, voice, notification, or Bluetooth plugins only after checking their Windows ARM64, Android, and browser behavior. Keep platform capabilities behind interfaces and show a clear fallback when unavailable.

The official Flutter CLI and `flutter doctor -v` are the environment gate. Record each detected toolchain issue; do not claim a target builds until its build has succeeded. Windows ARM64 target support is listed by Flutter, but this host currently exposes only a `windows-x64` device; verify native ARM64 output when a project and compatible build toolchain are available. iOS/macOS signing requires Apple tooling; Linux builds require a Linux environment.
