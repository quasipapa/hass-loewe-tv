# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Switching the TV off from Home Assistant, and what its entities show from then on.

Verifies openspec/specs/power-off.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import nullcontext

import pytest
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError

from custom_components.loewe import coordinator as coordinator_module

from .conftest import UPTIME
from .test_channel_lists import SAT_ARTE, SAT_ERSTE, _background, _poll, _set_up
from .test_channel_selects import FAV_DVBT_ID, FAV_SAT_ID, _select, _state

PLAYER = "media_player.loewe_tv"
REMOTE = "remote.loewe_tv"
PROGRAMME = "sensor.loewe_tv_current_programme"
SERVICE = "sensor.loewe_tv_current_service"
RECORDINGS = "sensor.loewe_tv_scheduled_recordings"

ARTE = "11. arte HD"


def _event(name: str) -> str:
    return f"<LiveEvent><Name>{name}</Name><Locator>{SAT_ARTE['locator']}</Locator></LiveEvent>"


def _timer(uuid: str) -> str:
    start = int(time.time()) + 86400
    return (
        f"<ResultTimerList><EntryUuid>{uuid}</EntryUuid><EntryTitle>Tatort</EntryTitle>"
        f"<Start>{start}</Start><End>{start + 5400}</End></ResultTimerList>"
    )


@pytest.fixture(autouse=True)
def reconnect_grace(monkeypatch, fake_tv):
    """The real grace period, which the fake_tv fixture switches off."""
    monkeypatch.setattr(coordinator_module, "RECONNECT_GRACE", 45)


@pytest.fixture
async def watching(hass, fake_tv, loewe_entry, clock, aioclient_mock):
    """The TV shows arte HD, with a programme and two recording timers."""
    aioclient_mock.get("https://api.tvmaze.com/search/shows", json=[])  # no artwork
    fake_tv.locator = SAT_ARTE["locator"]
    fake_tv.bodies = {
        "GetCurrentEvent": _event("Karambolage"),
        "GetNextEvent": _event("ARTE Journal"),
        "GetTimerList": f"<ResultTimerListFragment>{_timer('1')}{_timer('2')}</ResultTimerListFragment>",
    }
    coordinator = await _set_up(hass, loewe_entry)
    _assert_shows_arte(hass)
    assert _state(hass, REMOTE) == "on"
    assert _state(hass, PROGRAMME) == "Karambolage"
    assert _state(hass, SERVICE) == "arte HD"
    assert _state(hass, RECORDINGS) == "2"
    return coordinator


def _assert_shows_arte(hass) -> None:
    assert _state(hass, PLAYER) == "playing"
    assert hass.states.get(PLAYER).attributes["media_channel"] == "arte HD"
    assert _state(hass, FAV_SAT_ID) == ARTE


def _assert_off(hass) -> None:
    """Every entity shows the TV as off, and none a channel or programme."""
    player = hass.states.get(PLAYER)
    assert player.state == "off"
    assert "arte HD" not in str(player.attributes.get("media_channel"))
    assert "Karambolage" not in str(player.attributes)
    assert _state(hass, REMOTE) == "off"
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN
    assert _state(hass, FAV_DVBT_ID) == STATE_UNKNOWN
    programme = hass.states.get(PROGRAMME)
    assert programme.state == STATE_UNKNOWN
    assert programme.attributes["channel"] is None
    assert programme.attributes["next_programme"] is None
    assert _state(hass, SERVICE) not in ("arte HD", STATE_UNAVAILABLE)


async def _call(hass, action: str, entity_id: str, **data) -> None:
    domain, service = action.split(".")
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)


async def _player_off(hass) -> None:
    await _call(hass, "media_player.turn_off", PLAYER)


async def _remote_off(hass) -> None:
    await _call(hass, "remote.turn_off", REMOTE)


async def _command_off(hass) -> None:
    await _call(hass, "remote.send_command", REMOTE, command="power_off")


async def _until_requested(fake_tv, action: str, count: int) -> None:
    """Wait until the TV has received the action `count` times."""
    async with asyncio.timeout(5):
        while fake_tv.count(action) < count:
            await asyncio.sleep(0.001)


every_way = pytest.mark.parametrize("switch_off", [_player_off, _remote_off, _command_off])


# ---------- All entities show the TV as off once it has accepted the key ----------

@every_way
async def test_all_entities_show_off_at_once(hass, fake_tv, watching, switch_off):
    polls = fake_tv.count("GetCurrentStatus")
    await switch_off(hass)
    _assert_off(hass)
    assert fake_tv.count("GetCurrentStatus") == polls  # none of them waited for a poll


@every_way
async def test_recording_timers_stay(hass, fake_tv, watching, switch_off):
    await switch_off(hass)
    assert _state(hass, RECORDINGS) == "2"


async def test_other_keys_do_not_switch_off(hass, fake_tv, watching):
    """Among them "power", which toggles, and key 25 of the recorder's alphabet."""
    await _call(hass, "remote.send_command", REMOTE, command=["power", "info"])
    await watching.async_inject_rc_key(25, "l2700-hdr")
    _assert_shows_arte(hass)


async def test_remote_turn_off_does_not_poll(hass, fake_tv, watching):
    """The TV may still say that it is on right after the key."""
    polls = fake_tv.count("GetCurrentStatus")
    await _remote_off(hass)
    await _background(hass)
    assert fake_tv.count("GetCurrentStatus") == polls


async def test_polls_after_a_power_on_end_with_the_power_off(hass, fake_tv, watching, monkeypatch):
    fake_tv.power = "idle"
    await _poll(hass, watching)
    monkeypatch.setattr(coordinator_module, "FOLLOW_UP_INTERVAL", 0.05)
    await _call(hass, "media_player.turn_on", PLAYER)
    await _until_requested(fake_tv, "InjectRCKey", 1)

    await _player_off(hass)
    polls = fake_tv.count("GetCurrentStatus")
    await _background(hass)

    assert fake_tv.count("GetCurrentStatus") == polls
    _assert_off(hass)


# ---------- A poll under way does not undo the power-off ----------

@pytest.mark.parametrize("action", ["GetCurrentPlayback", "GetVolume", "GetCurrentEvent"])
async def test_switched_off_during_a_poll(hass, fake_tv, watching, clock, action):
    """The poll has read that the TV is on, and waits for its answer to `action`."""
    clock(120)  # the programme is due to be read again
    fake_tv.held[action] = asyncio.Event()
    asked = fake_tv.count(action)
    poll = hass.async_create_task(watching.async_refresh())
    await _until_requested(fake_tv, action, asked + 1)

    await _player_off(hass)
    _assert_off(hass)
    fake_tv.held[action].set()
    await poll
    await hass.async_block_till_done()

    assert watching.last_update_success
    _assert_off(hass)


async def test_running_poll_never_shows_the_channel_again(hass, fake_tv, watching):
    """Entities updated between the power-off and the end of the poll don't show the channel."""
    fake_tv.held["GetVolume"] = asyncio.Event()
    fake_tv.held["GetCurrentEvent"] = asyncio.Event()
    watching._event_expires = 0.0
    asked = fake_tv.count("GetVolume")
    poll = hass.async_create_task(watching.async_refresh())
    await _until_requested(fake_tv, "GetVolume", asked + 1)

    await _player_off(hass)
    fake_tv.held["GetVolume"].set()
    for _ in range(20):
        await asyncio.sleep(0)
        watching.async_update_listeners()  # e.g. the channel lists have been read again
        _assert_off(hass)

    fake_tv.held["GetCurrentEvent"].set()
    await poll
    _assert_off(hass)


async def test_running_poll_with_an_empty_status_keeps_the_entities_available(hass, fake_tv, watching):
    fake_tv.held["GetCurrentStatus"] = asyncio.Event()
    fake_tv.falsely_empty.add("GetCurrentStatus")
    asked = fake_tv.count("GetCurrentStatus")
    poll = hass.async_create_task(watching.async_refresh())
    await _until_requested(fake_tv, "GetCurrentStatus", asked + 1)

    await _player_off(hass)
    fake_tv.held["GetCurrentStatus"].set()
    await poll
    await hass.async_block_till_done()

    assert watching.last_update_success
    _assert_off(hass)


async def test_empty_status_without_a_power_off_still_fails_the_poll(hass, fake_tv, watching):
    fake_tv.falsely_empty.add("GetCurrentStatus")
    await _poll(hass, watching)
    assert _state(hass, PLAYER) == STATE_UNAVAILABLE


async def test_switched_off_while_the_programme_is_read(hass, fake_tv, watching, monkeypatch):
    """The follow-up after a channel change reads the programme on its own, without a poll."""
    monkeypatch.setattr(coordinator_module.asyncio, "sleep", _short_sleep(asyncio.sleep))
    fake_tv.locator = SAT_ERSTE["locator"]
    await _poll(hass, watching)

    async def no_refresh():
        return None

    monkeypatch.setattr(watching, "async_request_refresh", no_refresh)
    watching.current_event = {}
    fake_tv.held["GetCurrentEvent"] = asyncio.Event()
    asked = fake_tv.count("GetCurrentEvent")
    await _select(hass, FAV_SAT_ID, ARTE)
    await _until_requested(fake_tv, "GetCurrentEvent", asked + 1)

    await _player_off(hass)
    fake_tv.held["GetCurrentEvent"].set()
    await _background(hass)

    assert watching.last_update_success
    assert watching.current_event == {}
    _assert_off(hass)


def _short_sleep(sleep):
    """Seconds become milliseconds."""

    async def short(seconds: float) -> None:
        await sleep(seconds / 1000)

    return short


async def test_programme_read_for_a_channel_left_meanwhile_is_dropped(hass, fake_tv, watching):
    fake_tv.held["GetCurrentEvent"] = asyncio.Event()
    watching._event_expires = 0.0
    asked = fake_tv.count("GetCurrentEvent")
    read = hass.async_create_task(watching._async_update_events())
    await _until_requested(fake_tv, "GetCurrentEvent", asked + 1)

    watching._clear_now_playing()
    fake_tv.held["GetCurrentEvent"].set()
    await read

    assert (watching.current_event, watching.next_event, watching.artwork) == ({}, {}, None)


async def test_other_channel_chosen_while_the_programme_is_read(hass, fake_tv, watching, monkeypatch):
    """The poll must not show the new channel with the programme of the one before."""
    monkeypatch.setattr(coordinator_module.asyncio, "sleep", _short_sleep(asyncio.sleep))

    async def no_refresh():
        return None

    monkeypatch.setattr(watching, "async_request_refresh", no_refresh)
    fake_tv.held["GetCurrentEvent"] = asyncio.Event()
    watching._event_expires = 0.0
    asked = fake_tv.count("GetCurrentEvent")
    poll = hass.async_create_task(watching.async_refresh())
    await _until_requested(fake_tv, "GetCurrentEvent", asked + 1)

    await _select(hass, FAV_SAT_ID, "1. Das Erste HD")
    fake_tv.held["GetCurrentEvent"].set()
    await poll

    assert _state(hass, FAV_SAT_ID) == "1. Das Erste HD"
    assert _state(hass, PROGRAMME) == STATE_UNKNOWN
    await _background(hass)


async def test_switched_off_while_the_artwork_is_looked_up(hass, fake_tv, watching, monkeypatch):
    looking, found = asyncio.Event(), asyncio.Event()

    async def lookup(title):
        looking.set()
        await found.wait()
        return "https://example.com/karambolage.jpg"

    monkeypatch.setattr(watching, "async_lookup_artwork", lookup)
    watching._event_expires = 0.0
    read = hass.async_create_task(watching._async_update_events())
    await looking.wait()

    await _player_off(hass)
    found.set()
    await read

    assert (watching.current_event, watching.next_event, watching.artwork) == ({}, {}, None)


# ---------- A TV that stops answering after the power-off stays off ----------

@every_way
async def test_tv_that_stops_answering_stays_off(hass, fake_tv, watching, clock, switch_off):
    fake_tv.on_power_off = "silent"
    await switch_off(hass)
    for _ in range(12):  # two minutes
        clock(10)
        await _poll(hass, watching)
        _assert_off(hass)


async def test_switched_off_shortly_after_switching_on(hass, fake_tv, watching, clock):
    fake_tv.power = "idle"
    await _poll(hass, watching)
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    assert _state(hass, PLAYER) == "playing"

    clock(20)
    fake_tv.on_power_off = "silent"
    await _player_off(hass)
    for _ in range(6):
        clock(10)
        await _poll(hass, watching)
        _assert_off(hass)


async def test_switched_off_shortly_after_the_host_started(hass, fake_tv, watching, clock):
    """time.monotonic is still low then: a power-on that never was must not seem recent."""
    clock(10 - UPTIME)
    fake_tv.on_power_off = "silent"
    await _player_off(hass)
    clock(10)
    await _poll(hass, watching)
    _assert_off(hass)


async def test_tv_still_on_for_a_moment_is_off_with_the_first_unanswered_poll(
    hass, fake_tv, watching, clock
):
    await _player_off(hass)
    fake_tv.power = "tv"  # still says so shortly after the key
    clock(2)
    await _poll(hass, watching)
    _assert_shows_arte(hass)

    fake_tv.reachable = False
    for _ in range(6):
        clock(10)
        await _poll(hass, watching)
        _assert_off(hass)


# ---------- A TV that has gone from on to standby stays off ----------

async def _own_remote_off(hass, fake_tv, coordinator) -> None:
    """Switched off with the TV's own remote; a poll finds it in standby."""
    fake_tv.power = "idle"
    await _poll(hass, coordinator)
    _assert_off(hass)


async def _stays_off_unanswered(hass, fake_tv, coordinator, clock) -> None:
    fake_tv.reachable = False
    for seconds in (11, 19, 19, 10):
        clock(seconds)
        await _poll(hass, coordinator)
        _assert_off(hass)


async def test_own_remote_shortly_after_a_power_on(hass, fake_tv, watching, clock):
    await _own_remote_off(hass, fake_tv, watching)
    clock(100)
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    _assert_shows_arte(hass)

    clock(25)
    await _own_remote_off(hass, fake_tv, watching)
    await _stays_off_unanswered(hass, fake_tv, watching, clock)


async def test_own_remote_shortly_after_a_channel_chosen_in_standby(hass, fake_tv, watching, clock):
    await _own_remote_off(hass, fake_tv, watching)
    clock(100)
    await _select(hass, FAV_SAT_ID, ARTE)
    await _background(hass)
    _assert_shows_arte(hass)

    clock(25)
    await _own_remote_off(hass, fake_tv, watching)
    await _stays_off_unanswered(hass, fake_tv, watching, clock)


async def test_standby_reported_after_the_power_on_key(hass, fake_tv, watching, clock, monkeypatch):
    """Off and on again between two polls: the standby that follows is the one before the start."""
    await _player_off(hass)
    clock(5)
    monkeypatch.setattr(fake_tv, "_switch_on", lambda: None)  # takes the key, still in standby
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    _assert_off(hass)

    fake_tv.reachable = False
    for _ in range(3):
        clock(10)
        await _poll(hass, watching)
        assert _state(hass, PLAYER) == "on"


async def test_switched_on_from_home_assistant_after_its_own_remote(hass, fake_tv, watching, clock):
    await _own_remote_off(hass, fake_tv, watching)
    clock(10)
    fake_tv.boot_checks = 4  # the follow-up's check and the three polls below
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    assert _state(hass, PLAYER) == "on"

    for _ in range(3):
        clock(10)
        await _poll(hass, watching)
        assert _state(hass, PLAYER) == "on"


# ---------- A TV that reports on after the power-off is shown as on ----------

@pytest.mark.parametrize("on_power_off", ["standby", "silent"])
async def test_switched_on_again_with_its_own_remote(hass, fake_tv, watching, clock, on_power_off):
    fake_tv.on_power_off = on_power_off
    await _player_off(hass)
    clock(10)
    await _poll(hass, watching)
    _assert_off(hass)

    fake_tv.reachable, fake_tv.power = True, "tv"
    clock(10)
    await _poll(hass, watching)
    _assert_shows_arte(hass)


async def test_switched_on_again_from_home_assistant(hass, fake_tv, watching, clock):
    await _player_off(hass)
    clock(10)
    fake_tv.boot_checks = 4  # the follow-up's check and the three polls below
    await _call(hass, "media_player.turn_on", PLAYER)
    await _background(hass)
    assert _state(hass, PLAYER) == "on"

    for _ in range(3):
        clock(10)
        await _poll(hass, watching)
        assert _state(hass, PLAYER) == "on"

    clock(10)
    await _poll(hass, watching)
    _assert_shows_arte(hass)


# ---------- A power-off key the TV does not accept changes nothing ----------

@every_way
async def test_key_not_answered(hass, fake_tv, watching, clock, switch_off):
    fake_tv.on_power_off = "unanswered"
    # The key as a command reports it (remote-keys), turning off doesn't
    with pytest.raises(HomeAssistantError) if switch_off is _command_off else nullcontext():
        await switch_off(hass)
    _assert_shows_arte(hass)
    clock(10)
    await _poll(hass, watching)
    _assert_shows_arte(hass)


# ---------- A short network drop is not a power-off ----------

async def test_short_drop_while_watching(hass, fake_tv, watching, clock):
    fake_tv.reachable = False
    for _ in range(2):
        clock(10)
        await _poll(hass, watching)
        _assert_shows_arte(hass)
    fake_tv.reachable = True
    clock(10)
    await _poll(hass, watching)
    _assert_shows_arte(hass)


async def test_short_drop_long_after_a_power_off(hass, fake_tv, watching, clock):
    """The grace period is back once the TV is on again and the power-off is 45 s ago."""
    await _player_off(hass)
    clock(50)
    fake_tv.power = "tv"
    await _poll(hass, watching)
    fake_tv.reachable = False
    clock(20)
    await _poll(hass, watching)
    _assert_shows_arte(hass)


async def test_long_drop(hass, fake_tv, watching, clock):
    fake_tv.reachable = False
    clock(44)
    await _poll(hass, watching)
    _assert_shows_arte(hass)
    clock(2)
    await _poll(hass, watching)
    _assert_off(hass)
