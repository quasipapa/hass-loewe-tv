# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Shared fixtures for the Loewe TV tests."""

import time
from types import SimpleNamespace

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.loewe import coordinator as coordinator_module
from custom_components.loewe.const import DOMAIN
from custom_components.loewe.soap import LoeweSoapClient

from .browser import FAILED, dashboard  # noqa: F401 - a fixture for all tests
from .fake_tv import HOST, FakeTV

UPTIME = 3600


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """Tell the dashboard fixture that its test has failed."""
    report = yield
    if report.when == "call" and report.failed:
        item.stash[FAILED] = True
    return report


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/loewe."""
    yield


@pytest.fixture(autouse=True)
def config_dir(hass, tmp_path):
    """A config folder of the test's own, so the image cache (.cache/loewe) starts empty."""
    hass.config.config_dir = str(tmp_path)
    return tmp_path


@pytest.fixture
def fake_tv(monkeypatch, aioclient_mock) -> FakeTV:
    """A TV with channel lists that the integration reaches through its SOAP client."""
    tv = FakeTV()

    async def request(self, action, body, **kwargs):
        return await tv.request(action, body, **kwargs)

    async def request_access(self, device_name):
        return await tv.request_access()

    async def host_mac(hass):
        return "aa:bb:cc:00:00:10"

    monkeypatch.setattr(LoeweSoapClient, "request", request)
    monkeypatch.setattr(LoeweSoapClient, "request_access", request_access)
    monkeypatch.setattr("custom_components.loewe.async_get_device_mac", host_mac)
    monkeypatch.setattr(coordinator_module, "CHANNEL_LISTS_DELAY", 0.01)
    monkeypatch.setattr(coordinator_module, "RECONNECT_GRACE", 0)
    monkeypatch.setattr(coordinator_module, "FOLLOW_UP_INTERVAL", 0.01)
    # No channel logos unless a test adds some
    for folder in ("united-states", "international"):
        aioclient_mock.get(
            f"https://api.github.com/repos/tv-logo/tv-logos/contents/countries/{folder}", json=[]
        )
    return tv


@pytest.fixture
def loewe_entry(hass, hass_storage) -> MockConfigEntry:
    """The TV's config entry, not set up yet; storage is in memory (hass_storage)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Loewe TV",
        data={"host": HOST, "resource_path": "/loewe_tablet_0001", "client_mac": "aa:bb:cc:00:00:10"},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def clock(monkeypatch):
    """Moves the coordinator's clock forward: clock(20) is 20 seconds later.

    time.monotonic starts at UPTIME, not at the time since this computer was started,
    which is only a minute or two in CI. clock(100 - UPTIME) before the set-up makes it a
    computer that was started 100 seconds ago.
    """
    offset = 0.0
    start = time.monotonic()

    def forward(seconds: float) -> None:
        nonlocal offset
        offset += seconds

    monkeypatch.setattr(
        coordinator_module,
        "time",
        SimpleNamespace(time=lambda: time.time() + offset, monotonic=lambda: UPTIME + time.monotonic() - start + offset),
    )
    return forward
