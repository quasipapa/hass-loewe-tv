# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""The image cache on disk (/config/.cache/loewe) and its use for artwork and logos.

Verifies openspec/specs/image-cache.
"""

from __future__ import annotations

import asyncio
import errno
import io
import os
import time

import pytest
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.loewe.artwork import ProgrammeArtwork
from custom_components.loewe.cache import DiskCache
from custom_components.loewe.const import DOMAIN
from custom_components.loewe.logos import ChannelLogos

TVMAZE = "https://api.tvmaze.com/search/shows"
LISTING = "https://api.github.com/repos/tv-logo/tv-logos/contents/countries/{}"
CDN = "https://cdn.jsdelivr.net/gh/tv-logo/tv-logos@main/countries/{}/{}"
WILSBERG_IMG = "https://img/wilsberg.jpg"
ZDF_LOGO = CDN.format("germany", "zdf-de.png")
DAY = 86400


def _png(width: int = 512, height: int = 137) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (200, 0, 0, 255)).save(out, "PNG")
    return out.getvalue()


def _wilsberg(aioclient_mock) -> None:
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[
        {"score": 1, "show": {"name": "Wilsberg", "premiered": "1995-01-01", "image": {"original": WILSBERG_IMG}}},
    ])
    aioclient_mock.get(WILSBERG_IMG, content=b"wilsberg", headers={"Content-Type": "image/jpeg"})


def _logo_listings(aioclient_mock) -> None:
    aioclient_mock.get(LISTING.format("germany"), json=[{"name": "zdf-de.png", "type": "file"}])
    aioclient_mock.get(LISTING.format("international"), json=[])
    aioclient_mock.get(ZDF_LOGO, content=_png(), headers={"Content-Type": "image/png"})


@pytest.fixture
def slow_writes(monkeypatch):
    """Files take a moment to write, so writes asked for at the same time overlap."""
    replace = os.replace

    def slow_replace(source, target):
        time.sleep(0.02)
        replace(source, target)

    monkeypatch.setattr("custom_components.loewe.cache.os.replace", slow_replace)


@pytest.fixture
def disk(monkeypatch):
    """A disk that can be full: disk["full"] = True fails every write to the cache."""
    state = {"full": False}
    replace = os.replace

    def replace_unless_full(source, target):
        if state["full"]:
            raise OSError(errno.ENOSPC, "No space left on device")
        replace(source, target)

    monkeypatch.setattr("custom_components.loewe.cache.os.replace", replace_unless_full)
    return state


def _warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelname == "WARNING" and "loewe" in r.name]


def _leftovers(config_dir) -> list:
    return list((config_dir / ".cache" / "loewe").rglob("*.tmp"))


def _calls_to(aioclient_mock, host: str) -> int:
    return sum(call[1].host == host for call in aioclient_mock.mock_calls)


# ---------- DiskCache ----------

async def test_entries_and_files_survive_a_restart(hass, config_dir):
    cache = DiskCache(hass, "artwork")
    await cache.async_put("image:x", {"type": "image/jpeg"}, b"picture", ".jpg")
    await cache.async_flush()

    again = DiskCache(hass, "artwork")
    entry = await again.async_get("image:x")

    assert entry["type"] == "image/jpeg"
    assert await again.async_read(entry) == b"picture"
    assert (config_dir / ".cache" / "loewe" / "artwork" / entry["file"]).is_file()


async def test_disabled_cache_neither_reads_nor_writes(hass, config_dir):
    cache = DiskCache(hass, "artwork")
    await cache.async_put("image:x", {}, b"picture", ".jpg")
    cache.enabled = False

    assert await cache.async_get("image:x") is None
    await cache.async_put("image:y", {}, b"other", ".jpg")
    cache.enabled = True
    assert await cache.async_get("image:y") is None
    assert await cache.async_get("image:x") is not None  # kept while disabled


async def test_clear_removes_entries_and_files(hass, config_dir):
    cache = DiskCache(hass, "logos")
    await cache.async_put("logo:x", {}, b"logo", ".png")

    await cache.async_clear()

    assert await cache.async_get("logo:x") is None
    assert not list((config_dir / ".cache" / "loewe" / "logos").glob("*.png"))
    assert await DiskCache(hass, "logos").async_get("logo:x") is None


async def test_entries_unused_for_90_days_are_removed_at_start(hass, config_dir, freezer):
    cache = DiskCache(hass, "artwork")
    await cache.async_put("image:old", {}, b"old", ".jpg")
    await cache.async_put("image:new", {}, b"new", ".jpg")
    freezer.tick(60 * DAY)
    await cache.async_get("image:new")  # used again
    await cache.async_flush()
    freezer.tick(31 * DAY)

    again = DiskCache(hass, "artwork")

    assert await again.async_get("image:old") is None
    assert await again.async_get("image:new") is not None
    assert len(list((config_dir / ".cache" / "loewe" / "artwork").glob("*.jpg"))) == 1


# ---------- Writes at the same time ----------

async def test_entries_stored_at_the_same_time_are_all_kept(hass, config_dir, slow_writes):
    cache = DiskCache(hass, "artwork")

    await asyncio.gather(
        *(cache.async_put(f"title:{n}", {"url": f"https://img/{n}"}) for n in range(20)),
        *(cache.async_put(f"image:{n}", {}, b"picture %d" % n, ".jpg") for n in range(5)),
        *(cache.async_put("image:same", {}, b"same", ".jpg") for _ in range(5)),
    )

    again = DiskCache(hass, "artwork")  # as after a restart
    for n in range(20):
        assert (await again.async_get(f"title:{n}"))["url"] == f"https://img/{n}"
    for n in range(5):
        assert await again.async_read(await again.async_get(f"image:{n}")) == b"picture %d" % n
    assert await again.async_read(await again.async_get("image:same")) == b"same"
    assert not _leftovers(config_dir)


async def test_index_writes_waiting_for_each_other_are_combined(hass, monkeypatch, slow_writes):
    cache = DiskCache(hass, "artwork")
    written = []
    write_file = cache._write_file
    monkeypatch.setattr(cache, "_write_file", lambda name, content: (written.append(name), write_file(name, content)))

    await asyncio.gather(*(cache.async_put(f"title:{n}", {"url": None}) for n in range(20)))

    assert len(written) <= 2


async def test_two_tvs_store_the_same_pictures_at_the_same_time(hass, config_dir, slow_writes, caplog):
    caches = [DiskCache(hass, "artwork") for _ in range(4)]  # each TV has its own

    await asyncio.gather(
        *(cache.async_put(f"image:{n}", {}, b"picture", ".jpg") for cache in caches for n in range(5))
    )

    assert not _warnings(caplog)
    assert not _leftovers(config_dir)
    again = DiskCache(hass, "artwork")
    for n in range(5):
        assert await again.async_read(await again.async_get(f"image:{n}")) == b"picture"


async def test_clearing_while_pictures_are_stored(hass, config_dir, slow_writes, caplog):
    cache = DiskCache(hass, "artwork")
    await cache.async_put("image:old", {}, b"old", ".jpg")
    storing = [
        hass.async_create_task(cache.async_put(f"image:{n}", {}, b"picture", ".jpg")) for n in range(5)
    ]
    await asyncio.sleep(0.03)

    await cache.async_clear()
    await asyncio.gather(*storing)

    assert not _warnings(caplog)
    assert await cache.async_get("image:old") is None
    again = DiskCache(hass, "artwork")
    for n in range(5):  # stored before the clearing (and gone) or after it (and complete)
        if entry := await again.async_get(f"image:{n}"):
            assert await again.async_read(entry) == b"picture"


# ---------- Failed writes ----------

async def test_pictures_are_shown_when_the_disk_is_full(hass, aioclient_mock, config_dir, disk, caplog):
    hass.config.country = "DE"
    _wilsberg(aioclient_mock)
    _logo_listings(aioclient_mock)
    disk["full"] = True
    artwork = ProgrammeArtwork(hass)

    assert await artwork.async_image("Wilsberg") == (b"wilsberg", "image/jpeg")
    assert await artwork.async_image("Wilsberg") == (b"wilsberg", "image/jpeg")
    assert len(_warnings(caplog)) == 1
    assert "artwork" in _warnings(caplog)[0]

    logos = ChannelLogos(hass)
    await logos.async_load()
    assert await logos.async_image(logos.url_for("ZDF HD"), tile=False) == _png()
    assert not _leftovers(config_dir)


async def test_entries_of_a_failed_write_are_written_with_the_next(hass, disk, caplog):
    cache = DiskCache(hass, "artwork")
    disk["full"] = True
    await cache.async_put("title:first", {"url": "https://img/1"})
    disk["full"] = False
    await cache.async_put("title:second", {"url": "https://img/2"})

    again = DiskCache(hass, "artwork")
    assert (await again.async_get("title:first"))["url"] == "https://img/1"
    assert (await again.async_get("title:second"))["url"] == "https://img/2"

    disk["full"] = True  # a write succeeded in between: warn again
    await cache.async_put("title:third", {"url": None})
    assert len(_warnings(caplog)) == 2


async def test_failed_index_write_is_made_up_for_at_shutdown(hass, disk):
    cache = DiskCache(hass, "artwork")
    disk["full"] = True
    await cache.async_put("title:x", {"url": "https://img/x"})
    disk["full"] = False

    await cache.async_flush()

    assert await DiskCache(hass, "artwork").async_get("title:x") is not None


async def test_cancelled_index_write_is_made_up_for(hass, config_dir, slow_writes):
    cache = DiskCache(hass, "artwork")
    request = hass.async_create_task(cache.async_put("title:x", {"url": "https://img/x"}))
    await asyncio.sleep(0.01)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    await hass.async_add_executor_job(time.sleep, 0.05)  # the write itself may still have ended
    (config_dir / ".cache" / "loewe" / "artwork" / "index.json").unlink(missing_ok=True)

    await cache.async_flush()

    assert await DiskCache(hass, "artwork").async_get("title:x") is not None


# ---------- Programme artwork ----------

async def test_artwork_comes_from_disk_after_a_restart(hass, aioclient_mock):
    _wilsberg(aioclient_mock)
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg - Folge"}, json=[])
    first = ProgrammeArtwork(hass)
    assert await first.async_image("Wilsberg - Folge") == (b"wilsberg", "image/jpeg")
    await first.cache.async_flush()
    calls = len(aioclient_mock.mock_calls)

    second = ProgrammeArtwork(hass)  # as after a restart: nothing in memory

    assert await second.async_image("Wilsberg - Folge") == (b"wilsberg", "image/jpeg")
    assert len(aioclient_mock.mock_calls) == calls  # nothing asked online


async def test_title_without_artwork_is_asked_again_after_7_days(hass, aioclient_mock, freezer):
    aioclient_mock.get(TVMAZE, params={"q": "Tagesschau"}, json=[])
    assert await ProgrammeArtwork(hass).async_image("Tagesschau") == (None, None)
    assert _calls_to(aioclient_mock, "api.tvmaze.com") == 1

    freezer.tick(6 * DAY)
    assert await ProgrammeArtwork(hass).async_lookup("Tagesschau") is None
    assert _calls_to(aioclient_mock, "api.tvmaze.com") == 1

    freezer.tick(2 * DAY)
    assert await ProgrammeArtwork(hass).async_lookup("Tagesschau") is None
    assert _calls_to(aioclient_mock, "api.tvmaze.com") == 2


async def test_failed_lookup_is_not_remembered(hass, aioclient_mock):
    aioclient_mock.get(TVMAZE, params={"q": "Tatort"}, status=500)
    assert await ProgrammeArtwork(hass).async_lookup("Tatort") is None

    aioclient_mock.clear_requests()
    aioclient_mock.get(TVMAZE, params={"q": "Tatort"}, json=[
        {"score": 1, "show": {"name": "Tatort", "image": {"original": "https://img/tatort.jpg"}}},
    ])

    assert await ProgrammeArtwork(hass).async_lookup("Tatort") == "https://img/tatort.jpg"


async def test_episodes_of_one_series_share_one_file(hass, aioclient_mock, config_dir):
    _wilsberg(aioclient_mock)
    for episode in ("Eins", "Zwei"):
        aioclient_mock.get(TVMAZE, params={"q": f"Wilsberg - {episode}"}, json=[])
    artwork = ProgrammeArtwork(hass)

    await artwork.async_image("Wilsberg - Eins")
    await artwork.async_image("Wilsberg - Zwei")

    assert sum(call[1].host == "img" for call in aioclient_mock.mock_calls) == 1
    assert len(list((config_dir / ".cache" / "loewe" / "artwork").glob("*.jpg"))) == 1


async def test_with_cache_disabled_images_are_fetched_online(hass, aioclient_mock, config_dir):
    _wilsberg(aioclient_mock)
    artwork = ProgrammeArtwork(hass)
    artwork.cache.enabled = False

    await artwork.async_image("Wilsberg")
    await artwork.async_image("Wilsberg")

    assert sum(call[1].host == "img" for call in aioclient_mock.mock_calls) == 2
    assert not (config_dir / ".cache" / "loewe" / "artwork").exists()


async def test_clearing_artwork_looks_titles_up_again(hass, aioclient_mock):
    _wilsberg(aioclient_mock)
    artwork = ProgrammeArtwork(hass)
    await artwork.async_image("Wilsberg")

    await artwork.async_clear()
    await artwork.async_image("Wilsberg")

    assert _calls_to(aioclient_mock, "api.tvmaze.com") == 2
    assert sum(call[1].host == "img" for call in aioclient_mock.mock_calls) == 2


# ---------- Channel logos ----------

async def test_logos_come_from_disk_after_a_restart(hass, aioclient_mock):
    hass.config.country = "DE"
    _logo_listings(aioclient_mock)
    first = ChannelLogos(hass)
    await first.async_load()
    url = first.url_for("ZDF HD")
    tile = await first.async_image(url, tile=True)
    raw = await first.async_image(url, tile=False)
    await first.cache.async_flush()
    calls = len(aioclient_mock.mock_calls)

    second = ChannelLogos(hass)
    await second.async_load()

    assert second.url_for("ZDF HD") == url
    assert await second.async_image(url, tile=True) == tile
    assert await second.async_image(url, tile=False) == raw == _png()
    assert len(aioclient_mock.mock_calls) == calls


async def test_logo_lists_are_read_again_after_30_days(hass, aioclient_mock, freezer):
    hass.config.country = "DE"
    _logo_listings(aioclient_mock)
    first = ChannelLogos(hass)
    await first.async_load()
    await first.cache.async_flush()
    freezer.tick(31 * DAY)

    await ChannelLogos(hass).async_load()

    assert _calls_to(aioclient_mock, "api.github.com") == 4


async def test_clearing_logos_reads_everything_again(hass, aioclient_mock):
    hass.config.country = "DE"
    _logo_listings(aioclient_mock)
    logos = ChannelLogos(hass)
    await logos.async_load()
    await logos.async_image(ZDF_LOGO, tile=True)

    await logos.async_clear()
    await logos.async_load()
    await logos.async_image(ZDF_LOGO, tile=True)

    assert _calls_to(aioclient_mock, "api.github.com") == 4
    assert _calls_to(aioclient_mock, "cdn.jsdelivr.net") == 2


# ---------- Settings ----------

async def _options_entry(hass, aioclient_mock):
    from custom_components.loewe.coordinator import LoeweTVCoordinator

    hass.config.country = "DE"
    _logo_listings(aioclient_mock)
    _wilsberg(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"}, options={"tmdb_api_key": ""})
    entry.add_to_hass(hass)
    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)
    entry.runtime_data = coordinator
    return entry, coordinator


async def test_settings_menu_offers_settings_and_clearing(hass, aioclient_mock):
    entry, _ = await _options_entry(hass, aioclient_mock)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] == "menu"
    assert result["menu_options"] == ["settings", "clear_logos", "clear_artwork"]


async def test_clear_logos_from_the_settings(hass, aioclient_mock):
    entry, coordinator = await _options_entry(hass, aioclient_mock)
    await coordinator.logos.async_load()
    await coordinator.logos.async_image(ZDF_LOGO, tile=True)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "clear_logos"})

    assert result["type"] == "abort"
    assert result["reason"] == "logos_cleared"
    assert await coordinator.logos.cache.async_get(f"tile:{ZDF_LOGO}") is None


async def test_clear_artwork_from_the_settings(hass, aioclient_mock):
    entry, coordinator = await _options_entry(hass, aioclient_mock)
    await coordinator.async_programme_image("Wilsberg")

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "clear_artwork"})

    assert result["type"] == "abort"
    assert result["reason"] == "artwork_cleared"
    assert await coordinator.artwork_source.cache.async_get("title:Wilsberg") is None


async def test_cache_can_be_turned_off_in_the_settings(hass, aioclient_mock):
    entry, coordinator = await _options_entry(hass, aioclient_mock)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"tmdb_api_key": "", "cache_disabled": True}
    )

    assert result["type"] == "create_entry"
    assert entry.options["cache_disabled"] is True

    coordinator.apply_options(entry.options)
    assert coordinator.artwork_source.cache.enabled is False
    assert coordinator.logos.cache.enabled is False
