# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Programme artwork: TVmaze without a key, TMDB in addition when a key is set.

Verifies openspec/specs/programme-artwork.
"""

from __future__ import annotations

import asyncio

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.loewe.artwork import ProgrammeArtwork, TvmazeArtwork, series_title
from custom_components.loewe.const import CONF_TMDB_API_KEY, DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator

TVMAZE = "https://api.tvmaze.com/search/shows"
TMDB = "https://api.themoviedb.org/3/search/multi"
TMDB_IMAGE = "https://image.tmdb.org/t/p/w780"


def _show(name: str, image: str | None, premiered: str = "1995-01-01", score: float = 0.9) -> dict:
    return {
        "score": score,
        "show": {
            "name": name,
            "premiered": premiered,
            "image": {"medium": f"{image}-medium", "original": image} if image else None,
        },
    }


def _tmdb_movie(title: str, path: str) -> dict:
    return {"media_type": "movie", "title": title, "backdrop_path": path, "popularity": 10}


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Wilsberg - Unser tägliches Brot", "Wilsberg"),
        ("Der Bergdoktor – Schatten der Vergangenheit", "Der Bergdoktor"),
        ("KRANK Berlin", None),
        ("Spider-Man", None),
        (" - nur Folge", None),
    ],
)
def test_series_title(title, expected):
    assert series_title(title) == expected


async def test_tvmaze_uses_exact_match_only(hass, aioclient_mock):
    aioclient_mock.get(
        TVMAZE,
        params={"q": "Tatort"},
        json=[_show("Tatort: Die Kommissare", "https://img/kommissare.jpg", score=0.95),
              _show("Tatort", "https://img/tatort.jpg", score=0.8)],
    )
    aioclient_mock.get(
        TVMAZE, params={"q": "Tagesschau"}, json=[_show("Tagesschau 24", "https://img/ts24.jpg")]
    )
    tvmaze = TvmazeArtwork(hass)

    assert await tvmaze.async_lookup("Tatort") == "https://img/tatort.jpg"
    assert await tvmaze.async_lookup("Tagesschau") is None


async def test_tvmaze_prefers_matching_year(hass, aioclient_mock):
    aioclient_mock.get(
        TVMAZE,
        params={"q": "Das Boot"},
        json=[_show("Das Boot", "https://img/boot-1985.jpg", premiered="1985-02-24", score=0.9),
              _show("Das Boot", "https://img/boot-2018.jpg", premiered="2018-11-23", score=0.8)],
    )

    assert await TvmazeArtwork(hass).async_lookup("Das Boot (2018)") == "https://img/boot-2018.jpg"


async def test_tvmaze_caches_hits_and_misses_but_not_errors(hass, aioclient_mock):
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[_show("Wilsberg", "https://img/w.jpg")])
    aioclient_mock.get(TVMAZE, params={"q": "Heute"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "Morgen"}, status=429)
    tvmaze = TvmazeArtwork(hass)

    for _ in range(2):
        assert await tvmaze.async_lookup("Wilsberg") == "https://img/w.jpg"
        assert await tvmaze.async_lookup("Heute") is None
        assert await tvmaze.async_lookup("Morgen") is None

    queries = [str(call[1].query.get("q")) for call in aioclient_mock.mock_calls]
    assert queries.count("Wilsberg") == 1
    assert queries.count("Heute") == 1
    assert queries.count("Morgen") == 2  # an error is tried again next time


async def test_episode_title_falls_back_to_series_on_tvmaze(hass, aioclient_mock):
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg - Unser tägliches Brot"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[_show("Wilsberg", "https://img/w.jpg")])
    artwork = ProgrammeArtwork(hass)

    assert await artwork.async_lookup("Wilsberg - Unser tägliches Brot") == "https://img/w.jpg"


async def test_tmdb_is_asked_first_when_a_key_is_set(hass, aioclient_mock):
    aioclient_mock.get(
        TMDB, params={"query": "Der Schuh des Manitu"},
        json={"results": [_tmdb_movie("Der Schuh des Manitu", "/manitu.jpg")]},
    )
    artwork = ProgrammeArtwork(hass)
    artwork.set_tmdb_key("secret")

    assert await artwork.async_lookup("Der Schuh des Manitu") == f"{TMDB_IMAGE}/manitu.jpg"
    assert not any(call[1].host == "api.tvmaze.com" for call in aioclient_mock.mock_calls)


async def test_tvmaze_answers_when_tmdb_has_no_match(hass, aioclient_mock):
    aioclient_mock.get(TMDB, params={"query": "Wilsberg - Unser tägliches Brot"}, json={"results": []})
    aioclient_mock.get(TMDB, params={"query": "Wilsberg"}, json={"results": []})
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg - Unser tägliches Brot"}, json=[])
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[_show("Wilsberg", "https://img/w.jpg")])
    artwork = ProgrammeArtwork(hass)
    artwork.set_tmdb_key("secret")

    assert await artwork.async_lookup("Wilsberg - Unser tägliches Brot") == "https://img/w.jpg"


async def test_set_tmdb_key_reports_changes(hass):
    artwork = ProgrammeArtwork(hass)

    assert artwork.set_tmdb_key("secret") is True
    assert artwork.set_tmdb_key(" secret ") is False
    assert artwork.set_tmdb_key("") is True
    assert artwork.tmdb is None


async def test_coordinator_has_artwork_without_a_tmdb_key(hass, aioclient_mock):
    aioclient_mock.get(TVMAZE, params={"q": "Wilsberg"}, json=[_show("Wilsberg", "https://img/w.jpg")])
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"}, options={CONF_TMDB_API_KEY: ""})
    entry.add_to_hass(hass)
    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)

    assert await coordinator.async_lookup_artwork("Wilsberg") == "https://img/w.jpg"


async def test_tvmaze_requests_are_spaced_out(hass, aioclient_mock, monkeypatch):
    """TVmaze allows 20 requests in 10 s: a guide page asks for many titles at once."""
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("custom_components.loewe.artwork.asyncio.sleep", sleep)
    for title in ("Eins", "Zwei", "Drei"):
        aioclient_mock.get(TVMAZE, params={"q": title}, json=[])
    tvmaze = TvmazeArtwork(hass)

    await asyncio.gather(*(tvmaze.async_lookup(title) for title in ("Eins", "Zwei", "Drei", "Eins")))

    assert len(aioclient_mock.mock_calls) == 3  # the repeated title is asked once
    assert len([w for w in waits if w > 0]) == 2
    assert all(w <= 0.5 for w in waits)


async def test_umlauts_match_their_spelled_out_form(hass, aioclient_mock):
    """The TV says "Ungelöst", TVmaze "ungeloest"."""
    aioclient_mock.get(
        TVMAZE, params={"q": "Aktenzeichen XY... Ungelöst"},
        json=[_show("Aktenzeichen XY ... ungeloest", "https://img/xy.jpg")],
    )

    assert await TvmazeArtwork(hass).async_lookup("Aktenzeichen XY... Ungelöst") == "https://img/xy.jpg"


@pytest.mark.parametrize(
    ("first", "second"),
    [("Ungelöst", "ungeloest"), ("Grüße aus Köln", "Gruesse aus Koeln"), ("Ärger", "Aerger"), ("Café", "Cafe")],
)
def test_fold_spells_out_umlauts_and_drops_accents(first, second):
    from custom_components.loewe.tmdb import _fold

    assert _fold(first) == _fold(second)
