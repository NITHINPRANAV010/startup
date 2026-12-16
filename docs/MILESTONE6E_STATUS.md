# Milestone 6E — Isolated public read-only browsing

**Status: implementation and Linux isolation preflight pass. Public website access is still disabled pending Windows administrator authorization and live end-to-end acceptance.** The existing controlled fixture remains available under its separate development setting.

## Environment verified

- Windows 11 on Snapdragon X ARM64, with WSL2 3.0.5 and Ubuntu 26.04.1 LTS on `aarch64`.
- Dedicated Python 3.14.4 virtual environment, Playwright 1.66.0, and ARM64 Chromium installed under `/opt/aster-browser`.
- `aster-browser` is a dedicated unprivileged account. Worker code is root-owned, task profiles are short-lived, WSL Windows-drive automount and Windows command interop are disabled, and Windows paths are absent from the WSL namespace.
- A systemd-supervised preflight passed for ARM64, installed worker files, disabled mounts/interop, Chromium's sandbox, and the isolated network probe. Chromium required a finite `TasksMax=256`; 64 caused its renderer thread group to crash. Other finite limits remain in place.
- The worker's per-task Linux network namespace and nftables policy pass probes for loopback, private addresses, the Windows host, cloud metadata, public direct connections, IPv4/IPv6 bypass, and TCP/UDP DNS. The only namespace egress is TCP to that task's local gateway. The gateway permits HTTPS CONNECT only to the reviewed hostname, validates every DNS answer, pins a public address for each connection, and rechecks all browser requests and redirects against the exact host/path allowlist.

## Implemented application path

- The existing authenticated FastAPI command API registers `public_browser_research` dynamically only when the preflight is ready and the signed-in user can use the agent. Gemini selects browser navigation alongside registered API tools. No standalone browser app or website-specific navigation script was added.
- Each task gets a fresh Chromium context and private Linux network namespace. The current policy allows read-only requests to `docs.python.org` under the reviewed versioned documentation paths. Only GET/HEAD requests are allowed. Login, CAPTCHA, downloads, popups, dialogs, file URLs, unapproved paths/hosts and service workers are blocked.
- Actual DOM observations, source links, task events and screenshots flow through the existing authenticated task event and screenshot routes. The backend does not persist page body text or screenshot bytes in PostgreSQL. Flutter renders actual task-owned frames and verified source evidence through its existing responsive browser workspace.
- Pause, resume and cancellation are wired to the supervised WSL unit. Cancellation stops the worker process group. These controls have unit/API coverage, but live public navigation and interruption remain pending the firewall gate.
- Page content and screenshots are untrusted. Results require an exact source quote from the currently observed page. Real Gmail sending remains disabled. Calendar and the synthetic movie-booking flow are unchanged.

## Host firewall gate not yet applied

The prepared host policy has **not** been applied. An unprivileged read-only query of Hyper-V firewall settings was denied by Windows CIM permissions, so this session cannot confirm the current defaults. The script requires an elevated PowerShell session and affects **all WSL distributions that share the WSL VM creator ID**, not only Ubuntu. It changes WSL Hyper-V defaults to block inbound and outbound traffic, disables guest-host loopback and host-policy merge, allows only outbound TCP port `31337` from WSL to the detected Windows WSL adapter, and adds a Windows inbound rule for that port limited to the current WSL subnet and adapter. It refuses to apply if an unrelated WSL outbound allow rule exists. This temporarily blocks unrelated outbound traffic from every such WSL distribution. A backup and rollback option are provided.

After reviewing this scope and authorizing the change, run the following from a normal PowerShell window. It opens an elevated PowerShell process and triggers the Windows UAC prompt:

```powershell
Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\Agentic-ai\scripts\configure_wsl_browser_firewall.ps1'
```

Rollback from elevated PowerShell with:

```powershell
Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\Agentic-ai\scripts\configure_wsl_browser_firewall.ps1','-Rollback'
```

Once applied, restart FastAPI. Keep `ENABLE_PUBLIC_BROWSER=false` until the backend independently verifies every Hyper-V and Windows firewall setting and the WSL preflight. Then enable it in the local ignored `backend/.env`, restart FastAPI and confirm `/health` reports `public_browser: ready` before sending any browser command. Do not place the public browsing flag or credentials in Flutter.

## Remaining acceptance work

1. Obtain explicit user authorization for the cross-distribution firewall policy and apply it from elevated PowerShell.
2. Confirm FastAPI's health and Flutter's authenticated request while public browsing is enabled. Verify no browser task starts if any firewall setting or worker check drifts.
3. Run a live, read-only command on `docs.python.org`. Verify actual navigation/action events and streamed screenshots arrive in Flutter during execution, then verify the returned quote and source link against the observed page.
4. Verify pause, resume, stop and cancellation during a live operation. Confirm profiles, namespaces, veth links and nftables task tables are removed afterwards.
5. Complete full backend and Flutter regressions, lint/analysis and production Web build after the firewall is active, then review the final diff and secrets before committing/pushing.

No public website was opened as part of the current worker health checks. No paid billing, real transaction, Calendar change, or Gmail send was used.

## Verification record (16 December 2026)

- WSL worker installation and systemd-supervised preflight: passed. ARM64, worker files, inaccessible Windows/home files, disabled Windows mounts/interop, per-task network checks, and Chromium sandbox all reported ready.
- Backend Ruff lint/format: passed. Backend suite: **167 passed, 2 skipped**. The skipped tests are the unrelated Gmail PostgreSQL concurrency tests because `ASTER_TEST_POSTGRES_URL` is not exported in this verification process; no test database was touched.
- Flutter formatting and static analysis: passed. Flutter suite: **25 passed**. Production Web build: passed with local public Supabase client configuration loaded into an ignored temporary build-define file; its contents were not printed or committed.
- The FastAPI health endpoint returned `ok` with Gemini mode `live`. The production Web build returned HTTP 200, and the configured Flutter origin passed a CORS preflight. The backend reported `public_browser: disabled`; no authenticated command or public website was used.
- Windows ARM64 Flutter desktop and Android builds were outside this web-first check. Previous requirements and environment blockers remain in [cross-platform status](CROSS_PLATFORM.md).

## Files

- `backend/browser_worker/`: root-owned WSL namespace supervisor, read-only Playwright worker, and isolated HTTPS relay.
- `backend/src/aster_backend/browser_isolation.py`: fail-closed Windows firewall and WSL worker preflight.
- `backend/src/aster_backend/public_browser_security.py`: destination, DNS, TLS tunnel, byte, time, and peer policy.
- `backend/src/aster_backend/public_browser.py`: browser tool loop and WSL process/session manager.
- `scripts/install_wsl_browser_worker.ps1`: local ARM64 worker provisioning; no Windows firewall changes.
- `scripts/configure_wsl_browser_firewall.ps1`: separate administrator-only host policy with backup and rollback.
