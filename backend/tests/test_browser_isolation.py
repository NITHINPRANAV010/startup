from __future__ import annotations

import pytest

from aster_backend.browser_isolation import _systemd_properties, wsl_service_command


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
