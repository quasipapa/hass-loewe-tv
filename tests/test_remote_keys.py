# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Single and held presses of the TV's remote control keys.

Verifies openspec/specs/remote-keys.
"""

from __future__ import annotations

import re

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.remote import LoeweTVRemote

DOWN = ("l2700", "33")
RIGHT = ("l2700", "16")
VOL_UP = ("l2700", "21")
VOL_DOWN = ("l2700", "20")
FAST_FORWARD = ("l2700-hdr", "52")
SINGLE = ["press", "release"]


def _held(repeats: int) -> list[str]:
    return ["press", "delayed", *["repeat"] * repeats, "release"]


def _events(body: str) -> list[tuple[str, str, str]]:
    """The (alphabet, value, mode) of each key event in an InjectRCKey request."""
    return re.findall(r'<ltv:RCKeyEvent alphabet="([^"]*)" value="([^"]*)" mode="([^"]*)"/>', body)


def _key(body: str) -> tuple[tuple[str, str], list[str]]:
    """The one key an InjectRCKey request is about, and the modes of its events in order."""
    events = _events(body)
    keys = {(alphabet, value) for alphabet, value, _ in events}
    assert len(keys) == 1
    return keys.pop(), [mode for _, _, mode in events]


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"})
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def bodies() -> list[str]:
    """The bodies of the InjectRCKey requests the TV received."""
    return []


@pytest.fixture
async def coordinator(hass, entry, bodies) -> LoeweTVCoordinator:
    async def send(action: str, extra_xml: str) -> str:
        assert action == "InjectRCKey"
        bodies.append(extra_xml)
        return "<InjectRCKeyResponse/>"

    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)
    coordinator._send = send
    entry.runtime_data = coordinator
    yield coordinator
    await coordinator.async_shutdown()


@pytest.fixture
def remote(coordinator, entry) -> LoeweTVRemote:
    return LoeweTVRemote(coordinator, entry)


@pytest.fixture
def pauses(monkeypatch) -> list[float]:
    """The pauses between two presses, not waited for."""
    pauses: list[float] = []

    async def sleep(seconds: float) -> None:
        pauses.append(seconds)

    monkeypatch.setattr("custom_components.loewe.remote.asyncio.sleep", sleep)
    return pauses


def _limit_warnings(caplog) -> list[str]:
    return [
        record.getMessage() for record in caplog.records
        if record.levelname == "WARNING" and "10 seconds at most" in record.getMessage()
    ]


# ---------- The key request ----------

async def test_request_without_repeats_is_unchanged(coordinator, bodies):
    assert await coordinator.async_inject_rc_key(33)
    assert await coordinator.async_inject_rc_key(33, repeat=0)

    assert bodies == [
        "<ltv:InputEventSequence>"
        '<ltv:RCKeyEvent alphabet="l2700" value="33" mode="press"/>'
        '<ltv:RCKeyEvent alphabet="l2700" value="33" mode="release"/>'
        "</ltv:InputEventSequence>"
    ] * 2


async def test_repeats_go_between_press_and_release_in_one_request(coordinator, bodies):
    assert await coordinator.async_inject_rc_key(33, repeat=5)

    assert [_key(body) for body in bodies] == [(DOWN, _held(5))]


# ---------- remote.send_command: single presses ----------

async def test_key_without_hold_secs_is_a_single_press(remote, bodies):
    await remote.async_send_command(["down"])

    assert [_key(body) for body in bodies] == [(DOWN, SINGLE)]


@pytest.mark.parametrize("hold_secs", [0, -1])
async def test_hold_secs_of_0_or_less_is_a_single_press(remote, bodies, hold_secs):
    await remote.async_send_command(["vol_up"], hold_secs=hold_secs)

    assert [_key(body) for body in bodies] == [(VOL_UP, SINGLE)]


# ---------- remote.send_command: held keys ----------

@pytest.mark.parametrize(
    ("hold_secs", "repeats"),
    [(0.05, 1), (0.2, 1), (0.4, 2), (1, 5), (10, 50)],
)
async def test_hold_secs_sets_the_number_of_repeats(remote, bodies, caplog, hold_secs, repeats):
    await remote.async_send_command(["down"], hold_secs=hold_secs)

    assert [_key(body) for body in bodies] == [(DOWN, _held(repeats))]
    assert _limit_warnings(caplog) == []


async def test_recorder_key_is_held_in_its_own_alphabet(remote, bodies):
    await remote.async_send_command(["fast_forward"], hold_secs=1)

    assert [_key(body) for body in bodies] == [(FAST_FORWARD, _held(5))]


async def test_hold_over_the_limit_is_shortened_with_a_warning(remote, bodies, caplog):
    await remote.async_send_command(["vol_down"], hold_secs=60)

    assert [_key(body) for body in bodies] == [(VOL_DOWN, _held(50))]
    assert len(_limit_warnings(caplog)) == 1


async def test_limit_is_logged_once_per_action(remote, bodies, caplog, pauses):
    await remote.async_send_command(["vol_down"], hold_secs=60, num_repeats=2)

    assert [_key(body) for body in bodies] == [(VOL_DOWN, _held(50))] * 2
    assert len(_limit_warnings(caplog)) == 1


async def test_hold_applies_to_every_repetition(remote, bodies, pauses):
    await remote.async_send_command(["down"], hold_secs=1, num_repeats=2, delay_secs=0.3)

    assert [_key(body) for body in bodies] == [(DOWN, _held(5))] * 2
    assert pauses == [0.3]  # delay_secs only, not the length of the hold


async def test_hold_applies_to_every_key(remote, bodies, pauses):
    await remote.async_send_command(["down", "right"], hold_secs=1)

    assert [_key(body) for body in bodies] == [(DOWN, _held(5)), (RIGHT, _held(5))]


async def test_send_command_action_holds_the_key(hass, fake_tv, loewe_entry):
    """Through Home Assistant's action, which checks and converts hold_secs."""
    assert await hass.config_entries.async_setup(loewe_entry.entry_id)
    await hass.async_block_till_done()
    (entity_id,) = hass.states.async_entity_ids("remote")

    await hass.services.async_call(
        "remote", "send_command",
        {"entity_id": entity_id, "command": "down", "hold_secs": 1}, blocking=True,
    )
    await hass.services.async_call(
        "remote", "send_command", {"entity_id": entity_id, "command": "down"}, blocking=True
    )

    keys = [_key(body) for action, body in fake_tv.requests if action == "InjectRCKey"]
    assert keys == [(DOWN, _held(5)), (DOWN, SINGLE)]
