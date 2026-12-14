# Google Calendar OAuth setup

Milestone 4B is complete for the configured local account. OAuth, encrypted PostgreSQL token storage, refresh and disconnect, live availability, approval-bound event creation, and Google readback are implemented. The user approved a real event in Aster and independently confirmed it in Google Calendar; a fresh backend readback matched the event to the persisted approval and task history. Other adapters remain simulated. See [Milestone 4B verification](MILESTONE4B_VERIFICATION.md). Use the setup steps below when configuring another environment or Google account.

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


## Connect and verify locally

1. Start FastAPI from `backend` and the Flutter application with the public Supabase URL and publishable key. Sign in to Aster.
2. Open **Integrations**, select **Connect Google Calendar**, then **Open Google**. Complete Google's consent in the system browser using an approved test account. Return to Aster and select **Refresh status**. The callback displays a completion message and does not return Google tokens to the client.
3. To test the real workflow, submit a Calendar command. Review the primary-calendar event preview and grant approval only when you explicitly want Google Calendar changed. Verify the resulting event in Google Calendar.
4. Reconnect uses a new OAuth state and consent. Disconnect attempts Google revocation before removing the encrypted connection. A provider error does not select the simulated adapter.

The localhost callback is suitable only when the browser reaches the backend on the same machine. For Android, iOS, and remote desktops, configure a reachable HTTPS backend callback and register that exact URI with Google. The app opens the system browser; return to Aster and refresh status. Native platform builds and return behavior still require device testing.

OAuth callback access logs are filtered by the application. Any reverse proxy or hosting layer must also avoid recording callback query strings. `execution_outcome_unknown` means an event may have been created: inspect Google Calendar and task history before retrying. The existing Calendar default timezone is Asia/Kolkata; users should specify a different timezone in their command when needed.
