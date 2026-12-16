"""Fail-closed Windows/WSL isolation checks for public read-only browsing."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import shlex
import subprocess
import uuid
from dataclasses import dataclass

from aster_backend.public_browser_security import SecureConnectProxy

WSL_CREATOR_ID = "{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}"
GATEWAY_PORT = 31337
DEFAULT_WSL_DISTRO = "Ubuntu"


@dataclass(frozen=True)
class WslNetworkInfo:
    adapter_alias: str
    host_ip: str
    network_cidr: str


@dataclass(frozen=True)
class PublicBrowserPreflight:
    status: str
    network: WslNetworkInfo | None = None
    proxy: SecureConnectProxy | None = None


def _clean_host_environment() -> dict[str, str]:
    """Do not forward backend credentials or Windows variables into WSL/PowerShell."""
    system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    system32 = os.path.join(system_root, "System32")
    return {
        "SYSTEMROOT": system_root,
        "WINDIR": system_root,
        "PATH": system32,
        "WSLENV": "",
    }


def _powershell_json(script: str, *, timeout: float = 8) -> dict | None:
    if os.name != "nt":
        return None
    try:
        result = subprocess.run(
            [
                os.path.join(
                    os.environ.get("SYSTEMROOT", r"C:\Windows"),
                    "System32",
                    "WindowsPowerShell",
                    "v1.0",
                    "powershell.exe",
                ),
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
            env=_clean_host_environment(),
        )
        value = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def discover_wsl_network() -> WslNetworkInfo | None:
    script = r"""
$ErrorActionPreference = 'Stop'
$entry = Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object {
    $_.InterfaceAlias -like 'vEthernet (*WSL*' -and
    $_.IPAddress -notlike '169.254.*'
  } |
  Select-Object -First 1 InterfaceAlias,IPAddress,PrefixLength
if ($null -eq $entry) { exit 4 }
[pscustomobject]@{
  adapter_alias=$entry.InterfaceAlias
  host_ip=$entry.IPAddress
  prefix=$entry.PrefixLength
} |
  ConvertTo-Json -Compress
"""
    value = _powershell_json(script)
    if not value:
        return None
    try:
        host = ipaddress.ip_address(value["host_ip"])
        prefix = int(value["prefix"])
        if host.version != 4 or not host.is_private or not 0 <= prefix <= 32:
            return None
        network = ipaddress.ip_network(f"{host}/{prefix}", strict=False)
        alias = str(value["adapter_alias"])
    except (KeyError, TypeError, ValueError):
        return None
    return WslNetworkInfo(alias, str(host), str(network))


def _windows_firewall_network_address(network_cidr: str) -> str | None:
    """Return the address form emitted by Windows Firewall for an IPv4 subnet."""
    try:
        network = ipaddress.ip_network(network_cidr, strict=True)
    except ValueError:
        return None
    if network.version != 4:
        return None
    return f"{network.network_address}/{network.netmask}"


def verify_windows_firewall(network: WslNetworkInfo) -> bool:
    windows_network = _windows_firewall_network_address(network.network_cidr)
    if windows_network is None:
        return False
    script = rf"""
$ErrorActionPreference = 'Stop'
$creator = '{WSL_CREATOR_ID}'
$port = '{GATEWAY_PORT}'
$setting = Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $creator
$hyperRule = Get-NetFirewallHyperVRule -VMCreatorId $creator |
  Where-Object {{ $_.Name -eq 'AsterBrowserProxyOnly' }} | Select-Object -First 1
$otherOutboundAllows = @(Get-NetFirewallHyperVRule -VMCreatorId $creator |
  Where-Object {{ $_.Enabled -eq 'True' -and $_.Direction -eq 'Outbound' -and
    $_.Action -eq 'Allow' -and $_.Name -ne 'AsterBrowserProxyOnly' }})
function Test-WslCoreInboundRule($rule) {{
  if ($null -eq $rule) {{ return $false }}
  $guid = $creator.Trim('{{}}').ToLowerInvariant()
  $signatures = @(
    [pscustomobject]@{{
      Id='ICMPv4'
      Display='WslCore Inbound ICMPv4 Default Allow Rule'
      Protocol='ICMPv4'
      Ports=@('3','11')
      Address='Any'
    }},
    [pscustomobject]@{{
      Id='ICMPv6'
      Display='WslCore Inbound ICMPv6 Default Allow Rule'
      Protocol='ICMPv6'
      Ports=@('1','3','135','136')
      Address='Any'
    }},
    [pscustomobject]@{{
      Id='mDNS-IPv4'
      Display='WslCore Inbound IPv4 mDNS Default Allow Rule'
      Protocol='UDP'
      Ports=@('5353')
      Address='224.0.0.251'
    }},
    [pscustomobject]@{{
      Id='mDNS-IPv6'
      Display='WslCore Inbound IPv6 mDNS Default Allow Rule'
      Protocol='UDP'
      Ports=@('5353')
      Address='ff02::fb'
    }}
  )
  foreach ($signature in $signatures) {{
    $expectedName = "WslCore-Allow-Inbound-$($signature.Id)-1-$guid"
    if ($rule.Name -ne $expectedName) {{ continue }}
    $localPorts = @($rule.LocalPorts | ForEach-Object {{ "$($_)" }} | Sort-Object)
    $expectedPorts = @($signature.Ports | Sort-Object)
    $localAddresses = @($rule.LocalAddresses | ForEach-Object {{ "$($_)" }})
    $remotePorts = @($rule.RemotePorts | ForEach-Object {{ "$($_)" }})
    $remoteAddresses = @($rule.RemoteAddresses | ForEach-Object {{ "$($_)" }})
    return ($rule.DisplayName -eq $signature.Display -and $rule.Enabled -eq 'True' -and
      $rule.Direction -eq 'Inbound' -and $rule.Action -eq 'Allow' -and
      $rule.Protocol -eq $signature.Protocol -and $rule.Profiles -eq 'Any' -and
      ($localPorts -join ',') -eq ($expectedPorts -join ',') -and
      $localAddresses.Count -eq 1 -and $localAddresses[0] -eq $signature.Address -and
      $remotePorts.Count -eq 1 -and $remotePorts[0] -eq 'Any' -and
      $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq 'Any')
  }}
  return $false
}}
$unreviewedInboundAllows = @(Get-NetFirewallHyperVRule -VMCreatorId $creator |
  Where-Object {{ $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and
    $_.Action -eq 'Allow' -and -not (Test-WslCoreInboundRule $_) }})
$hostRule = Get-NetFirewallRule -PolicyStore ActiveStore `
  -Name 'AsterBrowserEgressGateway' -ErrorAction SilentlyContinue
$hyperRuleOk = $false
if ($null -ne $hyperRule) {{
  $remotePorts = @($hyperRule.RemotePorts | ForEach-Object {{ "$($_)" }})
  $remoteAddresses = @($hyperRule.RemoteAddresses | ForEach-Object {{ "$($_)" }})
  $hyperRuleOk = $hyperRule.Enabled -eq 'True' -and $hyperRule.Direction -eq 'Outbound' -and
    $hyperRule.Action -eq 'Allow' -and $hyperRule.Protocol -eq 'TCP' -and
    $remotePorts.Count -eq 1 -and $remotePorts[0] -eq $port -and
    $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq '{network.host_ip}'
}}
$hostRuleOk = $false
if ($null -ne $hostRule) {{
  $portFilter = $hostRule | Get-NetFirewallPortFilter
  $addressFilter = $hostRule | Get-NetFirewallAddressFilter
  $interfaceFilter = $hostRule | Get-NetFirewallInterfaceFilter
  $localAddresses = @($addressFilter.LocalAddress | ForEach-Object {{ "$($_)" }})
  $remoteAddresses = @($addressFilter.RemoteAddress | ForEach-Object {{ "$($_)" }})
  $localPorts = @($portFilter.LocalPort | ForEach-Object {{ "$($_)" }})
  $interfaces = @(
    $hostRule | Get-NetFirewallInterfaceFilter |
      ForEach-Object {{ "$($_.InterfaceAlias)" }}
  )
  $hostRuleOk = $hostRule.Enabled -eq 'True' -and $hostRule.Direction -eq 'Inbound' -and
    $hostRule.Action -eq 'Allow' -and $portFilter.Protocol -eq 'TCP' -and
    $localPorts.Count -eq 1 -and $localPorts[0] -eq $port -and
    $localAddresses.Count -eq 1 -and $localAddresses[0] -eq '{network.host_ip}' -and
    $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq '{windows_network}' -and
    $interfaces.Count -eq 1 -and $interfaces[0] -eq '{network.adapter_alias}'
}}
[pscustomobject]@{{
  enabled=($setting.Enabled -eq 'True')
  outbound_blocked=($setting.DefaultOutboundAction -eq 'Block')
  inbound_blocked=($setting.DefaultInboundAction -eq 'Block')
  host_policy_merge_enabled=($setting.AllowHostPolicyMerge -eq $true)
  no_other_outbound_allow=($otherOutboundAllows.Count -eq 0)
  no_unreviewed_inbound_allow=($unreviewedInboundAllows.Count -eq 0)
  loopback_disabled=(-not $setting.LoopbackEnabled)
  outbound_proxy_rule=$hyperRuleOk
  inbound_proxy_rule=$hostRuleOk
}} | ConvertTo-Json -Compress
"""
    value = _powershell_json(script)
    return bool(
        value
        and value.get("enabled") is True
        and value.get("outbound_blocked") is True
        and value.get("inbound_blocked") is True
        and value.get("host_policy_merge_enabled") is True
        and value.get("no_other_outbound_allow") is True
        and value.get("no_unreviewed_inbound_allow") is True
        and value.get("loopback_disabled") is True
        and value.get("outbound_proxy_rule") is True
        and value.get("inbound_proxy_rule") is True
    )


def _systemd_properties() -> list[str]:
    values = (
        "RuntimeMaxSec=45s",
        "TimeoutStopSec=5s",
        "MemoryMax=1G",
        # Chromium creates more threads than 64 even for a blank tab. Keep a
        # finite ceiling while leaving room for the browser's renderer/GPU helpers.
        "TasksMax=256",
        "LimitNOFILE=128",
        "CPUQuota=150%",
        "ProtectSystem=strict",
        "ProtectHome=yes",
        "PrivateTmp=yes",
        "PrivateDevices=yes",
        "NoNewPrivileges=yes",
        "ProtectKernelTunables=yes",
        "ProtectKernelModules=yes",
        "ProtectControlGroups=yes",
        "ProtectProc=invisible",
        "CapabilityBoundingSet=CAP_NET_ADMIN CAP_SYS_ADMIN CAP_SETUID CAP_SETGID",
        "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
        "ReadWritePaths=/run/netns /run/aster-browser /var/lib/aster-browser",
        "InaccessiblePaths=/mnt /home /root -/run/secrets",
    )
    return [argument for value in values for argument in ("--property", value)]


def wsl_service_command(distro: str, service_arguments: list[str]) -> list[str]:
    """Create volatile service directories inside the same WSL session as systemd-run."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", distro):
        raise ValueError("public_browser_distro_name_invalid")
    command = " && ".join(
        (
            "/usr/bin/install -d -o root -g root -m 0711 /run/aster-browser /var/lib/aster-browser",
            "/usr/bin/install -d -o root -g root -m 0755 /run/netns",
            "exec " + shlex.join(service_arguments),
        )
    )
    return ["wsl.exe", "-d", distro, "-u", "root", "--", "/bin/sh", "-c", command]


def verify_wsl_worker(distro: str = DEFAULT_WSL_DISTRO) -> bool:
    if os.name != "nt":
        return False
    unit = f"aster-browser-health-{uuid.uuid4().hex[:12]}"
    environment = _clean_host_environment()
    service_arguments = [
        "/usr/bin/systemd-run",
        "--quiet",
        "--wait",
        "--pipe",
        "--collect",
        f"--unit={unit}",
        "--service-type=exec",
        *_systemd_properties(),
        "/usr/bin/python3",
        "/opt/aster-browser/launcher.py",
        "--health",
    ]
    try:
        result = subprocess.run(
            wsl_service_command(distro, service_arguments),
            capture_output=True,
            text=True,
            timeout=50,
            check=True,
            env=environment,
        )
        value = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return False
    if not isinstance(value, dict):
        return False
    checks = value.get("checks", {})
    return (
        value.get("status") == "ready"
        and isinstance(checks, dict)
        and bool(checks)
        and all(checks.values())
    )


def prepare_public_browser(
    *,
    app_env: str,
    enabled: bool,
    distro: str = DEFAULT_WSL_DISTRO,
    port: int = GATEWAY_PORT,
) -> PublicBrowserPreflight:
    if not enabled:
        return PublicBrowserPreflight("disabled")
    if app_env != "development":
        return PublicBrowserPreflight("development_only")
    network = discover_wsl_network()
    if network is None:
        return PublicBrowserPreflight("wsl_network_unavailable")
    if not verify_windows_firewall(network):
        return PublicBrowserPreflight("windows_firewall_unverified", network)
    if not verify_wsl_worker(distro):
        return PublicBrowserPreflight("wsl_worker_unverified", network)
    proxy = SecureConnectProxy(
        network.host_ip,
        port,
        allowed_peer_networks=(network.network_cidr,),
    )
    return PublicBrowserPreflight("ready", network, proxy)
