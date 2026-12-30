# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Delivers the dashboard card "Loewe TV remote" to the browser."""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

CARD_FILE = Path(__file__).parent / "frontend" / "loewe-remote-card.js"
CARD_PATH = f"/{DOMAIN}/{CARD_FILE.name}"


async def async_card_url(hass: HomeAssistant) -> str:
    """The card's address, a new one whenever the file differs.

    Browsers keep the file for weeks. The version covers updates; the hash also
    covers a file that was exchanged without a new version.
    """
    integration = await async_get_integration(hass, DOMAIN)
    content = await hass.async_add_executor_job(CARD_FILE.read_bytes)
    return f"{CARD_PATH}?v={integration.version}-{hashlib.sha256(content).hexdigest()[:8]}"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card and have every page of the user interface load it; once per start."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_PATH, str(CARD_FILE), cache_headers=True)]
    )
    add_extra_js_url(hass, await async_card_url(hass))
