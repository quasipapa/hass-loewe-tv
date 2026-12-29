# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""How the recording entities follow the timers of the TV's DR+ recorder.

Verifies openspec/specs/recording-timers.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from homeassistant.const import STATE_UNKNOWN

from custom_components.loewe import coordinator as coordinator_module

from .conftest import UPTIME
from .test_channel_lists import _background, _poll, _set_up
from .test_channel_selects import _state

PLAYER = "media_player.loewe_tv"
STATUS = "sensor.loewe_tv_status"
RECORDING = "binary_sensor.loewe_tv_recording"
SCHEDULED = "sensor.loewe_tv_scheduled_recordings"


def _timer(
    title: str = "Tatort", *, recording: bool = False, ends_in: int = 5400, recording_type: int = 1
) -> str:
    """A timer as in GetTimerList; one that is recording has started 10 minutes ago."""
    now = int(time.time())
    start = now - 600 if recording else now + 86400
    end = now + ends_in if recording else start + 5400
    return (
        f"<ResultTimerList><EntryUuid>{title}</EntryUuid><EntryTitle>{title}</EntryTitle>"
        f"<SourceName>arte HD</SourceName><Start>{start}</Start><End>{end}</End>"
        f"<RecordingType>{recording_type}</RecordingType>"
        f"<Attributes>{0x80 if recording else 0}</Attributes></ResultTimerList>"
    )


def _set_timers(tv, *timers: str) -> None:
    tv.bodies["GetTimerList"] = f"<ResultTimerListFragment>{''.join(timers)}</ResultTimerListFragment>"


def _assert_recording(hass, on: bool, *, scheduled: int) -> None:
    """Both entities say the same about whether the TV is recording."""
    assert _state(hass, RECORDING) == ("on" if on else "off")
    timers = hass.states.get(SCHEDULED)
    assert timers.state == str(scheduled)
    assert timers.attributes["recording_now"] is on
    assert any(timer["recording"] for timer in timers.attributes["recordings"]) is on


async def _switch_off(hass) -> None:
    await hass.services.async_call("media_player", "turn_off", {"entity_id": PLAYER}, blocking=True)


@pytest.fixture(autouse=True)
def reconnect_grace(monkeypatch, fake_tv):
    """The real grace period, which the fake_tv fixture switches off."""
    monkeypatch.setattr(coordinator_module, "RECONNECT_GRACE", 45)


@pytest.fixture
async def idle(hass, fake_tv, loewe_entry, clock):
    """The TV is on and has no timers."""
    _set_timers(fake_tv)
    coordinator = await _set_up(hass, loewe_entry)
    _assert_recording(hass, False, scheduled=0)
    return coordinator


@pytest.fixture
async def recording(hass, fake_tv, loewe_entry, clock):
    """The TV is on and recording."""
    _set_timers(fake_tv, _timer(recording=True))
    coordinator = await _set_up(hass, loewe_entry)
    _assert_recording(hass, True, scheduled=1)
    return coordinator


@pytest.fixture
async def recording_in_standby(hass, fake_tv, recording, clock):
    """The TV was switched off while it was recording, and goes on recording."""
    await _switch_off(hass)
    await _background(hass)
    clock(10)
    await _poll(hass, recording)
    assert _state(hass, STATUS) == "standby"
    _assert_recording(hass, True, scheduled=1)
    return recording


# ---------- Recording timers follow the TV within about a minute ----------

async def test_recording_started_on_the_tv(hass, fake_tv, idle, clock):
    _set_timers(fake_tv, _timer(recording=True))
    clock(60)
    await _poll(hass, idle)
    _assert_recording(hass, True, scheduled=1)
    attributes = hass.states.get(RECORDING).attributes
    assert (attributes["title"], attributes["channel"]) == ("Tatort", "arte HD")


async def test_recording_stopped_early_on_the_tv(hass, fake_tv, recording, clock):
    _set_timers(fake_tv)
    clock(60)
    await _poll(hass, recording)
    _assert_recording(hass, False, scheduled=0)


async def test_timer_starts_to_record_in_standby(hass, fake_tv, loewe_entry, clock):
    fake_tv.power = "idle"
    _set_timers(fake_tv, _timer())
    coordinator = await _set_up(hass, loewe_entry)
    _assert_recording(hass, False, scheduled=1)

    _set_timers(fake_tv, _timer(recording=True))
    clock(60)
    await _poll(hass, coordinator)
    _assert_recording(hass, True, scheduled=1)


async def test_recording_past_its_planned_end(hass, fake_tv, recording, clock):
    """The TV may record a margin after it."""
    _set_timers(fake_tv, _timer(recording=True, ends_in=-120))
    clock(60)
    await _poll(hass, recording)
    _assert_recording(hass, True, scheduled=1)


async def test_timers_are_read_once_a_minute(hass, fake_tv, idle, clock):
    before = fake_tv.count("GetTimerList")
    for _ in range(12):  # two minutes
        clock(10)
        await _poll(hass, idle)
    assert fake_tv.count("GetTimerList") - before == 2


# ---------- The timers are read when the TV is switched off ----------

async def test_recording_stopped_then_switched_off(hass, fake_tv, recording, clock):
    _set_timers(fake_tv)
    clock(10)
    await _switch_off(hass)
    await _background(hass)
    _assert_recording(hass, False, scheduled=0)

    fake_tv.reachable = False
    for _ in range(6):
        clock(10)
        await _poll(hass, recording)
        _assert_recording(hass, False, scheduled=0)


async def test_recording_started_then_switched_off(hass, fake_tv, idle, clock):
    """The action does not wait for the TV's answer, and no poll is needed."""
    _set_timers(fake_tv, _timer(recording=True))
    fake_tv.held["GetTimerList"] = asyncio.Event()
    clock(10)
    await _switch_off(hass)
    assert _state(hass, PLAYER) == "off"
    _assert_recording(hass, False, scheduled=0)

    fake_tv.held["GetTimerList"].set()
    await _background(hass)
    _assert_recording(hass, True, scheduled=1)
    assert _state(hass, PLAYER) == "off"


async def test_switched_off_with_its_own_remote(hass, fake_tv, recording, clock):
    _set_timers(fake_tv)
    fake_tv.power = "idle"
    clock(10)
    await _poll(hass, recording)
    _assert_recording(hass, False, scheduled=0)

    before = fake_tv.count("GetTimerList")
    clock(10)
    await _poll(hass, recording)
    assert fake_tv.count("GetTimerList") == before


async def test_timer_list_not_answered_during_the_switch_off(hass, fake_tv, recording, clock):
    fake_tv.unanswered.add("GetTimerList")
    clock(10)
    await _switch_off(hass)
    await _background(hass)
    assert _state(hass, PLAYER) == "off"
    assert _state(hass, SCHEDULED) == "1"


# ---------- A TV that stops answering is no longer recording ----------

async def test_silent_tv_has_finished_recording(hass, fake_tv, recording_in_standby, clock):
    fake_tv.reachable = False
    for _ in range(4):  # up to 40 s after the last answer
        clock(10)
        await _poll(hass, recording_in_standby)
        assert _state(hass, STATUS) == "unreachable"
        _assert_recording(hass, True, scheduled=1)
    clock(10)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, False, scheduled=1)


async def test_missed_polls_do_not_end_a_recording(hass, fake_tv, recording_in_standby, clock):
    fake_tv.reachable = False
    for _ in range(2):
        clock(10)
        await _poll(hass, recording_in_standby)
        _assert_recording(hass, True, scheduled=1)
    fake_tv.reachable = True
    for _ in range(6):
        clock(10)
        await _poll(hass, recording_in_standby)
        _assert_recording(hass, True, scheduled=1)


async def test_network_drop_while_the_tv_is_on(hass, fake_tv, recording, clock):
    """Recording goes off together with the media player."""
    fake_tv.reachable = False
    clock(40)
    await _poll(hass, recording)
    assert _state(hass, PLAYER) != "off"
    _assert_recording(hass, True, scheduled=1)
    clock(10)
    await _poll(hass, recording)
    assert _state(hass, PLAYER) == "off"
    _assert_recording(hass, False, scheduled=1)


# ---------- Timers that are over do not count while the TV is silent ----------

def _titles(hass) -> list[str]:
    return [timer["title"] for timer in hass.states.get(SCHEDULED).attributes["recordings"]]


@pytest.mark.parametrize("recording_type", [1, 0x4], ids=["one-off", "daily"])
async def test_finished_recording_leaves_the_list(
    hass, fake_tv, recording_in_standby, clock, recording_type
):
    """The TV reports it as recording until it goes silent, minutes after the planned end."""
    _set_timers(
        fake_tv,
        _timer(recording=True, ends_in=-120, recording_type=recording_type),
        _timer("Karambolage"),
    )
    clock(60)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, True, scheduled=2)

    fake_tv.reachable = False
    clock(40)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, True, scheduled=2)
    clock(10)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, False, scheduled=1)
    assert _titles(hass) == ["Karambolage"]


async def test_timer_ends_while_the_tv_is_silent(hass, fake_tv, idle, clock):
    """It was never seen recording, for example because the TV has no power."""
    _set_timers(fake_tv, _timer("Tatort"), _timer("Karambolage", recording=True, ends_in=600))
    clock(60)
    await _poll(hass, idle)
    fake_tv.reachable = False
    clock(60)
    await _poll(hass, idle)
    _assert_recording(hass, False, scheduled=2)

    clock(600)
    await _poll(hass, idle)
    assert _titles(hass) == ["Tatort"]
    clock(86400 + 5400)
    await _poll(hass, idle)
    _assert_recording(hass, False, scheduled=0)


async def test_the_tvs_list_counts_again_once_it_answers(hass, fake_tv, recording_in_standby, clock):
    _set_timers(fake_tv, _timer(recording=True, ends_in=-120))
    clock(60)
    await _poll(hass, recording_in_standby)
    fake_tv.reachable = False
    clock(45)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, False, scheduled=0)

    fake_tv.reachable = True
    clock(10)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, True, scheduled=1)


# ---------- The timers are read with the first poll the TV answers ----------

async def test_computer_has_just_started(hass, fake_tv, loewe_entry, clock):
    clock(100 - UPTIME)
    _set_timers(fake_tv, _timer("Tatort"), _timer("Karambolage"))
    await _set_up(hass, loewe_entry)
    _assert_recording(hass, False, scheduled=2)


async def test_tv_does_not_answer_at_first(hass, fake_tv, loewe_entry, clock):
    clock(100 - UPTIME)
    _set_timers(fake_tv, _timer("Tatort"), _timer("Karambolage"))
    fake_tv.reachable = False
    coordinator = await _set_up(hass, loewe_entry)
    assert _state(hass, SCHEDULED) == STATE_UNKNOWN
    assert _state(hass, RECORDING) == STATE_UNKNOWN

    fake_tv.reachable = True
    clock(10)
    await _poll(hass, coordinator)
    _assert_recording(hass, False, scheduled=2)


async def test_network_drop_during_a_recording(hass, fake_tv, recording_in_standby, clock):
    fake_tv.reachable = False
    clock(45)
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, False, scheduled=1)

    fake_tv.reachable = True
    clock(10)  # 55 s after the last read
    await _poll(hass, recording_in_standby)
    _assert_recording(hass, True, scheduled=1)


async def test_tv_in_standby_goes_silent_just_after_the_computer_started(
    hass, fake_tv, loewe_entry, clock
):
    """A TV that has never been on must not count as recently on."""
    clock(30 - UPTIME)
    fake_tv.power = "idle"
    coordinator = await _set_up(hass, loewe_entry)
    assert _state(hass, STATUS) == "standby"

    fake_tv.reachable = False
    clock(5)
    await _poll(hass, coordinator)
    assert _state(hass, STATUS) == "unreachable"
