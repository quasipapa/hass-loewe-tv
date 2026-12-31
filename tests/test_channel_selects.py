# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Select entities for choosing a TV channel, one per channel list.

Verifies openspec/specs/channel-selects.
"""

from __future__ import annotations

from urllib.parse import unquote

import pytest
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.loewe.const import DOMAIN

from .fake_tv import HDMI
from .test_channel_lists import (
    AV,
    DVBT_ZDF,
    FAV_DVBT,
    FAV_SAT,
    SAT_3SAT,
    SAT_ARTE,
    SAT_ERSTE,
    SCAN_DVBT,
    SCAN_EMPTY,
    _background,
    _channel,
    _poll,
    _restart,
    _set_up,
)

FAV_DVBT_ID = "select.loewe_tv_favourites_fernsehen_dvb_t"
FAV_SAT_ID = "select.loewe_tv_favourites_fernsehen_sat"
ALL_DVBT_ID = "select.loewe_tv_all_channels_dvb_t"


def _registered(hass, entry) -> dict[str, er.RegistryEntry]:
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return {entity.entity_id: entity for entity in entities if entity.domain == "select"}


async def _enable(hass, entry, entity_id: str) -> None:
    """Enable an entity as the user does in its settings, then reload the integration."""
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    await _restart(hass, entry)


async def _select(hass, entity_id: str, option: str) -> None:
    await hass.services.async_call(
        "select", "select_option", {"entity_id": entity_id, "option": option}, blocking=True
    )


def _state(hass, entity_id: str) -> str:
    return hass.states.get(entity_id).state


def _options(hass, entity_id: str) -> list[str]:
    return hass.states.get(entity_id).attributes["options"]


# ---------- Which lists get a select ----------

async def test_one_select_per_list_named_after_it(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    assert {entity.original_name for entity in _registered(hass, loewe_entry).values()} == {
        "Favourites Fernsehen DVB-T", "Favourites Fernsehen SAT", "All channels DVB-T",
    }
    assert set(_registered(hass, loewe_entry)) == {FAV_DVBT_ID, FAV_SAT_ID, ALL_DVBT_ID}


async def test_no_select_for_empty_lists_and_inputs(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    unique_ids = " ".join(entity.unique_id for entity in _registered(hass, loewe_entry).values())
    assert FAV_SAT in unique_ids
    assert SCAN_EMPTY not in unique_ids
    assert AV not in unique_ids


async def test_full_lists_are_disabled_next_to_favourites(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    disabled = {entity_id: entity.disabled for entity_id, entity in _registered(hass, loewe_entry).items()}
    assert disabled == {FAV_DVBT_ID: False, FAV_SAT_ID: False, ALL_DVBT_ID: True}


async def test_full_lists_are_enabled_without_favourites(hass, fake_tv, loewe_entry):
    fake_tv.lists = [lst for lst in fake_tv.lists if not lst["view"].startswith("favlist")]
    await _set_up(hass, loewe_entry)
    assert _options(hass, ALL_DVBT_ID) == ["1. Das Erste", "2. ZDF", "3. 3sat"]


async def test_unread_favourites_do_not_count_as_none(hass, fake_tv, loewe_entry):
    """The favourites were not answered at first: the full list must not end up enabled."""
    fake_tv.unanswered = {FAV_DVBT, FAV_SAT}
    coordinator = await _set_up(hass, loewe_entry)
    assert not _registered(hass, loewe_entry)

    fake_tv.unanswered = set()
    await coordinator.async_refresh_sources()
    await _poll(hass, coordinator)
    assert _registered(hass, loewe_entry)[ALL_DVBT_ID].disabled


async def test_full_list_enabled_by_the_user_stays_enabled(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    await _enable(hass, loewe_entry, ALL_DVBT_ID)
    await _restart(hass, loewe_entry)
    assert _state(hass, ALL_DVBT_ID) != STATE_UNAVAILABLE


# ---------- Options ----------

async def test_options_are_number_and_name_in_the_tvs_order(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    assert _options(hass, FAV_SAT_ID) == ["1. Das Erste HD", "11. arte HD"]


async def test_options_are_unique(hass, fake_tv, loewe_entry):
    fake_tv.channels[FAV_SAT] = [
        _channel(name, number, f"chx{index}", "sl9ec9ebb2", f"chl0:00-0000000000000000000{index}")
        for index, (number, name) in enumerate(
            [("1", "Das Erste HD"), ("1", "NRJ"), ("610", "MTV"), ("743", "MTV"),
             ("5", "Test"), ("5", "Test"), ("", "Radio")]
        )
    ]
    await _set_up(hass, loewe_entry)
    assert _options(hass, FAV_SAT_ID) == [
        "1. Das Erste HD", "1. NRJ", "610. MTV", "743. MTV", "5. Test", "5. Test (2)", "Radio",
    ]

    await _select(hass, FAV_SAT_ID, "5. Test (2)")
    assert fake_tv.zaps() == [fake_tv.channels[FAV_SAT][5]["locator"]]
    assert _state(hass, FAV_SAT_ID) == "5. Test (2)"


async def test_counter_never_repeats_a_channels_own_name(hass, fake_tv, loewe_entry):
    fake_tv.channels[FAV_SAT] = [
        _channel(name, "5", f"chx{index}", "sl9ec9ebb2", f"chl0:00-0000000000000000000{index}")
        for index, name in enumerate(["Test", "Test", "Test (2)"])
    ]
    await _set_up(hass, loewe_entry)
    options = _options(hass, FAV_SAT_ID)
    assert len(options) == len(set(options)) == 3


# ---------- Choosing ----------

async def test_choosing_switches_to_the_entry_of_that_list(hass, fake_tv, loewe_entry):
    """The channel is in the favourites and in the full list, under two locators."""
    await _set_up(hass, loewe_entry)
    await _enable(hass, loewe_entry, ALL_DVBT_ID)

    await _select(hass, ALL_DVBT_ID, "2. ZDF")

    assert fake_tv.zaps() == ["channel://2:chdvbt2:sl9a5ad8a9"]


async def test_new_channel_is_shown_without_waiting_for_a_poll(hass, fake_tv, loewe_entry, monkeypatch):
    fake_tv.locator = DVBT_ZDF["locator"]
    coordinator = await _set_up(hass, loewe_entry)
    assert _state(hass, FAV_DVBT_ID) == "2. ZDF"

    async def no_refresh():
        return None

    monkeypatch.setattr(coordinator, "async_request_refresh", no_refresh)
    await _select(hass, FAV_SAT_ID, "11. arte HD")

    assert _state(hass, FAV_SAT_ID) == "11. arte HD"
    assert _state(hass, FAV_DVBT_ID) == STATE_UNKNOWN
    assert hass.states.get("media_player.loewe_tv").attributes["media_channel"] == "arte HD"


async def _in_standby(hass, fake_tv, entry):
    coordinator = await _set_up(hass, entry)
    fake_tv.power = "idle"
    await _poll(hass, coordinator)
    assert _state(hass, "media_player.loewe_tv") == "off"
    return coordinator


async def test_choosing_in_standby_switches_the_tv_on_with_the_channel(hass, fake_tv, loewe_entry):
    await _in_standby(hass, fake_tv, loewe_entry)

    await _select(hass, FAV_SAT_ID, "11. arte HD")
    await _background(hass)

    assert fake_tv.zaps() == [SAT_ARTE["locator"]]
    assert fake_tv.count("InjectRCKey") == 0
    assert _state(hass, FAV_SAT_ID) == "11. arte HD"
    assert _state(hass, "media_player.loewe_tv") == "playing"


async def test_tv_off_the_network_while_it_boots_with_the_channel(hass, fake_tv, loewe_entry, monkeypatch):
    # The polls in this test come before the follow-up's
    monkeypatch.setattr("custom_components.loewe.coordinator.FOLLOW_UP_INTERVAL", 0.3)
    coordinator = await _in_standby(hass, fake_tv, loewe_entry)
    fake_tv.boot_checks = 2

    await _select(hass, FAV_SAT_ID, "11. arte HD")
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN
    await _poll(hass, coordinator)  # not answered
    assert _state(hass, "media_player.loewe_tv") == "on"
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN

    await _poll(hass, coordinator)
    await _poll(hass, coordinator)
    assert _state(hass, "media_player.loewe_tv") == "playing"
    assert _state(hass, FAV_SAT_ID) == "11. arte HD"
    await _background(hass)


async def test_standby_tv_that_does_not_answer_the_switch_fails(hass, fake_tv, loewe_entry):
    await _in_standby(hass, fake_tv, loewe_entry)
    fake_tv.unanswered.add("ZapToMedia")
    with pytest.raises(HomeAssistantError) as error:
        await _select(hass, FAV_SAT_ID, "11. arte HD")
    assert error.value.translation_key == "channel_not_switched"
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN


async def test_choosing_while_the_tv_cannot_be_reached_fails(hass, fake_tv, loewe_entry):
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _poll(hass, coordinator)

    with pytest.raises(HomeAssistantError) as error:
        await _select(hass, FAV_SAT_ID, "11. arte HD")

    assert error.value.translation_key == "tv_is_off"
    assert "does not answer" in str(error.value)
    assert fake_tv.zaps() == []
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN


async def test_switch_the_tv_does_not_answer_fails(hass, fake_tv, loewe_entry):
    fake_tv.locator = SAT_ERSTE["locator"]
    await _set_up(hass, loewe_entry)
    fake_tv.unanswered.add("ZapToMedia")

    with pytest.raises(HomeAssistantError) as error:
        await _select(hass, FAV_SAT_ID, "11. arte HD")

    assert error.value.translation_key == "channel_not_switched"
    assert "11. arte HD" in str(error.value)
    assert _state(hass, FAV_SAT_ID) == "1. Das Erste HD"


# ---------- The channel being watched ----------

async def test_channel_changed_with_the_remote(hass, fake_tv, loewe_entry):
    fake_tv.locator = DVBT_ZDF["locator"]
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.locator = SAT_ARTE["locator"]
    await _poll(hass, coordinator)
    assert _state(hass, FAV_SAT_ID) == "11. arte HD"
    assert _state(hass, FAV_DVBT_ID) == STATE_UNKNOWN


async def test_channel_in_favourites_and_full_list_is_shown_in_both(hass, fake_tv, loewe_entry):
    fake_tv.channels[SCAN_DVBT][1]["number"] = "22"
    fake_tv.locator = DVBT_ZDF["locator"]
    await _set_up(hass, loewe_entry)
    await _enable(hass, loewe_entry, ALL_DVBT_ID)
    assert _state(hass, FAV_DVBT_ID) == "2. ZDF"
    assert _state(hass, ALL_DVBT_ID) == "22. ZDF"


async def test_channel_stays_selected_while_live_tv_is_paused(hass, fake_tv, loewe_entry):
    fake_tv.locator = SAT_ARTE["locator"]
    coordinator = await _set_up(hass, loewe_entry)
    for key in ("pause", "play"):
        fake_tv.press(key)
        await _poll(hass, coordinator)
        assert _state(hass, FAV_SAT_ID) == "11. arte HD"
        assert _state(hass, FAV_DVBT_ID) == STATE_UNKNOWN


@pytest.mark.parametrize("change", [{"locator": HDMI}, {"locator": "[DR+ URI]", "mode": "drplus"}, {"power": "idle"}])
async def test_no_channel_for_an_input_a_recording_or_a_tv_that_is_off(hass, fake_tv, loewe_entry, change):
    fake_tv.locator = SAT_ARTE["locator"]
    coordinator = await _set_up(hass, loewe_entry)
    for name, value in change.items():
        setattr(fake_tv, name, value)
    await _poll(hass, coordinator)
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN


# ---------- Picture ----------

@pytest.fixture
def arte_logo(aioclient_mock, fake_tv):
    """A logo for arte only."""
    aioclient_mock.clear_requests()
    base = "https://api.github.com/repos/tv-logo/tv-logos/contents/countries/"
    aioclient_mock.get(f"{base}united-states", json=[])
    aioclient_mock.get(f"{base}international", json=[{"name": "arte-int.png", "type": "file"}])


def _picture(hass, entity_id: str) -> str | None:
    return hass.states.get(entity_id).attributes.get("entity_picture")


async def test_picture_is_the_channels_logo_through_home_assistant(hass, fake_tv, loewe_entry, arte_logo):
    fake_tv.locator = SAT_ARTE["locator"]
    coordinator = await _set_up(hass, loewe_entry)
    await _poll(hass, coordinator)
    picture = unquote(_picture(hass, FAV_SAT_ID))
    assert picture.startswith("/api/media_player_proxy/media_player.loewe_tv/browse_media/")
    assert "logo/ch0379fc10" in picture
    assert _picture(hass, FAV_DVBT_ID) is None

    fake_tv.locator = SAT_ERSTE["locator"]  # a channel without a logo
    await _poll(hass, coordinator)
    assert _state(hass, FAV_SAT_ID) == "1. Das Erste HD"
    assert _picture(hass, FAV_SAT_ID) is None


async def test_no_picture_with_the_media_player_disabled(hass, fake_tv, loewe_entry, arte_logo):
    fake_tv.locator = SAT_ARTE["locator"]
    await _set_up(hass, loewe_entry)
    er.async_get(hass).async_update_entity("media_player.loewe_tv", disabled_by=er.RegistryEntryDisabler.USER)
    coordinator = await _restart(hass, loewe_entry)
    await _poll(hass, coordinator)
    assert _state(hass, FAV_SAT_ID) == "11. arte HD"
    assert _picture(hass, FAV_SAT_ID) is None


# ---------- Following the TV's lists ----------

async def _refresh(hass) -> None:
    await hass.services.async_call(DOMAIN, "refresh_sources", {}, blocking=True)
    await hass.async_block_till_done()


async def test_favourites_edited_on_the_tv(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.channels[FAV_SAT].append(SAT_3SAT)
    await _refresh(hass)
    assert _options(hass, FAV_SAT_ID) == ["1. Das Erste HD", "11. arte HD", "12. 3sat HD"]


async def test_lists_first_known_after_setup(hass, fake_tv, loewe_entry):
    fake_tv.reachable = False
    coordinator = await _set_up(hass, loewe_entry)
    assert not _registered(hass, loewe_entry)
    fake_tv.reachable = True
    await _poll(hass, coordinator)
    await _poll(hass, coordinator)  # adds nothing twice
    assert set(_registered(hass, loewe_entry)) == {FAV_DVBT_ID, FAV_SAT_ID, ALL_DVBT_ID}
    assert _options(hass, FAV_SAT_ID) == ["1. Das Erste HD", "11. arte HD"]


async def test_removed_list_is_unavailable_until_it_is_back(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    lists_ = fake_tv.lists
    fake_tv.lists = [lst for lst in lists_ if lst["view"] != FAV_SAT]
    await _refresh(hass)
    assert _state(hass, FAV_SAT_ID) == STATE_UNAVAILABLE
    assert _state(hass, FAV_DVBT_ID) == STATE_UNKNOWN

    fake_tv.lists = lists_
    await _refresh(hass)
    assert _options(hass, FAV_SAT_ID) == ["1. Das Erste HD", "11. arte HD"]


async def test_renamed_list_keeps_its_entity(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    next(lst for lst in fake_tv.lists if lst["view"] == FAV_SAT)["name"] = "Satellit"
    await _refresh(hass)
    assert set(_registered(hass, loewe_entry)) == {FAV_DVBT_ID, FAV_SAT_ID, ALL_DVBT_ID}
    state = hass.states.get(FAV_SAT_ID)
    assert state.attributes["options"] == ["1. Das Erste HD", "11. arte HD"]
    assert state.name == "Loewe TV Favourites Satellit"


async def test_available_after_a_restart_while_the_tv_is_off(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _restart(hass, loewe_entry)
    assert _state(hass, FAV_SAT_ID) == STATE_UNKNOWN
    assert _options(hass, FAV_SAT_ID) == ["1. Das Erste HD", "11. arte HD"]
