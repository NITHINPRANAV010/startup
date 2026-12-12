# Application Roadmap

Keep work milestone-based and verify each milestone before expanding scope.

## 1. Architecture and environment foundation — current

- Verify Flutter, Android command-line tools, Windows C++ toolchain, and Web target.
- Document the cross-platform client, backend boundaries, responsive design system, typed API/events, and first Calendar workflow.
- Review and approve this architecture before initializing the client implementation.

**Complete when:** docs are concise and consistent, `flutter doctor -v` results and blockers are recorded, and no unverified platform/dependency claims remain.

## 2. Flutter application shell — after review

- Initialize `apps/universal_client/` with the official Flutter CLI for Android, Windows, and Web.
- Add Riverpod, GoRouter, shared themes/tokens, adaptive navigation, and real loading/error/empty states.
- Use mock task responses only to build/test UI and label them clearly.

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
