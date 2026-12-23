# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Volume through the TV speakers or an external amplifier (HDMI-CEC).

Verifies openspec/specs/volume-control.

The GetSettings answers below are those of a Loewe Connect 32 (SL320F,
SW 5.4.6.0) with a Denon AVR-X4000 on HDMI ARC, once with the TV speakers
and once with the AVR as sound output.
"""

from __future__ import annotations

import time

import pytest
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockEntityPlatform,
    async_mock_service,
)

from custom_components.loewe import parsers
from custom_components.loewe.button import RC_BUTTONS, LoeweTVButton
from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.media_player import LoeweTVMediaPlayer
from custom_components.loewe.remote import LoeweTVRemote


def _settings(sound_via_cec: str, cec_entries: list[str]) -> str:
    entries = "".join(f"<m:V>{entry}</m:V>" for entry in cec_entries)
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        "<SOAP-ENV:Header/><SOAP-ENV:Body>"
        '<m:GetSettingsResponse xmlns:m="urn:loewe.de:RemoteTV:Tablet">'
        "<m:fcid>1</m:fcid><m:ClientId>LRemoteClient-0-1</m:ClientId>"
        "<m:WolEnable>0</m:WolEnable><m:NetworkHostName>Loewe Connect 32</m:NetworkHostName>"
        "<m:TvServiceAudioIndex>3</m:TvServiceAudioIndex>"
        "<m:SoundComponentPlaybackVia>6</m:SoundComponentPlaybackVia>"
        "<m:SoundVia>0</m:SoundVia>"
        f"<m:SoundViaCec>{sound_via_cec}</m:SoundViaCec>"
        "<m:SoundComponentPlaybackViaVec><m:V>0</m:V><m:V>10</m:V><m:V>2</m:V><m:V>6</m:V>"
        "</m:SoundComponentPlaybackViaVec>"
        "<m:SoundViaVec></m:SoundViaVec>"
        f"<m:SoundViaCecVec>{entries}</m:SoundViaCecVec>"
        "</m:GetSettingsResponse></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


SETTINGS_AVR = _settings("1", ["#3002", "AVR-X4000"])
SETTINGS_TV_SPEAKERS = _settings("0", ["#3002", "AVR-X4000"])


# ---------- The sound output the TV reports ----------

def test_amplifier_is_the_named_cec_audio_system():
    assert parsers.parse_sound_output(SETTINGS_AVR) == "AVR-X4000"


def test_tv_speakers_are_no_amplifier():
    assert parsers.parse_sound_output(SETTINGS_TV_SPEAKERS) is None


@pytest.mark.parametrize(
    "xml",
    [
        None,
        "",
        "not xml",
        _settings("", ["#3002", "AVR-X4000"]),
        _settings("x", ["#3002", "AVR-X4000"]),
        _settings("2", ["#3002", "AVR-X4000"]),  # index outside the list
        _settings("-1", ["#3002", "AVR-X4000"]),
        _settings("1", []),
    ],
)
def test_unreadable_sound_output_counts_as_tv_speakers(xml):
    assert parsers.parse_sound_output(xml) is None


def test_tv_text_reference_is_no_amplifier_whatever_its_position():
    """Another TV might list its entries in another order: a "#nnnn" entry is the TV's own text."""
    assert parsers.parse_sound_output(_settings("1", ["AVR-X4000", "#3002"])) is None
    assert parsers.parse_sound_output(_settings("0", ["AVR-X4000", "#3002"])) == "AVR-X4000"


# ---------- A TV that answers the poll ----------

def _answer(action: str, body: str) -> str:
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        f'<SOAP-ENV:Body><m:{action}Response xmlns:m="urn:loewe.de:RemoteTV:Tablet">'
        f"<m:fcid>1</m:fcid><m:ClientId>LRemoteClient-0-1</m:ClientId>{body}"
        f"</m:{action}Response></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


def _status(power: str) -> str:
    return _answer("GetCurrentStatus", f"<m:Power>{power}</m:Power><m:HdrPlayerState>idle</m:HdrPlayerState>")


class FakeTV:
    """Answers SOAP actions like the TV and records every request."""

    def __init__(self) -> None:
        self.answers: dict[str, str | None] = {
            "GetCurrentStatus": _status("tv"),
            "GetVolume": _answer("GetVolume", "<m:Value>340000</m:Value>"),
            "GetMute": _answer("GetMute", "<m:Value>0</m:Value>"),
            "GetSettings": SETTINGS_AVR,
            "SetVolume": _answer("SetVolume", "<m:Value>1</m:Value>"),
            "SetMute": _answer("SetMute", "<m:Value>1</m:Value>"),
            "InjectRCKey": _answer("InjectRCKey", ""),
        }
        self.requests: list[tuple[str, str]] = []

    async def send(self, action: str, extra_xml: str) -> str | None:
        self.requests.append((action, extra_xml))
        if action == "InjectRCKey" and 'value="13"' in extra_xml:
            # The mute key toggles the mute the TV reports, as on the real TV
            muted = "<m:Value>1</m:Value>" in (self.answers["GetMute"] or "")
            self.answers["GetMute"] = _answer("GetMute", f"<m:Value>{0 if muted else 1}</m:Value>")
        answer = self.answers.get(action)
        # The SOAP client hands the coordinator answers without the "m:" prefix
        return answer.replace("<m:", "<").replace("</m:", "</") if answer else answer

    def actions(self) -> list[str]:
        return [action for action, _ in self.requests]


@pytest.fixture
def tv() -> FakeTV:
    return FakeTV()


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.1"})
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def coordinator(hass, entry, tv) -> LoeweTVCoordinator:
    coordinator = LoeweTVCoordinator(hass, "192.0.2.1", "/loewe_tablet_0001", entry)
    coordinator._send = tv.send
    coordinator._sources_loaded = True  # no channel lists in these tests
    coordinator._timers_checked_at = time.monotonic()
    entry.runtime_data = coordinator
    yield coordinator
    await coordinator.async_shutdown()  # cancels a refresh requested after a key


async def _poll(coordinator: LoeweTVCoordinator) -> dict:
    coordinator.async_set_updated_data(await coordinator._async_update_data())
    return coordinator.data


async def test_poll_reports_the_amplifier(coordinator):
    data = await _poll(coordinator)

    assert data["device"]["sound_output"] == "AVR-X4000"


async def test_poll_reports_the_tv_speakers(coordinator, tv):
    tv.answers["GetSettings"] = SETTINGS_TV_SPEAKERS

    data = await _poll(coordinator)

    assert data["device"]["sound_output"] is None


async def test_poll_without_settings_answer_counts_as_tv_speakers(coordinator, tv):
    tv.answers["GetSettings"] = None

    data = await _poll(coordinator)

    assert data["device"]["sound_output"] is None


async def test_standby_has_no_sound_output_and_skips_the_settings(coordinator, tv):
    tv.answers["GetCurrentStatus"] = _status("idle")

    data = await _poll(coordinator)

    assert data["device"]["sound_output"] is None
    assert "GetSettings" not in tv.actions()


async def test_unreachable_tv_has_no_sound_output(coordinator, tv):
    tv.answers["GetCurrentStatus"] = None

    data = await _poll(coordinator)

    assert data["device"]["sound_output"] is None


# ---------- The media player shows the sound output ----------

@pytest.fixture
async def player(coordinator, entry) -> LoeweTVMediaPlayer:
    return LoeweTVMediaPlayer(coordinator, entry)


async def test_attribute_names_the_amplifier(coordinator, player):
    await _poll(coordinator)

    assert player.extra_state_attributes["sound_output"] == "AVR-X4000"


async def test_attribute_is_tv_with_the_tv_speakers(coordinator, player, tv):
    tv.answers["GetSettings"] = SETTINGS_TV_SPEAKERS
    await _poll(coordinator)

    assert player.extra_state_attributes["sound_output"] == "tv"


async def test_attribute_is_absent_while_off(coordinator, player, tv):
    tv.answers["GetCurrentStatus"] = _status("idle")
    await _poll(coordinator)

    assert "sound_output" not in (player.extra_state_attributes or {})


# ---------- Configure → Settings: the amplifier media player ----------

AMP = "media_player.denon_avr_x4000"


async def _settings_form(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})


def _selector(form, key: str):
    return next(value for marker, value in form["data_schema"].schema.items() if marker == key)


async def test_amplifier_media_player_can_be_chosen(hass, entry, coordinator):
    hass.config_entries.async_update_entry(entry, options={"tmdb_api_key": "", "cache_disabled": True})
    form = await _settings_form(hass, entry)

    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"tmdb_api_key": "", "cache_disabled": True, "amplifier_entity": AMP}
    )

    assert result["type"] == "create_entry"
    assert entry.options == {"tmdb_api_key": "", "cache_disabled": True, "amplifier_entity": AMP}


async def test_amplifier_media_player_can_be_cleared(hass, entry, coordinator):
    hass.config_entries.async_update_entry(entry, options={"tmdb_api_key": "", "amplifier_entity": AMP})
    form = await _settings_form(hass, entry)

    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"tmdb_api_key": "", "cache_disabled": False}
    )

    assert result["type"] == "create_entry"
    assert "amplifier_entity" not in entry.options
    assert entry.options["cache_disabled"] is False


async def test_amplifier_picker_offers_media_players_but_not_the_tv_itself(hass, entry, coordinator):
    own = er.async_get(hass).async_get_or_create(
        "media_player", DOMAIN, f"{entry.entry_id}_media", config_entry=entry
    )

    form = await _settings_form(hass, entry)

    config = _selector(form, "amplifier_entity").config
    assert config["domain"] == ["media_player"]
    assert config["exclude_entities"] == [own.entity_id]


# ---------- Where the volume slider goes ----------

AMP_ON = {"volume_level": 0.34, "is_volume_muted": False}


@pytest.fixture
def amplifier_calls(hass) -> dict[str, list]:
    """The amplifier media player's volume actions, as called."""
    return {
        service: async_mock_service(hass, "media_player", service)
        for service in ("volume_set", "volume_up", "volume_down", "volume_mute")
    }


def _no_amplifier_calls(amplifier_calls) -> bool:
    return all(calls == [] for calls in amplifier_calls.values())


def _choose_amplifier(hass, entry, entity_id: str | None = AMP) -> None:
    options = {"amplifier_entity": entity_id} if entity_id else {}
    hass.config_entries.async_update_entry(entry, options=options)
    entry.runtime_data.apply_options(entry.options)


def _keys(tv: FakeTV) -> list[str]:
    """The l2700 key codes the TV received."""
    return [extra.split('value="')[1].split('"')[0] for action, extra in tv.requests if action == "InjectRCKey"]


async def test_slider_goes_to_the_chosen_amplifier(hass, entry, coordinator):
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)

    assert coordinator.volume_entity == AMP


async def test_slider_stays_on_the_tv_with_the_tv_speakers(hass, entry, coordinator, tv):
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    tv.answers["GetSettings"] = SETTINGS_TV_SPEAKERS
    await _poll(coordinator)

    assert coordinator.volume_entity is None


async def test_no_slider_route_without_a_chosen_amplifier(hass, entry, coordinator):
    hass.states.async_set(AMP, "on", AMP_ON)
    await _poll(coordinator)

    assert coordinator.volume_entity is None


@pytest.mark.parametrize("state", ["unavailable", "unknown", "off", None])
async def test_no_slider_route_while_the_amplifier_is_unusable(hass, entry, coordinator, state):
    if state:
        hass.states.async_set(AMP, state)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)

    assert coordinator.volume_entity is None


async def test_amplifier_volume_set_calls_its_media_player(hass, entry, coordinator, amplifier_calls):
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)

    assert await coordinator.async_amplifier_set_volume(0.3)

    assert [c.data for c in amplifier_calls["volume_set"]] == [{"entity_id": AMP, "volume_level": 0.3}]


async def test_amplifier_volume_set_does_nothing_without_a_route(hass, entry, coordinator, amplifier_calls, tv):
    tv.answers["GetSettings"] = SETTINGS_TV_SPEAKERS
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)

    assert not await coordinator.async_amplifier_set_volume(0.3)
    assert _no_amplifier_calls(amplifier_calls)


# ---------- Media player: volume controls ----------

STEP_AND_MUTE = MediaPlayerEntityFeature.VOLUME_STEP | MediaPlayerEntityFeature.VOLUME_MUTE
VOLUME = STEP_AND_MUTE | MediaPlayerEntityFeature.VOLUME_SET


async def test_tv_speakers_offer_all_volume_controls(hass, entry, coordinator, player, tv):
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    tv.answers["GetSettings"] = SETTINGS_TV_SPEAKERS
    await _poll(coordinator)

    assert player.supported_features & VOLUME == VOLUME


async def test_chosen_amplifier_offers_all_volume_controls(hass, entry, coordinator, player):
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)

    assert player.supported_features & VOLUME == VOLUME


@pytest.mark.parametrize("amp_state", [None, "unavailable", "off"])
async def test_amplifier_without_usable_media_player_offers_no_slider(
    hass, entry, coordinator, player, amp_state
):
    if amp_state:
        hass.states.async_set(AMP, amp_state)
        _choose_amplifier(hass, entry)
    await _poll(coordinator)

    assert player.supported_features & VOLUME == STEP_AND_MUTE
    assert player.supported_features & MediaPlayerEntityFeature.SELECT_SOURCE
    assert player.volume_level == 0.34  # the level the TV reports stays visible


async def test_recording_controls_are_unchanged_with_the_amplifier(hass, entry, coordinator, player):
    await _poll(coordinator)
    coordinator.playback_mode = "drplus"

    assert player.supported_features & MediaPlayerEntityFeature.PAUSE
    assert player.supported_features & VOLUME == STEP_AND_MUTE


# ---------- Media player: volume commands ----------

@pytest.fixture
async def amplifier_player(hass, entry, coordinator, player) -> LoeweTVMediaPlayer:
    """The TV plays through the amplifier, whose media player is chosen and on."""
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)
    return player


async def test_volume_slider_goes_to_the_amplifier(amplifier_player, amplifier_calls, tv):
    tv.requests.clear()

    await amplifier_player.async_set_volume_level(0.30)

    assert [c.data for c in amplifier_calls["volume_set"]] == [{"entity_id": AMP, "volume_level": 0.30}]
    assert "SetVolume" not in tv.actions()


@pytest.mark.parametrize("chosen", [True, False])
async def test_volume_up_and_down_are_tv_keys_with_the_amplifier(hass, entry, coordinator, player, amplifier_calls, tv, chosen):
    if chosen:
        hass.states.async_set(AMP, "on", AMP_ON)
        _choose_amplifier(hass, entry)
    await _poll(coordinator)
    tv.requests.clear()

    await player.async_volume_up()
    await player.async_volume_down()

    assert _keys(tv) == ["21", "20"]
    assert "SetVolume" not in tv.actions()
    assert _no_amplifier_calls(amplifier_calls)


async def test_mute_is_the_tv_key_with_the_amplifier(amplifier_player, amplifier_calls, tv):
    tv.requests.clear()  # the TV reports not muted

    await amplifier_player.async_mute_volume(True)

    assert _keys(tv) == ["13"]
    assert "SetMute" not in tv.actions()
    assert _no_amplifier_calls(amplifier_calls)
    assert amplifier_player.is_volume_muted is True


async def test_mute_in_the_state_the_tv_reports_sends_no_key(amplifier_player, tv):
    tv.requests.clear()  # the TV reports not muted

    await amplifier_player.async_mute_volume(False)

    assert _keys(tv) == []


async def test_unmute_is_the_tv_key_when_the_tv_reports_muted(coordinator, player, tv):
    tv.answers["GetMute"] = _answer("GetMute", "<m:Value>1</m:Value>")
    await _poll(coordinator)
    tv.requests.clear()

    await player.async_mute_volume(False)

    assert _keys(tv) == ["13"]


async def test_tv_speakers_get_volume_and_mute_as_before(hass, entry, coordinator, player, amplifier_calls, tv):
    hass.states.async_set(AMP, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    tv.answers["GetSettings"] = SETTINGS_TV_SPEAKERS
    await _poll(coordinator)
    tv.requests.clear()

    await player.async_set_volume_level(0.30)
    await player.async_volume_up()  # the TV's level (0.30) + 0.01
    await player.async_mute_volume(True)

    assert tv.requests == [
        ("SetVolume", "<ltv:Value>300000</ltv:Value>"),
        ("SetVolume", "<ltv:Value>310000</ltv:Value>"),
        ("SetMute", "<ltv:Value>1</ltv:Value>"),
    ]
    assert _no_amplifier_calls(amplifier_calls)


# ---------- Media player: level from the amplifier, mute from the TV ----------

async def _add(hass, entity) -> str:
    """Add an entity to HA (so its state is written) and return its entity id."""
    platform = MockEntityPlatform(hass, domain="media_player", platform_name=DOMAIN)
    await platform.async_add_entities([entity])
    return entity.entity_id


async def test_level_comes_from_the_amplifier(hass, amplifier_player):
    hass.states.async_set(AMP, "on", {"volume_level": 0.5, "is_volume_muted": False})

    assert amplifier_player.volume_level == 0.5


async def test_mute_state_comes_from_the_tv_not_the_amplifier(hass, amplifier_player):
    """The Denon reported muted while it played; the TV follows the amplifier over CEC."""
    hass.states.async_set(AMP, "on", {"volume_level": 0.26, "is_volume_muted": True})

    assert amplifier_player.is_volume_muted is False


async def test_amplifier_change_updates_the_media_player_at_once(hass, amplifier_player):
    entity_id = await _add(hass, amplifier_player)

    hass.states.async_set(AMP, "on", {**AMP_ON, "volume_level": 0.42})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).attributes["volume_level"] == 0.42


async def test_newly_chosen_amplifier_is_followed(hass, entry, coordinator, player):
    other = "media_player.other_amp"
    hass.states.async_set(AMP, "on", AMP_ON)
    hass.states.async_set(other, "on", AMP_ON)
    _choose_amplifier(hass, entry)
    await _poll(coordinator)
    entity_id = await _add(hass, player)

    _choose_amplifier(hass, entry, other)
    hass.states.async_set(other, "on", {**AMP_ON, "volume_level": 0.6})
    hass.states.async_set(AMP, "on", {**AMP_ON, "volume_level": 0.1})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).attributes["volume_level"] == 0.6


async def test_amplifier_switched_off_removes_the_slider(hass, amplifier_player):
    entity_id = await _add(hass, amplifier_player)

    hass.states.async_set(AMP, "off")
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).attributes["supported_features"] & VOLUME == STEP_AND_MUTE


async def test_without_chosen_amplifier_the_tv_level_is_reported(coordinator, player):
    await _poll(coordinator)

    assert player.volume_level == 0.34
    assert player.is_volume_muted is False


# ---------- Volume buttons and remote: always TV keys ----------

def _button(coordinator, entry, key: str) -> LoeweTVButton:
    name = next(name for name, rc_key in RC_BUTTONS.items() if rc_key == key)
    return LoeweTVButton(coordinator, entry.entry_id, name, key)


@pytest.mark.parametrize(("key", "code"), [("vol_up", "21"), ("vol_down", "20"), ("mute", "13")])
async def test_volume_buttons_send_tv_keys_with_the_amplifier(amplifier_player, coordinator, entry, amplifier_calls, tv, key, code):
    tv.requests.clear()

    await _button(coordinator, entry, key).async_press()

    assert _keys(tv) == [code]
    assert _no_amplifier_calls(amplifier_calls)


@pytest.fixture
def remote(coordinator, entry) -> LoeweTVRemote:
    return LoeweTVRemote(coordinator, entry)


async def test_remote_volume_commands_send_tv_keys_with_the_amplifier(amplifier_player, remote, amplifier_calls, tv):
    tv.requests.clear()

    await remote.async_send_command(["mute"], delay_secs=0)
    await remote.async_send_command(["volume_up"], num_repeats=3, delay_secs=0)

    assert _keys(tv) == ["13", "21", "21", "21"]
    assert _no_amplifier_calls(amplifier_calls)
