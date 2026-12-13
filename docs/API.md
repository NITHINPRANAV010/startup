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
| `GET` | `/api/v1/approvals` | List the user’s pending, unexpired approvals. |
| `POST` | `/api/v1/approvals/{approval_id}/decision` | Approve or reject one exact, unexpired proposed action. |
| `POST` | `/api/v1/events/ticket` | Issue a short-lived, single-use WebSocket ticket for an owned task. |
| `GET` | `/api/v1/events` | Read recent persisted events for the authenticated user. |
| `WS` | `/api/v1/tasks/{task_id}/events` | Replay ordered events, then stream live task updates. |

Command submission currently plans and returns a task snapshot synchronously; the event stream supports replay and later live updates. Approval decisions carry the decision and an idempotency key. The backend binds an approval to user, action parameters, and expiry, then revalidates all three before execution. A materially changed action requires a new approval. Calendar event proposals must be based on the task’s persisted availability result.

## Typed client models

Start with `CommandRequest`, `TaskSnapshot`, `TaskStep`, `ApprovalRequest`, `ApprovalDecision`, and `CalendarEventPreview`. Model agent output as a discriminated set of recognized blocks: text, plan, progress, approval, Calendar preview, result, and error. Unknown block kinds must be safely ignored or rendered as a generic unsupported item, never executed.

Event envelope: `event_id`, `task_id`, monotonically increasing `sequence`, `occurred_at`, `type`, and structured `data`. Current event names include `task.created`, `task.planning`, `ai.usage`, `tool.started`, `tool.completed`, `approval.required`, `approval.rejected`, `task.executing`, `task.verifying`, `task.completed`, `task.failed`, and `task.cancelled`. Task snapshots include cumulative input/output token counts and an optional estimated USD cost when rates are configured. Clients refresh the authoritative snapshot on events and after reconnect; never infer successful external execution from a local animation.

## Auth, errors, and safety

Send the Supabase Auth access token as a bearer credential on REST requests; FastAPI verifies it and applies user-level authorization. A local development bearer token is available only when explicitly configured for development/test. Do not put access tokens in URLs or logs. For browser-compatible WebSockets, first obtain a short-lived single-use ticket over authenticated REST, then send it in the first WebSocket message. Google OAuth is not implemented yet; future credentials and tokens must stay on the backend.

Return structured errors for unauthenticated/forbidden access, invalid commands, expired or changed approvals, and integration failures. Never automatically retry consequential writes unless idempotency is enforced server-side. Client timeouts and network loss leave task state unknown until it is reconciled from the backend. All Calendar, email, reminder, and device adapters in the current implementation are simulated and identify themselves as such.
