# Milestone 6C — Controlled Movie Booking

Status: complete. The controlled movie workflow has a persisted, verified synthetic booking result and automated end-to-end coverage. The fixture and checkout are synthetic. No cinema, payment provider, or external website is contacted.

## Workflow

The authenticated task planner can select `controlled_movie_booking`. Gemini then operates a fresh Playwright session against the controlled fixture using observed page content, accessibility targets, and screenshots. It chooses among the site's current movies, theatres, showtimes, date options, and seat availability. The browser observes the page after each action, replans after transient action errors, and streams real page events and screenshots through the existing workspace.

On the site summary, the backend checks the selected ticket count, tomorrow date, evening window (17:00–22:59 in Asia/Kolkata), stated budget, adjacent seating requirement, INR total, and price arithmetic. It writes a user-owned PostgreSQL reservation and per-seat claims before proposing the approval tool. PostgreSQL uniqueness constraints block repeated reservations and concurrent seat claims. RLS policies isolate both tables by the authenticated user.

The approval card binds the exact film, theatre, date, time, seats, ticket count, per-ticket price, total, currency, and the explicitly simulated action. The checkout control is excluded from model-visible browser targets. Only the backend clicks it after approval. The browser confirmation page and persisted booking record are independently compared before the task is marked verified.

If the backend restarts while a confirmation is in progress, the reservation and task move to `outcome_unknown`. They are never automatically replayed. The user can request read-only reconciliation at `POST /api/v1/tasks/{task_id}/movie-booking/reconcile`; if no durable confirmation exists, the result remains unknown.

## Boundaries

- Navigation is limited to pages and local script assets on `https://aster-test.invalid`; external network requests remain blocked.
- The fixture has no payment flow. Confirming creates only a simulated record and code.
- Browser content is treated as untrusted. It cannot approve the checkout or modify the saved approval.
- Cancellation is cooperative at browser/model checkpoints; an in-flight Playwright call must return before the next check.
- Seat claims are user-scoped test data, not shared cinema inventory.
- The result is a synthetic booking confirmation, never a real ticket reservation.

## Manual test

Sign in to the local app and submit:

> Find two movie tickets for tomorrow evening under ₹600, select adjacent seats and prepare the booking for my approval.

Watch the live browser workspace select a current option and show the summary. Review the approval card's exact movie, theatre, show, seats, and INR total. Reject it to verify no checkout occurs, or approve the clearly labeled simulation to watch the synthetic confirmation. No external booking or payment will happen.

## Verification record

- Backend automated tests cover dynamic fixture interaction, screenshot/activity events, command constraints, approval binding, approval rejection, duplicate prevention, user scoping, confirmation verification, and restart recovery to `outcome_unknown`.
- Backend Ruff and all backend tests pass.
- Flutter tests cover the structured booking approval card; Flutter formatting and analysis pass.
- `flutter build web --release` passed with the configured public Supabase client values and backend URL.
- The local launch check found an older Aster process still owned port 8000, so a second backend launch failed to bind. After replacing only that identified Aster process, FastAPI health returned 200 in live Gemini mode, the Web preview returned 200, the Web origin passed CORS preflight, and unauthenticated task access returned 401.
- Manual-test failure investigation: Gemini selected the 17:45 show at ₹215 per ticket (₹430 total), but the backend used an 18:00 evening cutoff and failed with `movie_booking_time_mismatch` after closing the browser, before reservation or approval creation. The two matching failed tasks have no reservation or confirmation. Evening now means 17:00–22:59 IST; a regression test drives the 17:45/₹430 option through approval and verified simulated confirmation.
- The successful task record in PostgreSQL confirms the 17:45/₹430 booking was prepared, approved, completed, and matched to the synthetic confirmation. The two reported failed tasks ended at `movie_booking_time_mismatch`, with no reservation, approval, or confirmation; their action trail shows Gemini selected 17:45 at ₹215 per ticket. The evening cutoff was widened to 17:00–22:59 IST, and a regression test covers the same option. Separately, the expanded automated handoff test exposed a race in concurrent event sequence allocation; sequence increments are now atomic and covered by a two-session regression test.
- The original process did not retain a local runtime log file. The failure diagnosis is supported by each task's persisted `movie_booking_time_mismatch` code and ordered browser/tool events, plus the absence of reservation, approval, and confirmation rows.
- Final in-app testing of Milestone 6D's new private handoff remains a separate user acceptance step; see [Milestone 6D status](MILESTONE6D_STATUS.md).

For a future local backend restart, set `ENABLE_CONTROLLED_BROWSER=true` and `PLAYWRIGHT_BROWSERS_PATH=C:\Agentic-ai\backend\data\playwright-browsers` in that process before running Uvicorn. The normal user `.env` setting remains untouched.
