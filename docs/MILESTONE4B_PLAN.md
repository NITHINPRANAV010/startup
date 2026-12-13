# Milestone 4B: Google Calendar implementation plan (approval required)

Begin only after Milestone 4A verification is complete and the user approves this plan.

1. Configure Google Cloud OAuth consent and Calendar API with least-privilege scopes, test users and approved redirects; use local credential templates.
2. Implement backend-owned OAuth callback validation, encrypted token storage, refresh, revocation and integration status.
3. Implement real Calendar free/busy reads for the connected account, preserving user isolation and timezones.
4. Build an exact event proposal; require backend approval, then recheck permissions, OAuth scopes, token state and availability before creation.
5. Create the event, retrieve it to verify the external result, persist execution events and display accurate integration status.
6. Test denial, cross-user isolation, expired or revoked tokens, approval rejection and expiry, retries and duplicate prevention; verify a real test event and run backend and client tests.
