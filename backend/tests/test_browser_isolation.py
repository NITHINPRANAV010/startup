from __future__ import annotations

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
    assert "host_policy_merge_disabled" not in captured["script"]
    assert "WslCore-Allow-Inbound-$($signature.Id)" in captured["script"]
    assert "mDNS-IPv4" in captured["script"]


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
