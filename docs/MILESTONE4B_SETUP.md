# Google Calendar OAuth setup

Milestone 4B implementation is in progress. The local OAuth fields are configured and an encryption key has been generated. OAuth transport primitives for PKCE, code exchange, refresh and revocation are tested with mocked HTTP responses. The OAuth callback, user-bound state, encrypted database storage, integration controls and real Calendar execution are not yet connected; configuring credentials alone does not enable real actions.

1. In [Google Cloud Console](https://console.cloud.google.com/), create or select a project. In APIs & Services, enable Google Calendar API.
2. Open Google Auth Platform, configure Branding and Audience, select testing where applicable, and add your Google account as a test user. Google may require verification before a public release.
3. In Clients, create an OAuth client of type Web application. Add the exact authorized redirect URI `http://localhost:8000/api/v1/integrations/google/callback` for local backend development. Use an HTTPS callback for deployment and register its exact URI separately.
4. Select the narrow scopes `https://www.googleapis.com/auth/calendar.freebusy` and `https://www.googleapis.com/auth/calendar.events.owned` for availability and owned-calendar events, subject to implementation verification against Google API methods. See [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth).
5. In the ignored local `C:/Agentic-ai/backend/.env`, enter the web OAuth client ID in `GOOGLE_OAUTH_CLIENT_ID`, its client secret in `GOOGLE_OAUTH_CLIENT_SECRET`, and the exact registered callback in `GOOGLE_OAUTH_REDIRECT_URI`. Do not paste secrets in chat or commit them.
6. Generate a token-encryption key locally in PowerShell from `C:/Agentic-ai/backend`:

   ```powershell
   .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Copy the output directly into `OAUTH_TOKEN_ENCRYPTION_KEY` in `backend/.env`, then clear it from the terminal. Keep a secure backup: changing or losing the key makes previously encrypted tokens unreadable. Keep the key separate from the database and out of Git.

Google's authorization flow requires redirect URIs to match the registered URI and supports offline access for refresh tokens. See [Google web-server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server).
