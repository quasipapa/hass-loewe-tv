# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""TVs with several channel lists of one kind (e.g. DVB-T and satellite favourites).

Verifies openspec/specs/channel-lists.

The lists below follow a Loewe Connect 32 (SL320, SW 5.4.6.0): an empty first
full list, a DVB-T full list, and favourites for DVB-T and for satellite.
"""

from __future__ import annotations

import asyncio

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.media_player import LoeweTVMediaPlayer

AV = "avlistslf09ad194"
SCAN_EMPTY = "fastscansl161703c7"
SCAN_DVBT = "fastscansl9a5ad8a9"
FAV_DVBT = "favlistsl71b4c3ef"
FAV_SAT = "favlistsl9ec9ebb2"

CHANNEL_LISTS = [
    {"name": "#3051", "view": AV, "total": 2},
    {"name": "Analog", "view": SCAN_EMPTY, "total": 0},
    {"name": "DVB-T", "view": SCAN_DVBT, "total": 3},
    {"name": "Fernsehen DVB-T", "view": FAV_DVBT, "total": 2},
    {"name": "Fernsehen SAT", "view": FAV_SAT, "total": 2},
]


def _channel(name: str, number: str, channel_id: str, list_id: str, uuid: str) -> dict[str, str]:
    return {
        "name": name,
        "locator": f"channel://{number}:{channel_id}:{list_id}",
        "uuid": uuid,
        "number": number,
    }


DVBT_ERSTE = _channel("Das Erste", "1", "chdvbt1", "sl71b4c3ef", "chl0:00-22140000ffff04010101")
DVBT_ZDF = _channel("ZDF", "2", "chdvbt2", "sl71b4c3ef", "chl0:00-22140000ffff04010102")
SAT_ERSTE = _channel("Das Erste HD", "1", "chsat1", "sl9ec9ebb2", "chl0:00-00010000ffff044d6dca")
SAT_ARTE = _channel("arte HD", "11", "ch0379fc10", "sl9ec9ebb2", "chl0:00-00080001ffff03f32b7a")

CHANNELS = {
    AV: [
        {"name": "TV", "locator": "channel://1:tmp.TV.0@1:slf09ad194", "uuid": "", "number": "1"},
        {"name": "Apple TV", "locator": "channel://4:tmp.HDMI.0@4:slf09ad194", "uuid": "", "number": "4"},
    ],
    SCAN_EMPTY: [],
    SCAN_DVBT: [
        {**DVBT_ERSTE, "locator": "channel://1:chdvbt1:sl9a5ad8a9", "number": "1"},
        {**DVBT_ZDF, "locator": "channel://2:chdvbt2:sl9a5ad8a9", "number": "2"},
        _channel("3sat", "3", "chdvbt3", "sl9a5ad8a9", "chl0:00-22140000ffff04010103"),
    ],
    FAV_DVBT: [DVBT_ERSTE, DVBT_ZDF],
    FAV_SAT: [SAT_ERSTE, SAT_ARTE],
}


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"})
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def coordinator(hass, entry, aioclient_mock) -> LoeweTVCoordinator:
    # No channel logos in these tests
    aioclient_mock.get("https://api.github.com/repos/tv-logo/tv-logos/contents/countries/united-states", json=[])
    aioclient_mock.get("https://api.github.com/repos/tv-logo/tv-logos/contents/countries/international", json=[])
    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)

    async def channel_lists():
        return CHANNEL_LISTS

    async def channel_list(view_id: str):
        return CHANNELS[view_id]

    coordinator.async_get_channel_lists = channel_lists
    coordinator.async_get_channel_list = channel_list
    return coordinator


async def test_channel_in_second_favourite_list_is_found(coordinator):
    """The tuned channel comes from the second favourites list (satellite)."""
    await coordinator.async_refresh_sources()

    found = coordinator.lookup_channel(SAT_ARTE["locator"], SAT_ARTE["uuid"])

    assert found is not None
    assert found["name"] == "arte HD"


async def test_channel_in_second_full_list_is_found(coordinator):
    """A channel only in the second full list (the first one is empty) is found too."""
    await coordinator.async_refresh_sources()

    found = coordinator.lookup_channel("channel://3:chdvbt3:sl9a5ad8a9")

    assert found is not None
    assert found["name"] == "3sat"


async def test_lists_are_kept_per_list_without_empty_ones(coordinator):
    await coordinator.async_refresh_sources()

    assert [lst["name"] for lst in coordinator.favourite_lists] == ["Fernsehen DVB-T", "Fernsehen SAT"]
    assert [lst["name"] for lst in coordinator.channel_lists] == ["DVB-T"]
    assert [c["name"] for c in coordinator.favourite_channels] == [
        "Das Erste", "ZDF", "Das Erste HD", "arte HD",
    ]


async def test_favourites_folder_shows_one_folder_per_list(coordinator, entry):
    await coordinator.async_refresh_sources()
    player = LoeweTVMediaPlayer(coordinator, entry)

    folder = await player.async_browse_media(media_content_id="favourites")

    assert [child.title for child in folder.children] == ["Fernsehen DVB-T", "Fernsehen SAT"]
    assert all(child.can_expand and not child.can_play for child in folder.children)

    sat = await player.async_browse_media(media_content_id=folder.children[1].media_content_id)

    assert [child.title for child in sat.children] == ["1. Das Erste HD", "11. arte HD"]
    assert sat.children[1].media_content_id == SAT_ARTE["locator"]


async def test_single_list_folder_lists_channels_directly(coordinator, entry):
    """With only one full list, "All channels" stays a flat list as before."""
    await coordinator.async_refresh_sources()
    player = LoeweTVMediaPlayer(coordinator, entry)

    folder = await player.async_browse_media(media_content_id="all_channels")

    assert [child.title for child in folder.children] == ["1. Das Erste", "2. ZDF", "3. 3sat"]


async def test_guide_shows_one_folder_per_favourites_list(coordinator, entry):
    await coordinator.async_refresh_sources()
    player = LoeweTVMediaPlayer(coordinator, entry)

    guide = await player.async_browse_media(media_content_id="guide")

    assert [child.title for child in guide.children] == ["Fernsehen DVB-T", "Fernsehen SAT"]
    assert all(child.can_expand and not child.can_play for child in guide.children)

    sat = await player.async_browse_media(media_content_id=guide.children[1].media_content_id)

    assert [child.title for child in sat.children] == ["1. Das Erste HD", "11. arte HD"]
    assert sat.children[1].media_content_id == "guide/ch0379fc10"


async def test_guide_with_one_list_lists_channels_directly(coordinator, entry):
    """Without several lists the guide stays a flat list of channels as before."""
    coordinator.async_get_channel_lists = _lists_without(FAV_SAT)
    await coordinator.async_refresh_sources()
    player = LoeweTVMediaPlayer(coordinator, entry)

    guide = await player.async_browse_media(media_content_id="guide")

    assert [child.title for child in guide.children] == ["1. Das Erste", "2. ZDF"]
    assert guide.children[0].media_content_id == "guide/chdvbt1"


def _lists_without(view: str):
    async def channel_lists():
        return [lst for lst in CHANNEL_LISTS if lst["view"] != view]

    return channel_lists


# ---------- Set up as Home Assistant does: complete reads, stored lists, reading again ----------

async def _set_up(hass, entry) -> LoeweTVCoordinator:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def _restart(hass, entry) -> LoeweTVCoordinator:
    assert await hass.config_entries.async_unload(entry.entry_id)
    return await _set_up(hass, entry)


async def _poll(hass, coordinator) -> None:
    await coordinator.async_refresh()
    await hass.async_block_till_done()


async def _background(hass) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)


def _store_key(entry) -> str:
    return f"loewe.channels.{entry.entry_id}"


def _names(lists_) -> dict[str, list[str]]:
    return {lst["name"]: [c["name"] for c in lst["channels"]] for lst in lists_}


FAVOURITES = {"Fernsehen DVB-T": ["Das Erste", "ZDF"], "Fernsehen SAT": ["Das Erste HD", "arte HD"]}
FULL = {"DVB-T": ["Das Erste", "ZDF", "3sat"]}
SAT_3SAT = _channel("3sat HD", "12", "ch0379fc11", "sl9ec9ebb2", "chl0:00-00080001ffff03f32b7b")


async def test_long_list_is_read_page_by_page(hass, fake_tv, loewe_entry):
    fake_tv.page_size = 1
    coordinator = await _set_up(hass, loewe_entry)
    assert _names(coordinator.favourite_lists) == FAVOURITES
    assert _names(coordinator.channel_lists) == FULL


async def test_lists_keep_their_view_id(hass, fake_tv, loewe_entry):
    coordinator = await _set_up(hass, loewe_entry)
    assert [lst["view"] for lst in coordinator.favourite_lists] == [FAV_DVBT, FAV_SAT]
    assert [lst["view"] for lst in coordinator.channel_lists] == [SCAN_DVBT]


@pytest.mark.parametrize("failure", ["unanswered", "falsely_empty"])
async def test_failed_read_keeps_every_list(hass, fake_tv, loewe_entry, hass_storage, failure):
    """One list changed, the other can't be read: nothing of that read is used or stored."""
    coordinator = await _set_up(hass, loewe_entry)
    stored = hass_storage[_store_key(loewe_entry)]["data"]
    fake_tv.channels[FAV_DVBT].pop()
    getattr(fake_tv, failure).add(FAV_SAT)

    await coordinator.async_refresh_sources()

    assert _names(coordinator.favourite_lists) == FAVOURITES
    assert hass_storage[_store_key(loewe_entry)]["data"] == stored


async def test_read_failing_on_a_later_page_keeps_every_list(hass, fake_tv, loewe_entry):
    fake_tv.page_size = 1
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.unanswered.add(f"{FAV_SAT}@1")

    await coordinator.async_refresh_sources()

    assert _names(coordinator.favourite_lists) == FAVOURITES


async def test_incomplete_first_read_is_used_but_not_stored(hass, fake_tv, loewe_entry, hass_storage):
    fake_tv.unanswered.add(FAV_SAT)
    coordinator = await _set_up(hass, loewe_entry)
    assert _names(coordinator.favourite_lists) == {"Fernsehen DVB-T": ["Das Erste", "ZDF"]}
    assert _store_key(loewe_entry) not in hass_storage


async def test_list_emptied_by_the_user_is_gone(hass, fake_tv, loewe_entry):
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.channels[FAV_SAT].clear()

    await coordinator.async_refresh_sources()

    assert list(_names(coordinator.favourite_lists)) == ["Fernsehen DVB-T"]


async def test_lists_are_stored_only_when_they_change(hass, fake_tv, loewe_entry, hass_storage, monkeypatch):
    coordinator = await _set_up(hass, loewe_entry)
    data = hass_storage[_store_key(loewe_entry)]["data"]
    assert _names(data["favourites"]) == FAVOURITES
    assert _names(data["all_channels"]) == FULL

    saved = []
    save = coordinator._channel_store.async_save

    async def async_save(data):
        saved.append(data)
        await save(data)

    monkeypatch.setattr(coordinator._channel_store, "async_save", async_save)
    await coordinator.async_refresh_sources()
    assert not saved

    fake_tv.channels[FAV_SAT].append(SAT_3SAT)
    await coordinator.async_refresh_sources()
    assert len(saved) == 1
    stored = hass_storage[_store_key(loewe_entry)]["data"]
    assert _names(stored["favourites"])["Fernsehen SAT"] == ["Das Erste HD", "arte HD", "3sat HD"]


@pytest.mark.parametrize("options", [{}, {"cache_disabled": True}])
async def test_restart_while_the_tv_is_off(hass, fake_tv, loewe_entry, options):
    """The media browser shows the stored lists, whatever the image cache options."""
    await _set_up(hass, loewe_entry)
    hass.config_entries.async_update_entry(loewe_entry, options=options)
    fake_tv.reachable = False

    coordinator = await _restart(hass, loewe_entry)

    player = LoeweTVMediaPlayer(coordinator, loewe_entry)
    folder = await player.async_browse_media(media_content_id="favourites")
    assert [child.title for child in folder.children] == ["Fernsehen DVB-T", "Fernsehen SAT"]
    folder = await player.async_browse_media(media_content_id="all_channels")
    assert [child.title for child in folder.children] == ["1. Das Erste", "2. ZDF", "3. 3sat"]
    assert coordinator.lookup_channel(SAT_ARTE["locator"])["name"] == "arte HD"


async def test_first_setup_while_the_tv_is_off(hass, fake_tv, loewe_entry):
    fake_tv.reachable = False
    coordinator = await _set_up(hass, loewe_entry)
    assert coordinator.favourite_lists == coordinator.channel_lists == []

    fake_tv.reachable = True
    await _poll(hass, coordinator)
    assert _names(coordinator.favourite_lists) == FAVOURITES


async def test_stored_lists_are_replaced_at_the_first_contact(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.channels[FAV_SAT].append(SAT_3SAT)
    coordinator = await _restart(hass, loewe_entry)
    assert _names(coordinator.favourite_lists)["Fernsehen SAT"] == ["Das Erste HD", "arte HD", "3sat HD"]


async def test_unreadable_stored_lists_do_not_stop_the_setup(hass, fake_tv, loewe_entry, hass_storage):
    hass_storage[_store_key(loewe_entry)] = {"version": 99, "key": _store_key(loewe_entry), "data": {}}
    coordinator = await _set_up(hass, loewe_entry)
    assert _names(coordinator.favourite_lists) == FAVOURITES


async def test_removing_the_tv_deletes_its_stored_lists(hass, fake_tv, loewe_entry, hass_storage):
    await _set_up(hass, loewe_entry)
    assert _store_key(loewe_entry) in hass_storage
    await hass.config_entries.async_remove(loewe_entry.entry_id)
    await hass.async_block_till_done()
    assert _store_key(loewe_entry) not in hass_storage


async def _standby(hass, fake_tv, coordinator) -> None:
    fake_tv.power = "idle"
    await _poll(hass, coordinator)


async def test_lists_are_read_again_after_switching_on(hass, fake_tv, loewe_entry, hass_storage):
    coordinator = await _set_up(hass, loewe_entry)
    await _standby(hass, fake_tv, coordinator)
    fake_tv.channels[FAV_SAT].append(SAT_3SAT)
    fake_tv.power = "tv"
    av_reads = sum(1 for action, body in fake_tv.requests if action == "GetChannelList" and AV in body)

    await _poll(hass, coordinator)
    await _background(hass)

    assert _names(coordinator.favourite_lists)["Fernsehen SAT"][-1] == "3sat HD"
    assert coordinator.lookup_channel(SAT_3SAT["locator"])["name"] == "3sat HD"
    assert _names(hass_storage[_store_key(loewe_entry)]["data"]["favourites"])["Fernsehen SAT"][-1] == "3sat HD"
    assert av_reads == sum(1 for action, body in fake_tv.requests if action == "GetChannelList" and AV in body)


async def test_lists_are_not_read_again_while_the_tv_stays_on(hass, fake_tv, loewe_entry):
    coordinator = await _set_up(hass, loewe_entry)
    await _poll(hass, coordinator)
    await _background(hass)
    assert fake_tv.count("GetListOfChannelLists") == 1


async def test_lists_are_read_again_after_deep_sleep(hass, fake_tv, loewe_entry):
    """The TV goes from on straight to not answering, e.g. at a power cut."""
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _poll(hass, coordinator)
    fake_tv.reachable = True
    await _poll(hass, coordinator)
    await _background(hass)
    assert fake_tv.count("GetListOfChannelLists") == 2


async def test_short_dropout_is_no_switching_on(hass, fake_tv, loewe_entry, monkeypatch):
    monkeypatch.setattr("custom_components.loewe.coordinator.RECONNECT_GRACE", 45)
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _poll(hass, coordinator)
    fake_tv.reachable = True
    await _poll(hass, coordinator)
    await _background(hass)
    assert fake_tv.count("GetListOfChannelLists") == 1


async def test_tv_switched_off_before_the_lists_are_read(hass, fake_tv, loewe_entry, monkeypatch):
    monkeypatch.setattr("custom_components.loewe.coordinator.CHANNEL_LISTS_DELAY", 0.1)
    coordinator = await _set_up(hass, loewe_entry)
    await _standby(hass, fake_tv, coordinator)
    fake_tv.power = "tv"
    await _poll(hass, coordinator)
    await _standby(hass, fake_tv, coordinator)
    await _background(hass)
    assert fake_tv.count("GetListOfChannelLists") == 1
    assert _names(coordinator.favourite_lists) == FAVOURITES


async def test_polls_go_on_while_the_lists_are_read_once(hass, fake_tv, loewe_entry):
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.hold = asyncio.Event()
    for power in ("idle", "tv"):
        fake_tv.power = power
        await _poll(hass, coordinator)
    async with asyncio.timeout(1):
        while fake_tv.count("GetListOfChannelLists") < 2:
            await asyncio.sleep(0.01)

    # The read waits for the TV; polls still finish, and switching on again starts no second one
    for power in ("idle", "tv"):
        fake_tv.power = power
        async with asyncio.timeout(1):
            await _poll(hass, coordinator)
    await asyncio.sleep(0.05)
    assert fake_tv.count("GetListOfChannelLists") == 2

    fake_tv.hold.set()
    await _background(hass)
    assert _names(coordinator.favourite_lists) == FAVOURITES


async def test_unloading_cancels_the_read(hass, fake_tv, loewe_entry, monkeypatch):
    monkeypatch.setattr("custom_components.loewe.coordinator.CHANNEL_LISTS_DELAY", 0.05)
    coordinator = await _set_up(hass, loewe_entry)
    await _standby(hass, fake_tv, coordinator)
    fake_tv.power = "tv"
    await _poll(hass, coordinator)
    assert await hass.config_entries.async_unload(loewe_entry.entry_id)
    await asyncio.sleep(0.1)
    assert fake_tv.count("GetListOfChannelLists") == 1


@pytest.mark.parametrize("overview", ["unanswered", "only the AV inputs"])
async def test_missing_overview_keeps_every_list(hass, fake_tv, loewe_entry, hass_storage, overview):
    """Read again after switching on, the TV names no channel list at all."""
    coordinator = await _set_up(hass, loewe_entry)
    await _standby(hass, fake_tv, coordinator)
    if overview == "unanswered":
        fake_tv.unanswered.add("GetListOfChannelLists")
    else:
        fake_tv.lists = fake_tv.lists[:1]
    fake_tv.power = "tv"
    await _poll(hass, coordinator)
    await _background(hass)
    assert fake_tv.count("GetListOfChannelLists") == 2
    assert _names(coordinator.favourite_lists) == FAVOURITES
    assert _names(hass_storage[_store_key(loewe_entry)]["data"]["all_channels"]) == FULL
