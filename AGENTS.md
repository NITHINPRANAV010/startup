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

- Milestones 6A and 6B are complete and user-accepted. Milestone 6C's controlled movie workflow is verified end to end, including persisted reservation, exact approval, simulated checkout and independent fixture confirmation.
- Milestone 6D handoff and resume acceptance tests pass, and the user has manually inspected its interface. The full in-app sign-in/resume workflow has not yet been confirmed by the user.
- Milestone 6E now has an ARM64 Ubuntu WSL2 worker and systemd/namespace-enforced per-task isolation. The administrator-approved Hyper-V policy is active, its rules and WSL egress blocks pass elevated read-only checks, and worker health passes. Public-site access remains fail-closed because the ordinary FastAPI process cannot read the protected Windows firewall CIM provider to revalidate policy at runtime. Do not run the full backend as Administrator or set `ENABLE_PUBLIC_BROWSER=true` to bypass this limitation. See `docs/MILESTONE6E_STATUS.md` for the least-privilege runtime verifier blocker and next acceptance gate.
- Public browser observations are suppressed during private takeover. The owner-only private frame is temporary and not persisted. Pause/stop controls take effect at operation checkpoints.
- Movie checkout is simulation-only and never contacts a cinema or payment provider. The public browser worker is read-only and limited to reviewed Python documentation paths. Keep public access disabled until the OS-level firewall check passes. Real external-site writes remain unavailable.

## Product roadmap priorities

Prioritize autonomous browser interaction (Milestone 6), then native application interaction (7), reminders and persistent automation (8), real-time voice (9), personal memory (10), smart home and IoT (11), native releases (12), and a wearable wristband (13). Real Gmail sending remains disabled while its separate reliability restriction is unresolved. Keep external-site browser access gated until OS-enforced isolation is established and the access policy is reviewed.

Product principles: **Seamless Handoff** lets Aster stop, hand control to the user, and continue with the original goal. **Show It Once** (Milestones 7–8) may turn a user-consented demonstration into editable semantic steps that adapt to fresh page state; do not record fixed coordinates. **Remember My Rules, Not My Clicks** (Milestones 8 and 10) means user-inspectable, editable, and deletable preferences, separated from temporary instructions. Voice and wearable handoff commands are future interfaces only; do not implement demonstration learning, persistent preference memory, or wearable behavior as part of 6D.
