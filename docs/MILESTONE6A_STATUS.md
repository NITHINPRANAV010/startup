# Milestone 6A status

The controlled test-site browser is available to the authenticated FastAPI task API when `ENABLE_CONTROLLED_BROWSER=true`. Gemini can select `controlled_browser_research` dynamically; it opens a separate short-lived Playwright context for the requesting task. The backend records the tool choice and observed page titles and paths as user-owned task events. The existing Assistant shows browser observations and the exact page quote and source; the Activity page describes visits.

The controlled site is local fixture content at `backend/tests/browser_fixture`. Only fixed fixture paths under `https://aster-test.invalid` are fulfilled; other requests are aborted and scripts and form actions are blocked by CSP. This is a controlled test and is not a production network-isolation boundary or permission to browse external sites. Do not enable unrestricted browsing.

The agent must finish by proposing an exact quote. The backend checks that quote against the currently observed page before marking the quote verified. This verifies that the quote is present on the controlled page; it does not independently establish that the model chose the most relevant answer to every question.

Navigation has an action cap and a deadline checked between model calls and page actions. Cancellation is checked between these operations and after the handler returns. It does not interrupt a model call or browser action already in progress. Contexts close when the handler exits. On the Snapdragon X Windows host, x64 Python 3.11 and Playwright Chromium run under emulation. The project-local browser binaries are ignored by Git.

Verified on the isolated PostgreSQL test project: an authenticated FastAPI task using live Gemini selected the browser, observed three pages and returned a quote from `/library/hours`; task events were persisted. Backend and Flutter regression suites passed, with isolated PostgreSQL-only concurrency tests skipped in the default backend run. The release Web build passed. The browser workflow has not yet been manually accepted through the Flutter UI.

Local preview: start the backend with `ENABLE_CONTROLLED_BROWSER=true` and `PLAYWRIGHT_BROWSERS_PATH=C:\Agentic-ai\backend\data\playwright-browsers`. Sign in to Aster and submit: `Use the controlled test website to find the weekday library opening time.` The expected source is Library hours. The application is enabled only for this controlled site.

Google Calendar remains available. Real Gmail sending remains disabled due to unfinished historical fingerprint and recovery safeguards. Browser session interruption, OS-level network isolation, general web access, user takeover, screenshots, and broader adversarial testing are future work. Milestone 6A must not be marked complete before the user verifies the app workflow.
