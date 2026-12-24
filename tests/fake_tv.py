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

from .test_channel_lists import AV, CHANNEL_LISTS, CHANNELS

HOST = "192.0.2.1"
HDMI = CHANNELS[AV][1]["locator"]


def _answer(action: str, body: str) -> str:
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<SOAP-ENV:Body><{action}Response><fcid>1</fcid>{body}</{action}Response>"
        "</SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


class FakeTV:
    """Answers SOAP actions; change its attributes to change what the TV does."""

    def __init__(self) -> None:
        self.reachable = True
        self.power = "tv"  # "idle": standby
        self.locator = ""
        self.mode = "tv"  # "drplus": a recording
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
        self.boot_checks = 0  # status checks it leaves unanswered after it was switched on
        self._booting = 0
        self.requests: list[tuple[str, str]] = []

    async def request(self, action: str, body: str, **_: Any) -> str | None:
        self.requests.append((action, body))
        if self._booting:
            self._booting -= action == "GetCurrentStatus"
            return None
        if not self.reachable or action in self.unanswered:
            return None
        if action in self.held:
            await self.held[action].wait()
        if action in self.falsely_empty:
            return _answer(action, "").replace("<fcid>1</fcid>", "")
        if action == "GetCurrentStatus":
            return _answer(action, f"<Power>{self.power}</Power>")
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
            self.locator = re.search(r"Locator>([^<]*)<", body)[1]
            self._switch_on()  # a channel switches it on from standby
            return _answer(action, "")
        if action == "InjectRCKey":
            return self._key(body)
        return _answer(action, self.bodies.get(action, "<Value>0</Value>"))

    def _switch_on(self) -> None:
        if self.power == "idle":
            self.power, self._booting = "tv", self.boot_checks

    def _key(self, body: str) -> str | None:
        """React to the discrete power keys; every other key is only answered."""
        if 'alphabet="l2700" value="22"' in body:
            self._switch_on()
        elif 'alphabet="l2700" value="25"' in body:
            if self.on_power_off == "unanswered":
                return None
            if self.on_power_off == "silent":
                self.reachable = False
            else:
                self.power = "idle"
        return _answer("InjectRCKey", "")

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
