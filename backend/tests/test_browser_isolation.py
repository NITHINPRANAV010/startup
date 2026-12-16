from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from aster_backend import browser_isolation
from aster_backend.browser_isolation import (
    WslNetworkInfo,
    _systemd_properties,
    verify_windows_firewall,
    wsl_service_command,
)


def test_wsl_service_creates_volatile_directories_in_the_same_invocation():
    command = wsl_service_command("Ubuntu", ["/usr/bin/systemd-run", "--wait", "--pipe"])

    assert command[:5] == ["wsl.exe", "-d", "Ubuntu", "-u", "root"]
    shell_script = command[-1]
    assert "/run/aster-browser" in shell_script
    assert "/var/lib/aster-browser" in shell_script
    assert "/run/netns" in shell_script
    assert "exec /usr/bin/systemd-run --wait --pipe" in shell_script
    assert shell_script.index("install -d") < shell_script.index("exec /usr/bin/systemd-run")


@pytest.mark.parametrize("distro", ["Ubuntu;id", "../Ubuntu", "Ubuntu'\nwhoami", ""])
def test_wsl_service_rejects_untrusted_distribution_names(distro: str):
    with pytest.raises(ValueError, match="public_browser_distro_name_invalid"):
        wsl_service_command(distro, ["/usr/bin/systemd-run"])


def test_supervised_browser_has_bounded_resource_and_filesystem_policy():
    properties = _systemd_properties()
    values = {
        properties[index + 1]
        for index, argument in enumerate(properties[:-1])
        if argument == "--property"
    }

    assert "RuntimeMaxSec=45s" in values
    assert "MemoryMax=1G" in values
    assert "TasksMax=256" in values
    assert "CPUQuota=150%" in values
    assert "ProtectSystem=strict" in values
    assert "ProtectHome=yes" in values
    assert "NoNewPrivileges=yes" in values
    assert "InaccessiblePaths=/mnt /home /root -/run/secrets" in values


def test_firewall_preflight_preserves_host_policy_merging(monkeypatch):
    captured = {}

    def fake_powershell_json(script: str) -> dict[str, bool]:
        captured["script"] = script
        return {
            "enabled": True,
            "outbound_blocked": True,
            "inbound_blocked": True,
            "host_policy_merge_enabled": True,
            "no_other_outbound_allow": True,
            "no_unreviewed_inbound_allow": True,
            "loopback_disabled": True,
            "outbound_proxy_rule": True,
            "inbound_proxy_rule": True,
        }

    monkeypatch.setattr(browser_isolation, "_powershell_json", fake_powershell_json)
    network = WslNetworkInfo("vEthernet (WSL)", "172.30.96.1", "172.30.96.0/20")

    assert verify_windows_firewall(network)
    assert "AllowHostPolicyMerge -eq $true" in captured["script"]
    assert "enabled=($setting.Enabled -eq 'True')" in captured["script"]
    assert "172.30.96.0/255.255.240.0" in captured["script"]
    assert "172.30.96.0/20'" not in captured["script"]
    assert "host_policy_merge_disabled" not in captured["script"]
    assert "WslCore-Allow-Inbound-$($signature.Id)" in captured["script"]
    assert "mDNS-IPv4" in captured["script"]


@pytest.mark.parametrize(
    ("cidr", "expected"),
    [
        ("172.18.16.0/20", "172.18.16.0/255.255.240.0"),
        ("192.168.4.0/24", "192.168.4.0/255.255.255.0"),
        ("10.2.3.4/32", "10.2.3.4/255.255.255.255"),
    ],
)
def test_windows_firewall_network_representation(cidr, expected):
    assert browser_isolation._windows_firewall_network_address(cidr) == expected


@pytest.mark.parametrize("cidr", ["172.18.16.0/20-extra", "2001:db8::/64", "172.18.16.1/20"])
def test_windows_firewall_network_representation_rejects_invalid_scopes(cidr):
    assert browser_isolation._windows_firewall_network_address(cidr) is None


def test_firewall_preflight_fails_if_host_policy_merging_is_disabled(monkeypatch):
    monkeypatch.setattr(
        browser_isolation,
        "_powershell_json",
        lambda _: {
            "enabled": True,
            "outbound_blocked": True,
            "inbound_blocked": True,
            "host_policy_merge_enabled": False,
            "no_other_outbound_allow": True,
            "no_unreviewed_inbound_allow": True,
            "loopback_disabled": True,
            "outbound_proxy_rule": True,
            "inbound_proxy_rule": True,
        },
    )
    network = WslNetworkInfo("vEthernet (WSL)", "172.30.96.1", "172.30.96.0/20")

    assert not verify_windows_firewall(network)


@pytest.mark.parametrize("allow_field", ["no_other_outbound_allow", "no_unreviewed_inbound_allow"])
def test_firewall_preflight_fails_if_unreviewed_allow_rules_exist(monkeypatch, allow_field):
    result = {
        "enabled": True,
        "outbound_blocked": True,
        "inbound_blocked": True,
        "host_policy_merge_enabled": True,
        "no_other_outbound_allow": True,
        "no_unreviewed_inbound_allow": True,
        "loopback_disabled": True,
        "outbound_proxy_rule": True,
        "inbound_proxy_rule": True,
    }
    result[allow_field] = False
    monkeypatch.setattr(browser_isolation, "_powershell_json", lambda _: result)
    network = WslNetworkInfo("vEthernet (WSL)", "172.30.96.1", "172.30.96.0/20")

    assert not verify_windows_firewall(network)


def test_firewall_script_requires_confirmation_and_tracks_rule_ownership():
    repo_root = Path(__file__).resolve().parents[2]
    script = (repo_root / "scripts" / "configure_wsl_browser_firewall.ps1").read_text()

    assert "Type APPLY to continue" in script
    assert "CreatedHyperVRule = $true" in script
    assert "CreatedHostRule = $true" in script
    assert "Test-WslCoreInboundRule" in script
    assert "WslCore-Allow-Inbound-$($signature.Id)" in script
    assert "ICMPv4" in script
    assert "No firewall policy was changed." in script
    assert "-AllowHostPolicyMerge False" not in script
    assert "ConvertTo-NetworkFilterAddress $network" in script
    assert "ConvertTo-BackupSettingValue" in script
    assert "-RemoteAddress $adapter.Network" in script
    assert "$remoteAddresses[0] -eq $Adapter.NetworkFilterAddress" in script
    assert "The host rule changed during application, so it was preserved." in script


@pytest.mark.skipif(os.name != "nt", reason="the firewall helper requires Windows PowerShell")
def test_firewall_backup_decoder_restores_saved_numeric_enum_values():
    powershell = shutil.which("powershell.exe")
    if powershell is None:
        pytest.skip("Windows PowerShell is not installed")
    repo_root = Path(__file__).resolve().parents[2]
    script_path = str(repo_root / "scripts" / "configure_wsl_browser_firewall.ps1")
    escaped_path = script_path.replace("'", "''")
    command = rf"""
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile('{escaped_path}',[ref]$tokens,[ref]$errors)
if ($errors.Count -gt 0) {{ throw 'PowerShell parser reported errors.' }}
$names=@('ConvertTo-NetworkFilterAddress','ConvertTo-BackupSettingValue')
foreach($name in $names) {{
  $predicate={{param($item)
    $item -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
      $item.Name -eq $name
  }}
  $node=$ast.Find($predicate,$true)
  if ($null -eq $node) {{ throw "Missing helper $name" }}
  Invoke-Expression $node.Extent.Text
}}
Add-Type -TypeDefinition 'public enum AsterTestAction {{ NotConfigured=0, Allow=2, Block=4 }}'
[pscustomobject]@{{
  network=(ConvertTo-NetworkFilterAddress '172.18.16.0/20')
  enabled=(ConvertTo-BackupSettingValue 1 ([bool]))
  inbound=(ConvertTo-BackupSettingValue 4 ([AsterTestAction]))
  outbound=(ConvertTo-BackupSettingValue 2 ([AsterTestAction]))
  merge=(ConvertTo-BackupSettingValue 1 ([bool]))
}} | ConvertTo-Json -Compress
"""
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    decoded = json.loads(result.stdout)
    assert decoded == {
        "network": "172.18.16.0/255.255.240.0",
        "enabled": "True",
        "inbound": "Block",
        "outbound": "Allow",
        "merge": "True",
    }
