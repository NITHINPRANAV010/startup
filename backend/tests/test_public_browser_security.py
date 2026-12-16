from __future__ import annotations

import asyncio
import ipaddress

import pytest

from aster_backend.public_browser_security import (
    BrowserNetworkPolicyError,
    authorize_proxy_target,
    safe_source_url,
    validate_public_addresses,
    validate_public_url,
)


def test_accepts_only_reviewed_https_paths_and_strips_source_query():
    url = validate_public_url("https://docs.python.org/3.15/library/asyncio.html")
    assert url == "https://docs.python.org/3.15/library/asyncio.html"
    assert safe_source_url(url + "?q=private-search#fragment") == url


@pytest.mark.parametrize(
    "url",
    [
        "http://docs.python.org/3.15/",
        "https://docs.python.org:444/3.15/",
        "https://user:secret@docs.python.org/3.15/",
        "https://127.0.0.1/3.15/",
        "https://169.254.169.254/latest/meta-data/",
        "https://localhost/3.15/",
        "https://example.com/3.15/",
        "https://docs.python.org/dev/",
        "https://docs.python.org/release/",
        "https://docs.python.org/3.10/library/",
        "https://docs.python.org/3.15/%2e%2e/dev/",
        "file:///etc/passwd",
    ],
)
def test_blocks_unreviewed_url(url: str):
    with pytest.raises(BrowserNetworkPolicyError):
        validate_public_url(url)


@pytest.mark.parametrize(
    "addresses",
    [
        ["127.0.0.1"],
        ["10.0.0.1"],
        ["172.16.1.1"],
        ["192.168.1.1"],
        ["169.254.169.254"],
        ["224.0.0.1"],
        ["::1"],
        ["fe80::1"],
        ["fc00::1"],
        ["::ffff:127.0.0.1"],
        ["93.184.216.34", "10.0.0.1"],
    ],
)
def test_rejects_private_reserved_or_mixed_dns_answers(addresses: list[str]):
    with pytest.raises(BrowserNetworkPolicyError):
        validate_public_addresses(addresses)


def test_accepts_and_pins_public_dns_answer():
    assert validate_public_addresses(["93.184.216.34", "93.184.216.34"]) == ("93.184.216.34",)


def test_proxy_target_resolution_is_allowlisted_and_pinned():
    async def resolver(host: str, port: int):
        assert host == "docs.python.org"
        assert port == 443
        return ["93.184.216.34"]

    target = asyncio.run(authorize_proxy_target("DOCS.PYTHON.ORG.", 443, resolver=resolver))
    assert target.hostname == "docs.python.org"
    assert target.address == "93.184.216.34"


def test_rejects_mixed_dns_answer_before_connecting():
    async def resolver(_host: str, _port: int):
        return ["93.184.216.34", "10.1.2.3"]

    with pytest.raises(BrowserNetworkPolicyError):
        asyncio.run(authorize_proxy_target("docs.python.org", 443, resolver=resolver))


def test_policy_constants_are_specific_and_public():
    assert ipaddress.ip_address("198.18.0.1").is_private
    assert validate_public_url("https://docs.python.org/3.14/").startswith("https://")
