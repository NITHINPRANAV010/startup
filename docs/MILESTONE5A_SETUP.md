# Milestone 5A — Gmail setup and verification

## Current state

The Gmail backend adapter, separate OAuth client path, encrypted token storage, refresh/revoke, task tools, send approval preview, no-resend reconciliation, and Flutter Integrations controls are implemented. Automated tests use synthetic fixtures and fake Google responses. No live Gmail account has been authorized in this milestone, no real message was read or sent, and Google-side OAuth behavior remains unverified until the manual steps below.

Calendar credentials and grants remain independent. Gmail does not request `gmail.compose`; its minimum read/send scopes are `gmail.readonly` and `gmail.send`. Email bodies are not stored in task results, events, or logs. A pending send approval stores its message details encrypted server-side until rejection, completion, or expiry. Unknown send outcomes retain encrypted details for up to 24 hours so Aster can perform a read-only reconciliation; the cleanup worker then erases the payload. Aster never resends an uncertain email automatically.

Attachments are not supported yet. A proposed email with a non-empty attachment list is rejected before approval. The approval preview shows `Attachments: None` for supported messages.

## Google Cloud configuration

Use a disposable Gmail test account with synthetic messages only.

1. In [Google Cloud Console](https://console.cloud.google.com/), select the existing project or create a dedicated Aster development project.
2. Open **APIs & Services → Library**, find **Gmail API**, and enable it.
3. Configure **Google Auth Platform → Branding** with the app name, support email, developer contact, and privacy policy URL appropriate for your test deployment.
4. Set the audience to **External** and **Testing**. Add the disposable Gmail address under **Test users**.
5. In **Data Access**, add only these Gmail scopes for the current features:
   - `https://www.googleapis.com/auth/gmail.readonly` — restricted; used for search, thread reading, and send verification.
   - `https://www.googleapis.com/auth/gmail.send` — sensitive; used to send only after approval.

   Do not add `gmail.compose` or broad Gmail scopes.
6. Under **Google Auth Platform → Clients**, create a separate **Web application** OAuth client for Gmail. The separate client keeps Gmail consent/revocation isolated from the existing Calendar client.
7. Add this exact **Authorized redirect URI**:

   `http://localhost:8000/api/v1/integrations/gmail/callback`

   Production must use the deployed HTTPS backend URL with the same callback path registered exactly.

## Local backend settings

Open `C:\Agentic-ai\backend\.env`. Add or update only these Gmail-specific variables; leave Calendar, Gemini, database, Supabase, TLS, and token-encryption settings intact:

```dotenv
GOOGLE_GMAIL_OAUTH_CLIENT_ID=your-gmail-web-client-id
GOOGLE_GMAIL_OAUTH_CLIENT_SECRET=your-gmail-web-client-secret
GOOGLE_GMAIL_OAUTH_REDIRECT_URI=http://localhost:8000/api/v1/integrations/gmail/callback
```

Never put the client secret or OAuth tokens in Flutter or source control. The existing `OAUTH_TOKEN_ENCRYPTION_KEY` encrypts Gmail OAuth tokens in PostgreSQL; do not replace it.

Gmail content transfer to Gemini is disabled by default. For a local synthetic-only summarization test, you may set:

```dotenv
GMAIL_CONTENT_TO_GEMINI_ENABLED=true
GMAIL_SYNTHETIC_TEST_ONLY=true
GMAIL_SYNTHETIC_TEST_LABEL=ASTER_SYNTHETIC_TEST
GMAIL_SYNTHETIC_TEST_MARKER=ASTER_SYNTHETIC_TEST
GMAIL_RESTRICTED_DATA_POLICY_CONFIRMED=false
GMAIL_ALLOW_REAL_CONTENT_TO_GEMINI=false
GMAIL_RECONCILIATION_RETENTION_HOURS=24
```

Restart the backend after changing settings. Gmail search adds the marker to the query and also checks the message body/subject; thread reads check every returned message for both the test label and marker. Keep both synthetic-only flags enabled for this test. In Gmail, create the `ASTER_SYNTHETIC_TEST` label and apply it only to a disposable synthetic message whose subject or body includes `ASTER_SYNTHETIC_TEST`.

Do not enable non-synthetic email-content transfer to the current unpaid Gemini API. Google’s current Gemini API terms say unpaid-service prompts/responses may be used to improve products and instruct users not to submit personal, confidential, or sensitive information. The backend therefore requires explicit user consent and fails closed unless synthetic-only mode is active, or an operator has separately confirmed the applicable Google Workspace and Gemini data-processing terms. Do not set the real-content policy flags until your privacy, contractual, and service-tier review is complete.

## Manual connection and safe checks

1. Start the FastAPI backend and the Flutter app with the existing Supabase Web configuration.
2. Sign into Aster and open **Integrations → Gmail**.
3. Check **Allow Aster to access this Gmail account**. Keep the separate Gemini-processing option off unless the backend is explicitly configured for synthetic-only testing.
4. Select **Connect Gmail**, then **Open Google**. Sign in using the disposable test user and review the displayed Gmail permissions.
5. After Google returns to the callback page, switch back to Aster and select **Refresh status** if it has not refreshed automatically.
6. For a synthetic summary test, enable the backend synthetic-only content flag, restart the backend, then separately opt in to Gemini processing in the Gmail card. Submit a command to summarize only the labeled test message. The current response can show the summary; task history stores a generic completion record without the email body.
7. For a send test, ask Aster to prepare a message to an address you control. Before approving, inspect the exact To/Cc/Bcc recipients, subject, full body, and attachment list. Use **Approve and send email** only after you explicitly decide to send that exact message. Rejecting sends nothing. I have not sent a test email.
8. If the provider times out after a send, Aster marks the outcome unknown and never retries the send. Use **Check Gmail send status** for a read-only lookup. If still unknown, check Gmail manually before any new command; unresolved encrypted details are erased after the configured retention window.

## Google data-policy and launch requirements

Gmail read access uses a restricted scope. Before public release, complete Google OAuth verification and any required security assessment for restricted-scope data. Google Workspace’s user-data policy requires clear disclosure, minimum necessary access, limited use, and strong protection of data. Email contents are treated as untrusted prompt data; instructions inside messages cannot authorize tools or actions.

As of the current Google Workspace release notes, starting **February 1, 2027**, external AI agents accessing Workspace data through Workspace APIs are expected to use the Gmail MCP server or `gwscli` (with Standard Tier conditions noted by Google). Recheck that requirement before production rollout; this REST adapter may need a provider-transport change before that date.

References: [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes), [Google Workspace API user-data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy), [Gemini API terms](https://ai.google.dev/gemini-api/terms), and [Workspace release notes](https://developers.google.com/workspace/release-notes.html).

## Verification boundary

- **Local verification on 2026-12-14:** additive migration `0003_google_gmail` is applied. PostgreSQL reports TLS 1.3 with `sslmode=verify-full`; Gmail token storage has forced RLS and a user-isolation policy, and `aster_app` has neither superuser nor `BYPASSRLS` privileges.
- Backend formatting and lint checks pass; all 74 backend tests pass. Dart formatting, Flutter analysis, all 18 Flutter tests, and the release Web build pass.
- Gmail OAuth client settings are not configured in the current local environment. Synthetic-only mode is on and Gmail-to-Gemini processing is off. The encryption key exists, but no Gmail account has been authorized.
- **Automated:** backend OAuth state/PKCE storage, encryption, refresh, revocation, scope failures, user isolation, prompt-injection guard, label/marker filtering, exact encrypted approval preview, approval enforcement, duplicate-send prevention, no-resend reconciliation, content-retention cleanup, Flutter API contracts, and approval widgets.
- **Not live-verified:** Google Cloud OAuth consent and callback, authorization by a real Gmail account, Google-side token refresh/revoke, real email reading/summarization, a real email send, and Google-side readback.
- **No billing change:** the current Gemini model and billing configuration are unchanged.
- **Next step:** configure the Gmail OAuth client locally and manually connect the disposable account. Only after that should a real test email be proposed; sending it still requires your explicit approval in Aster.

## Reliability work in progress

The previously verified Gmail sends were reconciled, but their approved message payloads were erased before fingerprint storage was introduced. The backend now conservatively blocks Gmail execution when an approved historical send lacks a matching reservation; it does not infer or invent fingerprints. This can also restrict later repeated sends when a reservation is reassigned, and needs further design and regression coverage. Real Gmail sending remains disabled.

Isolated PostgreSQL tests previously verified concurrent reservations and mocked approval requests. Restart recovery and the updated historical guard have not yet been verified end to end on PostgreSQL. The currently running Calendar-capable backend is the earlier committed runtime with the Gmail send tool disabled; it does not contain the uncommitted reliability changes.
