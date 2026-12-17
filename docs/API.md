# Client and Backend API Contract

FastAPI is the only authority for tasks and external actions. Use versioned REST for commands and snapshots, plus authenticated WebSocket events for live progress. The client uses typed Dart request/response models and can always recover from a missed event by fetching a task snapshot.

## Initial endpoints

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Report API readiness and selected AI/auth mode; contains no credentials. |
| `POST` | `/api/v1/agent/commands` | Submit a command with a client request id for duplicate protection. |
| `GET` | `/api/v1/tasks` | List the authenticated user’s tasks with cursor pagination. |
| `GET` | `/api/v1/preferences` | Read the authenticated user’s persisted theme preference. |
| `PUT` | `/api/v1/preferences` | Set the user’s theme to `system`, `light`, or `dark`. |
| `GET` | `/api/v1/tasks/{task_id}` | Fetch the backend-authoritative snapshot and current sequence. |
| `POST` | `/api/v1/tasks/{task_id}/cancel` | Cancel a task while it is still safe to stop. |
| `POST` | `/api/v1/tasks/{task_id}/browser-control` | Pause/resume an owned task or take/return control during a detected intervention. Session retention requires separate opt-in on resume. |
| `POST` | `/api/v1/tasks/{task_id}/browser-input` | Send allow-listed pointer, keyboard, scroll, or form input to an owned browser only while the user has control. Request content is not persisted or logged. |
| `GET` | `/api/v1/tasks/{task_id}/browser-private-frame` | Fetch the temporary owner-only frame while private takeover is active; response is `no-store`. |
| `GET` / `DELETE` | `/api/v1/browser-sessions` / `/api/v1/browser-sessions/{session_id}` | List or delete only the authenticated user's explicitly saved, encrypted controlled-fixture session. |
| `POST` | `/api/v1/tasks/{task_id}/browser-saved-session` | Explicitly choose one owned, unexpired saved fixture session for the current task; saved state is never applied automatically. |
| `GET` | `/api/v1/tasks/{task_id}/browser-screenshots/{screenshot_id}` | Retrieve a recent redacted frame for an owned task. |
| `POST` | `/api/v1/tasks/{task_id}/movie-booking/reconcile` | Perform read-only reconciliation of an uncertain synthetic booking; never repeats checkout. |
| `GET` | `/api/v1/approvals` | List the user’s pending, unexpired approvals. |
| `POST` | `/api/v1/approvals/{approval_id}/decision` | Approve or reject one exact, unexpired proposed action. |
| `POST` | `/api/v1/events/ticket` | Issue a short-lived, single-use WebSocket ticket for an owned task. |
| `GET` | `/api/v1/events` | Read recent persisted events for the authenticated user. |
| `GET` | `/api/v1/integrations/google/status` | Read the signed-in user's Google Calendar connection and granted scopes. |
| `POST` | `/api/v1/integrations/google/authorize` | Create an expiring, one-time OAuth state and return a Google authorization URL. |
| `GET` | `/api/v1/integrations/google/callback` | Consume the OAuth state and store Google tokens encrypted on the backend. |
| `POST` | `/api/v1/integrations/google/disconnect` | Revoke the Google Calendar grant and remove the user's stored connection. |
| `GET` | `/api/v1/integrations/gmail/status` | Read Gmail connection, granted scopes, and separate access/content-consent state. |
| `POST` | `/api/v1/integrations/gmail/consent` | Save the user's separate Gmail access and AI-processing consent. |
| `POST` | `/api/v1/integrations/gmail/authorize` | Create user-bound, one-time PKCE state and return Gmail OAuth authorization. |
| `GET` | `/api/v1/integrations/gmail/callback` | Consume Gmail OAuth state and store the token encrypted on the backend. |
| `POST` | `/api/v1/integrations/gmail/disconnect` | Revoke and remove only the Gmail connection. |
| `POST` | `/api/v1/tasks/{task_id}/gmail/reconcile` | Read-only lookup for an uncertain Gmail send; it never resends. |
| `GET` | `/api/v1/integrations/computer-use/session` | Read the authenticated user's local Windows Notepad grant. Loopback and the development/test flag are required. |
| `POST` | `/api/v1/integrations/computer-use/session` | Explicitly grant Notepad launch, observation, and typing scope for at most 15 minutes. Requires `application: notepad` and `confirm_local_control: true`. |
| `DELETE` | `/api/v1/integrations/computer-use/session` | Expire the authenticated user's device grant, deactivate local controls, and clear bound UIA targets. |
| `WS` | `/api/v1/tasks/{task_id}/events` | Replay ordered events, then stream live task updates. |

Command submission currently plans and returns a task snapshot synchronously; the event stream supports replay and later live updates. Approval decisions carry the decision and an idempotency key. The backend binds an approval to user, action parameters, and expiry, then revalidates all three before execution. A materially changed action requires a new approval. Calendar event proposals must be based on the task’s persisted availability result.

For controlled browser tasks, `client_request_id` is also returned in task snapshots so an authenticated client can discover the task while its command request is still running. When explicitly enabled, Gemini may select `controlled_browser_research` or `controlled_movie_booking`; page observations and browser action events are persisted for the task owner. The movie-booking tool is restricted to the synthetic fixture and prepares a persisted, user-scoped reservation for exact approval. Only the backend performs the synthetic checkout after approval; `POST /api/v1/tasks/{task_id}/movie-booking/reconcile` is read-only. `browser.screenshot_captured` persists only a screenshot ID and page metadata. Authenticated WebSocket delivery attaches the actual redacted JPEG frame; clients may use the owned-task screenshot route after reconnect. The backend keeps frame bytes in bounded process memory for up to 15 minutes and never stores them in PostgreSQL. During a detected login, MFA/CAPTCHA, or blocked-state handoff, AI observations pause; the user receives a private, owner-only, `no-store` frame and allow-listed input. Typed values and screenshot bytes are not written to task history. Resume continues the same page and objective, rechecks authentication, and then returns to the dynamic agent loop. A saved session is an explicit separate opt-in, encrypted, fixture-domain-only, expires after seven days, and is never reused until the user selects it for a task. A process restart closes an in-flight browser session without replay; the client offers a safe retry from a reviewed new task. Booking details are revalidated against the persisted fixture reservation before checkout; changes supersede approval and require a new exact approval. The completed result contains source evidence checked against the observed page or booking confirmation. Cancellation, pause, and the browser deadline are checked between operations; they do not interrupt an in-flight model or browser call. Browser controls are available only while the controlled browser task is active.

Windows Computer Use is limited to the local development/test backend and Notepad. A device grant is owner-scoped in the `computer_use_sessions` table and is not restored as active after restart. Gemini receives the three typed tools only while the grant is active. Text entry uses the ordinary approval endpoint with an exact, user-visible target and text. The server binds its UIA target to a fresh process/window/editor/selected tab and never accepts arbitrary shell or process arguments. Ctrl+Alt+F12 is a local hotkey, not a network endpoint. It stops subsequent actions but cannot interrupt an in-flight COM call. The full workflow and limitations are in [Milestone 7 plan](MILESTONE7_PLAN.md).

## Typed client models

Start with `CommandRequest`, `TaskSnapshot`, `TaskStep`, `ApprovalRequest`, `ApprovalDecision`, and `CalendarEventPreview`. Model agent output as a discriminated set of recognized blocks: text, plan, progress, approval, Calendar preview, result, and error. Unknown block kinds must be safely ignored or rendered as a generic unsupported item, never executed.

Event envelope: `event_id`, `task_id`, monotonically increasing `sequence`, `occurred_at`, `type`, and structured `data`. Current event names include `task.created`, `task.planning`, `ai.usage`, `tool.started`, `tool.completed`, `approval.required`, `approval.rejected`, `task.executing`, `task.verifying`, `task.completed`, `task.failed`, `task.cancelled`, and browser session, action, page, screenshot, pause, resume, and stop events. Task snapshots include cumulative input/output token counts, browser-active/paused and cancellation state, and an optional estimated USD cost when rates are configured. Clients refresh the authoritative snapshot on events and after reconnect; never infer successful external execution from a local animation.

## Auth, errors, and safety

Send the Supabase Auth access token as a bearer credential on REST requests; FastAPI verifies it and applies user-level authorization. A local development bearer token is available only when explicitly configured for development/test. Do not put access tokens in URLs or logs. For browser-compatible WebSockets, first obtain a short-lived single-use ticket over authenticated REST, then send it in the first WebSocket message. Google OAuth authorization codes and tokens are handled only by the backend; callback query strings must not be logged by application servers or proxies.

Return structured errors for unauthenticated/forbidden access, invalid commands, expired or changed approvals, and integration failures. Never automatically retry consequential writes unless idempotency is enforced server-side. Client timeouts and network loss leave task state unknown until it is reconciled from the backend. Calendar uses the real adapter when the user has a connected Google account; the configured development simulation is labeled. Gmail tools are injected only when the user has a connected Gmail account, the required Gmail scopes, access consent, and (for reading) a separately enabled, consented data-processing path. Gmail search/read are label- and marker-restricted in synthetic-test mode. Gmail writes require the exact approval preview; an uncertain send can only be checked by readback and is never resent automatically. A real provider error does not fall back to simulation.
