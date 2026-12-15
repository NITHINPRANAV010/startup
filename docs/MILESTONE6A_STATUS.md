# Milestone 6A — Controlled browser integration

Status: **complete and manually accepted by the user (15 December 2026).** The signed-in user submitted a natural-language research command in Aster and received a page-checked result.

FastAPI registers `controlled_browser_research` dynamically for authenticated users with `agent:use` when `ENABLE_CONTROLLED_BROWSER=true`. Gemini selects it from the shared registry. The handler runs a new Playwright Chromium context for each task, records user-owned task events, checks the proposed answer against the current page, and closes the context when execution ends.

The browser serves only local fixture pages at `https://aster-test.invalid`. Requests are fulfilled from `backend/tests/browser_fixture`; unknown routes, external requests, non-GET requests, scripts, downloads, and form submissions are blocked. This is a controlled test environment, not general browsing or a production network-isolation boundary.

DOM text and accessibility information are treated as untrusted input. Completion requires an exact quote from the currently observed page. This proves that the quote appears on that page; it does not prove semantic relevance for every objective.

Action limits, deadlines, pause checks, and cancellation checks run between model calls and browser operations. They cannot interrupt a model or Playwright call already in progress. A process restart closes the browser and marks an active browser task interrupted; it does not automatically rerun the task. On the Snapdragon X development host, Python 3.11 x64 and Playwright Chromium run under emulation.

Milestone 6B adds the visual workspace and interaction features; see [MILESTONE6B_STATUS.md](MILESTONE6B_STATUS.md). Real Google Calendar remains available. Real Gmail sending remains disabled by its separate historical reliability restriction.
