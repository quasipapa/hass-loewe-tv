# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""The sensor that tells whether the TV is on, in standby, starting, or cannot be reached.

Verifies openspec/specs/tv-status.
"""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.translation import async_get_translations

from custom_components.loewe import coordinator as coordinator_module
from custom_components.loewe.const import DOMAIN

from .test_channel_lists import SAT_ARTE, _background, _poll, _restart, _set_up
from .test_channel_selects import FAV_SAT_ID, _select, _state

STATUS = "sensor.loewe_tv_status"
PLAYER = "media_player.loewe_tv"
REMOTE = "remote.loewe_tv"
VALUES = ["on", "standby", "starting", "start_failed", "unreachable"]


@pytest.fixture(autouse=True)
def waking(monkeypatch, fake_tv):
    """No real magic packets, and 90 seconds take a third of one."""
    async def send_wol(hass, mac):
        return None

    monkeypatch.setattr(coordinator_module, "async_send_wol", send_wol)
    monkeypatch.setattr(coordinator_module, "WAKE_CHECK_INTERVAL", 0.01)
    monkeypatch.setattr(coordinator_module, "WAKE_TIMEOUT", 0.3)


@pytest.fixture
async def asleep(hass, fake_tv, loewe_entry):
    """The TV was in standby and does not answer any more."""
    fake_tv.power = "idle"
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _poll(hass, coordinator)
    assert _state(hass, STATUS) == "unreachable"
    return coordinator


@pytest.fixture
def history(hass) -> list[tuple[str, str]]:
    """The states that the sensor and the media player change to, in order."""
    changes: list[tuple[str, str]] = []

    def changed(event) -> None:
        changes.append((event.data["entity_id"], event.data["new_state"].state))

    async_track_state_change_event(hass, [STATUS, PLAYER], changed)
    return changes


async def _call(hass, action: str, entity_id: str) -> None:
    domain, service = action.split(".")
    await hass.services.async_call(domain, service, {"entity_id": entity_id}, blocking=True)


async def _until_state(hass, state: str) -> None:
    async with asyncio.timeout(5):
        while _state(hass, STATUS) != state:
            await asyncio.sleep(0.001)


# ---------- The sensor ----------

async def test_sensor_is_enabled_and_lists_its_states(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)

    entry = er.async_get(hass).async_get(STATUS)
    assert entry.disabled_by is None and entry.entity_category is None
    state = hass.states.get(STATUS)
    assert state.name == "Loewe TV Status"
    assert state.attributes["device_class"] == "enum"
    assert state.attributes["options"] == VALUES


async def test_every_state_has_a_text(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    texts = await async_get_translations(hass, "en", "entity", {DOMAIN})
    for value in VALUES:
        assert texts[f"component.{DOMAIN}.entity.sensor.status.state.{value}"]


async def test_tv_on(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    assert _state(hass, STATUS) == "on"


async def test_short_drop_while_watching_stays_on(hass, fake_tv, loewe_entry, monkeypatch):
    monkeypatch.setattr(coordinator_module, "RECONNECT_GRACE", 45)
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _poll(hass, coordinator)
    assert _state(hass, PLAYER) != "off"
    assert _state(hass, STATUS) == "on"


# ---------- Standby and unreachable ----------

async def test_standby_then_unreachable(hass, fake_tv, loewe_entry):
    fake_tv.power = "idle"
    coordinator = await _set_up(hass, loewe_entry)
    assert _state(hass, STATUS) == "standby"

    fake_tv.reachable = False
    await _poll(hass, coordinator)
    assert _state(hass, STATUS) == "unreachable"

    fake_tv.reachable = True
    await _poll(hass, coordinator)
    assert _state(hass, STATUS) == "standby"


async def test_unreachable_shortly_after_it_was_on(hass, fake_tv, loewe_entry, clock, monkeypatch):
    """Switched off with its own remote: standby in one poll, no answer to the next."""
    monkeypatch.setattr(coordinator_module, "RECONNECT_GRACE", 45)
    coordinator = await _set_up(hass, loewe_entry)
    assert _state(hass, STATUS) == "on"

    fake_tv.power = "idle"
    clock(10)
    await _poll(hass, coordinator)
    assert _state(hass, STATUS) == "standby"

    fake_tv.reachable = False
    clock(10)
    await _poll(hass, coordinator)
    assert _state(hass, STATUS) == "unreachable"


async def test_switched_off_together_with_the_media_player(hass, fake_tv, loewe_entry, history):
    await _set_up(hass, loewe_entry)
    polls = fake_tv.count("GetCurrentStatus")
    history.clear()

    await _call(hass, "media_player.turn_off", PLAYER)
    await hass.async_block_till_done()

    assert sorted(history) == [(PLAYER, "off"), (STATUS, "standby")]
    assert fake_tv.count("GetCurrentStatus") == polls  # neither waited for a poll


async def test_restart_while_the_tv_does_not_answer(hass, asleep, loewe_entry):
    await _restart(hass, loewe_entry)
    assert _state(hass, STATUS) == "unreachable"


# ---------- Starting ----------

@pytest.mark.parametrize(("action", "entity_id"), [("media_player.turn_on", PLAYER), ("remote.turn_on", REMOTE)])
async def test_starting_until_the_tv_is_on(hass, fake_tv, asleep, history, action, entity_id):
    await _call(hass, action, entity_id)
    assert _state(hass, STATUS) == "starting"
    await _poll(hass, asleep)  # a poll that is not answered does not end it
    assert _state(hass, STATUS) == "starting"
    assert _state(hass, PLAYER) == "off"

    fake_tv.reachable = True
    await _background(hass)
    assert [state for entity, state in history if entity == STATUS] == ["starting", "on"]


async def test_on_while_the_tv_boots(hass, fake_tv, asleep):
    fake_tv.boot_checks = 3
    fake_tv.reachable = True
    await _call(hass, "media_player.turn_on", PLAYER)
    await _until_state(hass, "on")
    assert _state(hass, PLAYER) != "off"
    await _background(hass)
    assert _state(hass, STATUS) == "on"


async def test_channel_chosen_in_standby(hass, fake_tv, loewe_entry, history):
    fake_tv.power = "idle"
    await _set_up(hass, loewe_entry)
    history.clear()

    await _select(hass, FAV_SAT_ID, "11. arte HD")
    assert _state(hass, STATUS) == "starting"
    await _background(hass)

    assert [state for entity, state in history if entity == STATUS] == ["starting", "on"]
    assert fake_tv.zaps() == [SAT_ARTE["locator"]]


async def test_turned_off_while_starting(hass, fake_tv, asleep):
    await _call(hass, "media_player.turn_on", PLAYER)
    await _call(hass, "media_player.turn_off", PLAYER)
    assert _state(hass, STATUS) == "unreachable"
    await _background(hass)
    assert _state(hass, STATUS) == "unreachable"


async def test_turn_on_while_on(hass, fake_tv, loewe_entry, history):
    await _set_up(hass, loewe_entry)
    history.clear()
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    assert _state(hass, STATUS) == "on"
    assert [state for entity, state in history if entity == STATUS] == []


async def test_key_accepted_but_the_tv_stays_in_standby(hass, fake_tv, loewe_entry, monkeypatch):
    fake_tv.power = "idle"
    await _set_up(hass, loewe_entry)
    monkeypatch.setattr(fake_tv, "_switch_on", lambda: None)

    await _call(hass, "media_player.turn_on", PLAYER)
    assert _state(hass, STATUS) == "starting"
    await _background(hass)

    assert fake_tv.accepted_keys == ["22"]
    assert _state(hass, STATUS) == "standby"


async def test_the_end_of_an_older_start_does_not_end_a_newer_one(hass, fake_tv, loewe_entry, monkeypatch):
    fake_tv.power = "idle"
    coordinator = await _set_up(hass, loewe_entry)
    monkeypatch.setattr(fake_tv, "_switch_on", lambda: None)
    await _select(hass, FAV_SAT_ID, "11. arte HD")
    older = coordinator._start
    await _select(hass, FAV_SAT_ID, "1. Das Erste HD")

    coordinator._end_start(older)
    assert _state(hass, STATUS) == "starting"
    await _background(hass)
    assert _state(hass, STATUS) == "standby"


# ---------- A failed start ----------

@pytest.fixture
async def start_failed(hass, asleep, history):
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    assert [state for entity, state in history if entity == STATUS] == ["starting", "start_failed"]
    return asleep


async def test_failed_start_stays_while_the_tv_does_not_answer(hass, fake_tv, start_failed):
    for _ in range(3):
        await _poll(hass, start_failed)
        assert _state(hass, STATUS) == "start_failed"


async def test_late_answer_ends_the_failed_start(hass, fake_tv, start_failed):
    fake_tv.reachable = True
    await _poll(hass, start_failed)
    assert _state(hass, STATUS) == "standby"

    fake_tv.reachable = False
    await _poll(hass, start_failed)
    assert _state(hass, STATUS) == "unreachable"  # the failure is forgotten


async def test_second_attempt_after_a_failed_start(hass, fake_tv, start_failed):
    await _call(hass, "media_player.turn_on", PLAYER)
    assert _state(hass, STATUS) == "starting"


@pytest.mark.parametrize(("action", "entity_id"), [("media_player.turn_off", PLAYER), ("remote.turn_off", REMOTE)])
async def test_turned_off_after_a_failed_start(hass, fake_tv, start_failed, action, entity_id):
    await _call(hass, action, entity_id)
    assert _state(hass, STATUS) == "unreachable"
