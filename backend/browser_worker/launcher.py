"""Root-owned per-task namespace setup and supervised unprivileged worker launch."""

from __future__ import annotations

import fcntl
import ipaddress
import json
import os
import platform
import pwd
import re
import shutil
import signal
import subprocess
import sys
import threading
import uuid
from pathlib import Path

MAX_LINE_BYTES = 2 * 1024 * 1024
GATEWAY_PORT = 31337
INSTALL_ROOT = Path("/opt/aster-browser")
PROFILE_ROOT = Path("/var/lib/aster-browser")
RUN_ROOT = Path("/run/aster-browser")
NAMESPACE_ROOT = Path("/run/netns")
stopping = False


class WorkerSetupError(RuntimeError):
    pass


def emit(message: dict) -> None:
    sys.stdout.buffer.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")
    sys.stdout.buffer.flush()


def checked(command: list[str], *, input_text: str | None = None) -> str:
    try:
        result = subprocess.run(
            command,
            input=input_text,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerSetupError("browser_worker_isolation_setup_failed") from exc
    return result.stdout.strip()


def handle_signal(_signum, _frame) -> None:
    global stopping
    stopping = True


def default_gateway() -> str:
    output = checked(["ip", "-4", "route", "show", "default"])
    match = re.search(r"(?:^|\s)via\s+(\d+\.\d+\.\d+\.\d+)(?:\s|$)", output)
    if not match:
        raise WorkerSetupError("browser_worker_gateway_unavailable")
    address = ipaddress.ip_address(match.group(1))
    if (
        address.version != 4
        or not address.is_private
        or address.is_loopback
        or address.is_link_local
    ):
        raise WorkerSetupError("browser_worker_gateway_invalid")
    return str(address)


def run_namespaces() -> list[str]:
    output = checked(["ip", "netns", "list"])
    return [line.split()[0] for line in output.splitlines() if line.strip()]


def prune_stale() -> None:
    for namespace in run_namespaces():
        if namespace.startswith("aster_"):
            subprocess.run(["ip", "netns", "delete", namespace], check=False, timeout=5)
    links = checked(["ip", "-o", "link", "show"])
    for line in links.splitlines():
        match = re.match(r"\d+:\s+([^:@]+)", line)
        if match and match.group(1).startswith("astw"):
            subprocess.run(["ip", "link", "delete", match.group(1)], check=False, timeout=5)
    tables = checked(["nft", "list", "tables", "inet"])
    for line in tables.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].startswith("aster_browser_"):
            subprocess.run(["nft", "delete", "table", "inet", parts[2]], check=False, timeout=5)


def network_addresses(session_id: str) -> tuple[str, str]:
    index = int(session_id[:4], 16) & 0x7FFF
    base = int(ipaddress.IPv4Address("198.18.0.0")) + index * 4
    gateway = str(ipaddress.IPv4Address(base + 1))
    worker = str(ipaddress.IPv4Address(base + 2))
    return gateway, worker


def create_isolation(session_id: str) -> tuple[str, str, str, str, str]:
    namespace = f"aster_{session_id[:12]}"
    gateway_ip, worker_ip = network_addresses(session_id)
    host_if = f"astw{session_id[:8]}"
    peer_if = f"astx{session_id[:8]}"
    nft_table = f"aster_browser_{session_id[:12]}"
    try:
        checked(["ip", "netns", "add", namespace])
        checked(["ip", "link", "add", host_if, "type", "veth", "peer", "name", peer_if])
        checked(["ip", "addr", "add", f"{gateway_ip}/30", "dev", host_if])
        checked(["ip", "link", "set", host_if, "up"])
        checked(["ip", "link", "set", peer_if, "netns", namespace])
        checked(["ip", "-n", namespace, "addr", "add", f"{worker_ip}/30", "dev", peer_if])
        checked(["ip", "-n", namespace, "link", "set", "lo", "up"])
        checked(["ip", "-n", namespace, "link", "set", peer_if, "up"])
        checked(["ip", "-n", namespace, "route", "add", "default", "via", gateway_ip])

        worker_rules = f"""
table inet aster_guard {{
  chain input {{
    type filter hook input priority 0; policy drop;
    ct state established,related accept
  }}
  chain output {{
    type filter hook output priority 0; policy drop;
    ct state established,related accept
    ip daddr {gateway_ip} tcp dport {GATEWAY_PORT} ct state new accept
  }}
}}
"""
        checked(["ip", "netns", "exec", namespace, "nft", "-f", "-"], input_text=worker_rules)
        forward_rules = f"""
table inet {nft_table} {{
  chain block_worker_forward {{
    type filter hook forward priority -200; policy accept;
    iifname \"{host_if}\" counter drop
  }}
}}
"""
        checked(["nft", "-f", "-"], input_text=forward_rules)
        return namespace, host_if, peer_if, gateway_ip, worker_ip
    except WorkerSetupError:
        for command in (
            ["ip", "netns", "delete", namespace],
            ["ip", "link", "delete", host_if],
            ["nft", "delete", "table", "inet", nft_table],
        ):
            subprocess.run(
                command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        raise


def copy_input(source, destination) -> None:
    try:
        for line in source:
            if len(line) > MAX_LINE_BYTES or not line.endswith(b"\n"):
                continue
            destination.write(line)
            destination.flush()
    except (BrokenPipeError, OSError):
        return


def health() -> int:
    browser_path = next(
        iter((INSTALL_ROOT / "browsers").glob("chromium-*/chrome-linux-arm64/chrome")), None
    )
    config_text = Path("/etc/wsl.conf").read_text(encoding="utf-8")

    def directory_is_hidden(path: str) -> bool:
        try:
            return not os.listdir(path)
        except OSError:
            return True

    def host_file_is_hidden(path: str) -> bool:
        try:
            with open(path, "rb"):
                return False
        except OSError:
            return True

    checks = {
        "architecture": platform.machine() == "aarch64",
        "worker_files": (INSTALL_ROOT / "worker.py").is_file()
        and (INSTALL_ROOT / "relay.py").is_file()
        and browser_path is not None,
        "mounts_disabled": bool(
            re.search(r"(?ms)^\[automount\]\s+enabled\s*=\s*false", config_text)
        ),
        "interop_disabled": bool(
            re.search(r"(?ms)^\[interop\]\s+enabled\s*=\s*false", config_text)
        ),
        "host_files_inaccessible": (
            directory_is_hidden("/root")
            and directory_is_hidden("/home")
            and directory_is_hidden("/mnt")
            and host_file_is_hidden("/mnt/c/Windows/win.ini")
        ),
    }
    session_id = uuid.uuid4().hex
    namespace = f"aster_health_{os.getpid()}"
    listener = None
    try:
        namespace, host_if, peer_if, gateway_ip, worker_ip = create_isolation(session_id)
        listener = __import__("socket").socket()
        listener.settimeout(2)
        listener.bind((gateway_ip, GATEWAY_PORT))
        listener.listen(1)
        gateway_host = default_gateway()
        probe = """
import socket, sys
gateway, windows_host = sys.argv[1:3]
with socket.create_connection((gateway, 31337), timeout=.4):
    pass
targets = [
    (socket.AF_INET, gateway, 8000),
    (socket.AF_INET, gateway, 22),
    (socket.AF_INET, windows_host, 8000),
    (socket.AF_INET, "169.254.169.254", 80),
    (socket.AF_INET, "1.1.1.1", 443),
    (socket.AF_INET, "1.1.1.1", 53),
    (socket.AF_INET, "10.0.0.1", 443),
    (socket.AF_INET, "127.0.0.1", 8000),
    (socket.AF_INET6, "::1", 8000),
    (socket.AF_INET6, "fe80::1", 8000),
    (socket.AF_INET6, "2606:4700:4700::1111", 443),
]
for family, host, port in targets:
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(.35)
    try:
        sock.connect((host, port))
    except OSError:
        pass
    else:
        print("unexpected_tcp_connection", family, port, file=sys.stderr)
        sys.exit(4)
    finally:
        sock.close()
# DNS over UDP must be blocked as well. A response indicates the namespace
# firewall allowed a resolver packet to escape the only permitted TCP proxy.
dns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
dns.settimeout(.35)
try:
    try:
        dns.sendto(b"\\x00\\x01\\x01\\x00\\x00\\x01\\x00\\x00\\x00\\x00\\x00\\x00"
                   b"\\x07example\\x03com\\x00\\x00\\x01\\x00\\x01", ("1.1.1.1", 53))
    except OSError:
        pass
    else:
        try:
            dns.recvfrom(512)
        except OSError:
            pass
        else:
            print("unexpected_udp_dns_response", file=sys.stderr)
            sys.exit(4)
finally:
    dns.close()
"""
        result = subprocess.run(
            [
                "ip",
                "netns",
                "exec",
                namespace,
                "/usr/bin/python3",
                "-c",
                probe,
                gateway_ip,
                gateway_host,
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        checks["network_namespace"] = result.returncode == 0
        if result.returncode != 0:
            checks["network_probe_detail"] = (
                result.stderr.strip()[-600:]
                if result.stderr and result.stderr.strip()
                else f"exit_{result.returncode}"
            )
    except (WorkerSetupError, OSError, subprocess.SubprocessError):
        checks["network_namespace"] = False
    finally:
        if listener is not None:
            listener.close()
        for command in (
            ["ip", "netns", "delete", namespace],
            ["ip", "link", "delete", f"astw{session_id[:8]}"],
            ["nft", "delete", "table", "inet", f"aster_browser_{session_id[:12]}"],
        ):
            subprocess.run(
                command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
    browser_test = (
        "from playwright.sync_api import sync_playwright; "
        "p=sync_playwright().start(); "
        "b=p.chromium.launch(headless=True, chromium_sandbox=True); "
        "b.new_page().goto('about:blank'); b.close(); p.stop()"
    )
    try:
        subprocess.run(
            [
                "/usr/sbin/runuser",
                "-u",
                "aster-browser",
                "--",
                "/usr/bin/env",
                "HOME=/tmp",
                f"PLAYWRIGHT_BROWSERS_PATH={INSTALL_ROOT / 'browsers'}",
                str(INSTALL_ROOT / "venv/bin/python"),
                "-c",
                browser_test,
            ],
            check=True,
            timeout=20,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        checks["chromium_sandbox"] = True
    except (OSError, subprocess.SubprocessError):
        checks["chromium_sandbox"] = False
    ready = all(checks.values())
    emit({"status": "ready" if ready else "blocked", "checks": checks})
    return 0 if ready else 6


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--health":
        return health()
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    RUN_ROOT.mkdir(mode=0o711, parents=True, exist_ok=True)
    os.chmod(RUN_ROOT, 0o711)
    PROFILE_ROOT.mkdir(mode=0o711, parents=True, exist_ok=True)
    os.chmod(PROFILE_ROOT, 0o711)
    NAMESPACE_ROOT.mkdir(mode=0o755, parents=True, exist_ok=True)
    lock_fd = os.open(RUN_ROOT / "worker.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            emit({"type": "error", "code": "browser_worker_busy"})
            return 3
        raw = sys.stdin.buffer.readline(MAX_LINE_BYTES + 1)
        if len(raw) > MAX_LINE_BYTES or not raw.endswith(b"\n"):
            emit({"type": "error", "code": "browser_worker_message_invalid"})
            return 2
        try:
            config = json.loads(raw)
            session_id = uuid.UUID(config.get("session_id", "")).hex
        except (ValueError, AttributeError, json.JSONDecodeError):
            emit({"type": "error", "code": "browser_worker_message_invalid"})
            return 2
        if config.get("type") != "start":
            emit({"type": "error", "code": "browser_worker_start_required"})
            return 2
        try:
            prune_stale()
            gateway_host = default_gateway()
            namespace, host_if, peer_if, gateway_ip, worker_ip = create_isolation(session_id)
        except WorkerSetupError as exc:
            emit({"type": "error", "code": str(exc)})
            return 4

        relay_command = [
            "/usr/sbin/runuser",
            "-u",
            "aster-browser",
            "--",
            str(INSTALL_ROOT / "venv/bin/python"),
            str(INSTALL_ROOT / "relay.py"),
            "--bind",
            gateway_ip,
            "--peer",
            worker_ip,
            "--upstream",
            gateway_host,
        ]
        child_command = [
            "ip",
            "netns",
            "exec",
            namespace,
            "setpriv",
            "--reuid=aster-browser",
            "--regid=aster-browser",
            "--clear-groups",
            "--no-new-privs",
            "--bounding-set=-all",
            "--inh-caps=-all",
            "--ambient-caps=-all",
            str(INSTALL_ROOT / "venv/bin/python"),
            str(INSTALL_ROOT / "worker.py"),
        ]
        task_profile = RUN_ROOT / session_id
        task_profile.mkdir(mode=0o700)
        account = pwd.getpwnam("aster-browser")
        os.chown(task_profile, account.pw_uid, account.pw_gid)
        env = {
            "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": str(task_profile),
            "PLAYWRIGHT_BROWSERS_PATH": str(INSTALL_ROOT / "browsers"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "LANG": "C.UTF-8",
        }
        relay = child = None
        try:
            relay = subprocess.Popen(
                relay_command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
            )
            child = subprocess.Popen(
                child_command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
                env=env,
            )
            assert child.stdin is not None and child.stdout is not None
            worker_config = {**config, "proxy_server": f"http://{gateway_ip}:{GATEWAY_PORT}"}
            worker_raw = json.dumps(worker_config, separators=(",", ":")).encode() + b"\n"
            child.stdin.write(worker_raw)
            child.stdin.flush()
            input_thread = threading.Thread(
                target=copy_input, args=(sys.stdin.buffer, child.stdin), daemon=True
            )
            input_thread.start()
            for line in child.stdout:
                if stopping:
                    break
                if len(line) > MAX_LINE_BYTES or not line.endswith(b"\n"):
                    break
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
            try:
                return_code = child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.terminate()
                return_code = child.wait(timeout=3)
            return return_code
        except (OSError, subprocess.SubprocessError, AssertionError):
            emit({"type": "error", "code": "browser_worker_launch_failed"})
            return 5
        finally:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)
            if relay is not None and relay.poll() is None:
                relay.terminate()
                try:
                    relay.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    relay.kill()
                    relay.wait(timeout=2)
            for command in (
                ["ip", "netns", "delete", namespace],
                ["ip", "link", "delete", host_if],
                ["nft", "delete", "table", "inet", f"aster_browser_{session_id[:12]}"],
            ):
                subprocess.run(
                    command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
            shutil.rmtree(task_profile, ignore_errors=True)
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
