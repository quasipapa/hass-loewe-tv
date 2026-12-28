# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Single and held presses of the TV's remote control keys, and keys that do not arrive.

Verifies openspec/specs/remote-keys.
"""

from __future__ import annotations

import re

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.remote import LoeweTVRemote

from .test_channel_lists import _poll, _restart, _set_up

DOWN = ("l2700", "33")
RIGHT = ("l2700", "16")
VOL_UP = ("l2700", "21")
VOL_DOWN = ("l2700", "20")
FAST_FORWARD = ("l2700-hdr", "52")
SINGLE = ["press", "release"]


def _held(repeats: int) -> list[str]:
    return ["press", "delayed", *["repeat"] * repeats, "release"]


def _events(body: str) -> list[tuple[str, str, str]]:
    """The (alphabet, value, mode) of each key event in an InjectRCKey request."""
    return re.findall(r'<ltv:RCKeyEvent alphabet="([^"]*)" value="([^"]*)" mode="([^"]*)"/>', body)


def _key(body: str) -> tuple[tuple[str, str], list[str]]:
    """The one key an InjectRCKey request is about, and the modes of its events in order."""
    events = _events(body)
    keys = {(alphabet, value) for alphabet, value, _ in events}
    assert len(keys) == 1
    return keys.pop(), [mode for _, _, mode in events]


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"})
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def bodies() -> list[str]:
    """The bodies of the InjectRCKey requests the TV received."""
    return []


@pytest.fixture
async def coordinator(hass, entry, bodies) -> LoeweTVCoordinator:
    async def send(action: str, extra_xml: str) -> str:
        assert action == "InjectRCKey"
        bodies.append(extra_xml)
        return "<InjectRCKeyResponse/>"

    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)
    coordinator._send = send
    entry.runtime_data = coordinator
    yield coordinator
    await coordinator.async_shutdown()


@pytest.fixture
def remote(coordinator, entry) -> LoeweTVRemote:
    return LoeweTVRemote(coordinator, entry)


@pytest.fixture
def pauses(monkeypatch) -> list[float]:
    """The pauses between two presses, not waited for."""
    pauses: list[float] = []

    async def sleep(seconds: float) -> None:
        pauses.append(seconds)

    monkeypatch.setattr("custom_components.loewe.remote.asyncio.sleep", sleep)
    return pauses


def _limit_warnings(caplog) -> list[str]:
    return [
        record.getMessage() for record in caplog.records
        if record.levelname == "WARNING" and "10 seconds at most" in record.getMessage()
    ]


# ---------- The key request ----------

async def test_request_without_repeats_is_unchanged(coordinator, bodies):
    assert await coordinator.async_inject_rc_key(33)
    assert await coordinator.async_inject_rc_key(33, repeat=0)

    assert bodies == [
        "<ltv:InputEventSequence>"
        '<ltv:RCKeyEvent alphabet="l2700" value="33" mode="press"/>'
        '<ltv:RCKeyEvent alphabet="l2700" value="33" mode="release"/>'
        "</ltv:InputEventSequence>"
    ] * 2


async def test_repeats_go_between_press_and_release_in_one_request(coordinator, bodies):
    assert await coordinator.async_inject_rc_key(33, repeat=5)

    assert [_key(body) for body in bodies] == [(DOWN, _held(5))]


# ---------- remote.send_command: single presses ----------

async def test_key_without_hold_secs_is_a_single_press(remote, bodies):
    await remote.async_send_command(["down"])

    assert [_key(body) for body in bodies] == [(DOWN, SINGLE)]


@pytest.mark.parametrize("hold_secs", [0, -1])
async def test_hold_secs_of_0_or_less_is_a_single_press(remote, bodies, hold_secs):
    await remote.async_send_command(["vol_up"], hold_secs=hold_secs)

    assert [_key(body) for body in bodies] == [(VOL_UP, SINGLE)]


# ---------- remote.send_command: held keys ----------

@pytest.mark.parametrize(
    ("hold_secs", "repeats"),
    [(0.05, 1), (0.2, 1), (0.4, 2), (1, 5), (10, 50)],
)
async def test_hold_secs_sets_the_number_of_repeats(remote, bodies, caplog, hold_secs, repeats):
    await remote.async_send_command(["down"], hold_secs=hold_secs)

    assert [_key(body) for body in bodies] == [(DOWN, _held(repeats))]
    assert _limit_warnings(caplog) == []


async def test_recorder_key_is_held_in_its_own_alphabet(remote, bodies):
    await remote.async_send_command(["fast_forward"], hold_secs=1)

    assert [_key(body) for body in bodies] == [(FAST_FORWARD, _held(5))]


async def test_hold_over_the_limit_is_shortened_with_a_warning(remote, bodies, caplog):
    await remote.async_send_command(["vol_down"], hold_secs=60)

    assert [_key(body) for body in bodies] == [(VOL_DOWN, _held(50))]
    assert len(_limit_warnings(caplog)) == 1


async def test_limit_is_logged_once_per_action(remote, bodies, caplog, pauses):
    await remote.async_send_command(["vol_down"], hold_secs=60, num_repeats=2)

    assert [_key(body) for body in bodies] == [(VOL_DOWN, _held(50))] * 2
    assert len(_limit_warnings(caplog)) == 1


async def test_hold_applies_to_every_repetition(remote, bodies, pauses):
    await remote.async_send_command(["down"], hold_secs=1, num_repeats=2, delay_secs=0.3)

    assert [_key(body) for body in bodies] == [(DOWN, _held(5))] * 2
    assert pauses == [0.3]  # delay_secs only, not the length of the hold


async def test_hold_applies_to_every_key(remote, bodies, pauses):
    await remote.async_send_command(["down", "right"], hold_secs=1)

    assert [_key(body) for body in bodies] == [(DOWN, _held(5)), (RIGHT, _held(5))]


async def test_send_command_action_holds_the_key(hass, fake_tv, loewe_entry):
    """Through Home Assistant's action, which checks and converts hold_secs."""
    assert await hass.config_entries.async_setup(loewe_entry.entry_id)
    await hass.async_block_till_done()
    (entity_id,) = hass.states.async_entity_ids("remote")

    await hass.services.async_call(
        "remote", "send_command",
        {"entity_id": entity_id, "command": "down", "hold_secs": 1}, blocking=True,
    )
    await hass.services.async_call(
        "remote", "send_command", {"entity_id": entity_id, "command": "down"}, blocking=True
    )

    keys = [_key(body) for action, body in fake_tv.requests if action == "InjectRCKey"]
    assert keys == [(DOWN, _held(5)), (DOWN, SINGLE)]


# ---------- Keys the TV did not accept ----------

INFO, MENU, POWER_OFF = "79", "11", "25"
PLAYER = "media_player.loewe_tv"
REMOTE = "remote.loewe_tv"
STATUS = "sensor.loewe_tv_status"


async def _call(hass, action: str, entity_id: str, **data) -> None:
    domain, service = action.split(".")
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)


async def _send_command(hass, command, **data) -> None:
    await _call(hass, "remote.send_command", REMOTE, command=command, delay_secs=0, **data)


def _sent(fake_tv) -> list[str]:
    """The codes of the keys sent to the TV, accepted or not."""
    return [_key(body)[0][1] for action, body in fake_tv.requests if action == "InjectRCKey"]


def _assert_names(error, key: str) -> None:
    assert error.value.translation_key == "key_not_accepted"
    assert error.value.translation_placeholders == {"key": key}
    assert key in str(error.value)


async def test_key_without_an_answer_is_an_error(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.reachable = False

    with pytest.raises(HomeAssistantError) as error:
        await _send_command(hass, "info")

    _assert_names(error, "info")
    assert _sent(fake_tv) == [INFO]  # not sent a second time


@pytest.mark.parametrize("power", ["tv", "idle"])
async def test_accepted_key_is_no_error(hass, fake_tv, loewe_entry, power):
    fake_tv.power = power
    await _set_up(hass, loewe_entry)
    await _send_command(hass, "info")
    assert fake_tv.accepted_keys == [INFO]


async def test_sequence_stops_at_the_first_key_not_accepted(hass, fake_tv, loewe_entry, monkeypatch):
    await _set_up(hass, loewe_entry)
    key = fake_tv._key
    monkeypatch.setattr(fake_tv, "_key", lambda body: None if 'value="33"' in body else key(body))

    with pytest.raises(HomeAssistantError) as error:
        await _send_command(hass, ["menu", "down", "ok"], num_repeats=2)

    _assert_names(error, "down")
    assert _sent(fake_tv) == [MENU, MENU, "33"]


async def test_unknown_key_is_still_skipped(hass, fake_tv, loewe_entry, caplog):
    await _set_up(hass, loewe_entry)
    await _send_command(hass, ["nonsense", "info"])
    assert fake_tv.accepted_keys == [INFO]
    assert "Invalid RC key: nonsense" in caplog.text


async def test_key_is_tried_after_an_unanswered_poll(hass, fake_tv, loewe_entry):
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _poll(hass, coordinator)
    assert hass.states.get(STATUS).state == "unreachable"

    fake_tv.reachable = True
    await _send_command(hass, "info")
    assert fake_tv.accepted_keys == [INFO]


async def test_button_reports_a_lost_key(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    er.async_get(hass).async_update_entity("button.loewe_tv_menu", disabled_by=None)
    await _restart(hass, loewe_entry)
    await _call(hass, "button.press", "button.loewe_tv_menu")
    assert fake_tv.accepted_keys == [MENU]

    fake_tv.reachable = False
    with pytest.raises(HomeAssistantError) as error:
        await _call(hass, "button.press", "button.loewe_tv_menu")
    _assert_names(error, "menu")


@pytest.mark.parametrize(
    ("action", "code", "key"),
    [("channel_up", "24", "prog_up"), ("channel_down", "23", "prog_down")],
)
async def test_channel_step_reports_a_lost_key(hass, fake_tv, loewe_entry, action, code, key):
    await _set_up(hass, loewe_entry)
    await hass.services.async_call(DOMAIN, action, {"entity_id": PLAYER}, blocking=True)
    assert fake_tv.accepted_keys == [code]

    fake_tv.reachable = False
    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(DOMAIN, action, {"entity_id": PLAYER}, blocking=True)
    _assert_names(error, key)


async def test_channel_up_reaches_the_other_tv_although_the_first_fails(hass, fake_tv, loewe_entry, monkeypatch):
    first = await _set_up(hass, loewe_entry)
    entry = MockConfigEntry(domain=DOMAIN, title="Bedroom", data=dict(loewe_entry.data))
    entry.add_to_hass(hass)
    await _set_up(hass, entry)

    async def no_answer(action, body, **kwargs):
        return None

    monkeypatch.setattr(first.soap, "request", no_answer)
    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(DOMAIN, "channel_up", {}, blocking=True)

    _assert_names(error, "prog_up")
    assert fake_tv.accepted_keys == ["24"]


@pytest.mark.parametrize(
    ("action", "data", "code", "key"),
    [
        ("volume_up", {}, "21", "vol_up"),
        ("volume_down", {}, "20", "vol_down"),
        ("volume_mute", {"is_volume_muted": True}, "13", "mute"),
    ],
)
async def test_amplifier_key_reports_a_lost_key(hass, fake_tv, loewe_entry, action, data, code, key):
    fake_tv.sound_outputs, fake_tv.sound_output = ["#3002", "AVR-X4000"], 1
    await _set_up(hass, loewe_entry)
    fake_tv.unanswered.add("InjectRCKey")

    with pytest.raises(HomeAssistantError) as error:
        await _call(hass, f"media_player.{action}", PLAYER, **data)

    _assert_names(error, key)
    assert _sent(fake_tv) == [code]
    assert hass.states.get(PLAYER).attributes["is_volume_muted"] is False


@pytest.mark.parametrize(
    ("action", "entity_id"), [("media_player.turn_off", PLAYER), ("remote.turn_off", REMOTE)]
)
async def test_turn_off_without_an_answer_is_no_error(hass, fake_tv, loewe_entry, action, entity_id):
    await _set_up(hass, loewe_entry)
    fake_tv.reachable = False
    await _call(hass, action, entity_id)
    assert _sent(fake_tv) == [POWER_OFF]


# ---------- Keys that meet an expired session ----------

async def test_key_is_sent_again_with_a_renewed_session(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.session_expired = True

    await _send_command(hass, "info")

    assert fake_tv.accepted_keys == [INFO]
    assert _sent(fake_tv) == [INFO, INFO]
    assert fake_tv.count("RequestAccess") == 1


async def test_power_off_with_an_expired_session(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.session_expired = True

    await _call(hass, "media_player.turn_off", PLAYER)

    assert fake_tv.accepted_keys == [POWER_OFF]
    assert hass.states.get(PLAYER).state == "off"


async def test_session_renewed_by_a_poll_before_the_check(hass, fake_tv, loewe_entry, monkeypatch):
    coordinator = await _set_up(hass, loewe_entry)
    fake_tv.session_expired = True
    request = fake_tv.request

    async def poll_after_the_key(action, body, **kwargs):
        answer = await request(action, body, **kwargs)
        if action == "InjectRCKey" and fake_tv.session_expired:
            await coordinator.async_refresh()  # finds the session expired and renews it
            assert not fake_tv.session_expired
        return answer

    monkeypatch.setattr(fake_tv, "request", poll_after_the_key)
    await _send_command(hass, "info")

    assert fake_tv.accepted_keys == [INFO]
    assert _sent(fake_tv) == [INFO, INFO]


@pytest.mark.parametrize("expired", [False, True])
async def test_tv_that_answers_keys_without_content_gets_each_key_once(hass, fake_tv, loewe_entry, expired):
    await _set_up(hass, loewe_entry)
    fake_tv.empty_key_answers = True
    fake_tv.session_expired = expired

    await _send_command(hass, "vol_up")

    assert fake_tv.accepted_keys == ["21"]


async def test_session_that_cannot_be_renewed_is_an_error(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.session_expired, fake_tv.grants_access = True, False

    with pytest.raises(HomeAssistantError) as error:
        await _send_command(hass, "info")

    _assert_names(error, "info")
    assert _sent(fake_tv) == [INFO]


async def test_tv_gone_after_an_empty_answer_is_an_error(hass, fake_tv, loewe_entry):
    await _set_up(hass, loewe_entry)
    fake_tv.empty_key_answers = True
    fake_tv.unanswered.add("GetCurrentStatus")

    with pytest.raises(HomeAssistantError):
        await _send_command(hass, "info")

    assert _sent(fake_tv) == [INFO]
