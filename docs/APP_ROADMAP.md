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

## 3. Core agent engine and backend connectivity — implementation foundation complete

- Added FastAPI v1 routes, typed Pydantic contracts, SQLAlchemy persistence, Supabase JWT validation, structured logs, and REST/WebSocket event delivery.
- Added a Gemini function-calling provider behind an agent interface and a clearly labeled deterministic development planner.
- Registered typed, permission-checked simulated tools; write actions require backend approval, and Calendar event proposals must match persisted availability output.
- Connected the Flutter command, tasks, approvals, cancellation, activity, structured workflow blocks, auth session, and event ticket flow to the backend.
- Verified the simulated Calendar workflow through plan, availability, approval, execution, and adapter-result verification.
- Real Gemini planning, Supabase sign-in, Google OAuth, and external Calendar execution remain pending because credentials and the real integration are not configured.

## 4. Real vertical slice: Google Calendar

- Connect a user through the approved auth flow and least-privilege Google OAuth.
- Replace the Calendar mock with the real API adapter; retain exact-action approval and server-side idempotency.
- Fetch the created event from Google Calendar to verify it, persist the result, and deliver ordered task events.
- Test mock and real paths separately. If credentials or provider authorization block real execution, report the blocker and do not call the integration complete.

## 5. Stabilize prioritized targets

- Build/test Android, Windows ARM64, and Web. Check responsive layouts, reconnect/resync behavior, session expiry, and action failure paths.
- Add platform services only when the core task flow is reliable and each dependency passes compatibility checks.

## 6. Expand only after the slice works

Add Gmail, reminders, smart-home tools, broader memory, and later platform polish based on evaluation and user need. Keep wearable hardware outside this milestone; do not add microservices, multi-agent orchestration, or vector storage without evidence.
