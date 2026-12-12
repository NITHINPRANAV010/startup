# Application Roadmap

Keep work milestone-based and verify each milestone before expanding scope.

## 1. Architecture and environment foundation — complete

- Verify Flutter, Android command-line tools, Windows C++ toolchain, and Web target.
- Document the cross-platform client, backend boundaries, responsive design system, typed API/events, and first Calendar workflow.
- Architecture approved before client initialization.

**Complete when:** docs are concise and consistent, `flutter doctor -v` results and blockers are recorded, and no unverified platform/dependency claims remain.

## 2. Flutter application shell — complete

- Initialized `apps/universal_client/` with the official Flutter CLI for Android, iOS, Windows, macOS, Linux, and Web.
- Added Riverpod, GoRouter, Dio, typed request/task/approval/event models, shared themes/tokens, adaptive navigation, and task workflow components.
- Added assistant, tasks, approvals, integrations, activity, and settings screens. All sample actions are labeled and cannot claim execution.
- Dart formatting, static analysis, unit/widget tests, Web production build, and Chrome run passed.

## 3. Real vertical slice: Google Calendar

- Connect a user through the approved auth flow and least-privilege Google OAuth.
- Submit a meeting request; backend plans and selects a typed Calendar tool; UI renders the exact proposed event.
- Enforce approval in FastAPI; execute once with idempotency; fetch the event to verify it; stream and persist task status.
- Test mock and real paths separately. If credentials or provider authorization block real execution, report the blocker and do not call the integration complete.

## 4. Stabilize prioritized targets

- Build/test Android, Windows ARM64, and Web. Check responsive layouts, reconnect/resync behavior, session expiry, and action failure paths.
- Add platform services only when the core task flow is reliable and each dependency passes compatibility checks.

## 5. Expand only after the slice works

Add Gmail, reminders, smart-home tools, broader memory, and later platform polish based on evaluation and user need. Keep wearable hardware outside this milestone; do not add microservices, multi-agent orchestration, or vector storage without evidence.
