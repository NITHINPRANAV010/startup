"""Narrow local relay from the browser namespace to the Windows policy gateway."""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import re
from contextlib import suppress

MAX_HEADER = 8192
MAX_CONNECTIONS = 12
MAX_BYTES_PER_TUNNEL = 24 * 1024 * 1024
MAX_TUNNEL_SECONDS = 110
GATEWAY_PORT = 31337
ALLOWED_HOSTS = {"docs.python.org"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", required=True)
    parser.add_argument("--peer", required=True)
    parser.add_argument("--upstream", required=True)
    args = parser.parse_args()
    for value in (args.bind, args.peer, args.upstream):
        ipaddress.ip_address(value)
    return args


async def tunnel(client_reader, client_writer, upstream_reader, upstream_writer):
    total = 0

    async def copy(reader, writer):
        nonlocal total
        while True:
            data = await asyncio.wait_for(reader.read(65536), timeout=15)
            if not data:
                return
            total += len(data)
            if total > MAX_BYTES_PER_TUNNEL:
                return
            writer.write(data)
            await writer.drain()

    tasks = {
        asyncio.create_task(copy(client_reader, upstream_writer)),
        asyncio.create_task(copy(upstream_reader, client_writer)),
    }
    try:
        _done, pending = await asyncio.wait(
            tasks, timeout=MAX_TUNNEL_SECONDS, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def main() -> None:
    args = parse_args()
    peer = ipaddress.ip_address(args.peer)
    upstream = ipaddress.ip_address(args.upstream)
    semaphore = asyncio.Semaphore(MAX_CONNECTIONS)

    async def handle(reader, writer):
        remote_reader = remote_writer = None
        try:
            remote_info = writer.get_extra_info("peername")
            if not remote_info or ipaddress.ip_address(remote_info[0]) != peer:
                return
            async with semaphore:
                try:
                    header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=3)
                except (TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
                    return
                if len(header) > MAX_HEADER:
                    return
                line = header.split(b"\r\n", 1)[0].decode("ascii", errors="ignore")
                match = re.fullmatch(r"CONNECT ([A-Za-z0-9.-]+):443 HTTP/1\.[01]", line)
                if not match or match.group(1).lower().rstrip(".") not in ALLOWED_HOSTS:
                    writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                    await writer.drain()
                    return
                remote_reader, remote_writer = await asyncio.wait_for(
                    asyncio.open_connection(str(upstream), GATEWAY_PORT), timeout=5
                )
                remote_writer.write(header)
                await remote_writer.drain()
                status = await asyncio.wait_for(remote_reader.readuntil(b"\r\n\r\n"), timeout=5)
                writer.write(status)
                await writer.drain()
                if not status.startswith(b"HTTP/1.1 200 "):
                    return
                await tunnel(reader, writer, remote_reader, remote_writer)
        except Exception:
            return
        finally:
            for item in (remote_writer, writer):
                if item is not None:
                    item.close()
                    with suppress(Exception):
                        await item.wait_closed()

    server = await asyncio.start_server(handle, args.bind, GATEWAY_PORT, limit=MAX_HEADER)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
