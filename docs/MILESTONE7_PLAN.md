# Milestone 7 — Computer Use and Native Application Interaction

**Status: proposed for user approval. No Milestone 7 implementation has started.** This plan assumes Milestone 6E's host firewall gate and read-only live workflow have passed first.

## Objective

Let a signed-in Aster user ask for a task in a supported desktop application, watch the actual app interaction, approve consequential actions, take over at any time, and receive an independently verified result. The central FastAPI backend remains authoritative for planning, permissions, approvals, execution history and verification. A local device component is needed because only software running in the interactive desktop session can inspect and control native windows.

## Initial platform and scope

1. Start with **Windows 11 on the user's Snapdragon X ARM64 laptop** and a synthetic application/test harness. Prefer semantic Windows UI Automation over coordinates. Microsoft's UI Automation provider/client model exposes application controls and actions across supported Windows UI frameworks, while input injection remains a separate, higher-risk fallback.
2. Add macOS and Linux adapters only after their permission and build requirements are verified on real machines. Use macOS Accessibility APIs after the user grants the OS trust permission. Use Linux AT-SPI interfaces where the target desktop and app expose them.
3. Keep Android cross-platform support under investigation. Android's Accessibility Service is intended for specialized assistive tools and requires explicit user enablement and narrowly configured access. Before any distribution work, review current Google Play policy and product eligibility. Do not claim arbitrary iOS cross-app control. iOS support is limited to supported system-provided extension/share/shortcut surfaces unless Apple exposes an approved capability for the use case.
4. Exclude secure desktop/UAC prompts, login/MFA/CAPTCHA, password managers, credential fields, software installation, privileged system configuration, real purchases/payments, and destructive file operations from the first milestone.

## Architecture

### Central backend

- Extend the existing FastAPI modular monolith with a typed device-session API. Reuse the current agent tool registry, task/approval/event records, Gemini provider, owner checks, idempotency states and screenshot authorization.
- Register a `computer_use` capability only when the user has paired an available device and an allowed application is in scope. Gemini can request structured observations and semantic actions. It cannot supply executable code, shell commands, arbitrary process names, or unrestricted coordinates.
- Backend-issued task grants are short-lived and bind user, device, task, allowed app/window, permitted action classes, time/action limits and approval digest. Every action is checked again against the current observation before dispatch.
- Store concise audit metadata and verified results. Do not persist full screenshots, window text, clipboard content or credentials in task history. Short-lived, owner-authorized image frames are redacted and expire.

### Local device agent

- A separate, signed, least-privilege device component runs in the interactive user session. The Flutter UI can show its health, pairing status and active task. It is not a general remote shell and never accepts website-originated commands directly.
- Device pairing uses an authenticated, one-time, short-lived code confirmed in Flutter and on the local device. Create a per-device key pair, bind the device to one Supabase user, rotate/revoke credentials, and show a visible active-control indicator. Prefer an outbound TLS/WebSocket connection to the existing backend so no unauthenticated local server is exposed.
- The local agent validates backend signatures, task grant expiry and device identity, then invokes only registered adapter methods. Keep OS operations behind a narrow interface such as `list_windows`, `observe_tree`, `invoke`, `set_value`, `scroll`, `send_keys`, and `capture_frame`.
- Prefer accessibility tree and control patterns. If they are missing, request a fresh screenshot and use bounded visual grounding. Coordinate actions are allowed only against the current frame, with a short expiry and a fresh pre-action observation. Never replay stale coordinates.
- Keep the local agent and Windows native dependencies compatible with ARM64. Verify packaging and signing separately from the Flutter Web target. Do not migrate FastAPI or the rest of the project into WSL.

### Observe–plan–validate–act loop

1. Observe a user-approved app/window through accessibility metadata and, when needed, a screenshot.
2. Send a bounded, redacted representation to the backend. Treat all UI text, OCR, documents and visual instructions as untrusted input.
3. Gemini proposes one structured action using the registered adapter schema.
4. Backend policy validates application identity, target freshness, action class, scope, task limits and whether explicit approval is required.
5. The local agent revalidates the target and performs only the typed action.
6. Observe again after every action. Replan on changed state or stop safely if the target is ambiguous.
7. Verify final state independently from a fresh accessibility observation or application-supported readback. A model claim or click alone never establishes success.

## Permissions and approval

- The user explicitly pairs each device and chooses which applications are available. Scope grants are revocable and visible.
- Read-only discovery and navigation can proceed under the task grant. Sending messages, saving or modifying records, submitting forms, moving/deleting files, and other consequential writes require an exact preview and separate approval.
- Bind approval to device, application/window, control identity, exact values or content digest, and expiry. Reobserve immediately before a write. Any changed target or value invalidates approval.
- Duplicate and concurrent write safeguards reuse the durable reservation/outcome-unknown model already developed for Gmail and browser actions. An uncertain external action is reconciled read-only and is never automatically repeated.
- Pause, stop, handoff and continuation remain user-controlled. Stop cancels pending commands, disconnects task capabilities and leaves the device in a safe foreground state. Handoff gives the user exclusive control until they explicitly resume.

## Security and privacy

- The local agent has no unrestricted network, filesystem, shell, clipboard or process-launch capability. Add each capability only with a tested product need and a separate permission.
- Use OS-native user consent (Windows session boundaries; macOS Accessibility trust; Linux desktop permissions; Android's system Accessibility settings where applicable). Never use administrator/root privileges to automate normal applications.
- Exclude secrets and protected surfaces from model observations. Mask credential/payment fields, redact screen regions where possible, avoid clipboard reads, minimize text and screenshot retention, and make capture/activity visible.
- Validate observation and action schemas, rate-limit the device channel, protect against replay, cross-user task identifiers and compromised clients. UI content cannot grant permission, change the objective, expose secrets, or authorize actions.
- The local component executes no arbitrary model-produced script or command. Pin and review native dependencies, verify signed updates, and provide immediate disconnect/revocation.

## Delivery sequence and gates

### 7A — Windows feasibility and synthetic harness

Validate ARM64 packaging and a small synthetic Win32/WinUI application. Read its UI Automation tree, invoke safe controls, capture redacted frames and prove the active session/permission constraints. No external app writes.

### 7B — Secure device pairing and live observation

Implement user-bound pairing, device registry, outbound authenticated channel, one active task, actual event/screenshot streaming, stop and disconnect. Add cross-user/replay/expiry tests.

### 7C — Semantic interactions and approval-bound writes

Enable bounded semantic click, set-value, scroll and keyboard tools. Add exact-action approval cards, freshness checks, durable reservations, uncertain-outcome handling, handoff/resume and independent readback.

### 7D — Controlled application pilot and platform review

Complete a synthetic end-to-end task in the harness. Then review a narrow list of actual supported apps and each platform's distribution/consent rules. Any real write pilot requires separate user authorization. Add macOS/Linux only after native environment verification; treat mobile capability as a separate policy and product gate.

## Cost and operation

- Local UI Automation adds no hosted browser/computer-control subscription. It uses device CPU, memory and bandwidth. Avoid maintaining an always-on high-frame-rate stream; capture on state changes and cap resolution, frequency, bytes and task duration.
- Gemini costs depend on observation text, optional images, retries, model choice and number of actions. Keep the existing Flash-Lite configuration, measure per-task input/output tokens, and bound steps and vision calls. Do not enable paid billing.
- A signed helper adds build, update and support work. Keep one backend and a small per-platform adapter surface rather than introducing a separate agent platform or microservice fleet.

## Acceptance criteria

- A paired, signed-in user completes a natural-language task in the controlled synthetic app through live Gemini, with actual events/frames visible in Flutter.
- An unpaired device, wrong user, expired/replayed grant, unsupported app, stale target, malicious UI instruction, unapproved write, duplicate request and concurrent write are blocked by tests.
- Pause/stop/handoff are tested while actions are active. Restart recovery never silently repeats an uncertain write.
- The final result is verified from fresh application state. Backend and Flutter tests, static analysis, supported builds, privacy review and a documented platform matrix pass.
- Google Calendar continues to work, Gmail sending remains disabled, and all current approval and TLS requirements remain intact.

## References reviewed 16 December 2026

- [Microsoft UI Automation overview](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-uiautomationoverview) and [Microsoft UI Automation](https://learn.microsoft.com/en-us/windows/desktop/winauto/entry-uiauto-win32).
- [Android Accessibility Service guidance](https://developer.android.com/guide/topics/ui/accessibility/service), which describes the intended specialized assistive use and user-enabled service model.
- [Apple Accessibility trust APIs](https://developer.apple.com/documentation/applicationservices/1460720-axisprocesstrusted) and [macOS accessibility integration](https://developer.apple.com/documentation/Accessibility/integrating-accessibility-into-your-app).
- [GNOME AT-SPI2 documentation](https://docs.gtk.org/atspi2/).
