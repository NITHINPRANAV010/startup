# Milestone 6E — Public Website Browser Use

Status: blocked before enabling public-site access. The existing browser remains restricted to `https://aster-test.invalid`.

## Environment check

- Docker is not installed.
- Windows Subsystem for Linux is present as a Windows command, but the WSL feature and Linux distributions are not installed.
- Windows Sandbox is unavailable.
- The current development session is not elevated, so it cannot install or configure host firewall policy for browser egress.
- No public website was opened during this check. No public-site allowlist has been approved or enabled.

Playwright request interception by itself does not meet the required security boundary. URL checks in the application cannot prevent a compromised browser process from making direct network connections. Public browsing remains disabled until the browser process is separated from the FastAPI host and its outbound network is constrained independently of Playwright.

## Required execution boundary

Before enabling a public website, provide an isolated browser worker with:

1. A separate process or virtualized environment for each task, without access to host files, user profiles, local credentials, or application secrets.
2. Host-enforced network policy that allows browser traffic only through a dedicated egress gateway. The browser must have no direct network path.
3. Gateway enforcement for approved HTTPS hostnames, resolved destination addresses, every redirect, and each new connection. Reject localhost, private, loopback, link-local, reserved, multicast, and cloud metadata destinations across IPv4 and IPv6. Pin approved resolutions for each connection to prevent DNS rebinding.
4. Resource limits for processes, memory, navigation count, bytes, and elapsed time. Block file downloads and uploads.
5. Short-lived per-task profiles, no shared cookies, no persisted authentication state for public websites, and reliable cleanup after cancellation or worker failure.
6. A small site list whose access terms and intended automated use have been reviewed before inclusion.

An isolated Linux worker with a network namespace and an independently enforced egress gateway is one possible design. A Windows container or virtual machine with equivalent host-level network restrictions is another. The selected implementation must be tested against direct socket attempts, redirects to private addresses, mixed DNS answers, DNS rebinding, IPv6 bypasses, localhost/file URLs, downloads, and browser crashes before it is enabled.

## Intended application boundaries

The existing FastAPI planner and authenticated task API remain authoritative. Browser execution should depend on a small runtime interface that separates:

- Observation of DOM, accessibility data, page metadata, and optional screenshots.
- Policy-checked browser actions.
- Human handoff and task cancellation.
- Approval state and exact action binding.
- Independent source evidence and result verification.

The controlled fixture remains one runtime implementation. A public-site runtime may be registered only after it is backed by the isolated worker. A future local device agent for external browser windows and native applications belongs to Milestone 7. It must use explicit device pairing, user-visible permissions, task-scoped capabilities, and the same backend-owned policy, approval, and verification interfaces.

Website content remains untrusted. It cannot alter the objective, enable tools, widen the site policy, or authorize submissions. Initial public-site tasks remain read-only. Login, CAPTCHA, MFA, form submission, purchases, bookings, downloads, and uploads stop safely unless a separately reviewed flow authorizes them.

## Verification completed

- Milestone 6D private login continuation, cancellation, approval change detection, rejection, and takeover expiry tests passed using the synthetic fixture.
- The existing browser boundary still permits only `aster-test.invalid`. The full backend and Flutter verification results for the latest 6D implementation are recorded in [Milestone 6D status](MILESTONE6D_STATUS.md).
- No real website traffic, transaction, Gmail send, or paid service was used.

## Unblocking work

Install or provision an isolated browser runtime and grant the setup process permission to enforce its host network policy. Then implement and test the egress gateway and per-task worker, review a specific list of public websites, and run the read-only live acceptance workflow. Until these conditions pass, keep the external browser capability unavailable.
