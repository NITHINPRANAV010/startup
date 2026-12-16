"""One-shot read-only Playwright worker. All public traffic uses its fixed proxy."""

from __future__ import annotations

import base64
import ipaddress
import json
import re
import sys
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

MAX_LINE_BYTES = 2 * 1024 * 1024
MAX_SEARCH_CHARS = 200
EXPECTED_HOSTS = ("docs.python.org",)
EXPECTED_PATHS = {"docs.python.org": ("/3.11/", "/3.12/", "/3.13/", "/3.14/", "/3.15/")}


def emit(message: dict) -> None:
    raw = json.dumps(message, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    if len(raw) > MAX_LINE_BYTES:
        raw = json.dumps({"type": "error", "code": "browser_worker_response_too_large"}).encode()
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def read_message() -> dict | None:
    raw = sys.stdin.buffer.readline(MAX_LINE_BYTES + 1)
    if not raw:
        return None
    if len(raw) > MAX_LINE_BYTES or not raw.endswith(b"\n"):
        raise ValueError("browser_worker_message_invalid")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("browser_worker_message_invalid")
    return value


def allowed_url(value: str, hosts: tuple[str, ...], paths: dict[str, tuple[str, ...]]) -> bool:
    try:
        parts = urlsplit(value)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return False
    if (
        parts.scheme != "https"
        or not host
        or host.lower().rstrip(".") not in hosts
        or port not in (None, 443)
        or parts.username is not None
        or parts.password is not None
        or parts.fragment
        or re.search(r"%(?:2f|5c|2e|00)", parts.path, re.IGNORECASE)
    ):
        return False
    return any((parts.path or "/").startswith(prefix) for prefix in paths.get(host, ()))


def run() -> int:
    config = read_message()
    if config is None or config.get("type") != "start":
        emit({"type": "error", "code": "browser_worker_start_required"})
        return 2
    hosts = tuple(config.get("allowed_hosts", ()))
    paths = {key: tuple(value) for key, value in config.get("allowed_paths", {}).items()}
    start_url = config.get("start_url")
    proxy_server = config.get("proxy_server")
    if (
        not isinstance(start_url, str)
        or hosts != EXPECTED_HOSTS
        or paths != EXPECTED_PATHS
        or not allowed_url(start_url, hosts, paths)
        or not isinstance(proxy_server, str)
    ):
        emit({"type": "error", "code": "browser_destination_not_allowed"})
        return 2
    try:
        proxy_parts = urlsplit(proxy_server)
        proxy_ip = proxy_parts.hostname
        proxy_address = ipaddress.ip_address(proxy_ip)
    except (ValueError, TypeError):
        emit({"type": "error", "code": "browser_worker_proxy_invalid"})
        return 2
    if (
        proxy_parts.scheme != "http"
        or proxy_parts.port != 31337
        or proxy_address not in ipaddress.ip_network("198.18.0.0/15")
        or proxy_address.packed[-1] % 4 != 1
    ):
        emit({"type": "error", "code": "browser_worker_proxy_invalid"})
        return 2

    playwright = browser = context = page = None
    targets: dict[str, dict] = {}
    action_count = 0

    def observe() -> dict:
        nonlocal targets
        policy = {"hosts": list(hosts), "paths": paths}
        data = page.evaluate(
            """(policy) => {
              const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== 'none' &&
                  s.visibility !== 'hidden' && Number(s.opacity) !== 0;
              };
              const safe = (raw) => {
                try {
                  const u = new URL(raw, location.href);
                  return u.protocol === 'https:' && policy.hosts.includes(u.hostname) &&
                    (policy.paths[u.hostname] || []).some((p) => u.pathname.startsWith(p)) &&
                    !u.username && !u.password;
                } catch (_) { return false; }
              };
              const label = (el) => {
                const aria = el.getAttribute('aria-label') || el.getAttribute('title') ||
                  el.getAttribute('placeholder');
                if (aria) return aria.trim().slice(0, 160);
                if (el.id) {
                  const associated = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                  if (associated?.innerText) return associated.innerText.trim().slice(0, 160);
                }
                return (el.innerText || '').trim().slice(0, 160);
              };
              document.querySelectorAll('[data-aster-target-id]').forEach((el) =>
                el.removeAttribute('data-aster-target-id'));
              const links = [];
              const targets = [];
              let next = 0;
              const add = (el, kind, extra = {}) => {
                if (next >= 100) return;
                const id = `t${next++}`;
                el.setAttribute('data-aster-target-id', id);
                targets.push({id, kind, label: label(el), role: el.getAttribute('role') ||
                  (el.matches('a') ? 'link' : 'searchbox'), ...extra});
              };
              for (const el of document.querySelectorAll('a[href]')) {
                if (!visible(el)) continue;
                const u = new URL(el.href, location.href);
                if (!safe(u.href)) continue;
                const text = label(el);
                if (!text) continue;
                links.push({text, url: u.href});
                add(el, 'link', {url: u.href});
              }
              for (const el of document.querySelectorAll('input[type="search"]')) {
                if (!visible(el) || el.disabled || el.readOnly) continue;
                const form = el.closest('form');
                const action = form?.action || location.href;
                if ((form?.method || 'get').toLowerCase() !== 'get' || !safe(action) ||
                    el.type === 'password' || el.type === 'file') continue;
                add(el, 'search', {form_action: new URL(action, location.href).href});
              }
              const title = (document.title || '').slice(0, 200);
              const requiresInput =
                /\/(login|signin|sign-in|auth|captcha)(\/|$)/i.test(location.pathname) ||
                !!document.querySelector(
                  'input[type="password"], input[autocomplete="one-time-code"], ' +
                  'iframe[src*="captcha" i], [id*="captcha" i], [class*="captcha" i]'
                );
              return {
                title,
                url: location.href,
                path: location.pathname,
                text: requiresInput ? '' : (document.body?.innerText || '').slice(0, 16000),
                links: requiresInput ? [] : links.slice(0, 100),
                targets: requiresInput ? [] : targets,
                requires_input: requiresInput,
                untrusted_page_content: true
              };
            }""",
            policy,
        )
        if data["requires_input"]:
            data["intervention_required"] = True
            data["intervention_reason"] = "login_or_captcha_required"
            data["targets"] = []
            data["links"] = []
            data["text"] = ""
        targets = {item["id"]: item for item in data["targets"]}
        return data

    def screenshot(highlight: str | None = None) -> str:
        if highlight:
            page.locator(f'[data-aster-target-id="{highlight}"]').evaluate(
                "el => { el.setAttribute('data-aster-highlight','true'); "
                "el.style.outline='3px solid #ffb02e'; el.style.outlineOffset='2px'; }"
            )
        try:
            masks = page.locator('input:not([type="hidden"]),textarea,[contenteditable="true"]')
            image = page.screenshot(
                type="jpeg",
                quality=45,
                full_page=False,
                animations="disabled",
                timeout=5000,
                mask=[masks],
                mask_color="#20232a",
            )
        finally:
            if highlight:
                page.locator(f'[data-aster-target-id="{highlight}"]').evaluate(
                    "el => { el.removeAttribute('data-aster-highlight'); "
                    "el.style.removeProperty('outline'); "
                    "el.style.removeProperty('outline-offset'); }"
                )
        return base64.b64encode(image).decode("ascii")

    def route_request(route) -> None:
        request = route.request
        if request.method.upper() not in {"GET", "HEAD"} or not allowed_url(
            request.url, hosts, paths
        ):
            route.abort()
            return
        route.continue_()

    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(
            headless=True,
            chromium_sandbox=True,
            proxy={"server": proxy_server},
            args=["--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND"],
            timeout=15_000,
        )
        context = browser.new_context(
            accept_downloads=False,
            service_workers="block",
            viewport={"width": 1280, "height": 800},
            device_scale_factor=1,
            timezone_id="Asia/Kolkata",
            reduced_motion="reduce",
        )
        context.route("**/*", route_request)
        context.route_web_socket("**/*", lambda route: route.close())
        page = context.new_page()
        page.set_default_timeout(5_000)
        page.set_default_navigation_timeout(20_000)
        page.on("download", lambda item: item.cancel())
        page.on("dialog", lambda item: item.dismiss())
        page.on("popup", lambda item: item.close())
        emit({"type": "event", "event": "browser.navigation_started", "url": start_url})
        page.goto(start_url, wait_until="domcontentloaded", timeout=20_000)
        page.wait_for_timeout(250)
        current = observe()
        emit(
            {
                "type": "ready",
                "observation": current,
                "screenshot": screenshot(),
                "at": time.time(),
            }
        )
        if current.get("intervention_required"):
            emit({"type": "error", "code": "browser_login_or_captcha_blocked"})
            return 3

        paused = False
        for message in sys.stdin.buffer:
            if len(message) > MAX_LINE_BYTES or not message.endswith(b"\n"):
                emit({"type": "error", "code": "browser_worker_message_invalid"})
                return 2
            command = json.loads(message)
            if not isinstance(command, dict):
                emit({"type": "error", "code": "browser_worker_message_invalid"})
                return 2
            command_type = command.get("type")
            if command_type == "control":
                if command.get("action") not in {"pause", "resume", "cancel"}:
                    continue
                if command["action"] == "pause":
                    paused = True
                elif command["action"] == "resume":
                    paused = False
                emit({"type": "control", "action": command["action"]})
                if command["action"] == "cancel":
                    return 0
                while paused:
                    control_line = sys.stdin.buffer.readline(MAX_LINE_BYTES + 1)
                    if not control_line:
                        return 0
                    if len(control_line) > MAX_LINE_BYTES or not control_line.endswith(b"\n"):
                        return 2
                    control = json.loads(control_line)
                    if not isinstance(control, dict) or control.get("type") != "control":
                        continue
                    if control.get("action") == "cancel":
                        emit({"type": "control", "action": "cancel"})
                        return 0
                    if control.get("action") == "resume":
                        paused = False
                        emit({"type": "control", "action": "resume"})
                continue
            if command_type != "action":
                continue
            request_id = str(command.get("id", ""))[:64]
            action_name = command.get("action")
            if action_count >= 12:
                emit({"type": "result", "id": request_id, "status": "action_limit"})
                continue
            target_id = command.get("target_id")
            target = targets.get(target_id) if isinstance(target_id, str) else None
            target_label = target.get("label", "") if target else ""
            if action_name not in {"click", "search", "scroll", "observe"}:
                emit({"type": "result", "id": request_id, "status": "action_not_allowed"})
                continue
            if action_name in {"click", "search"} and not target:
                emit({"type": "result", "id": request_id, "status": "target_not_observed"})
                continue
            if action_name == "click" and target.get("kind") != "link":
                emit({"type": "result", "id": request_id, "status": "target_not_a_link"})
                continue
            if action_name == "search" and target.get("kind") != "search":
                emit({"type": "result", "id": request_id, "status": "target_not_searchable"})
                continue
            if action_name == "click" and not allowed_url(target["url"], hosts, paths):
                emit({"type": "result", "id": request_id, "status": "destination_not_allowed"})
                continue
            query = command.get("query", "")
            if action_name == "search" and (
                not isinstance(query, str)
                or not query.strip()
                or len(query) > MAX_SEARCH_CHARS
                or any(ord(char) < 32 for char in query)
                or not allowed_url(target["form_action"], hosts, paths)
            ):
                emit({"type": "result", "id": request_id, "status": "search_not_allowed"})
                continue
            if action_name == "scroll" and command.get("direction") not in {"up", "down"}:
                emit({"type": "result", "id": request_id, "status": "scroll_direction_invalid"})
                continue
            emit(
                {
                    "type": "event",
                    "event": "browser.action_started",
                    "id": request_id,
                    "action": action_name,
                    "target": target_label[:160] if target else "page",
                }
            )
            action_count += 1
            try:
                if target_id is not None:
                    emit(
                        {
                            "type": "screenshot",
                            "stage": "before_action",
                            "target": target_label[:160],
                            "observation": current,
                            "screenshot": screenshot(target_id),
                        }
                    )
                if action_name == "click":
                    page.locator(f'[data-aster-target-id="{target_id}"]').click(timeout=5_000)
                elif action_name == "search":
                    locator = page.locator(f'[data-aster-target-id="{target_id}"]')
                    locator.fill(query.strip(), timeout=5_000)
                    locator.press("Enter", timeout=5_000)
                elif action_name == "scroll":
                    delta = 600 if command["direction"] == "down" else -600
                    page.evaluate("delta => window.scrollBy(0, delta)", delta)
                page.wait_for_timeout(250)
                current = observe()
                if current.get("intervention_required"):
                    emit({"type": "result", "id": request_id, "status": "login_or_captcha_blocked"})
                    return 3
                frame = screenshot()
                emit(
                    {
                        "type": "event",
                        "event": "browser.action_completed",
                        "id": request_id,
                        "action": action_name,
                        "target": target_label[:160] if target else "page",
                    }
                )
                emit(
                    {
                        "type": "result",
                        "id": request_id,
                        "status": "ok",
                        "observation": current,
                        "screenshot": frame,
                        "action_count": action_count,
                    }
                )
            except PlaywrightError:
                current = observe()
                emit(
                    {
                        "type": "result",
                        "id": request_id,
                        "status": "action_failed",
                        "observation": current,
                        "screenshot": screenshot(),
                        "action_count": action_count,
                    }
                )
        return 0
    except Exception:
        emit({"type": "error", "code": "browser_worker_runtime_failed"})
        return 1
    finally:
        if context is not None:
            try:
                context.close()
            except PlaywrightError:
                pass
        if browser is not None:
            try:
                browser.close()
            except PlaywrightError:
                pass
        if playwright is not None:
            try:
                playwright.stop()
            except PlaywrightError:
                pass


if __name__ == "__main__":
    raise SystemExit(run())
