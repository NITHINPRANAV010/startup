# Milestone 4B verification

**Status: complete for the configured local account (2026-12-14).** The user's real Google account is connected. The user explicitly approved a real event through Aster and independently confirmed the event exists in Google Calendar.

## Live acceptance evidence

- PostgreSQL contains the completed task in real mode, the approved `calendar_create_event` approval, and the task's ordered execution events.
- The event ID is persisted in the task result and the matching `tool.completed` history event. The task result records successful Google verification and is not simulated.
- A fresh backend request to Google Calendar retrieved that event. Its ID and event fields matched the approved parameters and the persisted result.
- Google FreeBusy returned live availability for the connected primary calendar before event planning. Aster rechecks availability and permissions at approval execution time.
- The existing deterministic Google event ID allows a retry for the same task to reconcile with the already-created event rather than insert another. A separate task is a separate user action and still requires approval.
- Backend tests cover same-task duplicate reconciliation, approval enforcement, stale availability, disconnected/revoked permissions, wrong scopes, provider failures, and the prohibition on switching a real action to simulation. These provider tests use mocked Google responses; they complement, but do not replace, the live event readback above.

## Checks run

- Backend: 58 tests passed; Ruff passed.
- Flutter: formatting check passed with no changes; static analysis passed; 15 tests passed.
- Production Flutter Web build passed.
- The live persisted record and Google API readback were checked without printing the account ID, access token, refresh token, or event payload.

## Remaining platform checks

The real OAuth return flow and native builds have not been exercised on Android, iOS, Windows, macOS, or Linux devices. The local browser-based flow is verified; deployments using a remote or native client need a reachable HTTPS backend callback registered exactly in Google Cloud. Do not describe native live OAuth as verified until those target-specific checks pass. Other agent tools, including Gmail and reminders, remain outside Milestone 4B and simulated where previously documented.
