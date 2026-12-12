# Application Architecture

## Purpose and boundaries

The product is a device-independent execution layer. Flutter clients collect commands and display task state. The centralized FastAPI modular monolith owns planning, tool policy, approvals, integration credentials, execution, verification, and durable task history. Wearable hardware is a future client, not part of this milestone.

## System flow

```mermaid
flowchart LR
  U[User] --> C[Flutter client\nAndroid / Windows / Web]
  C -->|JWT-authenticated REST| API[FastAPI modular monolith]
  API --> AUTH[Identity and policy]
  API --> TASK[Task and execution store]
  API --> AGENT[Orchestrator and planner]
  AGENT --> TOOLS[Typed tool registry]
  TOOLS --> APPROVAL[Backend approval policy]
  APPROVAL -->|approval required| C
  C -->|decision for exact action| API
  API --> CAL[Google Calendar integration]
  CAL --> VERIFY[Verify event with Calendar API]
  VERIFY --> TASK
  TASK -->|ordered task events / snapshot| C
```

## Client structure

The Flutter client is initialized at `apps/universal_client/` with the official CLI. Keep feature code grouped by behavior, not by platform:

- `app/`: bootstrap, router, app configuration.
- `core/`: API client, auth session, errors, real-time connection, shared utilities.
- `design_system/`: tokens, themes, responsive layout primitives, shared controls.
- `features/assistant`, `tasks`, `approvals`, `integrations`, `activity`: presentation and application state for the MVP.
- `platform/`: interfaces and platform adapters for storage, voice, notifications, and later Bluetooth.

The current shell includes assistant, tasks, approvals, integrations, activity, settings, adaptive navigation, light/dark themes, typed task/event models, and one Dio API boundary. Calendar and command samples remain local demo content; they are not connected to FastAPI or Google Calendar.

Add domain/data separation where it clarifies real workflows; avoid empty layers and speculative modules.

## Backend structure

Keep one deployable FastAPI service with clear internal modules: API/auth, task lifecycle, orchestration, tool registry, approval policy, Google Calendar integration, persistence, real-time events, and audit history. Use Supabase Auth for identity and PostgreSQL for durable user/task state. The Flutter client must not call LLM providers or third-party action APIs directly.

## First vertical slice: Google Calendar

1. The user submits a natural-language event request.
2. FastAPI creates a durable task, plans the Calendar operation, validates typed tool arguments, and stores the exact proposed action.
3. The backend requests approval for the exact event details; the client renders the request and consequence clearly.
4. On approval, the backend rechecks user identity, action parameters, expiry, and idempotency before calling Google Calendar.
5. The backend fetches the created event to verify it, persists the result, and publishes ordered task events.
6. All signed-in clients can resynchronize to the authoritative task snapshot.

Mock adapters are permitted for automated tests and UI development, but must be visibly labeled. A mock result never counts as a verified Calendar action.

## Structured responses and task state

The client renders only typed, recognized components: text, task plan, progress event, approval request, Calendar preview, result, and error. Backend events—not timer-driven animations—drive progress. REST task snapshots recover missed events; the backend owns state and sequence numbers. The LLM may propose an action but cannot authorize it or emit executable UI code.
