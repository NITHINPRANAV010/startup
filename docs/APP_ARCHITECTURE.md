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
  API --> CAL[Registered Calendar adapter]
  API --> GMAIL[Separate Gmail adapter]
  CAL --> VERIFY[Verify adapter result]
  GMAIL --> VERIFY
  GMAIL -->|backend OAuth token| GOOGLEMAIL[Google Gmail API]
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

The current Flutter shell connects command entry, task history, approvals, cancellation, activity, preferences, and snapshots to FastAPI through typed models and Dio. Supabase Auth sessions are used when configured; the development token is accepted only in development/test and is not a Supabase sign-in fallback. Structured execution components display backend-reported state. Google Calendar is real when connected. Gmail has independent OAuth/consent controls and approval previews; automated provider tests pass, but live Gmail authorization and provider behavior still require manual test-account verification. Reminders and device actions remain outside the current implementation.

Add domain/data separation where it clarifies real workflows; avoid empty layers and speculative modules.

## Backend structure

Keep one deployable FastAPI service with clear internal modules: API/auth, task lifecycle, orchestration, tool registry, approval policy, provider adapter, persistence, real-time events, and audit history. The backend uses SQLAlchemy and Alembic with local SQLite by default and PostgreSQL through `DATABASE_URL`; PostgreSQL migrations install RLS policies and run request transactions under a restricted role with the authenticated user context. Supabase Auth JWT verification is configurable. The Flutter client must not call LLM providers or third-party action APIs directly. Development can use a deterministic mock planner; live planning uses Gemini function calling when configured and must fail clearly if its key or selected model is invalid.

## First vertical slice: Google Calendar

1. The user submits a natural-language event request.
2. FastAPI creates a durable task; the configured planner may select the typed Calendar availability tool.
3. The backend records the simulated availability result and only accepts an event proposal that matches one of those persisted slots.
4. The backend stores the exact event action and requests approval; the client renders its parameters and simulated status.
5. On approval, the backend rechecks identity, action hash, expiry, permissions, and idempotency before invoking the registered adapter.
6. The adapter result is verified, persisted, and published as ordered task events. The real adapter is used only for a connected account; otherwise the explicitly labeled development simulation may be used.
7. All signed-in clients can resynchronize to the authoritative task snapshot.

Mock adapters are permitted for automated tests and UI development, but must be visibly labeled. A mock adapter result may be internally checked for consistency, but it never counts as a verified external action. Gmail message contents remain untrusted prompt data, real-content transfer is fail-closed, and the exact send details are approval-bound.

## Structured responses and task state

The client renders only typed, recognized components: text, task plan, progress event, approval request, Calendar preview, result, and error. Backend events—not timer-driven animations—drive progress. REST task snapshots recover missed events; the backend owns state and sequence numbers. The LLM may propose an action but cannot authorize it or emit executable UI code.
