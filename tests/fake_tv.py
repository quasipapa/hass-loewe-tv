# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""A Loewe TV with channel lists, answering in place of the SOAP client.

For tests that set the integration up as Home Assistant does. The lists follow
a Loewe Connect 32 with a DVB-T and a satellite tuner.
"""

from __future__ import annotations

import asyncio
import copy
import re
from typing import Any
from xml.sax.saxutils import quoteattr

from custom_components.loewe.const import LOEWE_HDR_CODES

from .test_channel_lists import AV, CHANNEL_LISTS, CHANNELS

HOST = "192.0.2.1"
HDMI = CHANNELS[AV][1]["locator"]
RECORDER_KEYS = {str(code): key for key, code in LOEWE_HDR_CODES.items()}


def _answer(action: str, body: str) -> str:
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<SOAP-ENV:Body><{action}Response><fcid>1</fcid>{body}</{action}Response>"
        "</SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


def _empty(action: str) -> str:
    """An answer without content, not even the session's IDs."""
    return _answer(action, "").replace("<fcid>1</fcid>", "")


def settings_answer(sound_via_cec: str, cec_entries: list[str]) -> str:
    """The GetSettings answer of a Loewe Connect 32 with these CEC sound outputs, as it sends it."""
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


def _setting(body: str) -> tuple[str, str]:
    """Name and value in a SetSetting request."""
    return re.search(r"Name>([^<]*)<", body)[1], re.search(r"Value>([^<]*)<", body)[1]


class FakeTV:
    """Answers SOAP actions; change its attributes to change what the TV does."""

    def __init__(self) -> None:
        self.reachable = True
        self.power = "tv"  # "idle": standby
        self.locator = ""
        self.mode = "tv"  # "drplus": a recording or timeshift
        # HdrPlayerState and HdrSpeed of GetCurrentStatus. Without a player state of its own
        # it is "idle" or, in mode "drplus", "playback"
        self.player_state: str | None = None
        self.speed = "play"
        self.reports_player = True  # False: a TV that does not send the two fields
        # True: live TV that was paused is reported as such ("idle", but "pause") until settle()
        self.reports_timeshift_late = False
        self.recordings_in_progress: set[str] = set()  # locators of recordings still being made
        self._live = ""  # the channel to go back to from the recorder
        self.lists = [{"name": lst["name"], "view": lst["view"]} for lst in CHANNEL_LISTS]
        self.channels: dict[str, list[dict[str, str]]] = copy.deepcopy(CHANNELS)
        self.unanswered: set[str] = set()  # actions and views it doesn't answer
        self.falsely_empty: set[str] = set()  # views read as empty although they have channels, and actions answered without content
        self.page_size = 50
        self.hold: asyncio.Event | None = None  # channel list requests wait for it
        self.held: dict[str, asyncio.Event] = {}  # requests of these actions wait for their event
        self.bodies: dict[str, str] = {}  # what it answers to other actions, e.g. GetCurrentEvent
        # The power-off key: "standby", "silent" (answers the key, then nothing more) or
        # "unanswered" (doesn't answer the key and stays on)
        self.on_power_off = "standby"
        self.sound_outputs: list[str] = []  # as in SoundViaCecVec, e.g. ["#3002", "AVR-X4000"]
        self.sound_output = 0  # the index of the active one
        # Asked for another sound output: "switches", "rejects" or "ignores" (says OK, but doesn't switch)
        self.on_sound_output = "switches"
        self.sound_output_delay = 0  # reads that still get the old output after a switch
        self._sound_output_before = 0
        self._sound_output_reads = 0  # reads left that get it
        self.boot_checks = 0  # status checks it leaves unanswered after it was switched on
        self._booting = 0
        # An expired session: it answers requests without content and ignores keys,
        # until the integration has asked for access again
        self.session_expired = False
        self.grants_access = True
        self.empty_key_answers = False  # answers keys without content in a valid session too
        self.accepted_keys: list[str] = []  # codes of the keys that had an effect
        self.requests: list[tuple[str, str]] = []

    async def request_access(self) -> dict[str, str] | None:
        """Hand out a session; always the same IDs, as the real TV may do."""
        self.requests.append(("RequestAccess", ""))
        if not self.reachable:
            return None
        if not self.grants_access:
            return {"State": "Denied"}
        self.session_expired = False
        return {"State": "Accepted", "ClientId": "LRemoteClient-0-1", "fcid": "1"}

    async def request(self, action: str, body: str, **_: Any) -> str | None:
        self.requests.append((action, body))
        if self._booting:
            self._booting -= action == "GetCurrentStatus"
            return None
        if not self.reachable or action in self.unanswered:
            return None
        if action in self.held:
            await self.held[action].wait()
        if action in self.falsely_empty or self.session_expired:
            return _empty(action)
        if action == "GetCurrentStatus":
            return _answer(action, f"<Power>{self.power}</Power>{self._player()}")
        if action == "GetCurrentPlayback":
            return _answer(action, f"<Mode>{self.mode}</Mode><Locator>{self.locator}</Locator>")
        if action == "GetListOfChannelLists":
            return _answer(action, "".join(
                f"<ResultItemChannelList><View>{lst['view']}</View><Name>{lst['name']}</Name>"
                f"<TotalResults>{len(self.channels[lst['view']])}</TotalResults></ResultItemChannelList>"
                for lst in self.lists
            ))
        if action == "GetChannelList":
            return await self._channel_list(body)
        if action == "ZapToMedia":
            locator = re.search(r"Locator>([^<]*)<", body)[1]
            if locator.startswith("drplus://"):
                self.start_recording(in_progress=locator in self.recordings_in_progress)
            else:
                self.go_live(locator)
            self._switch_on()  # a channel switches it on from standby
            return _answer(action, "")
        if action == "InjectRCKey":
            return self._key(body)
        if action == "GetSettings" and self.sound_outputs:
            return self._settings()
        if action == "SetSetting":
            return self._set_setting(body)
        return _answer(action, self.bodies.get(action, "<Value>0</Value>"))

    def _player(self) -> str:
        if not self.reports_player:
            return ""
        state = self.player_state or ("playback" if self.mode == "drplus" else "idle")
        return f"<HdrPlayerState>{state}</HdrPlayerState><HdrSpeed>{self.speed}</HdrSpeed>"

    def start_recording(self, *, in_progress: bool = False) -> None:
        """Play a recording, as if chosen from the TV's list; one still being made looks like timeshift."""
        if self.mode == "tv":
            self._live = self.locator
        self.mode, self.speed = "drplus", "play"
        self.locator = "" if in_progress else "[DR+ URI]"
        self.player_state = "timeshift_playback" if in_progress else "playback"

    def go_live(self, locator: str | None = None) -> None:
        """Show a channel or input live; by default the one before timeshift or a recording."""
        self.mode, self.player_state, self.speed = "tv", None, "play"
        self.locator = locator or self._live

    def press(self, key: str) -> None:
        """A recorder key, as on the TV's own remote; pause toggles, and play starts timeshift too."""
        if self.mode == "tv":
            if key not in ("pause", "play") or not self.locator.startswith("channel://") or self.locator == HDMI:
                return
            self.speed = key
            if not self.reports_timeshift_late:
                self.settle()
        elif key == "pause":
            self.speed = "play" if self.speed == "pause" else "pause"
        elif key == "play":
            self.speed = "play"
        elif key == "stop":
            self.go_live()
        elif self.speed == "pause" and key in ("rewind", "fast_forward"):
            self.speed = "back_slow" if key == "rewind" else "forw_slow"  # else a jump, which is not reported

    def settle(self) -> None:
        """From now on, report live TV that was paused as timeshift."""
        self._live, self.locator = self.locator, ""
        self.mode, self.player_state = "drplus", "timeshift_playback"

    def _settings(self) -> str:
        output = self.sound_output
        if self._sound_output_reads:
            self._sound_output_reads -= 1
            output = self._sound_output_before
        # The SOAP client hands the coordinator answers without the "m:" prefix
        return settings_answer(str(output), self.sound_outputs).replace("<m:", "<").replace("</m:", "</")

    def _set_setting(self, body: str) -> str:
        name, value = _setting(body)
        if name != "SoundViaCec" or self.on_sound_output == "rejects":
            return _answer("SetSetting", "<Result>ERROR</Result>")
        if self.on_sound_output == "switches":
            self._sound_output_before, self.sound_output = self.sound_output, int(value)
            self._sound_output_reads = self.sound_output_delay
        return _answer("SetSetting", "<Result>OK</Result>")

    def _switch_on(self) -> None:
        if self.power == "idle":
            self.power, self._booting = "tv", self.boot_checks

    def _key(self, body: str) -> str | None:
        """React to the discrete power keys and the recorder's; every other key is only noted and answered."""
        if 'alphabet="l2700" value="22"' in body:
            self._switch_on()
        elif 'alphabet="l2700" value="25"' in body:
            if self.on_power_off == "unanswered":
                return None
            if self.on_power_off == "silent":
                self.reachable = False
            else:
                self.power = "idle"
        code = re.search(r'value="(\d+)"', body)[1]
        if 'alphabet="l2700-hdr"' in body:
            self.press(RECORDER_KEYS.get(code, ""))
        self.accepted_keys.append(code)
        return _empty("InjectRCKey") if self.empty_key_answers else _answer("InjectRCKey", "")

    async def _channel_list(self, body: str) -> str | None:
        view = re.search(r"ChannelListView>([^<]*)<", body)[1]
        start = int(re.search(r'startIndex="(\d+)"', body)[1])
        if self.hold and view != AV:
            await self.hold.wait()
        if not self.reachable or view in self.unanswered or f"{view}@{start}" in self.unanswered:
            return None
        channels = [] if view in self.falsely_empty else self.channels[view]
        return _answer("GetChannelList", f'<ResultItemFragment totalResults="{len(channels)}">' + "".join(
            f"<ResultItemReference locator={quoteattr(c['locator'])} shortInfo={quoteattr(c['name'])}"
            f" caption={quoteattr(c['number'])} mediaItemUuid={quoteattr(c['uuid'])}/>"
            for c in channels[start:start + self.page_size]
        ) + "</ResultItemFragment>")

    def count(self, action: str) -> int:
        return sum(1 for done, _ in self.requests if done == action)

    def zaps(self) -> list[str]:
        """The locators the TV was asked to switch to."""
        return [re.search(r"Locator>([^<]*)<", body)[1] for action, body in self.requests if action == "ZapToMedia"]

    def settings_written(self) -> list[tuple[str, str]]:
        """Name and value of the settings the TV was asked to change."""
        return [_setting(body) for action, body in self.requests if action == "SetSetting"]
