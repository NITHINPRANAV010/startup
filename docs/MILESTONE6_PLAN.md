# Milestone 6: Autonomous Browser Use — proposed plan

Status: 6A–6C are verified. 6D handoff tests pass and its interface has been manually inspected, with full in-app sign-in/resume acceptance pending. Milestone 6E's ARM64 WSL2 worker, Chromium sandbox and per-task network namespace health checks pass. Public-site access remains fail-closed until the Windows Hyper-V firewall policy is authorized and the live read-only acceptance workflow is verified. Real Gmail sending remains disabled under its existing safety restriction.

## Goal and boundaries

A user asks Aster to complete a website task. The backend plans, opens an isolated browser session, observes the page, proposes actions, requests approval for consequential changes, executes authorized steps, verifies the external result and records a useful audit trail. Flutter remains an adaptive viewer and approval surface; the FastAPI modular monolith remains authoritative.

## Proposed stack

- Python Playwright and Chromium in an isolated browser context managed by the backend; evaluate native dependency support on the actual Windows ARM64 host before adopting it. Start with a local development deployment; packaged remote operation requires its own security and cost review.
- Existing Gemini Flash-Lite and tool registry for structured planning. Treat page content, screenshots and tool output as untrusted. Do not send secrets or private content to an AI service without the applicable consent and data-processing review.
- Existing PostgreSQL task, approval and event infrastructure. Extend execution records with an action digest, attempt identity and durable unknown-outcome state after the Gmail reliability model is proven.
- Flutter displays the current site, proposed action, approval details, progress and verification. Browser execution remains backend-owned and can be consumed from mobile, web and desktop clients.

## Security and operational design

- Isolate browser state per user and task; apply short lifetimes, resource caps and explicit cleanup. Do not reuse personal browser profiles. Treat cookies and browser storage as credentials; encrypt any persistence, limit retention and never commit them.
- Allow navigation and read-only inspection only within a user-approved task and domain policy. Enforce URL and network egress controls against localhost, private networks, metadata endpoints, redirects and DNS rebinding, and restrict downloads/uploads. Page text cannot grant permissions or change policy.
- User takes over authentication, MFA and CAPTCHAs; never ask the model to bypass them. Provide pause, cancel, session expiry, visible activity and manual takeover.
- Preview the exact website, account, action, form fields, recipient, price and currency where applicable. Bind each approval to those values and expiry; recheck immediately before submission. Start with no payment or irreversible action support until separately approved and tested.
- Reserve consequential actions durably before submission. Unknown outcomes remain unknown and use read-only reconciliation; no automatic repeat after an uncertain submission. Never claim completion solely from a click or screenshot.

## Delivery sequence

1. **Feasibility:** verify Playwright/Chromium availability and Windows ARM64 compatibility; choose local execution boundary and record blockers. Add no paid infrastructure.
2. **Read-only slice:** navigate an allow-listed test site, inspect structured page content, summarize a result and record evidence; verify user isolation and network restrictions.
3. **Approval slice:** complete a reversible form on a controlled local test site. Bind approval to a preview; test changed fields, expiry, cancellation, concurrent requests, restart and readback.
4. **Real-site pilot:** with explicit user authorization, test one low-risk workflow on a supported site. Record independent outcome evidence; do not use purchases or payments.
5. **Hardening:** evaluate adversarial prompt injection, redirects, session isolation, trace redaction, browser crashes, slow sites, accessibility and costs before widening access.

Milestone 6A delivered the authenticated controlled-site read-only slice. Milestone 6B added accessible DOM actions, conditional screenshot understanding, live redacted frames, and cooperative browser controls. Milestone 6C added exact-approval synthetic movie booking. Milestone 6D adds private owner control for authentication and task continuation on the same Playwright page, with explicit opt-in encrypted state for the controlled fixture only. Milestone 6E adds a separate Linux worker and constrained HTTPS gateway but remains disabled until the Windows host policy is active and verified. Public-site uploads/downloads, purchases, and other consequential actions remain unavailable. See [Milestone 6E status](MILESTONE6E_STATUS.md).

## Costs and acceptance

Local development has no browser-provider subscription; CPU, memory, bandwidth and browser process limits still matter. Gemini usage depends on page size, screenshots, tool turns, model pricing and free-tier quotas. Instrument input/output tokens, session time and resource usage; enforce limits and show estimates where pricing is configured. Do not enable paid billing without user authorization. Check current [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) before estimating a per-task cost.

Acceptance requires automated isolation, permission, approval, redirect, injection, duplicate and restart tests; a controlled end-to-end workflow with verified readback; a user-approved real-site pilot; and documented platform/toolchain limitations. A failed or ambiguous action must remain visibly unresolved.

References: [Playwright isolation](https://playwright.dev/python/docs/browser-contexts), [Playwright authentication storage](https://playwright.dev/python/docs/auth), and [Playwright installation](https://playwright.dev/python/docs/intro).
