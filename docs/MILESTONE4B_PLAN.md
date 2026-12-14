# Milestone 4B: Real Google Calendar integration plan

Status: implementation and live end-to-end acceptance complete on 2026-12-14. See [Milestone 4B verification](MILESTONE4B_VERIFICATION.md). Native platform builds and OAuth return behavior still require device testing.

## Scope and prerequisites

Deliver one real vertical slice through the existing Flutter client and FastAPI modular monolith: command, live Gemini planning, Google Calendar availability, exact event proposal, backend approval, creation, and Google-side verification. Keep all other tools simulated and preserve user isolation and the existing design.

1. In Google Cloud, enable the Google Calendar API, configure OAuth consent in testing mode, add test users, and create a web-application OAuth client. Register an exact backend callback URI. Configure the client ID, client secret, redirect URI, and a separate token-encryption key locally through the existing ignored environment template. Never commit credentials. Public release may require Google verification. See [Google OAuth setup](https://developers.google.com/identity/protocols/oauth2/web-server).
2. Request the smallest scopes that support the initial primary-calendar workflow. Evaluate `calendar.freebusy` for availability and `calendar.events.owned` for creating and verifying events on owned calendars; confirm the selected scopes against the actual API methods during implementation. Ask for only necessary scopes and handle partial denial. See [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth).

## Backend connection and security

3. Add a backend-owned connect flow using an authorization code, one-time state bound to the signed-in user and expiry, exact redirect validation, and offline access when refresh is required. Store encrypted tokens server-side with per-user ownership and database migrations; protect encryption keys outside Git. Support refresh, disconnect/revocation, expired grants, and clear integration status without exposing tokens to Flutter.
4. Enforce verified Supabase identity, ownership, connected-account status, required Google scopes, and backend permissions on every Calendar call. Simulation settings must never authorize a real adapter. Recheck permissions and integration state when the user approves an action, not only during planning.

## Agent workflow and UX

5. Implement real free/busy reads for the selected owned calendar, with explicit date, timezone, duration, daylight-saving handling, and no invented availability. Ask for missing details. Show the connected account and whether each tool result is real or simulated in the existing UI.
6. Generate an exact event preview including calendar, title, start/end, timezone, and attendees. Bind approval to those parameters and an expiry. On approval, recheck authorization and availability; if the event details or slot change, request a new approval.
7. Create the Google event using an idempotency strategy to avoid duplicate events on retries. Retrieve the created event from Google and compare its identity and fields before marking it verified. Record task events and show actionable errors; uncertain outcomes require reconciliation, not blind retries.

## Verification and acceptance

8. Test OAuth state replay and expiry, invalid redirects, encryption, token refresh/revocation, missing scopes, disconnected accounts, two-user isolation, timezone boundaries, stale availability, approval denial/expiry/tampering, duplicate prevention, provider failures, and verification mismatch. Run backend and Flutter tests, analysis, and the Web build.
9. With the user's configured test account, perform a real approved end-to-end Calendar creation and verify it via Google. Clearly identify the test event and obtain explicit authorization before any cleanup or deletion. Confirm persisted history after restart and retain simulated labels for remaining mock tools.
