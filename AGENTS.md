# Project Instructions

## Product purpose

Build a universal, action-oriented personal assistant. Users give a goal; the system plans work, asks for approval when required, executes authorized actions, verifies the result, and explains what happened. This is an execution product, not a generic chatbot. The mobile app, desktop app, web client, and future wearable are interfaces to the same centralized backend.

## Architecture invariants

- Use Flutter and Dart for one adaptive client codebase. Prioritize Android, Windows, and Web; keep iOS, macOS, and Linux compatibility in view.
- Keep AI orchestration, tool selection, permissions, approvals, and execution in the centralized Python FastAPI modular monolith. Do not duplicate business logic in clients or split into microservices without evidence.
- The backend is authoritative for tasks, approvals, and external actions. Clients display backend events and may cache views, but local state never confirms an external action.
- Use typed API models and structured, allow-listed response components. Never render LLM-generated code or claim mock progress/results are real.
- Keep platform-specific audio, notifications, secure storage, Bluetooth, and desktop capabilities behind interfaces. Add plugins only after checking target-platform support.
- Wearable hardware is outside the current milestone.

## Security and Git

- Never commit secrets, credentials, OAuth tokens, private keys, or environment files. Keep `.env*`, credential JSON, certificates, and signing keys ignored.
- The backend enforces user isolation and sensitive-action approval. External OAuth tokens remain server-side and encrypted.
- Calendar simulation requires an explicit development/test setting; real integrations must independently enforce OAuth scopes, permissions, and approval. Verify database TLS certificates and hostname before treating a deployment as secure.
- Before every commit and push, inspect the complete diff and check for secrets. Push completed work to the configured GitHub repository as requested.

## Development workflow

- Read these instructions and the concise docs in `docs/` before changing architecture or behavior. Update docs when decisions or implementation change.
- Use the official Flutter CLI and current stable Flutter/Dart docs. Verify every dependency on Android, Windows ARM64, and Web before adopting it.
- Keep the backend modular monolith and implement one complete vertical slice before adding integrations: command, plan, tool, approval, execution, and verified result.
- Use mocks for tests or blocked credentials only; label simulated behavior in UI and documentation. Do not mark a real integration complete until an external result is verified.
- Run `dart format`, `flutter analyze`, tests, and available platform builds for implementation milestones. Report unavailable toolchains and blocked targets accurately.
- Prefer simple, affordable implementations. Do not introduce multiple agents, vector databases, extra services, or empty modules without a demonstrated need.

## Current milestone status

- Milestones 6A–6D are complete. The user reports a successful controlled browser result and the full simulated movie-booking workflow. Public-site access remains disabled.
- Milestone 6E is still gated. WSL2 Ubuntu is installed, but the authorized firewall script stopped on an unexpected pre-existing Aster host rule. Do not edit, delete, or bypass that rule until its provenance, exact settings, backup, and rollback are verified. Do not enable public browsing until host-level egress restrictions are tested.
- Milestone 7A is the current top product priority. Deliver a real, authenticated Windows Notepad control slice through the existing FastAPI task, permission, approval, persistence, cancellation, and verification flow. Run the backend under the signed-in user without elevation. Keep device tools absent unless that user explicitly connects and grants the required scope. Automated acceptance does not replace the user's manual observation gate.
- Keep Gemini function calling and Aster's custom orchestrator during 7A. Implement device control as an independent Windows UI Automation adapter behind the existing typed tool registry. Do not introduce LangGraph or another orchestration framework during this milestone.
- Use Microsoft UI Automation through the optional `pywinauto` dependency for semantic Windows control. Route calls through a dedicated, serialized, windowless COM MTA thread outside FastAPI request workers. This is an execution boundary inside the backend process, not an authorization boundary or a separate local endpoint. Keep app-specific adapters behind the existing typed tool registry. Verify the exact package stack and actual host behavior before expanding beyond Notepad. Do not execute model-generated shell, Python, or PowerShell. Use global coordinate control only as a separately reviewed fallback. See `docs/FRAMEWORK_EVALUATION_MILESTONE7.md` for the dedicated-process evaluation.
- The backend remains authoritative for user ownership, grants, approvals, task events, cancellation, and verification. Computer Use normally binds a single new Notepad HWND from native before/after enumeration, then verifies that exact handle and its process ID through UI Automation. The activation-manager PID is advisory because packaged Notepad can return a short-lived broker PID while the new HWND belongs to a reused Notepad process. If activation yields multiple new windows, stop without typing. A separate local, user-confirmed, one-use fallback may bind only a blank Notepad document with at most one tab. Never select a candidate automatically. Both paths check window, document, tab, blank content, session, and focus before input. Never save or delete files. The local emergency stop is Ctrl+Alt+F12. It prevents later actions but does not interrupt a Windows COM call already in progress. Treat application text as untrusted context.
- Keep real Gmail sending disabled. Preserve Calendar and controlled movie-booking behavior. Do not merge the incomplete Milestone 6E branch into `main` or begin Milestone 7B before 7A's automated and manual acceptance gates pass.

## Product roadmap priorities

Prioritize autonomous browser interaction (Milestone 6), then real native application interaction (Milestone 7), reminders and persistent automation (8), real-time voice (9), personal memory (10), smart home and IoT (11), native releases (12), and a wearable wristband (13). Real Gmail sending remains disabled while its separate reliability restriction is unresolved. Keep external-site browser access gated until OS-enforced isolation is established and the access policy is reviewed.

Product principles: **Seamless Handoff** lets Aster stop, hand control to the user, and continue with the original goal. **Show It Once** (Milestones 7–8) may turn a user-consented demonstration into editable semantic steps that adapt to fresh page state; do not record fixed coordinates. **Remember My Rules, Not My Clicks** (Milestones 8 and 10) means user-inspectable, editable, and deletable preferences, separated from temporary instructions. Voice and wearable handoff commands are future interfaces only; do not implement demonstration learning, persistent preference memory, or wearable behavior as part of 6D.
