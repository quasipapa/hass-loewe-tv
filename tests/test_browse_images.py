# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Channel logos in the media browser, programme images in the guide and recording thumbnails.

Verifies openspec/specs/channel-logos (tiles, inputs) and
openspec/specs/programme-artwork (where programme pictures appear).
"""

from __future__ import annotations

import io
import re
from urllib.parse import unquote

import pytest
from PIL import Image
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.media_player import LoeweTVMediaPlayer

from .test_channel_lists import CHANNEL_LISTS, CHANNELS, SAT_ARTE, SAT_ERSTE

LISTING = "https://api.github.com/repos/tv-logo/tv-logos/contents/countries/{}"
CDN = "https://cdn.jsdelivr.net/gh/tv-logo/tv-logos@main/countries/{}/{}"
TVMAZE = "https://api.tvmaze.com/search/shows"
ERSTE_LOGO = CDN.format("germany", "das-erste-de.png")
ARTE_LOGO = CDN.format("international", "arte-int.png")
PROXY = "/api/media_player_proxy/media_player.loewe_tv/browse_media/"


def _png(width: int, height: int) -> bytes:
    """A wide, opaque red logo as the collection has them."""
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (200, 0, 0, 255)).save(out, "PNG")
    return out.getvalue()


def _content_id(thumbnail: str) -> str:
    """The media_content_id in an image proxy URL (.../browse_media/<type>/<id>?token=...)."""
    return unquote(thumbnail.split("/browse_media/", 1)[1].split("?")[0].split("/", 1)[1])


def _assert_tile(content: bytes) -> None:
    """A 2:3 picture with the logo whole in its middle and transparent around it."""
    image = Image.open(io.BytesIO(content))
    width, height = image.size
    assert width * 3 == height * 2
    assert image.getpixel((width // 2, height // 2))[3] == 255  # the logo
    assert image.getpixel((2, 2))[3] == 0  # padding
    left, top, right, bottom = image.getbbox()
    assert left > 0 and right < width  # not cropped at the sides


@pytest.fixture
async def player(hass, aioclient_mock):
    hass.config.country = "DE"
    aioclient_mock.get(LISTING.format("germany"), json=[{"name": "das-erste-de.png", "type": "file"}])
    aioclient_mock.get(LISTING.format("international"), json=[{"name": "arte-int.png", "type": "file"}])
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"})
    entry.add_to_hass(hass)
    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)

    async def channel_lists():
        return [lst for lst in CHANNEL_LISTS if lst["view"] != "favlistsl71b4c3ef"]  # SAT favourites only

    async def channel_list(view_id: str):
        return CHANNELS[view_id]

    coordinator.async_get_channel_lists = channel_lists
    coordinator.async_get_channel_list = channel_list
    await coordinator.async_refresh_sources()
    entity = LoeweTVMediaPlayer(coordinator, entry)
    entity.hass = hass
    entity.entity_id = "media_player.loewe_tv"
    return entity


def _programmes(channel_key: str) -> list[dict]:
    now = int(dt_util.utcnow().timestamp())
    return [
        {"title": "Wilsberg - Unser tägliches Brot", "start": now - 600, "end": now + 3000,
         "description": "", "channel_id": channel_key},
        {"title": "heute journal", "start": now + 3000, "end": now + 4800,
         "description": "", "channel_id": channel_key},
    ]


async def test_favourites_show_channel_logos_fitted_to_the_tiles(player, aioclient_mock):
    aioclient_mock.get(ERSTE_LOGO, content=_png(512, 137), headers={"Content-Type": "image/png"})
    aioclient_mock.get(ARTE_LOGO, content=_png(512, 300), headers={"Content-Type": "image/png"})
    folder = await player.async_browse_media(media_content_id="favourites")

    assert all(child.thumbnail.startswith(PROXY) for child in folder.children)
    for child in folder.children:
        content, content_type = await player.async_get_browse_image(
            child.media_content_type, _content_id(child.thumbnail)
        )
        assert content_type == "image/png"
        _assert_tile(content)


async def test_inputs_have_no_logos(player):
    folder = await player.async_browse_media(media_content_id="inputs")

    assert folder.children
    assert all(child.thumbnail is None for child in folder.children)


async def test_guide_channels_show_logos(player):
    guide = await player.async_browse_media(media_content_id="guide")

    assert [_content_id(child.thumbnail) for child in guide.children] == [
        f"logo/{player.coordinator.channel_key(SAT_ERSTE)}",
        f"logo/{player.coordinator.channel_key(SAT_ARTE)}",
    ]


async def test_channel_without_logo_has_no_thumbnail(player):
    player.coordinator.logos._folders.clear()  # nothing matches
    player.coordinator.logos._retry_at = float("inf")

    folder = await player.async_browse_media(media_content_id="favourites")

    assert all(child.thumbnail is None for child in folder.children)


async def test_guide_programmes_load_artwork_through_the_proxy(player, aioclient_mock):
    key = player.coordinator.channel_key(SAT_ERSTE)

    programmes = _programmes(key)  # once: the TV's guide does not change between calls

    async def guide(channel, **kwargs):
        return programmes

    player.coordinator.async_get_guide = guide
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg - Unser tägliches Brot"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[
        {"score": 1, "show": {"name": "Wilsberg", "premiered": "1995-01-01",
                              "image": {"original": "https://img/wilsberg.jpg"}}},
    ])
    aioclient_mock.get(TVMAZE, params={"q": "heute journal"}, json=[])
    aioclient_mock.get("https://img/wilsberg.jpg", content=b"wilsberg", headers={"Content-Type": "image/jpeg"})
    aioclient_mock.get(ERSTE_LOGO, content=_png(512, 137), headers={"Content-Type": "image/png"})

    day = dt_util.now().date().isoformat()
    listing = await player.async_browse_media(media_content_id=f"guide/{key}/{day}")
    thumbnails = [child.thumbnail for child in listing.children]

    assert all(t and t.startswith("/api/media_player_proxy/media_player.loewe_tv/browse_media/") for t in thumbnails)

    images = [
        await player.async_get_browse_image(child.media_content_type, _content_id(child.thumbnail))
        for child in listing.children
    ]

    assert images[0] == (b"wilsberg", "image/jpeg")
    assert images[1][1] == "image/png"  # no artwork: the logo, fitted to the tile
    _assert_tile(images[1][0])


async def test_media_player_falls_back_to_the_channel_logo(player):
    player.coordinator.current_channel = SAT_ERSTE
    player.coordinator.data = {"channel": SAT_ERSTE, "artwork": None, "device": {}}

    assert player.media_image_url == ERSTE_LOGO

    player.coordinator.data = {"channel": SAT_ARTE, "artwork": "https://img/x.jpg", "device": {}}
    player.coordinator.current_channel = SAT_ARTE

    assert player.media_image_url == "https://img/x.jpg"


async def test_media_player_picture_is_the_logo_when_there_is_no_artwork(player, aioclient_mock):
    aioclient_mock.get(TVMAZE, params={"q": "heute journal"}, json=[])
    aioclient_mock.get(ERSTE_LOGO, content=_png(512, 137), headers={"Content-Type": "image/png"})
    player.coordinator.current_channel = SAT_ERSTE
    player.coordinator.data = {
        "channel": SAT_ERSTE, "event": {"name": "heute journal"}, "artwork": None, "device": {},
    }

    assert await player.async_get_media_image() == (_png(512, 137), "image/png")


async def test_media_player_picture_is_the_programme_artwork(player, aioclient_mock):
    aioclient_mock.get(TVMAZE, params={"q": "Tatort"}, json=[
        {"score": 1, "show": {"name": "Tatort", "image": {"original": "https://img/tatort.jpg"}}},
    ])
    aioclient_mock.get("https://img/tatort.jpg", content=b"tatort", headers={"Content-Type": "image/jpeg"})
    player.coordinator.current_channel = SAT_ERSTE
    player.coordinator.data = {
        "channel": SAT_ERSTE, "event": {"name": "Tatort"}, "artwork": "https://img/tatort.jpg", "device": {},
    }

    assert await player.async_get_media_image() == (b"tatort", "image/jpeg")


async def test_pictures_are_served_from_the_cache_once_fetched(player, aioclient_mock):
    """After the first time, logos and artwork come from disk: no network needed."""
    key = player.coordinator.channel_key(SAT_ERSTE)

    programmes = _programmes(key)  # once: the TV's guide does not change between calls

    async def guide(channel, **kwargs):
        return programmes

    player.coordinator.async_get_guide = guide
    aioclient_mock.get(TVMAZE, params={"q": "Tatort"}, json=[
        {"score": 1, "show": {"name": "Tatort", "image": {"original": "https://img/tatort.jpg"}}},
    ])
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg - Unser tägliches Brot"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "heute journal"}, json=[])
    aioclient_mock.get("https://img/tatort.jpg", content=b"tatort", headers={"Content-Type": "image/jpeg"})
    aioclient_mock.get(ERSTE_LOGO, content=_png(512, 137), headers={"Content-Type": "image/png"})
    player.coordinator.current_channel = SAT_ERSTE
    player.coordinator.data = {
        "channel": SAT_ERSTE, "event": {"name": "Tatort"}, "artwork": "https://img/tatort.jpg", "device": {},
    }
    day = dt_util.now().date().isoformat()

    async def everything(entity):
        listing = await entity.async_browse_media(media_content_id=f"guide/{key}/{day}")
        favourites = await entity.async_browse_media(media_content_id="favourites")
        tiles = [
            await entity.async_get_browse_image(child.media_content_type, _content_id(child.thumbnail))
            for child in [*listing.children, favourites.children[0]]
        ]
        return tiles, await entity.async_get_media_image()

    first = await everything(player)
    aioclient_mock.clear_requests()  # from now on any request fails the test
    fresh = LoeweTVMediaPlayer(player.coordinator, player.coordinator._entry)
    fresh.hass, fresh.entity_id = player.hass, player.entity_id

    assert await everything(fresh) == first
    assert first[1] == (b"tatort", "image/jpeg")


TV_THUMBNAIL = "http://192.0.2.1:8080/thumbnails/2.jpg"


def _recording(locator: str, title: str, image: str | None = None) -> dict:
    return {"locator": locator, "title": title, "subtitle": None, "channel": "Das Erste HD",
            "start": None, "duration": None, "image": image}


@pytest.fixture
async def recordings(player, aioclient_mock):
    """The Recordings folder: one with programme artwork, one with only the TV's thumbnail, one with neither."""
    async def archive():
        return [
            _recording("drplus://archive/1?id=a//b", "Tatort"),
            _recording("drplus://archive/2", "Urlaubsvideo", TV_THUMBNAIL),
            _recording("drplus://archive/3", "Testbild"),
        ]

    player.coordinator.async_get_recordings = archive
    aioclient_mock.get(TVMAZE, params={"q": "Tatort"}, json=[
        {"score": 1, "show": {"name": "Tatort", "image": {"original": "https://img/tatort.jpg"}}},
    ])
    aioclient_mock.get(TVMAZE, params={"q": "Urlaubsvideo"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "Testbild"}, json=[])
    aioclient_mock.get("https://img/tatort.jpg", content=b"tatort", headers={"Content-Type": "image/jpeg"})
    aioclient_mock.get(TV_THUMBNAIL, content=b"frame", headers={"Content-Type": "image/jpeg"})
    return await player.async_browse_media(media_content_id="recordings")


@pytest.mark.parametrize("merge_slashes", [False, True], ids=["local address", "proxy merging slashes"])
async def test_recording_thumbnails_load_through_the_image_proxy(
    hass, hass_client_no_auth, player, recordings, merge_slashes
):
    """Some reverse proxies (nginx by default) merge consecutive slashes in a path."""
    assert await async_setup_component(hass, MEDIA_PLAYER_DOMAIN, {})
    player._attr_device_info = None  # added without its config entry, so no device
    await hass.data[MEDIA_PLAYER_DOMAIN].async_add_entities([player])
    client = await hass_client_no_auth()

    pictures = []
    for child in recordings.children[:2]:
        path, query = child.thumbnail.split("?", 1)
        if merge_slashes:
            path = re.sub("/{2,}", "/", path)
        response = await client.get(f"{path}?{query}")
        pictures.append((response.status, await response.read()))

    assert pictures == [(200, b"tatort"), (200, b"frame")]


async def test_recording_thumbnail_paths_have_no_double_slash(recordings):
    artwork, tv_thumbnail, neither = recordings.children

    assert "//" not in unquote(artwork.thumbnail.split("?")[0])
    assert "//" not in unquote(tv_thumbnail.thumbnail.split("?")[0])
    assert neither.thumbnail is None


async def test_recordings_are_still_played_by_their_locator(recordings):
    assert [child.media_content_id for child in recordings.children] == [
        "drplus://archive/1?id=a//b", "drplus://archive/2", "drplus://archive/3",
    ]


async def test_unknown_recording_has_no_picture(player, recordings):
    assert await player.async_get_browse_image("episode", "recording/0000000000000000") == (None, None)
