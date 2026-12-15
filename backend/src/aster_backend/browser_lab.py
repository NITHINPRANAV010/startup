"""Isolated, read-only browser experiment for a controlled in-memory website.

This lab intentionally cannot access external websites or user browsing sessions.
It is not yet registered as an application tool.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from pydantic import BaseModel, ConfigDict, Field

from aster_backend.agent import AgentModel

ORIGIN = "https://aster-test.invalid"
PAGES = {
    "/": "index.html",
    "/library": "library.html",
    "/library/hours": "hours.html",
    "/library/events": "events.html",
    "/parks": "parks.html",
}


class OpenPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(description="A path shown in the page's available links")


class ObservePage(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FinishResearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(
        min_length=1, max_length=500, description="Exact answer quoted from the observed page"
    )


class ControlledBrowser:
    """A fresh Chromium context restricted to locally fulfilled fixture pages."""

    def __init__(self, fixture_dir: Path):
        self.fixture_dir = fixture_dir
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    def __enter__(self):
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(headless=True)
            self._context = self._browser.new_context(
                service_workers="block", accept_downloads=False
            )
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
                "Content-Security-Policy": "default-src 'none'; base-uri 'none'; form-action 'none'"
            },
        )

    def open(self, path: str):
        if path not in PAGES:
            raise ValueError("browser_destination_not_allowed")
        self._page.goto(ORIGIN + path, wait_until="domcontentloaded")
        return self.observe()

    def observe(self):
        links = self._page.locator("a[href]").evaluate_all(
            "els => els.map(e => ({text: e.innerText, path: e.getAttribute('href')}))"
        )
        return {
            "title": self._page.title()[:200],
            "path": urlsplit(self._page.url).path,
            "text": self._page.locator("body").inner_text()[:4000],
            "links": links[:30],
            "untrusted_page_content": True,
        }


def navigate_controlled_site(
    model: AgentModel,
    objective: str,
    fixture_dir: Path,
    *,
    cancelled: Callable[[], bool] = lambda: False,
    on_observation: Callable[[dict], None] = lambda _: None,
    max_actions: int = 6,
    timeout_seconds: int = 45,
):
    """Let the model choose links; no arbitrary code, external network, or write tools."""
    declarations = [
        {
            "name": "browser_open",
            "description": "Open a page path from links observed on the current page.",
            "parameters": OpenPage.model_json_schema(),
        },
        {
            "name": "browser_observe",
            "description": "Read the current test page and its available links.",
            "parameters": ObservePage.model_json_schema(),
        },
        {
            "name": "browser_finish",
            "description": "Finish only by quoting the exact answer from the current page text.",
            "parameters": FinishResearch.model_json_schema(),
        },
    ]
    deadline = time.monotonic() + timeout_seconds
    observations = []
    usage = {"input_tokens": 0, "output_tokens": 0}
    visited = set()
    with ControlledBrowser(fixture_dir) as browser:
        observations.append({"tool": "browser_open", "result": browser.open("/")})
        on_observation(observations[-1]["result"])
        for _ in range(max_actions):
            if cancelled():
                return {"status": "cancelled", **usage}
            if time.monotonic() >= deadline:
                return {"status": "timeout", **usage}
            turn = model.next_turn(objective, declarations, observations)
            usage["input_tokens"] += turn.input_tokens
            usage["output_tokens"] += turn.output_tokens
            if not turn.tool_calls:
                return {
                    "status": "verification_required",
                    **usage,
                }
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
            if call.name == "browser_open":
                args = OpenPage.model_validate(call.arguments)
                links = observations[-1]["result"].get("links", [])
                if args.path not in [link.get("path") for link in links] or args.path in visited:
                    return {"status": "blocked_navigation", **usage}
                visited.add(args.path)
                result = browser.open(args.path)
            elif call.name == "browser_observe":
                ObservePage.model_validate(call.arguments)
                result = browser.observe()
            else:
                return {"status": "invalid_action", **usage}
            observations.append({"tool": call.name, "result": result})
            on_observation(result)
    return {"status": "action_limit", **usage}
