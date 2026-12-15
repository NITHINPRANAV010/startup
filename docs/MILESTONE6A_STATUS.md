# Milestone 6A status

Status: controlled browser experiment only; the application browser feature is not implemented and this milestone is not complete.

On the Snapdragon X Windows host, x64 Python 3.11 and Playwright 1.66 launched Playwright Chromium 160 under x64 emulation. WSL is not installed. Browser binaries are stored locally in the ignored `backend/data/playwright-browsers` directory. Installation used `PLAYWRIGHT_BROWSERS_PATH` and `uv run playwright install chromium`.

`browser_lab.py` creates isolated ephemeral browser contexts and exposes a bounded structured navigation loop for the synthetic site under `tests/browser_fixture`. Requests are fulfilled locally only for a fixed synthetic origin and fixed fixture pages; other destinations are aborted, scripts and form actions are blocked by page CSP, and no real website is accessed. The model sees page text as untrusted. Live Gemini selected the library and hours pages and returned the correct synthetic opening time; the response was marked `answer_proposed`, not externally verified.

This is not a production security boundary or a general website browser. The lab is not connected to FastAPI task execution, authenticated users, Flutter or persistent browser sessions. Process and network isolation, arbitrary safe browsing, robust DNS/redirect controls, user takeover, multimodal understanding, cancellation during an in-flight action, independent result verification, and broader security tests remain to be implemented. Do not enable external browsing until those boundaries have been verified.

Existing Gmail reliability work remains a checkpoint. Real Gmail sending stays disabled because historical reservations and restart recovery still require verification. The previously committed Calendar-safe backend remains in use.

The shared task planner now checks persisted cancellation immediately before and after each model call. A regression test verifies that a tool selected after a cancellation is not started. This check does not interrupt a running model request or browser operation and is not yet the browser cancellation mechanism required for Milestone 6A.
