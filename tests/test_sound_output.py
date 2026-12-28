# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Choosing where the TV's sound plays: its own speakers or an HDMI-CEC amplifier.

Verifies openspec/specs/sound-output.
"""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.translation import async_get_translations

from custom_components.loewe import coordinator as coordinator_module
from custom_components.loewe import parsers

from .fake_tv import settings_answer
from .test_channel_lists import SAT_ARTE, _poll, _set_up
from .test_channel_selects import _options, _registered, _select, _state
from .test_power_off import PLAYER, _player_off, _until_requested

AVR = "AVR-X4000"
SOUND = "select.loewe_tv_sound_output"


# ---------- The sound outputs the TV lists ----------

@pytest.mark.parametrize(("selected", "active"), [("0", "tv"), ("1", AVR)])
def test_outputs_of_a_connect_32_with_an_amplifier(selected, active):
    assert parsers.parse_sound_outputs(settings_answer(selected, ["#3002", AVR])) == {
        "options": {"tv": 0, AVR: 1}, "active": active,
    }


def test_outputs_in_another_order_keep_their_index():
    assert parsers.parse_sound_outputs(settings_answer("1", [AVR, "#3002"])) == {
        "options": {AVR: 0, "tv": 1}, "active": "tv",
    }


def test_repeated_names_and_empty_entries_are_left_out():
    outputs = parsers.parse_sound_outputs(settings_answer("3", ["#3002", "", AVR, AVR, "#3003", "Soundbar"]))
    assert outputs == {"options": {"tv": 0, AVR: 2, "Soundbar": 5}, "active": AVR}


def test_only_the_tv_speakers():
    assert parsers.parse_sound_outputs(settings_answer("0", ["#3002"])) == {
        "options": {"tv": 0}, "active": "tv",
    }


@pytest.mark.parametrize(
    "xml",
    [
        None,
        "",
        "not xml",
        settings_answer("", ["#3002", AVR]),
        settings_answer("x", ["#3002", AVR]),
        settings_answer("2", ["#3002", AVR]),  # index outside the list
        settings_answer("-1", ["#3002", AVR]),
        settings_answer("1", ["#3002", "", AVR]),  # an entry without a name
        settings_answer("0", []),
    ],
)
def test_unreadable_outputs(xml):
    assert parsers.parse_sound_outputs(xml) is None


@pytest.fixture(autouse=True)
def read_interval(monkeypatch):
    monkeypatch.setattr(coordinator_module, "SOUND_OUTPUT_READ_INTERVAL", 0.01)


# ---------- The coordinator keeps them while the TV is on ----------

@pytest.fixture
async def coordinator(hass, fake_tv, loewe_entry):
    """The TV is on and plays through the amplifier."""
    fake_tv.sound_outputs = ["#3002", AVR]
    fake_tv.sound_output = 1
    return await _set_up(hass, loewe_entry)


def _assert_no_outputs(coordinator) -> None:
    assert coordinator.sound_outputs is None
    assert coordinator.sound_output is None


async def test_outputs_are_known_while_the_tv_is_on(coordinator):
    assert coordinator.sound_outputs == {"options": {"tv": 0, AVR: 1}, "active": AVR}
    assert coordinator.sound_output == AVR


async def test_unread_outputs_are_not_kept(hass, fake_tv, coordinator):
    fake_tv.unanswered.add("GetSettings")
    await _poll(hass, coordinator)
    _assert_no_outputs(coordinator)


async def test_no_outputs_in_standby(hass, fake_tv, coordinator):
    fake_tv.power = "idle"
    await _poll(hass, coordinator)
    _assert_no_outputs(coordinator)


async def test_no_outputs_while_not_answering(hass, fake_tv, coordinator):
    fake_tv.reachable = False
    await _poll(hass, coordinator)
    _assert_no_outputs(coordinator)


async def test_no_outputs_right_after_the_power_off_key(fake_tv, coordinator):
    polls = fake_tv.count("GetCurrentStatus")
    await coordinator.async_power_off()
    _assert_no_outputs(coordinator)
    assert fake_tv.count("GetCurrentStatus") == polls


async def test_a_poll_sends_no_extra_request(hass, fake_tv, coordinator):
    fake_tv.requests.clear()
    await _poll(hass, coordinator)
    assert [action for action, _ in fake_tv.requests] == [
        "GetCurrentStatus", "GetCurrentPlayback", "GetDeviceData", "GetVolume", "GetMute", "GetSettings",
    ]


# ---------- Switching: the coordinator writes the setting and reads it back ----------

@pytest.fixture
def no_refresh(monkeypatch, coordinator) -> list[bool]:
    """Refreshes requested from the coordinator, which are not carried out."""
    requested = []

    async def request_refresh():
        requested.append(True)

    monkeypatch.setattr(coordinator, "async_request_refresh", request_refresh)
    return requested


async def test_switch_writes_the_index_and_reads_it_back(fake_tv, coordinator, no_refresh):
    fake_tv.requests.clear()
    assert await coordinator.async_select_sound_output("tv")

    assert fake_tv.settings_written() == [("SoundViaCec", "0")]
    assert [action for action, _ in fake_tv.requests] == ["SetSetting", "GetSettings"]
    assert coordinator.sound_outputs["active"] == "tv"
    assert coordinator.sound_output is None
    assert no_refresh == [True]


@pytest.mark.parametrize(("output", "index"), [("tv", "2"), (AVR, "1")])
async def test_index_follows_the_order_of_the_tv(hass, fake_tv, coordinator, no_refresh, output, index):
    fake_tv.sound_outputs = ["", AVR, "#3002"]
    fake_tv.sound_output = 1 if output == "tv" else 2
    await _poll(hass, coordinator)

    assert await coordinator.async_select_sound_output(output)
    assert fake_tv.settings_written() == [("SoundViaCec", index)]
    assert coordinator.sound_outputs["active"] == output


@pytest.mark.parametrize(("delay", "switched"), [(1, True), (2, True), (3, False)])
async def test_reads_up_to_three_times(fake_tv, coordinator, no_refresh, delay, switched):
    fake_tv.sound_output_delay = delay
    fake_tv.requests.clear()
    assert await coordinator.async_select_sound_output("tv") is switched

    assert fake_tv.count("GetSettings") == min(delay + 1, 3)
    assert coordinator.sound_outputs["active"] == ("tv" if switched else AVR)


async def test_rejected_switch_is_not_read_back(fake_tv, coordinator, no_refresh):
    fake_tv.on_sound_output = "rejects"
    fake_tv.requests.clear()
    assert not await coordinator.async_select_sound_output("tv")
    assert [action for action, _ in fake_tv.requests] == ["SetSetting"]
    assert coordinator.sound_output == AVR


async def test_unanswered_switch_is_not_read_back(fake_tv, coordinator, no_refresh):
    fake_tv.unanswered.add("SetSetting")
    fake_tv.requests.clear()
    assert not await coordinator.async_select_sound_output("tv")
    assert [action for action, _ in fake_tv.requests] == ["SetSetting"]
    assert coordinator.sound_output == AVR


async def test_unreadable_read_back_keeps_the_last_reading(fake_tv, coordinator, no_refresh):
    fake_tv.unanswered.add("GetSettings")
    assert not await coordinator.async_select_sound_output("tv")
    assert coordinator.sound_output == AVR


async def test_list_that_changed_meanwhile_is_noticed(fake_tv, coordinator, no_refresh):
    """The index now belongs to another output: what the TV reports counts."""
    fake_tv.sound_outputs = [AVR, "#3002"]
    assert not await coordinator.async_select_sound_output("tv")
    assert coordinator.sound_outputs == {"options": {AVR: 0, "tv": 1}, "active": AVR}


async def test_output_the_tv_does_not_list_is_not_written(fake_tv, coordinator, no_refresh):
    assert not await coordinator.async_select_sound_output("Soundbar")
    assert fake_tv.settings_written() == []


async def test_read_back_after_a_power_off_is_discarded(hass, fake_tv, coordinator, no_refresh):
    fake_tv.held["GetSettings"] = asyncio.Event()
    asked = fake_tv.count("GetSettings")
    switch = hass.async_create_task(coordinator.async_select_sound_output("tv"))
    await _until_requested(fake_tv, "GetSettings", asked + 1)

    await coordinator.async_power_off()
    fake_tv.held["GetSettings"].set()
    assert not await switch

    _assert_no_outputs(coordinator)
    assert coordinator.is_off
    assert no_refresh == []


async def test_read_back_after_a_poll_found_the_tv_off_is_discarded(hass, fake_tv, coordinator, no_refresh):
    """Switched off with its own remote; the TV still answers in standby."""
    fake_tv.held["GetSettings"] = asyncio.Event()
    asked = fake_tv.count("GetSettings")
    switch = hass.async_create_task(coordinator.async_select_sound_output("tv"))
    await _until_requested(fake_tv, "GetSettings", asked + 1)

    fake_tv.power = "idle"
    await coordinator.async_refresh()
    fake_tv.held["GetSettings"].set()
    assert not await switch
    _assert_no_outputs(coordinator)


async def test_switched_during_a_poll(hass, fake_tv, coordinator, no_refresh, aioclient_mock):
    """The poll has read the old output, and waits for its answer about the programme."""
    fake_tv.locator = SAT_ARTE["locator"]
    fake_tv.held["GetCurrentEvent"] = asyncio.Event()
    asked = fake_tv.count("GetCurrentEvent")
    poll = hass.async_create_task(coordinator.async_refresh())
    await _until_requested(fake_tv, "GetCurrentEvent", asked + 1)
    assert coordinator._sound_outputs["active"] == AVR

    assert await coordinator.async_select_sound_output("tv")
    fake_tv.held["GetCurrentEvent"].set()
    await poll

    assert coordinator.current_channel["name"] == "arte HD"  # the poll's result is in use
    assert coordinator.sound_outputs["active"] == "tv"
    assert coordinator.sound_output is None


# ---------- The select: when there is one ----------

def _assert_shows(hass, output: str) -> None:
    """The select and the media player's attribute agree."""
    assert _state(hass, SOUND) == output
    assert hass.states.get(PLAYER).attributes["sound_output"] == output


async def test_select_with_an_amplifier(hass, loewe_entry, coordinator):
    entity = _registered(hass, loewe_entry)[SOUND]
    assert entity.unique_id == f"{loewe_entry.entry_id}_sound_output"
    assert entity.device_id == _registered(hass, loewe_entry)["select.loewe_tv_favourites_fernsehen_sat"].device_id
    assert entity.disabled is False
    assert entity.entity_category is None
    assert hass.states.get(SOUND).name == "Loewe TV Sound output"


@pytest.mark.parametrize("outputs", [["#3002"], []])
async def test_no_select_without_an_amplifier(hass, fake_tv, loewe_entry, outputs):
    fake_tv.sound_outputs = outputs
    await _set_up(hass, loewe_entry)
    assert SOUND not in _registered(hass, loewe_entry)


async def test_amplifier_connected_later(hass, fake_tv, loewe_entry):
    fake_tv.sound_outputs = ["#3002"]
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.sound_outputs = ["#3002", AVR]
    await _poll(hass, coordinator)
    _assert_shows(hass, "tv")


# ---------- The select: options and state ----------

async def test_options_are_the_tv_speakers_and_the_amplifier(hass, coordinator):
    assert _options(hass, SOUND) == ["tv", AVR]


async def test_tv_speakers_have_a_display_text(hass, coordinator):
    texts = await async_get_translations(hass, "en", "entity", {"loewe"})
    assert texts["component.loewe.entity.select.sound_output.state.tv"] == "TV speakers"


async def test_another_amplifier(hass, fake_tv, coordinator):
    fake_tv.sound_outputs = ["#3002", "Soundbar"]
    await _poll(hass, coordinator)
    assert _options(hass, SOUND) == ["tv", "Soundbar"]
    _assert_shows(hass, "Soundbar")


async def test_select_shows_the_active_output(hass, coordinator):
    _assert_shows(hass, AVR)


async def test_output_switched_in_the_menu_of_the_tv(hass, fake_tv, coordinator):
    fake_tv.sound_output = 0
    await _poll(hass, coordinator)
    _assert_shows(hass, "tv")


# ---------- The select: unavailable without a choice ----------

async def test_unavailable_once_switched_off(hass, fake_tv, coordinator):
    polls = fake_tv.count("GetCurrentStatus")
    await _player_off(hass)
    assert _state(hass, PLAYER) == "off"
    assert _state(hass, SOUND) == STATE_UNAVAILABLE
    assert fake_tv.count("GetCurrentStatus") == polls


async def test_unavailable_while_the_outputs_are_not_readable(hass, fake_tv, coordinator):
    fake_tv.unanswered.add("GetSettings")
    await _poll(hass, coordinator)
    assert _state(hass, SOUND) == STATE_UNAVAILABLE


async def test_restart_while_the_tv_is_off(hass, fake_tv, loewe_entry, coordinator):
    assert await hass.config_entries.async_unload(loewe_entry.entry_id)
    fake_tv.power = "idle"
    coordinator = await _set_up(hass, loewe_entry)
    assert _state(hass, SOUND) == STATE_UNAVAILABLE

    fake_tv.power = "tv"
    await _poll(hass, coordinator)
    _assert_shows(hass, AVR)
    assert len([e for e in _registered(hass, loewe_entry) if "sound" in e]) == 1


async def test_amplifier_no_longer_listed(hass, fake_tv, coordinator):
    fake_tv.sound_outputs, fake_tv.sound_output = ["#3002"], 0
    await _poll(hass, coordinator)
    assert _state(hass, SOUND) == STATE_UNAVAILABLE

    fake_tv.sound_outputs = ["#3002", AVR]
    await _poll(hass, coordinator)
    _assert_shows(hass, "tv")


# ---------- The select: choosing an option ----------

async def test_choose_the_tv_speakers(hass, fake_tv, coordinator, no_refresh):
    await _select(hass, SOUND, "tv")
    assert fake_tv.settings_written() == [("SoundViaCec", "0")]
    _assert_shows(hass, "tv")


async def test_choose_the_amplifier(hass, fake_tv, coordinator, no_refresh):
    fake_tv.sound_output = 0
    await _poll(hass, coordinator)
    await _select(hass, SOUND, AVR)
    assert fake_tv.settings_written() == [("SoundViaCec", "1")]
    _assert_shows(hass, AVR)


async def test_tv_reports_the_change_with_a_delay(hass, fake_tv, coordinator, no_refresh):
    fake_tv.sound_output_delay = 1
    await _select(hass, SOUND, "tv")
    _assert_shows(hass, "tv")


async def test_chosen_during_a_poll(hass, fake_tv, coordinator, no_refresh):
    fake_tv.locator = SAT_ARTE["locator"]
    fake_tv.held["GetCurrentEvent"] = asyncio.Event()
    asked = fake_tv.count("GetCurrentEvent")
    poll = hass.async_create_task(coordinator.async_refresh())
    await _until_requested(fake_tv, "GetCurrentEvent", asked + 1)

    await _select(hass, SOUND, "tv")
    _assert_shows(hass, "tv")
    fake_tv.held["GetCurrentEvent"].set()
    await poll
    _assert_shows(hass, "tv")


async def test_volume_slider_after_the_switch(hass, coordinator, no_refresh):
    def slider() -> int:
        return hass.states.get(PLAYER).attributes["supported_features"] & MediaPlayerEntityFeature.VOLUME_SET

    assert not slider()
    await _select(hass, SOUND, "tv")
    assert slider()


@pytest.mark.parametrize("on_sound_output", ["rejects", "ignores"])
async def test_tv_does_not_switch(hass, fake_tv, coordinator, on_sound_output):
    fake_tv.on_sound_output = on_sound_output
    with pytest.raises(HomeAssistantError) as error:
        await _select(hass, SOUND, "tv")
    assert str(error.value) == "The Loewe TV did not switch the sound to the TV speakers"
    _assert_shows(hass, AVR)


async def test_error_names_the_amplifier(hass, fake_tv, coordinator):
    fake_tv.sound_output = 0
    await _poll(hass, coordinator)
    fake_tv.on_sound_output = "rejects"
    with pytest.raises(HomeAssistantError) as error:
        await _select(hass, SOUND, AVR)
    assert str(error.value) == "The Loewe TV did not switch the sound to AVR-X4000"
    _assert_shows(hass, "tv")


async def test_tv_does_not_answer(hass, fake_tv, coordinator):
    fake_tv.reachable = False
    with pytest.raises(HomeAssistantError):
        await _select(hass, SOUND, "tv")
    assert _state(hass, SOUND) == AVR
