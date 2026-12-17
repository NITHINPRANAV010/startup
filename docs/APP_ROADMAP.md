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

## 3A. Live AI, authentication, and persistence — implementation ready; live checks pending credentials

- Gemini structured function calling now validates the model on backend startup, never falls back silently, and records token use with optional configured USD estimates.
- Flutter email registration/login/logout uses Supabase Auth sessions; FastAPI validates project JWTs, with development tokens restricted to development/test.
- Alembic migrations persist tasks, approvals, events, and theme preferences. PostgreSQL enables user-scoped RLS under a restricted `aster_app` role.
- Automated fakes and SQLite tests pass. Live Gemini, Supabase registration/JWT, PostgreSQL migration, and RLS policy verification wait for credentials in local `backend/.env`.
- See [Milestone 4A setup](MILESTONE4A_SETUP.md) for the configuration fields and verification steps.

## 4. Real vertical slice: Google Calendar

- Connect a user through the approved auth flow and least-privilege Google OAuth.
- Replace the Calendar mock with the real API adapter; retain exact-action approval and server-side idempotency.
- Fetch the created event from Google Calendar to verify it, persist the result, and deliver ordered task events.
- Test mock and real paths separately. If credentials or provider authorization block real execution, report the blocker and do not call the integration complete.

## 5A. Gmail integration — implementation complete; live verification pending

- Separate Gmail OAuth client and scopes; encrypted token storage, refresh, revocation, and disconnect.
- Search/read tools are dynamically registered only with connection, scopes, user access consent, and a separate AI-content consent. Synthetic mode requires both the test label and in-message marker.
- Send approval shows the exact recipients, subject, body, and attachments; writes require approval, use deterministic operation IDs, verify by Gmail readback, and never retry an uncertain send.
- Email content is not persisted in normal task history. Pending send content is encrypted and removed after resolution or its bounded expiry. Attachments are blocked until supported.
- Automated test coverage is complete. Manual OAuth authorization and real provider verification remain pending local Google Cloud configuration. See [Milestone 5A setup](MILESTONE5A_SETUP.md).
- Do not send real email-content to the current unpaid Gemini API; Workspace/Gemini policy and any required restricted-scope assessment must be reviewed before production.

## Milestone 6 — active; controlled-site scope only

6. **Autonomous Browser Use:** 6A research, 6B live workspace, and 6C synthetic movie booking are verified. 6D handoff tests pass and the user has inspected its interface, while full in-app sign-in/resume acceptance remains pending. 6E public-site browsing is blocked until OS-enforced browser egress isolation is available. External websites and real consequential actions remain gated.
7. **Computer Use and native applications — active and current top product priority:** Milestone 7A delivers an authenticated Windows Notepad vertical slice using semantic UI Automation, explicit device consent, Aster's existing backend permission and approval engine, and independent UI readback. Automated tests cover the tool and approval path. User-observed interaction through Aster remains the final acceptance gate. Expand to supported applications only after the real local slice and safety gates pass. **Show It Once** remains future work and must produce editable semantic steps, never a coordinate replay. Keep Gemini and the custom orchestrator. Evaluate LangGraph only later if complex multi-application workflows and durable restart recovery demonstrate a measurable benefit.
8. **Reminders and persistent automation:** durable scheduling, recovery, notifications, and approvals for external writes. **Show It Once** workflows can be scheduled only with user review and bounded approval. **Remember My Rules, Not My Clicks:** offer user-inspectable, editable, and deletable recurring constraints separately from task-specific instructions.
9. **Real-time voice assistant:** cross-platform voice interaction with explicit microphone permissions.
10. **Personal memory:** user-controlled storage, retrieval, review, and deletion.
11. **Smart home and IoT:** permission-scoped device integrations and safe execution.
12. **Native application releases:** production packaging and platform validation.
13. **Wearable AI wristband:** hardware development after the core assistant is reliable.

**Seamless Handoff (6D):** Aster can pause, hand control to the user, then continue the original objective from the current page. Future voice and wearable interfaces may expose “Aster, stop,” “Let me take over,” “Continue where you left off,” “Remember this preference,” and “Do this the same way next time.” These voice commands, preference memory, and demonstration learning are future work; they are not implemented in 6D.

Milestone 5A keeps real Gmail sending disabled pending its separate historical reliability safeguard. Milestone 6A was manually accepted by the user on 15 December 2026. External browsing is not enabled while the WSL host firewall conflict remains unresolved. Milestone 7 uses Windows UI Automation and does not depend on WSL. Framework tradeoffs and adoption decisions are recorded in [Milestone 7 framework evaluation](FRAMEWORK_EVALUATION_MILESTONE7.md).
