"""Network policy and HTTPS CONNECT gateway for the isolated public browser."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

DEFAULT_PUBLIC_BROWSER_HOSTS = ("docs.python.org",)
DEFAULT_PUBLIC_BROWSER_PATHS = {
    "docs.python.org": ("/3.11/", "/3.12/", "/3.13/", "/3.14/", "/3.15/"),
}
MAX_PROXY_HEADER_BYTES = 8192
MAX_PROXY_CONNECTIONS = 16
MAX_PROXY_TUNNEL_SECONDS = 120
MAX_PROXY_TUNNEL_BYTES = 32 * 1024 * 1024


class BrowserNetworkPolicyError(ValueError):
    """A public browser destination is outside the reviewed read-only policy."""


def normalize_hostname(hostname: str) -> str:
    candidate = hostname.rstrip(".").lower()
    if not candidate or any(char in candidate for char in "\\/%\x00"):
        raise BrowserNetworkPolicyError("browser_destination_invalid")
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        pass
    else:
        raise BrowserNetworkPolicyError("browser_ip_literal_blocked")
    try:
        normalized = candidate.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise BrowserNetworkPolicyError("browser_destination_invalid") from exc
    if len(normalized) > 253 or any(
        not label or len(label) > 63 or not re.fullmatch(r"[a-z0-9-]+", label)
        for label in normalized.split(".")
    ):
        raise BrowserNetworkPolicyError("browser_destination_invalid")
    return normalized


def validate_public_url(
    raw_url: str,
    *,
    allowed_hosts: Iterable[str] = DEFAULT_PUBLIC_BROWSER_HOSTS,
    allowed_paths: dict[str, tuple[str, ...]] = DEFAULT_PUBLIC_BROWSER_PATHS,
) -> str:
    """Canonicalize an HTTPS URL within the reviewed hostname and path policy."""
    try:
        parts = urlsplit(raw_url)
        host_value = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise BrowserNetworkPolicyError("browser_destination_invalid") from exc
    if (
        parts.scheme.lower() != "https"
        or host_value is None
        or parts.username is not None
        or parts.password is not None
        or port not in (None, 443)
        or parts.fragment
    ):
        raise BrowserNetworkPolicyError("browser_destination_invalid")
    host = normalize_hostname(host_value)
    hosts = {normalize_hostname(item) for item in allowed_hosts}
    if host not in hosts:
        raise BrowserNetworkPolicyError("browser_destination_not_allowed")
    path = parts.path or "/"
    if re.search(r"%(?:2f|5c|2e|00)", path, re.IGNORECASE) or "\\" in path:
        raise BrowserNetworkPolicyError("browser_path_not_allowed")
    prefixes = allowed_paths.get(host, ())
    if not any(path.startswith(prefix) for prefix in prefixes):
        raise BrowserNetworkPolicyError("browser_path_not_allowed")
    return urlunsplit(("https", host, path, parts.query, ""))


def safe_source_url(raw_url: str) -> str:
    """Return a displayable source link without query data or fragments."""
    parts = urlsplit(raw_url)
    if parts.scheme != "https" or not parts.hostname:
        raise BrowserNetworkPolicyError("browser_source_invalid")
    return urlunsplit(("https", parts.netloc, parts.path or "/", "", ""))


def validate_public_addresses(addresses: Iterable[str]) -> tuple[str, ...]:
    """Reject the complete DNS answer set if any answer is not public unicast."""
    values = tuple(dict.fromkeys(addresses))
    if not values:
        raise BrowserNetworkPolicyError("browser_dns_no_addresses")
    validated: list[str] = []
    for raw in values:
        try:
            address = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise BrowserNetworkPolicyError("browser_dns_invalid_address") from exc
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            raise BrowserNetworkPolicyError("browser_private_address_blocked")
        if (
            not address.is_global
            or address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        ):
            raise BrowserNetworkPolicyError("browser_private_address_blocked")
        validated.append(str(address))
    return tuple(validated)


async def resolve_public_addresses(host: str, port: int) -> tuple[str, ...]:
    loop = asyncio.get_running_loop()
    entries = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return validate_public_addresses(entry[4][0] for entry in entries)


@dataclass(frozen=True)
class ProxyTarget:
    hostname: str
    address: str
    port: int = 443


async def authorize_proxy_target(
    hostname: str,
    port: int,
    *,
    allowed_hosts: Iterable[str] = DEFAULT_PUBLIC_BROWSER_HOSTS,
    resolver: Callable[[str, int], Awaitable[Iterable[str]]] = resolve_public_addresses,
) -> ProxyTarget:
    host = normalize_hostname(hostname)
    if host not in {normalize_hostname(item) for item in allowed_hosts}:
        raise BrowserNetworkPolicyError("browser_destination_not_allowed")
    if port != 443:
        raise BrowserNetworkPolicyError("browser_port_not_allowed")
    addresses = validate_public_addresses(await resolver(host, port))
    return ProxyTarget(hostname=host, address=addresses[0], port=port)


class SecureConnectProxy:
    """Allow only approved HTTPS CONNECT tunnels to pinned public addresses."""

    def __init__(
        self,
        bind_host: str,
        bind_port: int,
        *,
        allowed_hosts: Iterable[str] = DEFAULT_PUBLIC_BROWSER_HOSTS,
        allowed_peer_networks: Iterable[str] = (),
        resolver: Callable[[str, int], Awaitable[Iterable[str]]] = resolve_public_addresses,
        connector: Callable[
            [str, int], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]
        ]
        | None = None,
        max_connections: int = MAX_PROXY_CONNECTIONS,
        max_tunnel_seconds: int = MAX_PROXY_TUNNEL_SECONDS,
    ) -> None:
        self.bind_host = bind_host
        self.bind_port = bind_port
        self.allowed_hosts = tuple(normalize_hostname(item) for item in allowed_hosts)
        self.allowed_peer_networks = tuple(
            ipaddress.ip_network(item, strict=False) for item in allowed_peer_networks
        )
        self.resolver = resolver
        self.connector = connector or self._connect_pinned
        self.max_tunnel_seconds = max_tunnel_seconds
        self._connections = asyncio.Semaphore(max_connections)
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> None:
        if self._server is None:
            self._server = await asyncio.start_server(
                self._handle,
                self.bind_host,
                self.bind_port,
                limit=MAX_PROXY_HEADER_BYTES,
            )

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _connect_pinned(
        self, address: str, port: int
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        parsed = ipaddress.ip_address(address)
        family = socket.AF_INET6 if parsed.version == 6 else socket.AF_INET
        return await asyncio.wait_for(
            asyncio.open_connection(str(parsed), port, family=family), timeout=5
        )

    def _peer_allowed(self, peer: object) -> bool:
        if not isinstance(peer, tuple) or not peer:
            return False
        try:
            address = ipaddress.ip_address(peer[0])
        except ValueError:
            return False
        return any(
            address.version == network.version and address in network
            for network in self.allowed_peer_networks
        )

    async def _reject(self, writer: asyncio.StreamWriter, status: int) -> None:
        reasons = {
            400: "Bad Request",
            403: "Forbidden",
            429: "Too Many Requests",
            502: "Bad Gateway",
        }
        reason = reasons[status]
        writer.write(f"HTTP/1.1 {status} {reason}\r\nConnection: close\r\n\r\n".encode())
        with suppress(Exception):
            await writer.drain()

    async def _handle(
        self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
    ) -> None:
        remote_reader: asyncio.StreamReader | None = None
        remote_writer: asyncio.StreamWriter | None = None
        try:
            if not self._peer_allowed(client_writer.get_extra_info("peername")):
                await self._reject(client_writer, 403)
                return
            async with self._connections:
                try:
                    raw_header = await asyncio.wait_for(
                        client_reader.readuntil(b"\r\n\r\n"), timeout=3
                    )
                except (
                    TimeoutError,
                    asyncio.IncompleteReadError,
                    asyncio.LimitOverrunError,
                ):
                    await self._reject(client_writer, 400)
                    return
                if len(raw_header) > MAX_PROXY_HEADER_BYTES:
                    await self._reject(client_writer, 400)
                    return
                first_line = raw_header.split(b"\r\n", 1)[0].decode("ascii", errors="ignore")
                match = re.fullmatch(
                    r"CONNECT ([A-Za-z0-9.-]+):([0-9]{1,5}) HTTP/1\.[01]", first_line
                )
                if not match:
                    await self._reject(client_writer, 403)
                    return
                try:
                    target = await authorize_proxy_target(
                        match.group(1),
                        int(match.group(2)),
                        allowed_hosts=self.allowed_hosts,
                        resolver=self.resolver,
                    )
                    remote_reader, remote_writer = await self.connector(target.address, target.port)
                except BrowserNetworkPolicyError:
                    await self._reject(client_writer, 403)
                    return
                except Exception:
                    await self._reject(client_writer, 502)
                    return
                client_writer.write(
                    b"HTTP/1.1 200 Connection Established\r\nProxy-Agent: Aster\r\n\r\n"
                )
                await client_writer.drain()
                await self._tunnel(client_reader, client_writer, remote_reader, remote_writer)
        except Exception:
            # Never log request headers, URLs, or page content from the proxy.
            return
        finally:
            for writer in (remote_writer, client_writer):
                if writer is not None:
                    writer.close()
                    with suppress(Exception):
                        await writer.wait_closed()

    async def _tunnel(
        self,
        left_reader: asyncio.StreamReader,
        left_writer: asyncio.StreamWriter,
        right_reader: asyncio.StreamReader,
        right_writer: asyncio.StreamWriter,
    ) -> None:
        transferred = 0

        async def copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            nonlocal transferred
            while True:
                data = await asyncio.wait_for(reader.read(65536), timeout=15)
                if not data:
                    return
                transferred += len(data)
                if transferred > MAX_PROXY_TUNNEL_BYTES:
                    raise ConnectionError("browser_proxy_tunnel_limit")
                writer.write(data)
                await writer.drain()

        tasks = {
            asyncio.create_task(copy(left_reader, right_writer)),
            asyncio.create_task(copy(right_reader, left_writer)),
        }
        try:
            done, pending = await asyncio.wait(
                tasks, timeout=self.max_tunnel_seconds, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
