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

The prepared host policy has **not** been applied. The current WSL inventory contains one distribution, Ubuntu on WSL2. Hyper-V firewall settings are scoped by WSL's shared VM creator ID, so this policy necessarily affects every WSL2 distribution under that ID, including distributions added later. It does not change Windows Firewall defaults or Windows network adapters. The single Windows inbound exception is restricted to the WSL virtual adapter, its current local address, the WSL subnet, and TCP port `31337`. Windows browsing and applications using their normal Windows network interfaces remain outside the rule scope. WSL outbound networking is blocked except for the gateway, and guest-host localhost access is disabled. WSL-dependent tools that rely on localhost forwarding or guest internet access may therefore be affected.

The reviewed script preserves the existing Windows host-policy merge setting and refuses to continue if that setting is already disabled. It refuses unrelated enabled WSL outbound allows and unreviewed inbound allows. It recognizes only the four exact WSL Core ICMP and multicast-DNS inbound rules, validates their names, protocols, ports, and address scope, and preserves them. Before changing anything, it prints the WSL distribution inventory and requires the administrator to type `APPLY`. Its versioned backup records the original Hyper-V settings and which Aster rules the script owns. Rollback removes only those recorded rules and restores the saved settings. The script has not been run successfully, so rollback has been syntax- and code-reviewed but not exercised against the live firewall.

The user has authorized this policy. To apply the corrected version, run the following from a normal PowerShell window. It opens an elevated PowerShell process and triggers the Windows UAC prompt. The script then displays the current WSL distributions and asks for `APPLY` before making changes:

```powershell
Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\Agentic-ai\scripts\configure_wsl_browser_firewall.ps1'
```

Rollback from elevated PowerShell with:

```powershell
Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\Agentic-ai\scripts\configure_wsl_browser_firewall.ps1','-Rollback'
```

Once applied, restart FastAPI. Keep `ENABLE_PUBLIC_BROWSER=false` until the backend independently verifies every Hyper-V and Windows firewall setting and the WSL preflight. Then enable it in the local ignored `backend/.env`, restart FastAPI and confirm `/health` reports `public_browser: ready` before sending any browser command. Do not place the public browsing flag or credentials in Flutter.

## Remaining acceptance work

1. The user has authorized the cross-distribution firewall policy. Apply the corrected script from elevated PowerShell and type `APPLY` after reviewing its current distro list.
2. Confirm FastAPI's health and Flutter's authenticated request while public browsing is enabled. Verify no browser task starts if any firewall setting or worker check drifts.
3. Run a live, read-only command on `docs.python.org`. Verify actual navigation/action events and streamed screenshots arrive in Flutter during execution, then verify the returned quote and source link against the observed page.
4. Verify pause, resume, stop and cancellation during a live operation. Confirm profiles, namespaces, veth links and nftables task tables are removed afterwards.
5. Complete full backend and Flutter regressions, lint/analysis and production Web build after the firewall is active, then review the final diff and secrets before committing/pushing.

No public website was opened as part of the current worker health checks. No paid billing, real transaction, Calendar change, or Gmail send was used.

## Verification record (16 December 2026)

- WSL worker installation and systemd-supervised preflight: passed. ARM64, worker files, inaccessible Windows/home files, disabled Windows mounts/interop, per-task network checks, and Chromium sandbox all reported ready.
- Backend Ruff lint/format: passed. Backend suite: **172 passed, 2 skipped**. The skipped tests are the unrelated Gmail PostgreSQL concurrency tests because `ASTER_TEST_POSTGRES_URL` is not exported in this verification process; no test database was touched.
- Flutter formatting and static analysis: passed. Flutter suite: **25 passed**. Production Web build: passed with local public Supabase client configuration loaded into an ignored temporary build-define file; its contents were not printed or committed.
- The FastAPI health endpoint returned `ok` with Gemini mode `live`. The production Web build returned HTTP 200, and the configured Flutter origin passed a CORS preflight. The backend reported `public_browser: disabled`; no authenticated command or public website was used.
- Windows ARM64 Flutter desktop and Android builds were outside this web-first check. Previous requirements and environment blockers remain in [cross-platform status](CROSS_PLATFORM.md).

## Firewall policy review (16 December 2026)

- Read-only WSL checks found one installed distro, Ubuntu on WSL2, and returned `aarch64`. Its dedicated runtime reports Python 3.14.4 and Playwright 1.66.0. The prior systemd worker isolation preflight remains the source for Chromium sandbox and namespace results.
- Microsoft documents Hyper-V firewall settings as scoped by VM creator ID. The WSL creator ID is shared by WSL distributions, so Windows exposes no per-distro scope for this policy. See [Microsoft's Hyper-V firewall documentation](https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/hyper-v-firewall).
- Review found that the earlier script disabled host-policy merging and could remove reserved-name rules without proving ownership. The revised script preserves host-policy merging, refuses if it is already disabled, lists WSL distros, requires typing `APPLY`, validates standard WSL Core inbound rules, rejects other unreviewed inbound/outbound allow rules, and records rule ownership plus the exact adapter scope in a versioned backup. Rollback verifies rule ownership and restored settings before deleting the backup.
- The script parses successfully in PowerShell. Backend Ruff checks and the complete backend suite passed, with two PostgreSQL-only Gmail concurrency tests skipped because the separate test database URL was not exported. Flutter formatting and analysis passed, all 25 Flutter tests passed, and the production Web build succeeded.
- No firewall change has been applied. The live Hyper-V configuration and rollback have not been exercised. Ordinary Windows network interfaces and firewall defaults are outside the script's scope. WSL networking and host-to-WSL localhost forwarding are affected by design, so WSL-dependent tools may need adjustment.

## Authorized policy check (16 December 2026)

- The active Hyper-V firewall is enabled, but its default outbound action is still `Allow`; guest-host loopback is still enabled. Neither Aster gateway rule nor the Aster rollback backup exists. Public browsing remains disabled.
- The intended policy did not take effect. The earlier preflight would reject the four enabled inbound rules because it did not recognize the standard `WslCore` rules for ICMPv4, ICMPv6, and IPv4/IPv6 mDNS. The revised script validates and preserves exactly those signatures while continuing to reject any unreviewed inbound allow rule.
- The revised PowerShell script and generated FastAPI preflight parse successfully. A live read-only classifier accepted the four WSL Core rules and rejected a modified signature. The revised firewall-specific tests and full backend suite passed. The Windows policy has not been applied, and no public-site request has been made.

## Files

- `backend/browser_worker/`: root-owned WSL namespace supervisor, read-only Playwright worker, and isolated HTTPS relay.
- `backend/src/aster_backend/browser_isolation.py`: fail-closed Windows firewall and WSL worker preflight.
- `backend/src/aster_backend/public_browser_security.py`: destination, DNS, TLS tunnel, byte, time, and peer policy.
- `backend/src/aster_backend/public_browser.py`: browser tool loop and WSL process/session manager.
- `scripts/install_wsl_browser_worker.ps1`: local ARM64 worker provisioning; no Windows firewall changes.
- `scripts/configure_wsl_browser_firewall.ps1`: separate administrator-only host policy with backup and rollback.
