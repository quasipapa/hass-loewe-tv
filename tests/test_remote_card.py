# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""The dashboard card that works as the TV's remote control, in a real browser.

Verifies openspec/specs/remote-control-card.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from xml.sax.saxutils import escape

import pytest
import yaml
from homeassistant.components import frontend
from homeassistant.helpers import entity_registry as er
from playwright.async_api import Locator, expect
from pytest_homeassistant.common import MockConfigEntry

from custom_components.loewe import card as card_module, coordinator as coordinator_module
from custom_components.loewe.const import DOMAIN, LOEWE_HDR_CODES, LOEWE_RC_CODES, RC_ALPHABET, RC_ALPHABET_HDR
from custom_components.loewe.soap import LoeweSoapClient

from .browser import CARD, TV, until
from .fake_tv import HDMI, FakeTV
from .test_cache import _png
from .test_channel_lists import DVBT_ZDF, SAT_ARTE, SAT_ERSTE, SCAN_DVBT, _poll, _restart, _set_up
from .test_channel_selects import FAV_DVBT_ID, FAV_SAT_ID, _options, _state
from .test_playback import Evening, _archive, _timers
from .test_remote_keys import SINGLE, _key

REPOSITORY = Path(__file__).parents[1]
REMOTE = "remote.loewe_tv"
STATUS = "sensor.loewe_tv_status"

KEY_NAMES = {(RC_ALPHABET, str(code)): name for name, code in LOEWE_RC_CODES.items()}
KEY_NAMES |= {(RC_ALPHABET, str(digit)): str(digit) for digit in range(10)}
KEY_NAMES |= {(RC_ALPHABET_HDR, str(code)): name for name, code in LOEWE_HDR_CODES.items()}
ELEMENTS = [
    "power", "volume", "programme", "dpad", "navigation", "colours", "playback", "inputs", "digits", "extras",
]
LONG_TITLE = "Karambolage: Das deutsch-französische Magazin über Unterschiede im Alltag"
LONG_TEXT = "Ein sehr langer Beschreibungstext mit Donaudampfschifffahrtsgesellschaftskapitän. " * 12


def _presses(fake_tv: FakeTV) -> list[tuple[str, bool]]:
    """The keys the TV was asked to take, in order, and whether each was held."""
    keys = [_key(body) for action, body in fake_tv.requests if action == "InjectRCKey"]
    return [(KEY_NAMES[key], modes != SINGLE) for key, modes in keys]


def _keys(fake_tv: FakeTV) -> list[str]:
    return [name for name, _ in _presses(fake_tv)]


def _button(card: Locator, name: str) -> Locator:
    return card.get_by_role("button", name=name, exact=True)


async def _press(card: Locator, fake_tv: FakeTV, *names: str) -> None:
    """Press keys on the card, and wait until the TV has got them."""
    for name in names:
        count = len(_keys(fake_tv))
        await _button(card, name).first.click()
        await until(lambda: len(_keys(fake_tv)) > count)


async def _order(card: Locator) -> list[str]:
    """The elements the card shows, from top to bottom and left to right."""
    return await card.evaluate(
        "card => [...card.shadowRoot.querySelectorAll('[data-element]')]"
        ".filter(element => element.offsetParent).map(element => element.dataset.element)"
    )


async def _columns(card: Locator) -> list[list[str]]:
    return await card.evaluate(
        "card => [...card.shadowRoot.querySelectorAll('.column')].map(column =>"
        " [...column.querySelectorAll('[data-element]')].map(element => element.dataset.element))"
    )


@pytest.fixture
async def tv(hass, dashboard, fake_tv, loewe_entry, aioclient_mock):
    """The TV is on and shows arte HD with a programme.

    It asks for `dashboard` because that has to be there before the integration is set up.
    """
    aioclient_mock.get("https://api.tvmaze.com/search/shows", json=[])  # no artwork
    fake_tv.locator = SAT_ARTE["locator"]
    _programme(fake_tv, "Karambolage", "Das Magazin")
    return await _set_up(hass, loewe_entry)


def _programme(fake_tv: FakeTV, title: str, description: str) -> None:
    fake_tv.bodies["GetCurrentEvent"] = (
        f"<LiveEvent><Name>{escape(title)}</Name><ExtendedInfo>{escape(description)}</ExtendedInfo>"
        f"<Locator>{SAT_ARTE['locator']}</Locator></LiveEvent>"
    )


# ---------- The test environment ----------

def test_frontend_version_fits():
    """The pinned frontend is the one that the tested Home Assistant asks for."""
    manifest = json.loads((Path(frontend.__file__).parent / "manifest.json").read_text())
    wanted = next(r for r in manifest["requirements"] if r.startswith("home-assistant-frontend=="))
    pinned = re.search(r"^home-assistant-frontend==.*$", (REPOSITORY / "requirements_test.txt").read_text(), re.M)[0]
    assert pinned == wanted, f"requirements_test.txt needs {wanted} for Home Assistant {version('homeassistant')}"


async def test_other_addresses_are_blocked(hass, fake_tv, loewe_entry, dashboard):
    await _set_up(hass, loewe_entry)
    await dashboard.open()
    failed = await dashboard.page.evaluate("fetch('https://example.com/x').then(() => false, () => true)")
    assert failed
    assert "https://example.com/x" in dashboard.blocked


def test_failed_test_leaves_a_screenshot(tmp_path):
    (tmp_path / "conftest.py").write_text("from tests.conftest import *\n")
    (tmp_path / "test_fails.py").write_text(
        "async def test_fails(dashboard):\n    await dashboard.open()\n    assert False\n"
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-c", REPOSITORY / "pytest.ini", "--rootdir", tmp_path,
         "-p", "no:cacheprovider", "test_fails.py"],
        cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(REPOSITORY)}, capture_output=True, text=True,
    )
    assert "1 failed" in result.stdout, result.stdout + result.stderr
    assert (tmp_path / "test-results" / "test_fails.png").stat().st_size > 1000


# ---------- Delivery ----------

def _card_urls(hass) -> list[str]:
    return [url for url in hass.data[frontend.DATA_EXTRA_MODULE_URL].urls if "loewe" in url]


async def test_card_file_is_served(hass, fake_tv, loewe_entry, hass_client):
    await _set_up(hass, loewe_entry)
    [url] = _card_urls(hass)
    response = await (await hass_client()).get(url)
    assert response.status == 200
    assert "javascript" in response.headers["Content-Type"]
    assert "max-age" in response.headers["Cache-Control"]
    assert await response.text() == card_module.CARD_FILE.read_text()


async def _address(hass, content: str, path: Path, monkeypatch) -> str:
    path.write_text(content)
    monkeypatch.setattr(card_module, "CARD_FILE", path)
    return await card_module.async_card_url(hass)


async def test_address_has_the_version_and_changes_with_the_content(hass, tmp_path, monkeypatch):
    manifest = json.loads((REPOSITORY / "custom_components/loewe/manifest.json").read_text())
    first = await _address(hass, "one", tmp_path / "card.js", monkeypatch)
    second = await _address(hass, "two", tmp_path / "card.js", monkeypatch)
    assert f"?v={manifest['version']}-" in first
    assert first != second
    assert first == await _address(hass, "one", tmp_path / "card.js", monkeypatch)


async def test_two_tvs_register_the_card_once(hass, fake_tv, loewe_entry):
    second = MockConfigEntry(domain=DOMAIN, title="Bedroom", data={**loewe_entry.data, "host": "192.0.2.2"})
    second.add_to_hass(hass)
    await _set_up(hass, loewe_entry)
    assert len(_card_urls(hass)) == 1


async def test_dashboard_shows_the_card(hass, fake_tv, loewe_entry, dashboard):
    await _set_up(hass, loewe_entry)
    card = await dashboard.open()
    await expect(card.locator("ha-card")).to_be_visible()


# ---------- Which TV, and its entities ----------

async def test_renamed_entities_are_found(hass, tv, fake_tv, dashboard):
    registry = er.async_get(hass)
    for old, new in (
        (TV, "media_player.glotze"), (REMOTE, "remote.fernbedienung"),
        (STATUS, "sensor.zustand"), (FAV_SAT_ID, "select.sat"),
    ):
        registry.async_update_entity(old, new_entity_id=new)
    await hass.async_block_till_done()

    card = await dashboard.open({"type": CARD, "entity": "media_player.glotze", "channels": "select.sat"})
    await _press(card, fake_tv, "Menu")
    assert _keys(fake_tv) == ["menu"]
    await expect(card.get_by_role("combobox", name="Channel")).to_have_value("11. arte HD")

    fake_tv.reachable = False
    await _poll(hass, tv)
    await expect(card.get_by_role("status")).to_have_text("TV cannot be reached")


async def test_second_tv(hass, tv, fake_tv, dashboard, monkeypatch):
    second_tv = FakeTV()

    async def request(self, action, body, **kwargs):
        return await (second_tv if self.host == "192.0.2.2" else fake_tv).request(action, body, **kwargs)

    monkeypatch.setattr(LoeweSoapClient, "request", request)
    second = MockConfigEntry(domain=DOMAIN, title="Bedroom", data={"host": "192.0.2.2"})
    second.add_to_hass(hass)
    await _set_up(hass, second)
    entities = er.async_entries_for_config_entry(er.async_get(hass), second.entry_id)
    player = next(entity.entity_id for entity in entities if entity.domain == "media_player")
    fake_tv.requests.clear()
    second_tv.requests.clear()

    card = await dashboard.open({"type": CARD, "entity": player})
    await _press(card, second_tv, "Menu", "Volume up")
    await card.get_by_role("combobox", name="Channel").select_option("2. ZDF")
    await until(second_tv.zaps)
    await _button(card, "Turn TV off").click()
    await until(lambda: second_tv.power == "idle")

    assert _keys(second_tv) == ["menu", "vol_up", "power_off"]
    assert not _keys(fake_tv) and not fake_tv.zaps()


@pytest.mark.parametrize(
    ("config", "note"),
    [
        ({"entity": "media_player.gone"}, "media_player.gone does not exist"),
        ({"entity": "media_player.radio"}, "media_player.radio is not a Loewe TV"),
        ({"entity": REMOTE}, f"{REMOTE} is not a Loewe TV"),
        ({}, "Choose a Loewe TV"),
    ],
)
async def test_note_instead_of_controls(hass, tv, fake_tv, dashboard, config, note):
    hass.states.async_set("media_player.radio", "on")
    card = await dashboard.open({"type": CARD, **config}, {"type": CARD, "entity": TV})
    await expect(card).to_contain_text(note)
    await expect(card.get_by_role("button")).to_have_count(0)
    await _press(dashboard.page.locator("loewe-remote-card").nth(1), fake_tv, "Menu")


async def test_tv_removed_while_the_card_is_open(hass, tv, loewe_entry, dashboard):
    card = await dashboard.open()
    await expect(_button(card, "Menu")).to_be_visible()
    await hass.config_entries.async_remove(loewe_entry.entry_id)
    await expect(card).to_contain_text(f"{TV} does not exist")


# ---------- Keys ----------

async def test_navigation_keys(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _press(card, fake_tv, "Back", "Menu", "Home", "Info", "EPG")
    assert _presses(fake_tv) == [(key, False) for key in ("end", "menu", "media", "info", "epg")]


KEYS = {
    "Up": "up", "Down": "down", "Left": "left", "Right": "right", "OK": "ok",
    "Volume up": "vol_up", "Volume down": "vol_down", "Channel up": "prog_up", "Channel down": "prog_down",
    "Red": "red", "Green": "green", "Yellow": "yellow", "Blue": "blue",
    "Rewind": "rewind", "Play": "play", "Pause": "pause", "Stop": "stop", "Fast forward": "fast_forward",
    **{str(digit): str(digit) for digit in range(10)},
    "Teletext": "ttx", "Recordings": "recordings", "Timer": "timer", "Record": "record", "Picture": "pic",
    "Sound": "sound", "Aspect": "aspect", "PiP": "pip", "TV mode": "tv_mode", "Radio mode": "radio_mode",
}


async def test_every_other_key(tv, fake_tv, dashboard):
    """Each reaches the TV as the key of its name, so the integration knows them all."""
    card = await dashboard.open(width=1280, card_width=1000)
    await _press(card, fake_tv, *KEYS)
    assert _presses(fake_tv) == [(key, False) for key in KEYS.values()]


async def test_keyboard(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _button(card, "Menu").focus()
    # Enter goes on clicking while it is held; the TV gets the key once
    for _ in range(5):
        await dashboard.page.keyboard.down("Enter")
    await dashboard.page.keyboard.up("Enter")
    await until(lambda: _keys(fake_tv))
    await _press(card, fake_tv, "Info")
    assert _keys(fake_tv) == ["menu", "info"]


async def _touch(dashboard, kind: str, x: float = 0, y: float = 0) -> None:
    if not hasattr(dashboard, "touch"):
        dashboard.touch = await dashboard.page.context.new_cdp_session(dashboard.page)
    points = [] if kind == "touchEnd" else [{"x": x, "y": y}]
    await dashboard.touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})


async def _centre(button: Locator) -> tuple[float, float]:
    box = await button.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


@pytest.mark.parametrize("key", ["OK", "Up"])
async def test_scrolling_across_the_card(tv, fake_tv, dashboard, key):
    card = await dashboard.open(height=500, touch=True)
    x, y = await _centre(_button(card, key))
    await _touch(dashboard, "touchStart", x, y)
    for step in range(1, 11):
        await _touch(dashboard, "touchMove", x, y - step * 12)
    await _touch(dashboard, "touchEnd")
    await until_scrolled(dashboard)
    await asyncio.sleep(0.6)  # longer than a press takes to become a hold
    assert _keys(fake_tv) == []

    # The next touch is a press again
    await _button(card, key).tap()
    await until(lambda: _keys(fake_tv))
    assert _presses(fake_tv) == [(KEYS[key], False)]


async def until_scrolled(dashboard) -> None:
    await dashboard.page.wait_for_function("scrollY > 20")


# ---------- Holding a key ----------

@pytest.fixture
def slow_keys(fake_tv, monkeypatch):
    """The TV needs a moment for a key; the most requests it had at the same time."""
    answer, running, most = fake_tv.request, 0, [0]

    async def request(action, body, **kwargs):
        nonlocal running
        if action != "InjectRCKey":
            return await answer(action, body, **kwargs)
        running += 1
        most[0] = max(most[0], running)
        await asyncio.sleep(0.2)
        running -= 1
        return await answer(action, body, **kwargs)

    monkeypatch.setattr(fake_tv, "request", request)
    return most


async def _hold(dashboard, card: Locator, name: str) -> None:
    """Press the mouse on a key, and leave it down."""
    x, y = await _centre(_button(card, name).first)
    await dashboard.page.mouse.move(x, y)
    await dashboard.page.mouse.down()


async def _assert_no_more_keys(fake_tv: FakeTV) -> None:
    await asyncio.sleep(0.3)  # a key that was on its way
    count = len(_keys(fake_tv))
    await asyncio.sleep(1.2)  # more than two further holds
    assert len(_keys(fake_tv)) == count


@pytest.mark.parametrize("name", ["Volume up", "Volume down", "Up", "Down", "Left", "Right"])
async def test_held_key_goes_on_until_released(tv, fake_tv, dashboard, slow_keys, name):
    card = await dashboard.open()
    await _hold(dashboard, card, name)
    await asyncio.sleep(2)
    await dashboard.page.mouse.up()
    await _assert_no_more_keys(fake_tv)
    # Every 0.5 s from 0.4 s on; the click that follows the release sends nothing
    assert 2 <= len(_keys(fake_tv)) <= 4
    assert set(_presses(fake_tv)) == {(KEYS[name], True)}
    assert slow_keys == [1]

    await _press(card, fake_tv, name)
    assert _presses(fake_tv)[-1] == (KEYS[name], False)


async def test_other_keys_are_sent_once_when_held(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _hold(dashboard, card, "Menu")
    await asyncio.sleep(2)
    assert _keys(fake_tv) == []
    await dashboard.page.mouse.up()
    await until(lambda: _keys(fake_tv))
    assert _presses(fake_tv) == [("menu", False)]


async def test_held_by_touch(tv, fake_tv, dashboard):
    """A long touch opens the context menu on Android; the key must go on all the same."""
    card = await dashboard.open(touch=True)
    key = _button(card, "Down")
    await _touch(dashboard, "touchStart", *await _centre(key))
    prevented = await key.evaluate(
        "key => !key.dispatchEvent(new PointerEvent('contextmenu',"
        " {bubbles: true, cancelable: true, pointerType: 'touch'}))"
    )
    assert prevented
    await until(lambda: len(_keys(fake_tv)) >= 3)
    await _touch(dashboard, "touchEnd")
    await _assert_no_more_keys(fake_tv)
    assert set(_presses(fake_tv)) == {("down", True)}


HOLD_ENDS = {
    "pointercancel": "key => key.dispatchEvent(new PointerEvent('pointercancel', {bubbles: true}))",
    "lostpointercapture": "key => key.dispatchEvent(new PointerEvent('lostpointercapture', {bubbles: true}))",
    "context menu of the mouse":
        "key => key.dispatchEvent(new PointerEvent('contextmenu', {bubbles: true, pointerType: 'mouse'}))",
    "page hidden": """() => {
        Object.defineProperty(document, 'hidden', {value: true, configurable: true});
        document.dispatchEvent(new Event('visibilitychange'));
    }""",
    "window loses focus": "() => window.dispatchEvent(new Event('blur'))",
    "card removed": "key => key.getRootNode().host.remove()",
}


@pytest.mark.parametrize("end", HOLD_ENDS)
async def test_hold_ends(tv, fake_tv, dashboard, end):
    card = await dashboard.open()
    await _hold(dashboard, card, "Down")
    await until(lambda: _keys(fake_tv))
    await _button(card, "Down").evaluate(HOLD_ENDS[end])
    await _assert_no_more_keys(fake_tv)


async def test_mouse_leaves_the_key(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _hold(dashboard, card, "Down")
    await dashboard.page.mouse.move(5, 5)
    await asyncio.sleep(0.6)
    await dashboard.page.mouse.up()
    assert _keys(fake_tv) == []

    await _hold(dashboard, card, "Down")
    await until(lambda: _keys(fake_tv))
    await dashboard.page.mouse.move(5, 5)
    await _assert_no_more_keys(fake_tv)
    await dashboard.page.mouse.up()


async def test_hold_ends_when_the_tv_goes_off(hass, tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _hold(dashboard, card, "Down")
    await until(lambda: _keys(fake_tv))
    fake_tv.power = "idle"
    await _poll(hass, tv)
    await expect(_button(card, "Down")).to_be_disabled()
    await _assert_no_more_keys(fake_tv)


async def test_hold_ends_when_the_tv_stops_answering(tv, fake_tv, dashboard):
    card = await dashboard.open()
    fake_tv.unanswered.add("InjectRCKey")
    await _hold(dashboard, card, "Down")
    await until(lambda: _keys(fake_tv))
    await asyncio.sleep(1.5)
    assert _keys(fake_tv) == ["down"]
    await dashboard.page.mouse.up()
    await asyncio.sleep(0.2)
    assert _keys(fake_tv) == ["down"]


async def test_hold_ends_after_ten_seconds(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await dashboard.page.clock.install()
    await _hold(dashboard, card, "Down")
    await until(lambda: _keys(fake_tv))
    await dashboard.page.clock.fast_forward(9_000)
    await until(lambda: len(_keys(fake_tv)) >= 2)
    await dashboard.page.clock.fast_forward(1_000)
    await _assert_no_more_keys(fake_tv)


# ---------- Elements and layout ----------

async def test_all_elements_in_the_default_order(tv, dashboard):
    card = await dashboard.open()
    await expect(_button(card, "Menu")).to_be_visible()
    assert await _order(card) == ELEMENTS


async def test_no_elements_chosen_shows_all(tv, dashboard):
    card = await dashboard.open({"type": CARD, "entity": TV, "elements": []})
    await expect(_button(card, "Menu")).to_be_visible()
    assert await _order(card) == ELEMENTS


async def test_elements_removed_and_reordered(tv, dashboard):
    chosen = ["dpad", "power", "volume"]
    card = await dashboard.open({"type": CARD, "entity": TV, "elements": chosen})
    await expect(_button(card, "OK")).to_be_visible()
    assert await _order(card) == chosen
    tops = [
        (await card.locator(f"[data-element={element}]").bounding_box())["y"] for element in chosen
    ]
    assert tops == sorted(tops) and len(set(tops)) == 3


async def test_unknown_element(tv, dashboard):
    await dashboard.open({"type": CARD, "entity": TV, "elements": ["power", "teleporter"]}, edit=True)
    await expect(dashboard.page.locator("hui-error-card")).to_contain_text("teleporter")


THREE_COLUMNS = [
    ["power", "volume", "programme", "playback"], ["dpad", "navigation", "colours"], ["inputs", "digits", "extras"],
]
TWO_COLUMNS = [
    ["power", "volume", "programme", "playback", "inputs"], ["dpad", "navigation", "colours", "digits", "extras"],
]


@pytest.mark.parametrize(
    ("width", "columns"),
    [(400, [ELEMENTS]), (599, [ELEMENTS]), (600, TWO_COLUMNS), (899, TWO_COLUMNS), (900, THREE_COLUMNS), (1000, THREE_COLUMNS)],
)
async def test_columns_follow_the_width_of_the_card(tv, dashboard, width, columns):
    card = await dashboard.open(width=1600, card_width=width)
    await expect(card.locator(".column")).to_have_count(len(columns))
    assert await _columns(card) == columns
    lefts = [(await column.bounding_box())["x"] for column in await card.locator(".column").all()]
    assert lefts == sorted(set(lefts))
    await _assert_nothing_cut_off(card)


async def test_order_applies_within_a_column(tv, dashboard):
    card = await dashboard.open(
        {"type": CARD, "entity": TV, "elements": ["extras", "colours", "inputs", "dpad"]},
        width=1600, card_width=1000,
    )
    await expect(card.locator(".column")).to_have_count(2)  # no column without elements
    assert await _columns(card) == [["colours", "dpad"], ["extras", "inputs"]]


async def test_card_becomes_wider(tv, dashboard):
    card = await dashboard.open()
    await expect(card.locator(".column")).to_have_count(1)
    await _button(card, "Digits").click()
    await expect(card.get_by_role("dialog")).to_be_visible()

    await dashboard.page.set_viewport_size({"width": 720, "height": 900})
    await dashboard.set_card_width(700)
    await expect(card.locator(".column")).to_have_count(2)
    await expect(card.get_by_role("dialog")).to_have_count(0)
    await expect(_button(card, "5")).to_be_visible()


async def _assert_nothing_cut_off(card: Locator) -> None:
    cut_off = await card.evaluate(
        """card => {
          const {left, right} = card.shadowRoot.querySelector("ha-card").getBoundingClientRect();
          const shown = [...card.shadowRoot.querySelectorAll("ha-card *")].filter(e => e.getClientRects().length);
          return shown.filter(e => {
            const box = e.getBoundingClientRect();
            return box.left < left || box.right > right + 0.5;
          }).map(e => e.outerHTML.slice(0, 200));
        }"""
    )
    assert cut_off == []


@pytest.mark.parametrize("amplifier", [None, "Ein Verstärker mit einem langen Namen"])
@pytest.mark.parametrize("width", [340, 360, 390, 599])
async def test_card_fits_on_a_phone(hass, fake_tv, tv, dashboard, width, amplifier):
    _programme(fake_tv, LONG_TITLE, LONG_TEXT)
    if amplifier:
        fake_tv.sound_outputs, fake_tv.sound_output = ["#3002", amplifier], 1
    tv._event_expires = 0  # read the programme again
    await _poll(hass, tv)
    card = await dashboard.open(width=width, card_width=width)
    await expect(card).to_contain_text(LONG_TITLE)
    assert await _order(card) == ELEMENTS
    box = await card.locator("ha-card").bounding_box()
    assert box["width"] == width
    assert box["height"] <= 640
    await _assert_nothing_cut_off(card)
    assert await dashboard.page.evaluate("document.documentElement.scrollWidth <= innerWidth")


async def test_digits_stay_open(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await expect(_button(card, "1")).to_have_count(0)
    await _button(card, "Digits").click()
    await _press(card, fake_tv, "1", "2")
    assert _keys(fake_tv) == ["1", "2"]
    dialog = card.get_by_role("dialog", name="Digits")
    await expect(dialog).to_be_visible()
    await _button(dialog, "Close").click()
    await expect(dialog).to_have_count(0)


async def test_extras_close_after_a_choice(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _button(card, "Extras").click()
    await _press(card, fake_tv, "Teletext")
    assert _keys(fake_tv) == ["ttx"]
    await expect(card.get_by_role("dialog")).to_have_count(0)


async def test_popup_closes_with_a_press_beside_it(tv, dashboard):
    card = await dashboard.open()
    await _button(card, "Digits").click()
    await expect(card.get_by_role("dialog")).to_be_visible()
    await dashboard.page.mouse.click(5, 5)
    await expect(card.get_by_role("dialog")).to_have_count(0)


@pytest.mark.parametrize("width", [700, 1000])
async def test_no_popups_on_wide_cards(tv, dashboard, width):
    card = await dashboard.open(width=1600, card_width=width)
    for shown in ("Input Apple TV", "5", "Teletext"):
        await expect(_button(card, shown)).to_be_visible()
    for popup in ("Inputs", "Digits", "Extras"):
        await expect(_button(card, popup)).to_have_count(0)


# ---------- The state of the TV ----------

@pytest.fixture
def wake_packets(monkeypatch) -> list[str]:
    """No real magic packets, and a quick look whether the TV answers."""
    packets: list[str] = []

    async def send_wol(hass, mac):
        packets.append(mac)

    monkeypatch.setattr(coordinator_module, "async_send_wol", send_wol)
    monkeypatch.setattr(coordinator_module, "WAKE_CHECK_INTERVAL", 0.01)
    return packets


async def _go_off(hass, coordinator, fake_tv: FakeTV, reachable: bool) -> None:
    """The TV is in standby, or does not answer any more."""
    fake_tv.power = "idle"
    await _poll(hass, coordinator)
    if not reachable:
        fake_tv.reachable = False
        await _poll(hass, coordinator)


async def _active(card: Locator) -> set[str]:
    """The names of all controls that can be used at the moment."""
    return set(await card.evaluate(
        """card => [...card.shadowRoot.querySelectorAll("button, select, input")]
          .filter(e => e.offsetParent && !e.disabled).map(e => e.ariaLabel || e.textContent.trim())"""
    ))


WIDE = {"width": 1280, "card_width": 1000}


async def test_programme_instead_of_a_state_while_on(tv, dashboard):
    card = await dashboard.open()
    await expect(card).to_contain_text("Karambolage")
    await expect(card.get_by_role("status")).to_have_count(0)


async def test_standby(hass, tv, fake_tv, dashboard):
    await _go_off(hass, tv, fake_tv, reachable=True)
    card = await dashboard.open(**WIDE)
    await expect(card.get_by_role("status")).to_have_text("TV is off")
    assert await _active(card) == {"Turn TV on", "Channel"}


async def test_unreachable(hass, tv, fake_tv, dashboard):
    await _go_off(hass, tv, fake_tv, reachable=False)
    card = await dashboard.open(**WIDE)
    await expect(card.get_by_role("status")).to_have_text("TV cannot be reached")
    assert await _active(card) == {"Turn TV on"}


async def test_switching_on(hass, tv, fake_tv, dashboard, wake_packets):
    tv.wake_macs = ["02:00:00:00:00:01"]
    await _go_off(hass, tv, fake_tv, reachable=False)
    card = await dashboard.open(**WIDE)
    await _button(card, "Turn TV on").click()
    await expect(card.get_by_role("status")).to_have_text("TV is starting …")
    assert await _active(card) == {"Turn TV off"}
    assert wake_packets == ["02:00:00:00:00:01"]

    fake_tv.reachable = True
    await expect(card).to_contain_text("Karambolage")
    await expect(card.get_by_role("status")).to_have_count(0)
    assert "power_on" in _keys(fake_tv)
    await expect(_button(card, "Menu")).to_be_enabled()


async def test_did_not_start(hass, tv, fake_tv, dashboard, wake_packets, clock):
    await _go_off(hass, tv, fake_tv, reachable=False)
    card = await dashboard.open(**WIDE)
    await _button(card, "Turn TV on").click()
    await expect(card.get_by_role("status")).to_have_text("TV is starting …")
    clock(91)
    await expect(card.get_by_role("status")).to_have_text("TV did not answer")
    assert await _active(card) == {"Turn TV on"}
    await _button(card, "Turn TV on").click()
    await expect(card.get_by_role("status")).to_have_text("TV is starting …")


async def test_starting_can_be_cancelled(hass, tv, fake_tv, dashboard, wake_packets):
    await _go_off(hass, tv, fake_tv, reachable=False)
    card = await dashboard.open()
    await _button(card, "Turn TV on").click()
    await _button(card, "Turn TV off").click()
    await expect(card.get_by_role("status")).to_have_text("TV cannot be reached")


async def test_every_state_has_its_own_icon(hass, tv, dashboard):
    card = await dashboard.open()
    icons = set()
    for state, text in (
        ("standby", "off"), ("starting", "starting"), ("start_failed", "did not answer"), ("unreachable", "reached"),
    ):
        hass.states.async_set(TV, "off", hass.states.get(TV).attributes)
        hass.states.async_set(STATUS, state)
        await expect(card.get_by_role("status")).to_contain_text(text)
        icons.add(await card.get_by_role("status").locator("ha-icon").evaluate("icon => icon.icon"))
    assert len(icons) == 4


@pytest.mark.parametrize("reachable", [True, False])
async def test_status_sensor_disabled(hass, tv, fake_tv, loewe_entry, dashboard, reachable):
    er.async_get(hass).async_update_entity(STATUS, disabled_by=er.RegistryEntryDisabler.USER)
    coordinator = await _restart(hass, loewe_entry)
    await _go_off(hass, coordinator, fake_tv, reachable)
    card = await dashboard.open(**WIDE)
    await expect(card.get_by_role("status")).to_have_text("TV is off")
    assert await _active(card) == {"Turn TV on", "Channel"}


async def test_media_player_unavailable(hass, tv, loewe_entry, dashboard):
    await hass.config_entries.async_unload(loewe_entry.entry_id)
    card = await dashboard.open(**WIDE)
    await expect(card.get_by_role("status")).to_have_text("TV is not available in Home Assistant")
    assert await _active(card) == set()


@pytest.mark.parametrize(
    ("elements", "above"), [(["volume", "power", "dpad"], ["volume", "power"]), (["volume", "dpad"], [])]
)
async def test_state_is_shown_without_the_programme(hass, tv, fake_tv, dashboard, elements, above):
    await _go_off(hass, tv, fake_tv, reachable=True)
    card = await dashboard.open({"type": CARD, "entity": TV, "elements": elements})
    status = await card.get_by_role("status").bounding_box()
    for element in elements:
        top = (await card.locator(f"[data-element={element}]").bounding_box())["y"]
        assert (top < status["y"]) == (element in above)


async def test_popup_closes_when_the_tv_goes_off(hass, tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _button(card, "Digits").click()
    await expect(card.get_by_role("dialog")).to_be_visible()
    await _go_off(hass, tv, fake_tv, reachable=True)
    await expect(card.get_by_role("dialog")).to_have_count(0)
    assert await _active(card) == {"Turn TV on", "Channel"}


async def test_switching_off(tv, fake_tv, dashboard):
    card = await dashboard.open()
    colour = "button => getComputedStyle(button).color + getComputedStyle(button).backgroundColor"
    on = await _button(card, "Turn TV off").evaluate(colour)
    await _button(card, "Turn TV off").click()
    await expect(card.get_by_role("status")).to_have_text("TV is off")
    assert fake_tv.power == "idle"
    assert await _button(card, "Turn TV on").evaluate(colour) != on


# ---------- Channel ----------

SAT_CARD = {"type": CARD, "entity": TV, "channels": FAV_SAT_ID}


def _channel(card: Locator) -> Locator:
    return card.get_by_role("combobox", name="Channel")


async def _channels(card: Locator) -> list[str]:
    return await _channel(card).locator("option").all_text_contents()


async def test_first_favourites_as_long_as_no_channel_is_known(hass, tv, fake_tv, dashboard):
    fake_tv.locator = HDMI
    await _poll(hass, tv)
    card = await dashboard.open()
    await expect(_channel(card)).to_be_enabled()
    assert await _channels(card) == _options(hass, FAV_DVBT_ID)


async def test_favourites_with_the_channel_being_watched(hass, tv, fake_tv, dashboard):
    card = await dashboard.open()
    await expect(_channel(card)).to_have_value("11. arte HD")
    assert await _channels(card) == _options(hass, FAV_SAT_ID)

    fake_tv.locator = DVBT_ZDF["locator"]
    await _poll(hass, tv)
    await expect(_channel(card)).to_have_value("2. ZDF")
    assert await _channels(card) == _options(hass, FAV_DVBT_ID)


async def test_last_list_is_kept_without_a_channel(hass, tv, fake_tv, dashboard):
    card = await dashboard.open()
    await expect(_channel(card)).to_have_value("11. arte HD")
    fake_tv.locator = HDMI
    await _poll(hass, tv)
    await expect(card).to_contain_text("Apple TV")
    assert await _channels(card) == _options(hass, FAV_SAT_ID)

    await _go_off(hass, tv, fake_tv, reachable=True)
    await dashboard.page.reload()
    await expect(card.get_by_role("status")).to_have_text("TV is off")
    assert await _channels(card) == _options(hass, FAV_SAT_ID)


async def test_chosen_list_does_not_follow_the_channel(hass, tv, dashboard):
    card = await dashboard.open({**SAT_CARD, "channels": FAV_DVBT_ID})
    await expect(_channel(card)).to_be_enabled()
    assert await _channels(card) == _options(hass, FAV_DVBT_ID)


async def test_first_full_list_without_favourites(hass, fake_tv, loewe_entry, dashboard):
    fake_tv.lists = [lst for lst in fake_tv.lists if not lst["view"].startswith("fav")]
    await _set_up(hass, loewe_entry)
    card = await dashboard.open()
    await expect(_channel(card)).to_be_enabled()
    assert await _channels(card) == [f"{c['number']}. {c['name']}" for c in fake_tv.channels[SCAN_DVBT]]


async def test_chosen_channel_list(hass, tv, dashboard):
    card = await dashboard.open(SAT_CARD)
    await expect(_channel(card)).to_have_value("11. arte HD")
    assert await _channels(card) == _options(hass, FAV_SAT_ID)


async def test_select_that_is_no_channel_list_is_ignored(hass, tv, fake_tv, dashboard):
    fake_tv.sound_outputs = ["#3002", "AVR-X4000"]
    await _poll(hass, tv)
    card = await dashboard.open({**SAT_CARD, "channels": "select.loewe_tv_sound_output"})
    await expect(_channel(card)).to_be_enabled()
    assert await _channels(card) == _options(hass, FAV_SAT_ID)


async def test_channel_and_logo_follow_the_tv(hass, dashboard, fake_tv, loewe_entry, aioclient_mock):
    aioclient_mock.clear_requests()
    base = "https://api.github.com/repos/tv-logo/tv-logos/contents/countries/"
    aioclient_mock.get(f"{base}united-states", json=[])
    aioclient_mock.get(f"{base}international", json=[{"name": "arte-int.png", "type": "file"}])
    aioclient_mock.get(re.compile(r".*/arte-int\.png$"), content=_png(), headers={"Content-Type": "image/png"})
    aioclient_mock.get("https://api.tvmaze.com/search/shows", json=[])
    fake_tv.locator = SAT_ERSTE["locator"]
    coordinator = await _set_up(hass, loewe_entry)
    card = await dashboard.open(SAT_CARD)
    await expect(_channel(card)).to_have_value("1. Das Erste HD")
    logo = card.locator("img")
    await expect(logo).to_be_hidden()

    fake_tv.locator = SAT_ARTE["locator"]
    await _poll(hass, coordinator)
    await expect(_channel(card)).to_have_value("11. arte HD")
    await expect(logo).to_be_visible()
    assert await logo.evaluate("logo => logo.decode().then(() => logo.naturalWidth)") > 0


async def test_no_channel_selected_on_an_input(hass, tv, fake_tv, dashboard):
    fake_tv.locator = HDMI
    await _poll(hass, tv)
    card = await dashboard.open(SAT_CARD)
    await expect(card).to_contain_text("Apple TV")
    assert await _channel(card).evaluate("select => select.selectedIndex") == -1
    assert await _channels(card) == _options(hass, FAV_SAT_ID)

    await _channel(card).select_option("1. Das Erste HD")
    await until(lambda: fake_tv.zaps() == [SAT_ERSTE["locator"]])
    await expect(_channel(card)).to_have_value("1. Das Erste HD")


async def test_channel_chosen_in_standby(hass, tv, fake_tv, dashboard, monkeypatch):
    monkeypatch.setattr(coordinator_module, "FOLLOW_UP_INTERVAL", 0.5)
    await _go_off(hass, tv, fake_tv, reachable=True)
    card = await dashboard.open(SAT_CARD)
    await _channel(card).select_option("11. arte HD")
    await expect(card.get_by_role("status")).to_have_text("TV is starting …")
    await expect(card.get_by_role("status")).to_have_count(0)
    await expect(_channel(card)).to_have_value("11. arte HD")
    assert fake_tv.zaps() == [SAT_ARTE["locator"]]


async def test_channel_not_switched(tv, fake_tv, dashboard):
    fake_tv.unanswered.add("ZapToMedia")
    card = await dashboard.open(SAT_CARD)
    await _channel(card).select_option("1. Das Erste HD")
    await expect(dashboard.message("did not switch to 1. Das Erste HD")).to_be_visible()
    await expect(_channel(card)).to_have_value("11. arte HD")


# ---------- Volume ----------

def _slider(card: Locator) -> Locator:
    return card.get_by_role("slider", name="Volume")


def _volumes(fake_tv: FakeTV) -> list[int]:
    return [int(re.search(r"Value>(\d+)<", body)[1]) for action, body in fake_tv.requests if action == "SetVolume"]


@pytest.fixture
async def loud(hass, tv, fake_tv):
    """The volume of the TV is at 34 %."""
    fake_tv.bodies["GetVolume"] = "<Value>340000</Value>"
    await _poll(hass, tv)


async def test_volume_level_and_slider(loud, fake_tv, dashboard):
    card = await dashboard.open()
    volume = card.locator("[data-element=volume]")
    await expect(volume).to_contain_text("34%")
    await expect(_slider(card)).to_have_value("34")
    await expect(_button(volume, "Volume up")).to_have_count(0)
    await _slider(card).fill("30")
    await until(lambda: _volumes(fake_tv))
    await expect(volume).to_contain_text("30%")
    assert _volumes(fake_tv) == [300000]


async def test_volume_is_set_when_the_slider_is_released(loud, fake_tv, dashboard):
    card = await dashboard.open()
    box = await _slider(card).bounding_box()
    y, mouse = box["y"] + box["height"] / 2, dashboard.page.mouse
    await mouse.move(box["x"] + box["width"] * 0.34, y)
    await mouse.down()
    await mouse.move(box["x"] + box["width"] * 0.7, y, steps=10)
    assert _volumes(fake_tv) == []
    shown = await _slider(card).input_value()
    await mouse.up()
    await until(lambda: _volumes(fake_tv))
    assert _volumes(fake_tv) == [int(shown) * 10_000]
    assert 60 < int(shown) < 80


async def test_slider_follows_the_tv_after_a_touch_that_was_cancelled(hass, loud, tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _slider(card).evaluate(
        "slider => { slider.value = 90; slider.dispatchEvent(new Event('input'));"
        " slider.dispatchEvent(new PointerEvent('pointercancel')); }"
    )
    await expect(_slider(card)).to_have_value("34")
    assert _volumes(fake_tv) == []


async def test_mute(hass, tv, fake_tv, dashboard):
    card = await dashboard.open()
    mute = _button(card, "Mute")
    await expect(mute).to_have_attribute("aria-pressed", "false")
    await mute.click()
    await expect(mute).to_have_attribute("aria-pressed", "true")
    assert [action for action, _ in fake_tv.requests if action.startswith("Set")] == ["SetMute"]


async def test_amplifier_without_media_player(hass, loud, tv, fake_tv, dashboard):
    fake_tv.sound_outputs, fake_tv.sound_output = ["#3002", "AVR-X4000"], 1
    await _poll(hass, tv)
    card = await dashboard.open()
    volume = card.locator("[data-element=volume]")
    await expect(volume).to_contain_text("34%")
    await expect(_slider(card)).to_have_count(0)
    await _button(volume, "Volume up").click()
    await _button(volume, "Volume down").click()
    await until(lambda: _keys(fake_tv) == ["vol_up", "vol_down"])


async def test_level_is_read_once_after_volume_keys(hass, loud, tv, fake_tv, dashboard):
    card = await dashboard.open()
    polls = fake_tv.count("GetCurrentStatus")
    fake_tv.bodies["GetVolume"] = "<Value>400000</Value>"
    await _press(card, fake_tv, "Volume up")
    await _hold(dashboard, card, "Volume up")
    await until(lambda: len(_keys(fake_tv)) >= 3)
    assert fake_tv.count("GetCurrentStatus") == polls
    await dashboard.page.mouse.up()
    await expect(card.locator("[data-element=volume]")).to_contain_text("40%")
    await asyncio.sleep(1.2)
    assert fake_tv.count("GetCurrentStatus") == polls + 1


async def test_switch_to_the_tv_speakers(hass, tv, fake_tv, dashboard, monkeypatch):
    monkeypatch.setattr(coordinator_module, "SOUND_OUTPUT_READ_INTERVAL", 0.01)
    fake_tv.sound_outputs, fake_tv.sound_output = ["#3002", "AVR-X4000"], 1
    await _poll(hass, tv)
    card = await dashboard.open()
    tv_side, amplifier_side = _button(card, "Sound on TV"), _button(card, "Sound on AVR-X4000")
    await expect(tv_side).to_have_text("TV")
    await expect(tv_side).to_have_attribute("aria-pressed", "false")
    await expect(amplifier_side).to_have_attribute("aria-pressed", "true")

    await tv_side.click()
    await expect(tv_side).to_have_attribute("aria-pressed", "true")
    await expect(amplifier_side).to_have_attribute("aria-pressed", "false")
    assert fake_tv.sound_output == 0
    await expect(_slider(card)).to_be_visible()


async def test_no_switch_without_amplifier(tv, dashboard):
    card = await dashboard.open()
    await expect(_button(card, "Mute")).to_be_visible()
    await expect(card.get_by_role("button", name="Sound on")).to_have_count(0)


# ---------- Programme and inputs ----------

async def test_title_and_description(tv, dashboard):
    card = await dashboard.open()
    programme = card.locator("[data-element=programme]")
    await expect(programme).to_contain_text("Karambolage")
    await expect(programme).to_contain_text("Das Magazin")


async def test_whole_description_in_a_popup(hass, tv, fake_tv, dashboard):
    _programme(fake_tv, LONG_TITLE, LONG_TEXT)
    tv._event_expires = 0
    await _poll(hass, tv)
    card = await dashboard.open()
    await card.locator("[data-element=programme]").get_by_text(LONG_TEXT[:40]).click()
    text = card.get_by_role("dialog", name=LONG_TITLE).get_by_text(LONG_TEXT[:40])
    await expect(text).to_be_visible()
    assert (await text.text_content()).strip() == LONG_TEXT.strip()
    assert await text.evaluate("text => text.scrollHeight <= text.clientHeight + 1")


async def test_line_breaks_take_no_space_in_the_short_description(hass, tv, fake_tv, dashboard):
    _programme(fake_tv, "heute journal", "Erstes Thema\n\nZweites Thema")
    tv._event_expires = 0
    await _poll(hass, tv)
    card = await dashboard.open()
    text = card.locator("[data-element=programme]").get_by_text("Erstes Thema")
    assert await text.evaluate("text => getComputedStyle(text).whiteSpace") == "normal"
    assert await text.evaluate("text => text.scrollHeight <= text.clientHeight + 1")
    await text.click()
    whole = card.get_by_role("dialog").get_by_text("Erstes Thema")
    assert await whole.evaluate("text => getComputedStyle(text).whiteSpace") == "pre-line"


async def test_whole_description_on_wide_cards(hass, tv, fake_tv, dashboard):
    _programme(fake_tv, LONG_TITLE, LONG_TEXT)
    tv._event_expires = 0
    await _poll(hass, tv)
    card = await dashboard.open(**WIDE)
    text = card.locator("[data-element=programme]").get_by_text(LONG_TEXT[:40])
    await expect(text).to_be_visible()
    assert await text.evaluate("text => text.scrollHeight <= text.clientHeight + 1")


async def test_markup_in_a_title(hass, tv, fake_tv, dashboard):
    markup = "<img src=x onerror=alert(1)>"
    _programme(fake_tv, markup, markup)
    tv._event_expires = 0
    await _poll(hass, tv)
    card = await dashboard.open()
    programme = card.locator("[data-element=programme]")
    await expect(programme).to_contain_text(markup)
    await programme.get_by_text(markup).last.click()
    await expect(card.get_by_role("dialog", name=markup)).to_contain_text(markup)
    assert await card.locator("img[src=x]").count() == 0


async def test_input_name_as_programme(hass, tv, fake_tv, dashboard):
    fake_tv.locator = HDMI
    await _poll(hass, tv)
    card = await dashboard.open()
    await expect(card.locator("[data-element=programme]")).to_have_text("Apple TV")


async def _inputs(card: Locator) -> list[str]:
    return await card.get_by_role("group", name="Inputs").get_by_role("button").all_text_contents()


async def test_all_inputs_by_default(tv, dashboard):
    card = await dashboard.open(**WIDE)
    await expect(_button(card, "Input Apple TV")).to_be_visible()
    assert await _inputs(card) == ["TV", "Apple TV"]


async def test_chosen_inputs_in_their_order(tv, dashboard):
    card = await dashboard.open({"type": CARD, "entity": TV, "inputs": ["Apple TV", "Xbox", "TV"]}, **WIDE)
    await expect(_button(card, "Input Apple TV")).to_be_visible()
    assert await _inputs(card) == ["Apple TV", "TV"]


async def test_input_in_the_popup(tv, fake_tv, dashboard):
    card = await dashboard.open()
    await _button(card, "Inputs").click()
    await _button(card, "Input Apple TV").click()
    await expect(card.get_by_role("dialog")).to_have_count(0)
    await expect(card.locator("[data-element=programme]")).to_have_text("Apple TV")
    assert fake_tv.zaps() == [HDMI]

    await _button(card, "Inputs").click()
    await expect(_button(card, "Input Apple TV")).to_have_attribute("aria-pressed", "true")
    await _button(card, "Input TV").click()  # the last channel
    await until(lambda: fake_tv.zaps() == [HDMI, SAT_ARTE["locator"]])


# ---------- Playback ----------

async def _play_recording(hass, coordinator, fake_tv: FakeTV) -> None:
    fake_tv.mode, fake_tv.locator = "drplus", "[DR+ URI]"
    coordinator.recording_title = "Tatort"
    await _poll(hass, coordinator)


@pytest.mark.parametrize("width", [390, 700, 1000])
async def test_playback_keys_move_while_a_recording_plays(hass, tv, fake_tv, dashboard, width):
    elements = ["programme", "power", "volume", "dpad", "playback"]
    card = await dashboard.open({"type": CARD, "entity": TV, "elements": elements}, width=1280, card_width=width)
    await expect(_button(card, "Pause")).to_be_visible()
    before = await _columns(card)
    assert before[0][:2] == ["programme", "power"]

    await _play_recording(hass, tv, fake_tv)
    await expect(card).to_contain_text("Tatort")
    assert (await _columns(card))[0][:3] == ["programme", "playback", "power"]

    fake_tv.mode, fake_tv.locator = "tv", SAT_ARTE["locator"]
    await _poll(hass, tv)
    await expect(card).to_contain_text("Karambolage")
    assert await _columns(card) == before


async def test_playback_keys_of_a_recording(hass, tv, fake_tv, dashboard):
    await _play_recording(hass, tv, fake_tv)
    card = await dashboard.open()
    await _press(card, fake_tv, "Pause")
    await until(lambda: _state(hass, TV) == "paused")
    await _press(card, fake_tv, "Play")
    await until(lambda: _state(hass, TV) == "playing")
    await _press(card, fake_tv, "Rewind", "Fast forward", "Stop")
    assert _keys(fake_tv) == ["pause", "play", "rewind", "fast_forward", "stop"]


# ---------- Timeshift, and the progress bar ----------

@pytest.fixture
async def evening(hass, dashboard, fake_tv, loewe_entry, aioclient_mock, clock):
    """Starts an evening on arte HD some minutes ago, so that the browser's time fits its end.

    The programme "Karambolage" is on for 60 minutes from the start, unless said otherwise.
    """
    aioclient_mock.get("https://api.tvmaze.com/search/shows", json=[])  # no artwork
    fake_tv.locator = SAT_ARTE["locator"]

    async def begin(minutes_ago: float, title: str = "Karambolage") -> Evening:
        clock(-minutes_ago * 60)
        _timers(fake_tv)
        evening = Evening(hass, fake_tv, clock)
        evening.schedule = [(title, 0, 60), ("ARTE Journal", 60, 120), ("Tracks", 120, 180)]
        evening.broadcast()
        evening.coordinator = await _set_up(hass, loewe_entry)
        return evening

    return begin


def _bar(card: Locator) -> Locator:
    return card.get_by_role("progressbar", name="Progress")


async def _assert_bar(card: Locator, played: float, live: float) -> None:
    """How much of the bar each part fills; at least the last minute can be on its way."""
    await expect(_bar(card)).to_be_visible()
    shown = await _bar(card).evaluate(
        "bar => ['div:not(.live)', '.live'].map(part =>"
        " bar.querySelector(part).getBoundingClientRect().width / bar.getBoundingClientRect().width)"
    )
    assert shown == pytest.approx([played, live], abs=0.02)


def _hint(card: Locator) -> Locator:
    return card.locator(".hint span")


async def _places(card: Locator) -> dict[str, dict]:
    """Where every key is."""
    return await card.evaluate(
        "card => Object.fromEntries([...card.shadowRoot.querySelectorAll('[data-element] button:not(.text)')]"
        ".filter(key => key.offsetParent)"
        ".map((key, index) => [index, JSON.stringify(key.getBoundingClientRect())]))"
    )


async def test_bar_on_live_tv(evening, dashboard):
    await evening(15)
    card = await dashboard.open()
    await _assert_bar(card, 0.25, 0.25)
    await expect(_bar(card)).to_have_attribute("aria-valuetext", "15 of 60 minutes")
    await expect(card.locator(".hint")).to_be_hidden()

    width = "bar => parseFloat(bar.lastChild.style.width)"
    before = await _bar(card).evaluate(width)
    async with asyncio.timeout(8):
        while await _bar(card).evaluate(width) <= before:  # Home Assistant reports nothing new
            await asyncio.sleep(0.2)


@pytest.mark.parametrize("dark", [False, True])
async def test_bar_during_timeshift(evening, dashboard, dark):
    tonight = await evening(30)
    await tonight.later(15)
    await tonight.key("pause")
    await tonight.later()
    await tonight.later(15)
    card = await dashboard.open(dark=dark)
    await _assert_bar(card, 0.25, 0.5)
    await expect(_bar(card)).to_have_attribute("aria-valuetext", "15 of 60 minutes, 15 minutes behind live")

    # The parts differ in brightness: track, live TV, played
    shades = await _bar(card).evaluate("""bar => {
        const context = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d');
        const paint = (node) => {
            const style = getComputedStyle(node);
            context.globalAlpha = style.opacity;
            context.fillStyle = style.backgroundColor;
            context.fillRect(0, 0, 1, 1);
            const [red, green, blue] = context.getImageData(0, 0, 1, 1).data;
            return 0.21 * red + 0.72 * green + 0.07 * blue;
        };
        paint(bar.closest('ha-card'));
        return [bar, bar.querySelector('.live'), bar.querySelector('div:not(.live)')].map(paint);
    }""")
    assert abs(shades[0] - shades[1]) > 15 and abs(shades[1] - shades[2]) > 15


async def test_bar_when_the_programme_is_over_on_live_tv(evening, dashboard):
    tonight = await evening(70)
    await tonight.later(15)
    await tonight.key("pause")
    await tonight.later()
    await tonight.later(55)
    card = await dashboard.open()
    await _assert_bar(card, 0.25, 1)
    await expect(card).to_contain_text("Karambolage")


async def test_bar_of_a_recording(evening, fake_tv, dashboard):
    tonight = await evening(60)
    _archive(fake_tv)
    await tonight.play_recording()
    await tonight.later(45)
    await tonight.player("media_pause")
    await tonight.later(15)
    card = await dashboard.open()
    await expect(card).to_contain_text("Tatort")
    await _assert_bar(card, 0.5, 0.5)
    await expect(_bar(card)).to_have_attribute("aria-valuetext", "45 of 90 minutes")
    await expect(_hint(card)).to_have_text("Paused")

    await tonight.player("media_play")
    await expect(card.locator(".hint")).to_be_hidden()


async def test_no_bar_after_winding(evening, fake_tv, dashboard):
    tonight = await evening(30)
    await tonight.key("pause", "play")
    await tonight.later(20)
    card = await dashboard.open()
    await expect(_bar(card)).to_be_visible()
    await tonight.key("pause")
    await tonight.later(10)
    await tonight.key("play")
    await tonight.key("fast_forward")
    await tonight.later(1)
    await expect(_hint(card)).to_have_text("Time-shifted · 8 min behind live")
    await expect(_bar(card)).to_be_visible()
    fake_tv.speed = "forw_fast_medium"
    await tonight.later(10)
    await expect(_bar(card)).to_be_hidden()
    await expect(_hint(card)).to_have_text("Time-shifted")
    await expect(card).to_contain_text("Karambolage")


@pytest.mark.parametrize(("width", "card_width"), [(390, 340), (1280, 900), (1280, 700)])
async def test_note_with_the_delay(evening, dashboard, width, card_width):
    tonight = await evening(130)
    await tonight.key("pause")
    await tonight.later()
    await tonight.later(12)
    card = await dashboard.open(width=width, card_width=card_width)
    await expect(_hint(card)).to_have_text("Paused · 12 min behind live")
    await expect(card.locator("[data-element=programme]")).to_contain_text("Karambolage")
    await expect(_channel(card)).to_have_value("11. arte HD")

    await tonight.later(108)
    await tonight.key("play")
    await tonight.later()
    await expect(_hint(card)).to_have_text("Time-shifted · 120 min behind live")
    assert await _hint(card).evaluate("note => note.scrollWidth <= note.clientWidth")  # not shortened

    await tonight.key("stop")
    await tonight.later(1)
    await expect(_hint(card)).to_have_text("")


@pytest.mark.parametrize("title", ["Karambolage", LONG_TITLE])
@pytest.mark.parametrize("description", ["", "Kurz", LONG_TEXT])
@pytest.mark.parametrize("card_width", [390, 700, 1000])
async def test_no_key_moves_during_timeshift(evening, fake_tv, dashboard, monkeypatch, card_width, title, description):
    broadcast = Evening.broadcast

    def with_description(self) -> None:
        broadcast(self)
        for action in ("GetCurrentEvent", "CreateIterator"):
            self.tv.bodies[action] = self.tv.bodies[action].replace(f"Text zu {title}", description)

    monkeypatch.setattr(Evening, "broadcast", with_description)
    tonight = await evening(30, title)
    card = await dashboard.open(width=1280, card_width=card_width)
    await expect(card).to_contain_text(title)
    await expect(_bar(card)).to_be_visible()
    before = await _places(card)
    columns = await _columns(card)

    for key, delay, note in (
        ("pause", 5, "Paused · 5 min behind live"),
        ("play", 5, "Time-shifted · 5 min behind live"),
        ("held", 5, "Time-shifted"),
    ):
        if key == "held":
            fake_tv.speed = "forw_fast_medium"
        else:
            await tonight.key(key)
        await tonight.later()
        await tonight.later(delay)
        await expect(_hint(card)).to_have_text(note)
        assert await _places(card) == before
        assert await _columns(card) == columns
    await tonight.key("stop")
    await tonight.later(1)
    await expect(_bar(card)).to_be_visible()
    assert await _places(card) == before


@pytest.mark.parametrize("amplifier", [None, "Ein Verstärker mit einem langen Namen"])
@pytest.mark.parametrize("width", [340, 390, 599])
async def test_card_fits_on_a_phone_during_timeshift(evening, fake_tv, dashboard, width, amplifier):
    if amplifier:
        fake_tv.sound_outputs, fake_tv.sound_output = ["#3002", amplifier], 1
    tonight = await evening(30, LONG_TITLE)
    fake_tv.bodies["GetCurrentEvent"] = fake_tv.bodies["GetCurrentEvent"].replace("Text zu", LONG_TEXT)
    tonight.coordinator._event_expires = 0  # read the programme again
    await _poll(tonight.hass, tonight.coordinator)
    await tonight.key("pause")
    await tonight.later()
    await tonight.later(20)
    card = await dashboard.open(width=width, card_width=width)
    await expect(_hint(card)).to_have_text("Paused · 20 min behind live")
    await expect(_bar(card)).to_be_visible()
    assert (await card.locator("ha-card").bounding_box())["height"] <= 640
    await _assert_nothing_cut_off(card)


async def test_stop_key_during_timeshift(evening, fake_tv, dashboard):
    tonight = await evening(30)
    card = await dashboard.open()
    await expect(_button(card, "Stop")).to_have_attribute("title", "Stop")
    await tonight.key("pause")
    await tonight.later(20)
    await expect(_button(card, "Back to live")).to_have_attribute("title", "Back to live")
    await expect(_button(card, "Stop")).to_have_count(0)
    await _press(card, fake_tv, "Back to live")
    assert _keys(fake_tv)[-1] == "stop"
    await expect(_button(card, "Stop")).to_be_visible()
    await expect(_button(card, "Back to live")).to_have_count(0)


async def test_note_soon_after_the_pause_key(evening, fake_tv, dashboard):
    """Without a poll: the card has the state read again."""
    await evening(0)
    card = await dashboard.open()
    await _press(card, fake_tv, "Pause")
    await expect(_hint(card)).to_have_text("Paused", timeout=3000)
    await expect(card).to_contain_text("Karambolage")


@pytest.mark.parametrize("recording", [False, True])
async def test_several_playback_keys_lead_to_one_update(evening, fake_tv, dashboard, recording):
    tonight = await evening(0)
    if recording:
        fake_tv.start_recording()
        await tonight.later()
    card = await dashboard.open()
    await expect(_button(card, "Pause")).to_be_enabled()
    polls = fake_tv.count("GetCurrentPlayback")
    await _press(card, fake_tv, "Pause", "Play", "Fast forward")
    assert fake_tv.count("GetCurrentPlayback") == polls
    await until(lambda: fake_tv.count("GetCurrentPlayback") > polls)
    await asyncio.sleep(1.5)
    assert fake_tv.count("GetCurrentPlayback") == polls + 1


async def test_another_key_does_not_cancel_the_update(evening, fake_tv, dashboard):
    await evening(0)
    card = await dashboard.open()
    await _press(card, fake_tv, "Pause", "Info")
    await expect(_hint(card)).to_have_text("Paused", timeout=3000)


# ---------- Failures ----------

async def test_key_not_accepted(tv, fake_tv, dashboard):
    fake_tv.unanswered.add("InjectRCKey")
    card = await dashboard.open()
    await _button(card, "Menu").click()
    await expect(dashboard.message("did not accept the key menu")).to_be_visible()
    await expect(_button(card, "Menu")).to_be_enabled()


async def test_input_not_switched(tv, fake_tv, dashboard):
    fake_tv.unanswered.add("ZapToMedia")
    card = await dashboard.open(**WIDE)
    await _button(card, "Input Apple TV").click()
    await expect(dashboard.message("did not switch to Apple TV")).to_be_visible()
    await expect(_button(card, "Input Apple TV")).to_have_attribute("aria-pressed", "false")


async def test_sound_output_not_switched(hass, tv, fake_tv, dashboard, monkeypatch):
    monkeypatch.setattr(coordinator_module, "SOUND_OUTPUT_READ_INTERVAL", 0.01)
    fake_tv.sound_outputs, fake_tv.on_sound_output = ["#3002", "AVR-X4000"], "rejects"
    await _poll(hass, tv)
    card = await dashboard.open()
    await _button(card, "Sound on AVR-X4000").click()
    await expect(dashboard.message("did not switch the sound to AVR-X4000")).to_be_visible()
    await expect(_button(card, "Sound on TV")).to_have_attribute("aria-pressed", "true")


# ---------- Screen readers and themes ----------

@pytest.mark.parametrize("width", [390, 1000])
@pytest.mark.parametrize("amplifier", [False, True])
async def test_every_control_has_its_own_name(hass, tv, fake_tv, dashboard, width, amplifier):
    if amplifier:
        fake_tv.sound_outputs, fake_tv.sound_output = ["#3002", "AVR-X4000"], 1
        await _poll(hass, tv)
    card = await dashboard.open(width=1280, card_width=width)
    await expect(card.locator(".column")).to_have_count(1 if width == 390 else 3)
    controls = re.findall(r"- (button|slider|combobox)(?: \"([^\"]*)\")?", await card.aria_snapshot())
    assert len(controls) > 20
    assert all(name for _, name in controls)
    names = [name for role, name in controls if role == "button" and name not in ("Volume up", "Volume down")]
    assert len(names) == len(set(names))


async def _colours(card: Locator) -> tuple[list[int], list[int]]:
    """Background and text colour, each as [red, green, blue]."""
    colours = await card.locator("ha-card").evaluate(
        "card => [getComputedStyle(card).backgroundColor, getComputedStyle(card).color]"
    )
    return tuple([int(float(n)) for n in re.findall(r"[\d.]+", colour)[:3]] for colour in colours)


@pytest.mark.parametrize("dark", [False, True])
async def test_light_and_dark_mode(tv, dashboard, dark):
    card = await dashboard.open(dark=dark)
    await expect(_button(card, "Menu")).to_be_visible()
    background, text = await _colours(card)
    assert (sum(background) < sum(text)) == dark
    for part in (_button(card, "Menu"), _channel(card)):
        colour = await part.evaluate("part => getComputedStyle(part).color")
        assert [int(n) for n in re.findall(r"\d+", colour)[:3]] == text


def test_only_the_colour_keys_have_fixed_colours():
    script = card_module.CARD_FILE.read_text()
    assert len(re.findall(r"#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(", script)) == 4


# ---------- Card picker and form ----------

async def test_adding_the_card_and_removing_an_element(tv, dashboard):
    await dashboard.open({"type": "markdown", "content": "Hello"}, width=1280, height=1000, edit=True)
    page = dashboard.page
    await page.get_by_role("button", name="Add card").first.click()
    await page.get_by_text("By card", exact=True).click()
    await page.get_by_placeholder("Search cards").fill("Loewe")
    picker = page.locator("hui-card-picker")
    await expect(picker.locator("loewe-remote-card")).to_be_visible()
    await picker.get_by_text("Loewe TV remote", exact=True).click(force=True)

    form = page.locator("hui-form-editor")
    await expect(form).to_contain_text("Channel list")
    preview = page.locator("hui-dialog-edit-card loewe-remote-card")
    await expect(_button(preview, "Menu")).to_be_visible()
    await expect(preview.locator("[data-element=colours]")).to_be_visible()
    await form.locator("ha-input-chip", has_text="Colour keys").get_by_role("button").last.click()
    await expect(preview.locator("[data-element=colours]")).to_have_count(0)
    await page.locator("hui-dialog-edit-card").get_by_role("button", name="Save").click()

    await until(lambda: len(dashboard.stored_cards) == 2)
    assert dashboard.stored_cards[-1] == {
        "type": CARD, "entity": TV, "elements": [element for element in ELEMENTS if element != "colours"],
    }


# ---------- Documentation ----------

async def test_example_in_the_readme(tv, dashboard):
    readme = (REPOSITORY / "README.md").read_text()
    [example] = [block for block in re.findall(r"```yaml\n(.*?)```", readme, re.S) if CARD in block]
    config = yaml.safe_load(
        example.replace("media_player.lounge_tv", TV).replace("select.lounge_tv_favourites_satellite", FAV_SAT_ID)
    )
    card = await dashboard.open(config, **WIDE)
    await expect(_channel(card)).to_have_value("11. arte HD")
    assert await _inputs(card) == config["inputs"]
    assert sum(await _columns(card), []) == config["elements"]
    assert set(re.findall(r"`(\w+)`", re.search(r"\| `elements` \|(.*)", readme)[1])) == set(ELEMENTS)
