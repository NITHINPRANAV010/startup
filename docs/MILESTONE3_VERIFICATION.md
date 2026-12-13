# Milestone 3 verification and Milestone 4 setup

## Current boundary

The Flutter client and FastAPI modular monolith implement a simulated command, Calendar availability, plan, approval, execution, and internally checked result workflow. The deterministic demo planner ignores command details and proposes a fixed sample meeting. No external Calendar event is created.

The Web command failure came from Random.secure() in request-ID generation before the POST. The client now uses Web-compatible idempotency IDs. The backend now accepts the documented comma-separated CORS_ORIGINS value. Platform results and blockers are in CROSS_PLATFORM.md.

## Local preview

Copy backend/.env.example to backend/.env, set a private local-only DEV_AUTH_TOKEN, and leave LLM_PROVIDER=mock. Run from backend/:

    .\.venv\Scripts\python.exe -m uvicorn aster_backend.main:app --app-dir src --host 127.0.0.1 --port 8000

From apps/universal_client/, run flutter pub get once to create package metadata. On this machine it currently exits at Windows plugin symlink creation; the downloaded packages still support Web checks with --no-pub. Enable Windows Developer Mode to make pub get complete. Run with the same local token:

    flutter run -d chrome --web-port=5217 --no-pub --dart-define=API_BASE_URL=http://127.0.0.1:8000 --dart-define=API_AUTH_TOKEN=your-local-development-token

Submit “Check tomorrow evening and schedule a project meeting.” Confirm the Demo AI label, Calendar availability and create-event tools, approval preview, and simulated result after approval. Submit another command and reject it; submit a third and cancel it. Check Tasks and Activity for the states and events.

## Credentials to obtain before Milestone 4

Keep server credentials only in C:\Agentic-ai\backend\.env, which Git ignores. Do not place provider secrets in Flutter Dart defines or browser/mobile builds.

| Purpose | Obtain from | Variable or destination |
| --- | --- | --- |
| Gemini planning | [Google AI Studio API keys](https://aistudio.google.com/api-keys) | GEMINI_API_KEY in backend/.env; set LLM_PROVIDER=gemini when ready. GEMINI_MODEL is a model name, not a credential. |
| Supabase identity | [Supabase project API keys](https://supabase.com/docs/guides/getting-started/api-keys) | SUPABASE_URL and current backend SUPABASE_ANON_KEY in backend/.env. Flutter needs public SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY as Dart defines. The backend currently requires the legacy anon key; migrate to a publishable key in Milestone 4. No service-role key is required by the present token verifier. |
| PostgreSQL | Supabase Dashboard → [Connect](https://supabase.com/docs/guides/database/connecting-to-postgres) → Session pooler | DATABASE_URL in backend/.env. Copy the host, user and port; insert your database password with special characters percent-encoded; use SQLAlchemy's postgresql+psycopg:// prefix and append ?sslmode=require for TLS. SQLite remains the local default. |
| Google sign-in through Supabase, if chosen | [Google Auth Platform Clients](https://supabase.com/docs/guides/auth/social-sign-in/auth-google) | Create a Web OAuth client. Enter its ID and secret in Supabase Authentication → Providers → Google, not Flutter. Register the exact Supabase callback shown there and local Web origin http://localhost:5217. Native platform identifiers are later platform work. |
| Google Calendar OAuth | [Google Auth Platform Clients](https://developers.google.com/identity/protocols/oauth2/web-server) | Create a separate Web OAuth client. Reserve GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET and GOOGLE_OAUTH_REDIRECT_URI in backend/.env for the future backend adapter. The planned local callback is http://localhost:8000/api/v1/integrations/google/callback; it is not implemented yet. Use an exact HTTPS callback in production. |
| Refresh token encryption | Generate a private application key locally when the token store is built. | Reserve OAUTH_TOKEN_ENCRYPTION_KEY in backend/.env. The current backend does not read it. |

Enable the Google Calendar API in the Google Cloud project. Configure OAuth Branding, Audience, and Data Access. In external Testing mode, add your own Google account as a test user. Planned narrow scopes are https://www.googleapis.com/auth/calendar.events.freebusy for availability and https://www.googleapis.com/auth/calendar.events.owned for creating and reading back events on calendars the user owns. The future backend must request offline access, encrypt refresh tokens, enforce approval, and verify a created event through Google Calendar. Public use of sensitive scopes may require [Google verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification). See [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth).

No external credentials have been configured or tested. Real execution begins only after authentication, consent, encrypted token storage, and external result verification are implemented.

## Recommended Milestone 4 sequence

1. Migrate backend Supabase API-key configuration to the current publishable key, complete sign-in/session handling, and verify user isolation.
2. Move persistence to PostgreSQL with a migration path; add encrypted server-side OAuth token storage.
3. Configure Gemini function calling and test proposal validation against the existing typed tool registry.
4. Implement the backend Google OAuth connection, availability read, exact-action approval, event creation, and readback verification. Test mock and real paths separately before claiming an external action works.