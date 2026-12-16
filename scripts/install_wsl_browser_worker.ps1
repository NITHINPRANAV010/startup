param(
  [string]$Distro = 'Ubuntu',
  [string]$RepositoryRoot = 'C:\Agentic-ai'
)

$ErrorActionPreference = 'Stop'
$workerRoot = Join-Path $RepositoryRoot 'backend\browser_worker'
$names = @('launcher.py', 'relay.py', 'worker.py')
foreach ($name in $names) {
  if (-not (Test-Path -LiteralPath (Join-Path $workerRoot $name) -PathType Leaf)) {
    throw "Required worker source is missing: $name"
  }
}

$architecture = & wsl.exe -d $Distro -u root -- /usr/bin/uname -m
if ($LASTEXITCODE -ne 0 -or $architecture.Trim() -ne 'aarch64') {
  throw 'The selected WSL distribution is not ARM64 (aarch64).'
}
$version = & wsl.exe -d $Distro -u root -- /opt/aster-browser/venv/bin/python -c "import importlib.metadata; print(importlib.metadata.version('playwright'))"
if ($LASTEXITCODE -ne 0 -or $version.Trim() -ne '1.66.0') {
  throw 'The isolated worker requires the verified Playwright 1.66.0 WSL installation.'
}

& wsl.exe -d $Distro -u root -- /usr/bin/mkdir -p /opt/aster-browser
if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the root-owned WSL worker directory.' }
foreach ($name in $names) {
  $sourcePath = Join-Path $workerRoot $name
  $encoded = [Convert]::ToBase64String([IO.File]::ReadAllBytes($sourcePath))
  $encoded | & wsl.exe -d $Distro -u root -- /bin/sh -c "base64 --decode > '/opt/aster-browser/$name'"
  if ($LASTEXITCODE -ne 0) { throw "Could not transfer the reviewed worker source file $name into WSL." }
}

& wsl.exe -d $Distro -u root -- /usr/bin/bash -lc 'id aster-browser >/dev/null 2>&1 || useradd --system --home-dir /var/lib/aster-browser --shell /usr/sbin/nologin aster-browser; install -d -o root -g root -m 0755 /opt/aster-browser /opt/aster-browser/browsers; install -d -o root -g root -m 0711 /var/lib/aster-browser /run/aster-browser; install -d -o root -g root -m 0755 /run/netns; chown root:root /opt/aster-browser/*.py; chmod 0644 /opt/aster-browser/*.py'
if ($LASTEXITCODE -ne 0) { throw 'Could not set root ownership and worker permissions in WSL.' }

$unit = 'aster-browser-install-health-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
$serviceArguments = @(
  '/usr/bin/systemd-run', '--quiet', '--wait', '--pipe', '--collect',
  "--unit=$unit", '--service-type=exec',
  '--property=RuntimeMaxSec=45s', '--property=TimeoutStopSec=5s',
  '--property=MemoryMax=1G', '--property=TasksMax=256',
  '--property=LimitNOFILE=128', '--property=CPUQuota=150%',
  '--property=ProtectSystem=strict', '--property=ProtectHome=yes',
  '--property=PrivateTmp=yes', '--property=PrivateDevices=yes',
  '--property=NoNewPrivileges=yes', '--property=ProtectKernelTunables=yes',
  '--property=ProtectKernelModules=yes', '--property=ProtectControlGroups=yes',
  '--property=ProtectProc=invisible',
  '--property=CapabilityBoundingSet=CAP_NET_ADMIN CAP_SYS_ADMIN CAP_SETUID CAP_SETGID',
  '--property=RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK',
  '--property=ReadWritePaths=/run/netns /run/aster-browser /var/lib/aster-browser',
  '--property=InaccessiblePaths=/mnt /home /root -/run/secrets',
  '/usr/bin/python3', '/opt/aster-browser/launcher.py', '--health'
)
$quotedServiceArguments = $serviceArguments | ForEach-Object {
  "'" + $_.Replace("'", "'\''") + "'"
}
$serviceCommand = $quotedServiceArguments -join ' '
$healthCommand = '/usr/bin/install -d -o root -g root -m 0711 /run/aster-browser /var/lib/aster-browser && ' +
  '/usr/bin/install -d -o root -g root -m 0755 /run/netns && exec ' + $serviceCommand
$checks = & wsl.exe -d $Distro -u root -- /bin/sh -c $healthCommand
if ($LASTEXITCODE -ne 0) {
  Write-Output $checks
  throw 'Worker preflight failed. Public browsing remains disabled. Inspect the non-secret WSL health output before continuing.'
}
Write-Output $checks
Write-Output 'WSL browser worker source is installed. This step did not change Windows firewall policy or open a public website.'
