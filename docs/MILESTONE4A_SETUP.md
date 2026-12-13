# Milestone 4A: Gemini, Supabase Auth, and PostgreSQL

## Implemented boundary

- Gemini is selected only by `LLM_PROVIDER=gemini`. Startup checks the configured model with the Gemini Models API; missing keys or invalid configuration stop live mode. There is no fallback to the mock planner. The default is `gemini-3.5-flash-lite`. Live tests completed a two-turn tool workflow with this model after `gemini-3.8-flash` and `gemini-3.6-flash` returned 504s on chained function calls. Google describes Flash-Lite as cost-efficient for agentic tasks and currently lists free Standard input/output pricing; quotas and terms still apply ([model and pricing details](https://ai.google.dev/gemini-api/docs/pricing)).
- Function calls remain proposals. The backend validates arguments, applies tool permissions, checks the Calendar availability observation, and still requires approval before a write. Calendar tools remain simulated.
- Task snapshots store provider input/output token counts. Optional per-million-token rates produce an estimated USD cost. Set both rates from [Google's current pricing page](https://ai.google.dev/gemini-api/docs/pricing); leave them unset to show token counts without claiming a zero cost. The estimate covers token charges and not other account-level fees or discounts.
- The Flutter Settings screen already supports email sign-up, sign-in, session restore, and sign-out through Supabase Flutter. A configured Supabase session is the only API bearer token used; the local development token is not used as a sign-in fallback.
- FastAPI verifies Supabase asymmetric JWTs from the project's JWKS and validates legacy HS256 tokens through Supabase Auth's user endpoint. Publishable keys are accepted; service-role/secret keys are not needed.
- SQLAlchemy task, approval, event, and user-theme preference records persist through Alembic. PostgreSQL migrations install user policies and create a `NOLOGIN NOBYPASSRLS` `aster_app` role. Each request transaction switches to this role and sets the authenticated user context; startup recovery uses a separate app-controlled system context. SQLite remains the local test default.

## Live verification snapshot (2026-12-13)

- A signed-in user submitted a Calendar task in Flutter. PostgreSQL records a completed simulated result, live model token usage, availability and event tool events, an approved approval, and a verified result. The task, approval, and 12 events remained after a backend restart.
- The Supabase CA is stored in the ignored local `backend/secrets` directory. A fresh session-pooler connection succeeded with `sslmode=verify-full` and the CA, validating the certificate and hostname. Keep the CA local and out of Git.
- After SSL enforcement, a fresh connection and backend restart passed `verify-full`, and `pg_stat_ssl` reported TLS active on the pooler-to-database leg. See [Supabase pooler SSL guidance](https://supabase.com/kb/troubleshooting/pg_stat_ssl-shows-ssl-false-when-connecting-via-the-connection-pooler-59edc3).
- Supabase sign-in and an authenticated task succeeded. The user confirmed session restoration after browser refresh and that each signed-in account could not see the other account’s task. A direct RLS test using two confirmed Supabase user identities verified the task owner can read the task and the other user cannot read its task, approval or events or update it; no user IDs were printed.
- `ENABLE_CALENDAR_SIMULATION=true` permits only registered simulated Calendar tools for authenticated users in development/test. Production and real tools retain their required permissions; simulated writes still require approval.

## Configure the local backend file

The local file is [backend/.env](C:/Agentic-ai/backend/.env). It was created from the example only because it did not exist. It is excluded by `backend/.gitignore`; keep it local. Enter values after the equals sign for:

| Field | Obtain it from |
| --- | --- |
| `GEMINI_API_KEY` | [Google AI Studio API keys](https://aistudio.google.com/api-keys). Keep this server-side. |
| `SUPABASE_URL` | Supabase Dashboard → Project Settings → API. Use the project URL. |
| `SUPABASE_PUBLISHABLE_KEY` | The same Supabase API settings page. This is the current client-safe publishable key. The backend also accepts legacy `SUPABASE_ANON_KEY`, but prefer the publishable key. Do not use a service-role or secret key. |
| `DATABASE_URL` | Supabase Dashboard → Connect → Session pooler. Copy the full connection details and use `postgresql+psycopg://` as the SQLAlchemy scheme. Percent-encode reserved characters in the password and use `sslmode=verify-full` with the locally downloaded Supabase CA configured via `sslrootcert`. Alembic startup migrations need database DDL and CREATEROLE privileges. |

For PostgreSQL, use the supplied owner connection for migrations. The migration creates `aster_app` without login or `BYPASSRLS`, grants it only table access, and grants membership to the current database login. Every request then executes as `aster_app`, including when the pooler login itself can bypass RLS. Do not remove the role switch or disable RLS.

Also replace the local `DEV_AUTH_TOKEN` placeholder with a long random value. It is accepted only when `APP_ENV=development` or `test`. Never use it in deployment. Do not put `GEMINI_API_KEY`, database passwords, or an anon/secret project key in Flutter defines.

Set `LLM_PROVIDER=gemini` after adding a Gemini key. The app checks model access when FastAPI starts and fails startup with a sanitized error if the key or model is invalid. To use the token-cost estimate, set both `GEMINI_INPUT_USD_PER_MILLION_TOKENS` and `GEMINI_OUTPUT_USD_PER_MILLION_TOKENS` using the current model and tier prices from Google; pricing can change.

## Configure the Flutter Web client

Flutter needs the public Supabase project URL and publishable key at build/run time so the official Supabase SDK can perform registration and login. From `apps/universal_client/`, launch with:

```powershell
flutter run -d chrome --web-port=5217 --no-pub `
  --dart-define=API_BASE_URL=http://localhost:8000 `
  --dart-define=SUPABASE_URL=<same-project-url> `
  --dart-define=SUPABASE_PUBLISHABLE_KEY=<publishable-key>
```

The publishable key is designed for clients and must be protected by Supabase Auth and database policies. Never pass a Gemini key or database password as a Dart define. For local-only mock testing before Supabase is configured, use the backend's `DEV_AUTH_TOKEN` as the `API_AUTH_TOKEN` define.

Enter test-user credentials only in the local Flutter app under **Settings → Account**. Use the existing **Sign in** form; use **Create account** only for a new disposable test identity. Do not put passwords or access/refresh tokens in `backend/.env`, Dart defines, Git, or chat. To check session restoration, reload the local app after sign-in; then sign out and sign in as a second test user for isolation checks. With email confirmation enabled, confirm the registration email before password sign-in.

In Supabase Authentication settings, choose whether email confirmation is required and configure the redirect/site URLs for the client origin.

## Verification after credentials are entered

From `backend/`, run the API. With `LLM_PROVIDER=gemini`, startup contacts the selected model and will not silently switch providers. Then run the Flutter command above and verify sign-up, sign-in, sign-out, a natural-language command, approval, and the simulated result. Restart FastAPI and verify task, approval, events, and theme persistence.

To verify PostgreSQL RLS, use an isolated Supabase project/database, not production data. Sign in as two users and prove each sees only their own tasks, approvals, events, and theme; directly query under `aster_app` with each `app.user_id` and verify cross-user reads/writes are denied. A Supabase `postgres` login has `BYPASSRLS`; the application transaction role switch is required for policies to apply. See [Supabase RLS guidance](https://supabase.com/docs/guides/database/postgres/row-level-security).

## Current limits

- Milestone 4A is complete for the approved live Gemini, Supabase sign-in, PostgreSQL persistence, and simulated Calendar workflow. Browser session restoration and two-way client task isolation were confirmed by the user. Registration and logout were not independently re-exercised in this final check.
- Calendar tools remain simulated. Google Calendar OAuth is outside 4A.
- Real external tools must independently verify OAuth scopes, integration state, permissions, and approval before execution; simulated permission exceptions must never apply to real adapters.
- Native Android and Windows toolchain blockers remain in [cross-platform status](CROSS_PLATFORM.md).
