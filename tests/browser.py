# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""A real browser that shows a dashboard of the test's own Home Assistant.

Everything here that depends on the inside of Home Assistant or its frontend is
in this file: what the frontend asks for before it shows a dashboard, and how a
browser is logged in.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from typing import Any

import pytest
import voluptuous as vol
from aiohttp.test_utils import TestServer
from homeassistant.components import media_player, remote, websocket_api
from homeassistant.core import callback
from homeassistant.setup import async_setup_component
from playwright.async_api import Browser, Locator, Page, Route, async_playwright

CARD = "custom:loewe-remote-card"
TV = "media_player.loewe_tv"
FAILED = pytest.StashKey[bool]()  # set by pytest_runtest_makereport in conftest.py
RESULTS = Path("test-results")
DASHBOARD = "tv-remote"
_STORE = "lovelace.tv_remote"  # where Home Assistant keeps this dashboard's cards


async def until(condition: Callable[[], Any], timeout: float = 5) -> None:
    """Wait until something is true on Home Assistant's or the TV's side."""
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


@websocket_api.websocket_command({vol.Required("type"): "recorder/info"})
@callback
def _recorder_info(hass, connection, msg) -> None:
    """The frontend asks for it while loading; the recorder itself is not needed."""
    connection.send_result(msg["id"], {
        "backlog": 0, "db_in_default_location": True, "max_backlog": 1,
        "migration_in_progress": False, "migration_is_live": False,
        "recording": False, "thread_running": False,
    })


class Dashboard:
    """The dashboard in the browser, and what a user does with it."""

    def __init__(self, hass, storage: dict[str, Any], browser: Browser, token: str) -> None:
        self.url = ""
        self.page: Page | None = None
        self.blocked: list[str] = []  # addresses outside the test that the page asked for
        self.errors: list[str] = []  # errors in the card's script; a test with one fails
        self._server = TestServer(hass.http.app)
        self._storage = storage
        self._browser = browser
        self._token = token

    async def open(
        self,
        *cards: dict[str, Any],
        width: int = 390,
        height: int = 844,
        card_width: int | None = None,
        dark: bool = False,
        touch: bool = False,
        edit: bool = False,
    ) -> Locator:
        """Open a dashboard with these cards (default: the card for the TV); returns the first one.

        The card fills the window, or is `card_width` wide on a wider one. With `edit`, the
        dashboard is an ordinary one with columns, and in edit mode.
        """
        shown = list(cards) or [{"type": CARD, "entity": TV}]
        self._store(
            {"title": "TV", "type": "masonry", "cards": shown} if edit
            else {"title": "TV", "type": "panel", "cards": [{"type": "vertical-stack", "cards": shown}]}
        )
        await self._start_server()
        context = await self._browser.new_context(
            viewport={"width": width, "height": height},
            color_scheme="dark" if dark else "light",
            has_touch=touch,
            reduced_motion="reduce",
        )
        tokens = {
            "access_token": self._token, "token_type": "Bearer", "refresh_token": "", "expires_in": 1800,
            "expires": int(time.time() * 1000) + 1_800_000, "hassUrl": self.url, "clientId": f"{self.url}/",
        }
        await context.add_init_script(f"localStorage.setItem('hassTokens', {json.dumps(json.dumps(tokens))})")
        await context.route(re.compile(".*"), self._only_own_server)
        self.page = await context.new_page()
        self.page.set_default_timeout(10_000)
        self.page.on("pageerror", self._script_error)
        await self.page.goto(f"{self.url}/{DASHBOARD}/0{'?edit=1' if edit else ''}")
        if card_width:
            await self.set_card_width(card_width)
        return self.card

    async def _start_server(self) -> None:
        """Only now: no integration can add an address once the server runs."""
        if not self.url:
            await self._server.start_server()
            self.url = str(self._server.make_url("")).rstrip("/")

    async def close(self) -> None:
        await self._browser.close()
        await self._server.close()

    def _store(self, view: dict[str, Any]) -> None:
        self._storage[_STORE] = {
            "version": 1, "minor_version": 1, "key": _STORE, "data": {"config": {"views": [view]}},
        }

    @property
    def stored_cards(self) -> list[dict[str, Any]]:
        """The cards of the first view as Home Assistant has saved them."""
        return self._storage[_STORE]["data"]["config"]["views"][0]["cards"]

    def _script_error(self, error: Any) -> None:
        # The frontend itself reports some requests that this small Home Assistant does not know
        if "loewe-remote-card" in (stack := getattr(error, "stack", None) or ""):
            self.errors.append(stack)

    async def _only_own_server(self, route: Route) -> None:
        address = route.request.url
        if address.startswith((self.url, "data:", "blob:")):
            await route.continue_()
        else:
            self.blocked.append(address)
            await route.abort()

    @property
    def card(self) -> Locator:
        return self.page.locator("loewe-remote-card").first

    def message(self, text: str) -> Locator:
        """An error message of Home Assistant's; the frontend repeats it for screen readers."""
        return self.page.get_by_text(text).first

    async def set_card_width(self, width: int) -> None:
        """Give the card itself a width, whatever the size of the window."""
        await self.card.evaluate("(card, width) => { card.style.width = `${width}px`; }", width)

    async def screenshot(self, name: str) -> None:
        RESULTS.mkdir(exist_ok=True)
        await self.page.screenshot(path=RESULTS / f"{re.sub(r'[^\w.-]+', '_', name)}.png")


@pytest.fixture
async def dashboard(
    request, monkeypatch, hass, hass_storage, hass_access_token, socket_enabled
) -> AsyncGenerator[Dashboard]:
    """Home Assistant's user interface on a port of this computer, and a browser logged in to it.

    Ask for this fixture before setting the TV up, because the integration loads the frontend,
    which reads its dashboards then; and set the TV up before opening the dashboard. A failed test leaves a screenshot in
    test-results/.
    """
    # The frontend asks for a description of every action. Home Assistant then imports all
    # its base components, some of which need packages that the tests do not install.
    monkeypatch.setattr(
        "homeassistant.helpers.service._base_components",
        lambda: {"media_player": media_player, "remote": remote},
    )
    hass_storage["onboarding"] = {
        "version": 4, "minor_version": 1, "key": "onboarding",
        "data": {"done": ["user", "core_config", "analytics", "integration"]},
    }
    hass_storage["lovelace_dashboards"] = {
        "version": 1, "minor_version": 1, "key": "lovelace_dashboards",
        "data": {"items": [{
            "id": _STORE.partition(".")[2], "url_path": DASHBOARD, "title": "TV", "mode": "storage",
            "icon": "mdi:television", "show_in_sidebar": True, "require_admin": False,
        }]},
    }
    for component in ("homeassistant", "brands", "frontend"):
        assert await async_setup_component(hass, component, {})
    websocket_api.async_register_command(hass, _recorder_info)

    async with async_playwright() as playwright:
        shown = Dashboard(hass, hass_storage, await playwright.chromium.launch(), hass_access_token)
        try:
            yield shown
            if shown.page and request.node.stash.get(FAILED, False):
                await shown.screenshot(request.node.name)
        finally:
            await shown.close()
        assert shown.errors == []
