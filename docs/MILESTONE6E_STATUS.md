# Milestone 6E — Isolated public read-only browsing

**Status: the WSL isolation checks and applied Windows policy have now passed read-only verification. Public website access remains disabled because the normal FastAPI process cannot read the protected Windows firewall CIM provider, so it cannot independently revalidate the policy at runtime.** The existing controlled fixture remains available under its separate development setting.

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

## Firewall inspection and validator correction

The administrator-approved policy is already active. Read-only inspection found one WSL2 distribution, Ubuntu. Hyper-V policy is enabled with inbound and outbound defaults set to `Block`, guest-host loopback disabled, and host-policy merging enabled. The Aster Hyper-V exception allows only outbound TCP to `172.18.16.1:31337`. The Aster Windows inbound rule allows TCP local port `31337` only on `vEthernet (WSL (Hyper-V firewall))`, local address `172.18.16.1`, remote subnet `172.18.16.0/20`, with edge traversal blocked. Four exact WSL Core ICMP/mDNS inbound rules remain present. Unrelated ScreenXpert, MyASUS, ASUS GlideX and StoryCube rules were inspected and left untouched.

Windows reports the host rule's remote subnet as `172.18.16.0/255.255.240.0`, while the saved Aster backup uses CIDR `172.18.16.0/20`. This equivalent notation caused the script's exact validator to reject the rule after `APPLY`. The rule is in the local `PersistentStore`, and Windows reported no rule owner. The version-2 Aster backup records `CreatedHostRule=true` and `CreatedHyperVRule=true`, the exact adapter scope, and the original Hyper-V settings. This is evidence that the prior Aster setup created the existing rules. The policy was not changed by the failed rerun.

The script and FastAPI preflight now compare canonical IPv4 address/netmask notation without loosening any scope. The rollback decoder also handles the numeric values emitted by the existing backup, and cleanup verifies a rule still matches the exact Aster policy before removing it. No rollback was run and the backup remains intact. A second preflight defect was fixed: the PowerShell firewall provider serializes its `Enabled` enum numerically, so the backend now emits an explicit JSON boolean.

The corrected script can be re-run idempotently from an ordinary PowerShell window using the exact administrator command below. It opens elevated PowerShell, lists the WSL distributions, and asks for `APPLY`. Since the policy is already in the expected state, no new rule should be created and unrelated rules are not changed:

```powershell
Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\Agentic-ai\scripts\configure_wsl_browser_firewall.ps1'
```

Do not rerun the script solely to resolve the earlier validator message. The active rules already match the backup scope. Do not roll back, since the saved settings restore WSL outbound `Allow`. Keep `ENABLE_PUBLIC_BROWSER` unset or false. The read-only checks pass when run elevated, including the WSL worker probes, but the normal developer token cannot access the firewall CIM provider and fails to discover the WSL adapter. Running the entire FastAPI application elevated would resolve this immediate query failure but unnecessarily gives the authenticated application administrator privileges. Public browsing must remain disabled until a narrowly scoped privileged read-only verifier is designed, or another least-privilege supported mechanism is established. Do not set the public browsing flag or expose credentials in Flutter.

## Remaining acceptance work

1. Resolve least-privilege runtime firewall verification. Do not run the full FastAPI backend as Administrator just to make this check pass.
2. After the normal backend can independently verify firewall policy and worker health, start FastAPI and Flutter, sign in manually, and verify no browser task starts if a firewall or worker check drifts.
3. Only then run a live, read-only command on `docs.python.org`. Verify actual navigation/action events and streamed screenshots arrive in Flutter during execution, then verify the returned quote and source link against the observed page.
4. Verify pause, resume, stop and cancellation during a live operation. Confirm profiles, namespaces, veth links and nftables task tables are removed afterwards.
5. Complete full backend and Flutter regressions, lint/analysis and production Web build after that gate, then review the final diff and secrets before merging the branch.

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

## Post-application verification (16 December 2026)

- Elevated read-only inspection confirmed the policy described above, the Aster backup ownership flags, and the unchanged unrelated Windows application rules. No firewall changes were made during this investigation.
- PowerShell canonicalized the saved WSL subnet from `/20` CIDR to `/255.255.240.0` netmask. The script validator mismatch was corrected. The PowerShell preflight also needed to explicitly serialize the `Enabled` enum as a JSON boolean. Both fixes preserve exact rule validation.
- The corrected preflight returned `ready` when run elevated. WSL worker health passed all checks for ARM64, worker files, disabled Windows mounts and interop, Chromium sandbox, isolated network namespace, and host file inaccessibility.
- Connect-only probes from the ordinary WSL network namespace timed out for public IPv4 HTTPS, public TCP DNS, cloud metadata, and the Windows backend port. Public IPv6 had no reachable route. The existing OS-level block therefore remains in effect. No web request or public website navigation occurred.
- The ordinary FastAPI developer token cannot query `Get-NetIPAddress` or the Hyper-V firewall CIM provider. It consequently returns `wsl_network_unavailable` and cannot independently enforce its runtime firewall gate. The full backend was not started elevated and `ENABLE_PUBLIC_BROWSER` remains unset/false. This is the remaining blocker for the live browser workflow.
- The preexisting saved Hyper-V settings would restore outbound `Allow` if rollback were run. Do not invoke rollback while public-browser isolation is required. The corrected script now decodes those saved values for future rollback accuracy, but rollback was not exercised.

## Files

- `backend/browser_worker/`: root-owned WSL namespace supervisor, read-only Playwright worker, and isolated HTTPS relay.
- `backend/src/aster_backend/browser_isolation.py`: fail-closed Windows firewall and WSL worker preflight.
- `backend/src/aster_backend/public_browser_security.py`: destination, DNS, TLS tunnel, byte, time, and peer policy.
- `backend/src/aster_backend/public_browser.py`: browser tool loop and WSL process/session manager.
- `scripts/install_wsl_browser_worker.ps1`: local ARM64 worker provisioning; no Windows firewall changes.
- `scripts/configure_wsl_browser_firewall.ps1`: separate administrator-only host policy with backup and rollback.
