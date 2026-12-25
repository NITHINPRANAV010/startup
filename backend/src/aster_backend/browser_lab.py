"""Read-only, interaction-capable browser for the controlled fixture site."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from playwright.sync_api import Locator, sync_playwright
from pydantic import BaseModel, ConfigDict, Field

from aster_backend.agent import AgentModel

ORIGIN = "https://aster-test.invalid"
PAGES = {
    "/": "index.html",
    "/library": "library.html",
    "/library/hours": "hours.html",
    "/library/events": "events.html",
    "/parks": "parks.html",
    "/contact": "contact.html",
    "/movies": "movies.html",
    "/movies/checkout": "movie_checkout.html",
}
ASSETS = {"/assets/movie_booking.js": "movie_booking.js"}
_VISUAL_CUES = re.compile(
    r"\b(visual|visually|screenshot|image|color|colour|left|right|above|below|chart|diagram|icon|layout)\b",
    re.IGNORECASE,
)


class OpenPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(description="A path shown in a link on the controlled test site")


class TargetAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_id: str = Field(pattern=r"^t\d{1,3}$")


class ToggleAction(TargetAction):
    selected: bool


class FillField(TargetAction):
    text: str = Field(max_length=250, description="Synthetic test text only")


class ScrollPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: Literal["up", "down"]


class ObservePage(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FinishResearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(
        min_length=1, max_length=500, description="Exact answer quoted from the observed page"
    )


class ControlledBrowser:
    """A fresh Chromium context restricted to locally fulfilled fixture pages."""

    def __init__(
        self, fixture_dir: Path, *, storage_state: dict | None = None, visible: bool = False
    ):
        self.visible = visible
        self.fixture_dir = fixture_dir
        self.storage_state_value = storage_state
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._targets: dict[str, dict] = {}

    def __enter__(self):
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(
                headless=not self.visible, chromium_sandbox=self.visible
            )
            context_options = dict(
                service_workers="block",
                accept_downloads=False,
                viewport={"width": 1280, "height": 800},
                device_scale_factor=1,
                timezone_id="Asia/Kolkata",
                reduced_motion="reduce",
            )
            if self.storage_state_value is not None:
                context_options["storage_state"] = self.storage_state_value
            self._context = self._browser.new_context(**context_options)
            self._context.route("**/*", self._route)
            self._page = self._context.new_page()
            self._page.set_default_timeout(5000)
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    def _route(self, route):
        url = urlsplit(route.request.url)
        filename = PAGES.get(url.path)
        asset = ASSETS.get(url.path)
        if (
            route.request.method == "GET"
            and url.scheme == "https"
            and url.netloc == "aster-test.invalid"
            and not url.query
            and asset
        ):
            route.fulfill(
                status=200,
                content_type="text/javascript",
                body=(self.fixture_dir / asset).read_text(encoding="utf-8-sig"),
                headers={
                    "Content-Security-Policy": "default-src 'none'; script-src 'self'",
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                },
            )
            return
        if (
            route.request.method != "GET"
            or url.scheme != "https"
            or url.netloc != "aster-test.invalid"
            or url.query
            or not filename
        ):
            route.abort()
            return
        route.fulfill(
            status=200,
            content_type="text/html",
            body=(self.fixture_dir / filename).read_text(encoding="utf-8-sig"),
            headers={
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
                    "base-uri 'none'; "
                    "form-action 'none'; "
                    "frame-ancestors 'none'; object-src 'none'"
                ),
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
            },
        )

    def open(self, path: str):
        if path not in PAGES:
            raise ValueError("browser_destination_not_allowed")
        self._page.goto(ORIGIN + path, wait_until="load")
        if path == "/movies":
            self._page.wait_for_function("() => window.asterMovieSummary !== undefined")
        elif path == "/movies/checkout":
            self._page.wait_for_function(
                "() => typeof window.asterLoadApprovedBooking === 'function'"
            )
        return self.observe()

    def observe(self):
        intervention = self.detect_intervention()
        if intervention is not None:
            # Never expose auth-page text, labels, field values, or accessibility snapshots.
            return {
                "title": self._page.title()[:200],
                "path": urlsplit(self._page.url).path,
                "url": self._page.url,
                "text": "",
                "links": [],
                "targets": [],
                "accessibility_tree": "",
                "unlabeled_action_count": 0,
                "untrusted_page_content": True,
                "intervention_required": True,
                "intervention_reason": intervention,
            }
        data = self._page.evaluate(
            """() => {
              const allowed = new Set(["/", "/library", "/library/hours",
                "/library/events", "/parks", "/contact", "/movies", "/movies/checkout"]);
              const visible = (element) => {
                const rect = element.getBoundingClientRect();
                const style = getComputedStyle(element);
                return rect.width > 0 && rect.height > 0 && style.visibility !== "hidden" &&
                  style.display !== "none" && Number(style.opacity) !== 0;
              };
              const label = (element) => {
                const labelled = element.getAttribute("aria-label") ||
                  element.getAttribute("title") || element.getAttribute("placeholder");
                if (labelled) return labelled.trim().slice(0, 160);
                const id = element.getAttribute("id");
                if (id) {
                  const associated = document.querySelector(`label[for="${CSS.escape(id)}"]`);
                  if (associated?.innerText) return associated.innerText.trim().slice(0, 160);
                }
                return (element.innerText || element.value || "").trim().slice(0, 160);
              };
              const links = [...document.querySelectorAll("a[href]")]
                .filter(visible).map((element) => {
                  const raw = element.getAttribute("href") || "";
                  const url = new URL(raw, location.href);
                  const safe = url.origin === location.origin && allowed.has(url.pathname) &&
                    !url.search && !url.hash;
                  return {text: label(element), path: safe ? url.pathname : null, safe};
                }).filter((link) => link.safe).slice(0, 30);
              const targets = [];
              const selectors = "a[href],button:not([data-aster-approval-required])," +
                "input:not([type=hidden]),textarea,select,[role=button],[role=link]," +
                "[contenteditable=true]";
              for (const element of document.querySelectorAll(selectors)) {
                if (!visible(element) || element.disabled || element.type === "password" ||
                    element.type === "file" || element.type === "submit" ||
                    element.type === "reset") continue;
                const kind = element.getAttribute("role") || element.tagName.toLowerCase();
                if (element.matches("a[href]")) {
                  const url = new URL(element.getAttribute("href"), location.href);
                  if (url.origin !== location.origin || !allowed.has(url.pathname) ||
                      url.search || url.hash) continue;
                }
                if (element.matches("button") && element.closest("form")) continue;
                const id = `t${targets.length + 1}`;
                element.setAttribute("data-aster-target", id);
                targets.push({id, role: kind, label: label(element),
                  can_fill: element.matches("input:not([type=hidden]),textarea," +
                    "[contenteditable=true]"),
                  can_select: element.matches("select"),
                  can_toggle: element.matches("input[type=checkbox],input[type=radio]"),
                  selected: element.matches("input[type=checkbox],input[type=radio]")
                    ? element.checked : element.getAttribute("aria-pressed") === "true",
                  options: element.matches("select")
                    ? [...element.options].map((option) => option.label).slice(0, 30) : []});
                if (targets.length >= 60) break;
              }
              return {links, targets,
                text: (document.body?.innerText || "").slice(0, 4000),
                unlabeled_action_count: targets.filter((target) => !target.label).length};
            }"""
        )
        self._targets = {target["id"]: target for target in data["targets"]}
        try:
            accessibility = self._page.locator("body").aria_snapshot()[:4000]
        except Exception:
            accessibility = ""
        return {
            "title": self._page.title()[:200],
            "path": urlsplit(self._page.url).path,
            "url": self._page.url,
            "text": data["text"],
            "links": data["links"],
            "targets": data["targets"],
            "accessibility_tree": accessibility,
            "unlabeled_action_count": data["unlabeled_action_count"],
            "untrusted_page_content": True,
        }

    def detect_intervention(self) -> str | None:
        """Inspect only auth-control metadata and coarse page cues, never field values."""
        return self._page.evaluate(
            """() => {
              const visible = (element) => {
                const rect = element.getBoundingClientRect();
                const style = getComputedStyle(element);
                return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' &&
                  style.display !== 'none' && Number(style.opacity) !== 0;
              };
              const controls = [...document.querySelectorAll('input,textarea,select')]
                .filter(visible);
              if (controls.some((el) => el.autocomplete === 'one-time-code' ||
                  /(?:^|[-_])(otp|mfa|verification[-_]?code)(?:$|[-_])/i.test(
                    `${el.name} ${el.id} ${el.autocomplete}`))) return 'mfa_required';
              if (document.querySelector('[data-sitekey],iframe[src*="captcha" i],' +
                  'iframe[title*="captcha" i],.g-recaptcha')) return 'captcha_required';
              if (controls.some((el) => el.type === 'password')) return 'login_required';
              const visibleText = (document.body?.innerText || '').slice(0, 2500);
              if (/choose an account|select an account|use another account/i.test(visibleText))
                return 'account_selection_required';
              if (
                /access denied|blocked by site|additional verification required/i.test(
                  visibleText,
                )
              )
                return 'site_restriction';
              const signInPage = /sign in|log in|authenticate|verify your account/i
                .test(visibleText);
              if (signInPage && controls.some((el) =>
                  /username|user-name|email/i.test(
                    `${el.name} ${el.id} ${el.autocomplete} ${el.type}`)))
                return 'login_required';
              if (controls.some((el) => el.required)) return 'user_input_required';
              return null;
            }"""
        )

    def user_input(self, command: dict):
        action = command.get("action")
        if action in {"click", "tap"}:
            self._page.mouse.click(float(command["x"]), float(command["y"]))
        elif action == "scroll":
            self._page.mouse.wheel(0, -600 if command["direction"] == "up" else 600)
        elif action == "key":
            self._page.keyboard.press(command["key"])
        elif action == "text":
            self._page.keyboard.insert_text(command["text"])
        elif action == "restore_session":
            self.apply_storage_state(command["storage_state"])
        else:
            raise ValueError("browser_input_not_allowed")

    def storage_state(self) -> dict:
        return self._context.storage_state()

    def apply_storage_state(self, storage_state: dict) -> None:
        cookies = storage_state.get("cookies", [])
        origins = storage_state.get("origins", [])
        if any(cookie.get("domain", "").lstrip(".") != "aster-test.invalid" for cookie in cookies):
            raise ValueError("browser_saved_session_site_mismatch")
        if any(origin.get("origin") != ORIGIN for origin in origins):
            raise ValueError("browser_saved_session_site_mismatch")
        if cookies:
            self._context.add_cookies(cookies)
        for origin in origins:
            for entry in origin.get("localStorage", []):
                self._page.evaluate(
                    "([key, value]) => localStorage.setItem(key, value)",
                    [entry["name"], entry["value"]],
                )
        self._page.evaluate("() => window.asterReloadFixtureAuthentication?.()")

    def fixture_authenticated(self) -> bool:
        if urlsplit(self._page.url).netloc != "aster-test.invalid":
            return False
        return self._page.evaluate("() => localStorage.getItem('aster_fixture_auth') === 'true'")

    def _target(self, target_id: str, *, fillable: bool = False) -> Locator:
        target = self._targets.get(target_id)
        if target is None or (fillable and not target.get("can_fill")):
            raise ValueError("browser_target_not_observed")
        return self._page.locator(f'[data-aster-target="{target_id}"]')

    def highlight(self, target_id: str) -> str:
        target = self._targets.get(target_id)
        if target is None:
            raise ValueError("browser_target_not_observed")
        self._target(target_id).evaluate(
            "element => { window.__asterPreviousTarget?.removeAttribute('data-aster-highlight'); "
            "element.setAttribute('data-aster-highlight', 'true'); "
            "window.__asterPreviousTarget = element; }"
        )
        self._page.add_style_tag(
            content="[data-aster-highlight='true'] { outline: 3px solid #2f7cf6 !important; "
            "outline-offset: 3px !important; box-shadow: 0 0 0 5px #2f7cf640 !important; }"
        )
        return target.get("label") or target.get("role") or "interactive element"

    def click(self, target_id: str):
        self._target(target_id).click()
        return self.observe()

    def fill(self, target_id: str, text: str):
        if len(text) > 250:
            raise ValueError("browser_input_too_long")
        target = self._target(target_id, fillable=True)
        role = self._targets[target_id].get("role")
        if role == "select":
            raise ValueError("browser_select_tool_required")
        target.fill(text)
        return self.observe()

    def select(self, target_id: str, label: str):
        target = self._target(target_id)
        if not self._targets[target_id].get("can_select"):
            raise ValueError("browser_target_not_select")
        target.select_option(label=label)
        return self.observe()

    def toggle(self, target_id: str, selected: bool):
        target = self._target(target_id)
        if not self._targets[target_id].get("can_toggle"):
            raise ValueError("browser_target_not_toggle")
        if bool(target.is_checked()) != selected:
            target.click()
        return self.observe()

    def movie_booking_summary(self) -> dict | None:
        return self._page.evaluate("() => window.asterMovieSummary || null")

    def scroll(self, direction: Literal["up", "down"]):
        amount = -600 if direction == "up" else 600
        self._page.evaluate("amount => window.scrollBy({top: amount, behavior: 'instant'})", amount)
        return self.observe()

    def screenshot(self) -> tuple[bytes, int]:
        redacted = self._page.evaluate(
            """() => {
              document.querySelectorAll('[data-aster-redaction]').forEach((item) => item.remove());
              const email = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}/i;
              const phone = /\\+?\\d[\\d\\s().-]{7,}\\d/;
              const card = /\\b(?:\\d[ -]*?){13,19}\\b/;
              const candidates = new Set(document.querySelectorAll(
                'input:not([type=hidden]),textarea,select,[contenteditable=true],' +
                '[data-sensitive],[autocomplete*=password i],[autocomplete*=cc- i]'));
              for (const element of document.querySelectorAll('body *')) {
                if (element.children.length || !element.innerText ||
                    element.innerText.length > 160) continue;
                const value = element.innerText.trim();
                if (email.test(value) || phone.test(value) || card.test(value)) {
                  candidates.add(element);
                }
              }
              let count = 0;
              for (const element of candidates) {
                const rect = element.getBoundingClientRect();
                if (!rect.width || !rect.height || rect.bottom < 0 || rect.right < 0 ||
                    rect.top > innerHeight || rect.left > innerWidth) continue;
                const mask = document.createElement('div');
                mask.dataset.asterRedaction = 'true';
                Object.assign(mask.style, {position:'fixed', left:`${Math.max(0, rect.left)}px`,
                  top:`${Math.max(0, rect.top)}px`, width:`${Math.min(rect.width, innerWidth)}px`,
                  height:`${Math.min(rect.height, innerHeight)}px`, zIndex:'2147483647',
                  background:'#20242b', border:'1px solid #3b4350', borderRadius:'3px',
                  pointerEvents:'none'});
                document.documentElement.appendChild(mask);
                count++;
              }
              return count;
            }"""
        )
        try:
            image = self._page.screenshot(
                type="jpeg", quality=48, full_page=False, animations="disabled", timeout=5000
            )
        finally:
            self._page.evaluate(
                "document.querySelectorAll('[data-aster-redaction]').forEach("
                "(item) => item.remove())"
            )
        return image, redacted


def _needs_visual_input(objective: str, observation: dict) -> bool:
    return bool(_VISUAL_CUES.search(objective)) or observation.get("unlabeled_action_count", 0) > 0


def _declarations() -> list[dict]:
    return [
        {
            "name": "browser_open",
            "description": "Open a page path linked from the current controlled test page.",
            "parameters": OpenPage.model_json_schema(),
        },
        {
            "name": "browser_click",
            "description": "Click an observed, labeled interactive target by target_id.",
            "parameters": TargetAction.model_json_schema(),
        },
        {
            "name": "browser_fill",
            "description": (
                "Fill an observed synthetic-test field. Never enter passwords or secrets."
            ),
            "parameters": FillField.model_json_schema(),
        },
        {
            "name": "browser_select",
            "description": "Choose an available label from an observed dropdown control.",
            "parameters": FillField.model_json_schema(),
        },
        {
            "name": "browser_toggle",
            "description": "Set an observed checkbox or radio control to the requested value.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target_id": {"type": "string", "pattern": "^t\\d{1,3}$"},
                    "selected": {"type": "boolean"},
                },
                "required": ["target_id", "selected"],
                "additionalProperties": False,
            },
        },
        {
            "name": "browser_scroll",
            "description": "Scroll the current controlled page up or down one bounded amount.",
            "parameters": ScrollPage.model_json_schema(),
        },
        {
            "name": "browser_observe",
            "description": "Observe current page text and controls.",
            "parameters": ObservePage.model_json_schema(),
        },
        {
            "name": "browser_finish",
            "description": "Finish only by quoting the exact answer from the current page text.",
            "parameters": FinishResearch.model_json_schema(),
        },
        {
            "name": "browser_prepare_booking",
            "description": (
                "Finish the movie search only after the live booking summary shows the chosen "
                "movie, theatre, show, adjacent seats and total within the user's constraints. "
                "This only prepares a simulation and never checks out."
            ),
            "parameters": ObservePage.model_json_schema(),
        },
    ]


def navigate_controlled_site(
    model: AgentModel,
    objective: str,
    fixture_dir: Path,
    *,
    cancelled: Callable[[], bool] = lambda: False,
    control_state: Callable[[], str] = lambda: "running",
    on_observation: Callable[[dict], None] = lambda _: None,
    on_screenshot: Callable[
        [dict, bytes, str, str | None, int], None
    ] = lambda _page, _image, _stage, _action, _redacted: None,
    on_action: Callable[[str, str, str], None] = lambda _action, _target, _stage: None,
    on_intervention: Callable[[str, dict], None] = lambda _reason, _page: None,
    on_user_action: Callable[[str], None] = lambda _action: None,
    on_handoff_resumed: Callable[[ControlledBrowser, bool], None] = lambda _browser, _save: None,
    handoffs=None,
    owner_id: str | None = None,
    task_id: str | None = None,
    initial_storage_state: dict | None = None,
    max_actions: int = 8,
    timeout_seconds: int = 90,
    prepare_booking: bool = False,
    visible: bool = False,
):
    """Run a dynamic DOM/accessibility action loop on the isolated fixture site."""
    declarations = _declarations()
    if not prepare_booking:
        declarations = [item for item in declarations if item["name"] != "browser_prepare_booking"]
    deadline = time.monotonic() + timeout_seconds
    observations = []
    usage = {"input_tokens": 0, "output_tokens": 0}
    visited = set()

    def active(browser: ControlledBrowser | None = None) -> str:
        while True:
            state = control_state()
            if state == "cancelled" or cancelled():
                return "cancelled"
            if handoffs is not None and owner_id is not None and task_id is not None:
                try:
                    handoff = handoffs.state(owner_id, task_id)
                except KeyError:
                    return "timeout"
                mode = handoff["mode"]
                if mode == "stop_requested":
                    return "cancelled"
                if mode == "takeover_required":
                    if time.monotonic() >= deadline:
                        return "timeout"
                    time.sleep(0.1)
                    continue
                if mode in {"human", "resume_requested"}:
                    if browser is None:
                        time.sleep(0.1)
                        continue
                    if mode == "human" and handoffs.private_frame(owner_id, task_id) is None:
                        try:
                            frame, _ = browser.screenshot()
                            handoffs.set_private_frame(owner_id, task_id, frame)
                        except Exception:
                            pass
                    command = handoffs.next_command(owner_id, task_id)
                    if command is None:
                        if time.monotonic() >= deadline:
                            return "timeout"
                        time.sleep(0.05)
                        continue
                    if command.get("action") == "resume":
                        reason = browser.detect_intervention()
                        if reason:
                            handoffs.require_intervention(owner_id, task_id, reason)
                            on_intervention(
                                reason,
                                {
                                    "title": browser._page.title()[:200],
                                    "path": urlsplit(browser._page.url).path,
                                    "url": browser._page.url,
                                },
                            )
                            continue
                        save_session = command.get("save_session") is True
                        if save_session:
                            on_handoff_resumed(browser, True)
                        handoffs.complete_resume(owner_id, task_id)
                        on_handoff_resumed(browser, False)
                        continue
                    user_action = str(command.get("action", "input"))
                    try:
                        browser.user_input(command)
                    finally:
                        command.clear()
                    on_user_action(user_action)
                    continue
            if state != "paused":
                return "running" if time.monotonic() < deadline else "timeout"
            if time.monotonic() >= deadline:
                return "timeout"
            time.sleep(0.1)

    def handle_intervention(browser: ControlledBrowser, page: dict):
        if not page.get("intervention_required"):
            return page, None
        reason = page.get("intervention_reason", "user_intervention_required")
        if handoffs is None or owner_id is None or task_id is None:
            return page, "intervention_required"
        handoffs.require_intervention(owner_id, task_id, reason)
        on_intervention(reason, page)
        control = active(browser)
        if control != "running":
            return page, control
        resumed_page = browser.observe()
        if resumed_page.get("intervention_required"):
            return resumed_page, "intervention_required"
        return resumed_page, None

    def record_page(browser: ControlledBrowser, action: str | None = None):
        page = browser.observe()
        page, intervention_status = handle_intervention(browser, page)
        if intervention_status:
            return page, None, intervention_status
        on_observation(page)
        image, redacted = browser.screenshot()
        on_screenshot(page, image, "after_action" if action else "page", action, redacted)
        return page, image, None

    if handoffs is not None and owner_id is not None and task_id is not None:
        handoffs.register(owner_id, task_id)
    try:
        with ControlledBrowser(
            fixture_dir, storage_state=initial_storage_state, visible=visible
        ) as browser:
            initial_state = active(browser)
            if initial_state != "running":
                return {"status": initial_state, **usage}
            on_action("navigation", "home", "started")
            first = browser.open("/")
            on_action("navigation", "home", "completed")
            first, intervention_status = handle_intervention(browser, first)
            if intervention_status:
                return {"status": intervention_status, **usage}
            on_observation(first)
            first_image, redacted = browser.screenshot()
            on_screenshot(first, first_image, "page", None, redacted)
            observations.append({"tool": "browser_open", "result": first})
            current_image = first_image

            for _ in range(max_actions):
                control = active(browser)
                if control != "running":
                    return {"status": control, **usage}
                observation = observations[-1]["result"]
                visual_method = getattr(model, "next_turn_with_image", None)
                safe_observations = observations
                if _needs_visual_input(objective, observation):
                    if visual_method is None:
                        return {"status": "visual_model_unavailable", **usage}
                    turn = visual_method(
                        objective, declarations, safe_observations, current_image, "image/jpeg"
                    )
                else:
                    turn = model.next_turn(objective, declarations, safe_observations)
                usage["input_tokens"] += turn.input_tokens
                usage["output_tokens"] += turn.output_tokens
                control = active(browser)
                if control != "running":
                    return {"status": control, **usage}
                if not turn.tool_calls:
                    return {"status": "verification_required", **usage}
                if len(turn.tool_calls) != 1:
                    return {"status": "invalid_action", **usage}
                call = turn.tool_calls[0]
                if call.name == "browser_finish":
                    args = FinishResearch.model_validate(call.arguments)
                    current = browser.observe()
                    if args.answer not in current["text"]:
                        return {"status": "evidence_mismatch", **usage}
                    return {
                        "status": "verified",
                        "answer": args.answer,
                        "source_title": current["title"],
                        "source_path": current["path"],
                        "source_text": current["text"],
                        **usage,
                    }
                if call.name == "browser_prepare_booking":
                    if not prepare_booking:
                        return {"status": "invalid_action", **usage}
                    ObservePage.model_validate(call.arguments)
                    summary = browser.movie_booking_summary()
                    if not isinstance(summary, dict):
                        return {"status": "booking_summary_unavailable", **usage}
                    return {
                        "status": "prepared",
                        "booking_details": summary,
                        "source_title": browser.observe()["title"],
                        "source_path": browser.observe()["path"],
                        "fixture_authenticated": browser.fixture_authenticated(),
                        **usage,
                    }

                if call.name == "browser_open":
                    args = OpenPage.model_validate(call.arguments)
                    allowed_paths = [link.get("path") for link in observation.get("links", [])]
                    if args.path not in allowed_paths or args.path in visited:
                        return {"status": "blocked_navigation", **usage}
                    visited.add(args.path)
                    action, target_label = "navigation", args.path
                    act = partial(browser.open, args.path)
                elif call.name == "browser_click":
                    args = TargetAction.model_validate(call.arguments)
                    if args.target_id not in {
                        target["id"] for target in observation.get("targets", [])
                    }:
                        return {"status": "blocked_target", **usage}
                    target_label = browser.highlight(args.target_id)
                    image, redacted = browser.screenshot()
                    on_screenshot(observation, image, "before_action", target_label, redacted)
                    action = "click"
                    act = partial(browser.click, args.target_id)
                elif call.name == "browser_fill":
                    args = FillField.model_validate(call.arguments)
                    if args.target_id not in {
                        target["id"] for target in observation.get("targets", [])
                    }:
                        return {"status": "blocked_target", **usage}
                    target_label = browser.highlight(args.target_id)
                    image, redacted = browser.screenshot()
                    on_screenshot(observation, image, "before_action", target_label, redacted)
                    action = "fill"
                    act = partial(browser.fill, args.target_id, args.text)
                elif call.name == "browser_select":
                    args = FillField.model_validate(call.arguments)
                    target = next(
                        (
                            item
                            for item in observation.get("targets", [])
                            if item["id"] == args.target_id
                        ),
                        None,
                    )
                    if (
                        not target
                        or not target.get("can_select")
                        or args.text not in target.get("options", [])
                    ):
                        return {"status": "blocked_target", **usage}
                    target_label = browser.highlight(args.target_id)
                    image, redacted = browser.screenshot()
                    on_screenshot(observation, image, "before_action", target_label, redacted)
                    action = "select"
                    act = partial(browser.select, args.target_id, args.text)
                elif call.name == "browser_toggle":
                    args = ToggleAction.model_validate(call.arguments)
                    selected = args.selected
                    target = next(
                        (
                            item
                            for item in observation.get("targets", [])
                            if item["id"] == args.target_id
                        ),
                        None,
                    )
                    if not target or not target.get("can_toggle") or not isinstance(selected, bool):
                        return {"status": "blocked_target", **usage}
                    target_label = browser.highlight(args.target_id)
                    image, redacted = browser.screenshot()
                    on_screenshot(observation, image, "before_action", target_label, redacted)
                    action = "toggle"
                    act = partial(browser.toggle, args.target_id, selected)
                elif call.name == "browser_scroll":
                    args = ScrollPage.model_validate(call.arguments)
                    action, target_label = "scroll", args.direction
                    act = partial(browser.scroll, args.direction)
                elif call.name == "browser_observe":
                    ObservePage.model_validate(call.arguments)
                    page, current_image, intervention_status = record_page(browser)
                    if intervention_status:
                        return {"status": intervention_status, **usage}
                    observations.append({"tool": call.name, "result": page})
                    continue
                else:
                    return {"status": "invalid_action", **usage}

                on_action(action, target_label, "started")
                control = active(browser)
                if control != "running":
                    return {"status": control, **usage}
                try:
                    page = act()
                except Exception:
                    failures = sum(
                        item.get("tool") == "browser_action_error" for item in observations
                    )
                    if failures >= 2:
                        return {"status": "action_failed", "failed_action": action, **usage}
                    page = browser.observe()
                    page, intervention_status = handle_intervention(browser, page)
                    if intervention_status:
                        return {"status": intervention_status, **usage}
                    on_observation(page)
                    observations.append(
                        {
                            "tool": "browser_action_error",
                            "result": {"action": action, "state": page},
                        }
                    )
                    current_image, _ = browser.screenshot()
                    continue
                on_action(action, target_label, "completed")
                page, intervention_status = handle_intervention(browser, page)
                if intervention_status:
                    return {"status": intervention_status, **usage}
                on_observation(page)
                current_image, redacted = browser.screenshot()
                on_screenshot(page, current_image, "after_action", target_label, redacted)
                observations.append({"tool": call.name, "result": page})
        return {"status": "action_limit", **usage}
    finally:
        if handoffs is not None and owner_id is not None and task_id is not None:
            handoffs.unregister(owner_id, task_id)
