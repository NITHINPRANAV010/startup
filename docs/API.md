# Client and Backend API Contract

FastAPI is the only authority for tasks and external actions. Use versioned REST for commands and snapshots, plus authenticated WebSocket events for live progress. The client uses typed Dart request/response models and can always recover from a missed event by fetching a task snapshot.

## Initial endpoints

| Method | Route | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/agent/commands` | Submit a user command; accept a client request id for duplicate protection. |
| `GET` | `/api/v1/tasks` | List the signed-in user’s tasks with cursor pagination. |
| `GET` | `/api/v1/tasks/{task_id}` | Fetch authoritative task snapshot and current sequence. |
| `POST` | `/api/v1/tasks/{task_id}/cancel` | Request cancellation; backend decides whether it is still safe. |
| `GET` | `/api/v1/approvals` | List unexpired approvals for the signed-in user. |
| `POST` | `/api/v1/approvals/{approval_id}/decision` | Approve or reject one exact, unexpired proposed action. |
| `GET` / `WS` | `/api/v1/events` | Subscribe to authenticated task and approval events. |

Command submission returns a task identifier and initial state; long work continues independently of the HTTP request. Approval decisions carry the decision and an idempotency key. The backend binds an approval to user, action parameters, and expiry, then revalidates all three before execution. A materially changed action requires a new approval.

## Typed client models

Start with `CommandRequest`, `TaskSnapshot`, `TaskStep`, `ApprovalRequest`, `ApprovalDecision`, and `CalendarEventPreview`. Model agent output as a discriminated set of recognized blocks: text, plan, progress, approval, Calendar preview, result, and error. Unknown block kinds must be safely ignored or rendered as a generic unsupported item, never executed.

Event envelope: `event_id`, `task_id`, monotonically increasing `sequence`, `occurred_at`, `type`, and typed `data`. Initial types: `task.created`, `task.plan_ready`, `task.step_started`, `task.step_completed`, `approval.required`, `task.completed`, `task.failed`, and `task.cancelled`. Deduplicate by `event_id`; on a sequence gap or reconnect, fetch the task snapshot before resuming live updates.

## Auth, errors, and safety

Send the Supabase Auth access token as a bearer credential on REST requests; FastAPI verifies it and applies user-level authorization. Do not put tokens in URLs or logs. WebSocket authentication must use a transport-safe handshake supported by browsers and native clients. Google OAuth credentials and tokens stay on the backend.

Return structured errors for unauthenticated/forbidden access, invalid commands, expired or changed approvals, rate limits, and integration failures. Never automatically retry consequential writes unless idempotency is enforced server-side. Client timeouts and network loss leave task state unknown until it is reconciled from the backend.
