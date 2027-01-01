# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""What the media player shows while the TV plays from its recorder: timeshift and recordings.

Verifies openspec/specs/playback.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

import pytest
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import callback

from custom_components.loewe import coordinator as coordinator_module
from custom_components.loewe.playback import PictureClock

from .browser import until
from .fake_tv import HDMI, FakeTV
from .test_channel_lists import SAT_ARTE, SAT_ERSTE, _background, _poll, _set_up
from .test_channel_selects import FAV_SAT_ID, _select, _state

PLAYER = "media_player.loewe_tv"
REMOTE = "remote.loewe_tv"
PROGRAMME = "sensor.loewe_tv_current_programme"
SERVICE = "sensor.loewe_tv_current_service"

MINUTE = 60
CONTROLS = (
    MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
)
# The requests of a poll that finds nothing new
POLL = ["GetCurrentStatus", "GetCurrentPlayback", "GetDeviceData", "GetVolume", "GetMute", "GetSettings"]
TATORT = "drplus://archive/1"

# Programmes on arte HD, as title and minutes from the beginning of the test. The first one
# has been on for 30 minutes and goes on for 60 (90 in all); the others last 25 minutes.
SCHEDULE = [("Festkonzert", -30, 60)] + [
    (f"Folge {number}", 35 + 25 * number, 60 + 25 * number) for number in range(1, 13)
]


class Evening:
    """A TV that shows arte HD on an evening with a schedule, and Home Assistant with it."""

    def __init__(self, hass, tv: FakeTV, clock) -> None:
        self.hass = hass
        self.tv = tv
        self.coordinator: Any = None
        self._clock = clock
        self.start = self.now
        self.schedule = SCHEDULE
        self.broadcast()

    @property
    def now(self) -> float:
        return coordinator_module.time.time()

    @property
    def attributes(self) -> dict[str, Any]:
        return self.hass.states.get(PLAYER).attributes

    @property
    def state(self) -> str:
        return _state(self.hass, PLAYER)

    @property
    def position(self) -> float:
        """The position in minutes, as a card works it out."""
        position = self.attributes["media_position"]
        if self.state == "playing":
            updated: datetime = self.attributes["media_position_updated_at"]
            position += self.now - updated.timestamp()
        return position / MINUTE

    def broadcast(self) -> None:
        """What the TV says about now and next, and its guide, which lacks programmes that are over."""
        start, now = int(self.start), self.now
        left = [
            (title, start + begin * MINUTE, start + end * MINUTE)
            for title, begin, end in self.schedule if start + end * MINUTE > now
        ]
        for action, programme in zip(("GetCurrentEvent", "GetNextEvent"), [*left, None, None]):
            self.tv.bodies[action] = programme and (
                f"<LiveEvent><Name>{programme[0]}</Name><ExtendedInfo>Text zu {programme[0]}</ExtendedInfo>"
                f"<Locator>{SAT_ARTE['locator']}</Locator>"
                f'<ScheduledTime startTime="{programme[1]}" duration="{programme[2] - programme[1]}"/></LiveEvent>'
            ) or "<Value/>"
        rows = "".join(
            f"<Row><V>{begin}</V><V>{title}</V><V>Text zu {title}</V><V>{begin}</V><V>{end}</V></Row>"
            for title, begin, end in left
        )
        self.tv.bodies["CreateIterator"] = f"<Rows>{rows}</Rows>"

    async def later(self, minutes: float = 0, *, seconds: float = 0) -> None:
        """Time passes, and Home Assistant polls the TV."""
        self._clock(minutes * MINUTE + seconds)
        self.broadcast()
        await _poll(self.hass, self.coordinator)

    def wait(self, *, seconds: float) -> None:
        """Time passes without a poll."""
        self._clock(seconds)

    async def key(self, *keys: str) -> None:
        """Recorder keys sent with Home Assistant's remote, as the card does on live TV."""
        for key in keys:
            await self._call("remote.send_command", REMOTE, command=key)

    async def player(self, action: str, **data: Any) -> None:
        await self._call(f"media_player.{action}", PLAYER, **data)

    async def play_recording(self, locator: str = TATORT) -> None:
        await self.player("play_media", media_content_type="episode", media_content_id=locator)

    async def _call(self, action: str, entity_id: str, **data: Any) -> None:
        await self.hass.services.async_call(
            *action.split("."), {"entity_id": entity_id, **data}, blocking=True
        )

    def sent(self) -> list[str]:
        """The actions of the requests that the TV got, except those for its timers."""
        return [action for action, _ in self.tv.requests if action != "GetTimerList"]

    # ---------- What is shown ----------

    def assert_live(self, title: str = "Festkonzert") -> None:
        self._assert_arte(title, "playing")
        assert self.attributes["timeshift"] is False
        assert "timeshift_delay" not in self.attributes

    def assert_timeshift(self, state: str, title: str = "Festkonzert", delay: int | None = 0) -> None:
        self._assert_arte(title, state)
        assert self.attributes["timeshift"] is True
        assert self.attributes.get("timeshift_delay") == delay

    def _assert_arte(self, title: str, state: str) -> None:
        shown = self.attributes
        assert (self.state, shown["media_title"], shown["media_channel"]) == (state, title, "arte HD")
        assert (shown["source"], shown["media_content_type"]) == ("TV", "channel")
        assert shown.get("programme_description") == (f"Text zu {title}" if title != "arte HD" else None)
        assert _state(self.hass, SERVICE) == "arte HD"
        assert _state(self.hass, FAV_SAT_ID) == "11. arte HD"

    def assert_recording(self, title: str = "Recording", *, channel: str | None = None, state: str = "playing") -> None:
        shown = self.attributes
        assert (self.state, shown["media_title"], shown.get("media_channel")) == (state, title, channel)
        assert (shown["source"], shown["media_content_type"]) == ("Recording", "episode")
        assert "timeshift" not in shown and "timeshift_delay" not in shown
        assert _state(self.hass, FAV_SAT_ID) == "unknown"

    def assert_no_position(self) -> None:
        assert not {"media_position", "media_duration", "media_position_updated_at"} & set(self.attributes)


@pytest.fixture
def before(hass, fake_tv, clock, aioclient_mock) -> Evening:
    """The evening before the TV is set up in Home Assistant."""
    aioclient_mock.get("https://api.tvmaze.com/search/shows", json=[])  # no artwork
    fake_tv.locator = SAT_ARTE["locator"]
    _timers(fake_tv)
    return Evening(hass, fake_tv, clock)


@pytest.fixture
async def evening(hass, before, loewe_entry) -> Evening:
    """arte HD shows "Festkonzert"; nothing is being recorded."""
    before.coordinator = await _set_up(hass, loewe_entry)
    await _background(hass)
    before.assert_live()
    return before


def _timers(tv: FakeTV, *recording: tuple[str, str]) -> None:
    """The timers that are recording now, as title and channel, and one for later."""
    now = int(coordinator_module.time.time())
    timers = [(title, channel, now - 600, 0x80) for title, channel in recording]
    tv.bodies["GetTimerList"] = "<ResultTimerListFragment>" + "".join(
        f"<ResultTimerList><EntryUuid>{title}</EntryUuid><EntryTitle>{title}</EntryTitle>"
        f"<SourceName>{channel}</SourceName><Start>{start}</Start><End>{start + 5400}</End>"
        f"<RecordingType>1</RecordingType><Attributes>{attributes}</Attributes></ResultTimerList>"
        for title, channel, start, attributes in [*timers, ("Später", "ZDF", now + 86400, 0)]
    ) + "</ResultTimerListFragment>"


def _archive(tv: FakeTV, *, resume: int | None = 0, minutes: int = 90) -> None:
    """The recorder has "Tatort"; `resume` is the minute at which the TV goes on with it."""
    position = "" if resume is None else f"<ResumePos>{resume * MINUTE * 1000}</ResumePos>"
    tv.bodies["GetDRPlusArchive"] = (
        f"<ResultItemDRPlusFragment><ResultItemDRPlus><Locator>{TATORT}</Locator><Title>Tatort</Title>"
        f"<ServiceName>Das Erste</ServiceName><StartTime>2026-12-27T20:15:00+01:00</StartTime>"
        f"<Duration>{minutes // 60:02}:{minutes % 60:02}:00.000</Duration>{position}"
        "</ResultItemDRPlus></ResultItemDRPlusFragment>"
    )


# ---------- Timeshift stays live TV ----------

async def test_live_tv_paused_and_played_on(evening):
    evening.tv.press("pause")
    await evening.later(seconds=10)
    evening.assert_timeshift("paused")
    assert _state(evening.hass, PROGRAMME) == "Festkonzert"
    assert evening.hass.states.get(PROGRAMME).attributes["channel"] == "arte HD"

    evening.tv.press("play")
    await evening.later(seconds=10)
    evening.assert_timeshift("playing")


async def test_back_to_live_tv_after_the_paused_programme(evening):
    evening.tv.press("pause")
    await evening.later(seconds=10)
    await evening.later(65)
    evening.assert_timeshift("paused", delay=65)
    evening.tv.press("stop")
    await evening.later(seconds=10)
    evening.assert_live("Folge 1")


async def test_another_channel_during_timeshift(evening):
    evening.tv.press("pause")
    await evening.later(seconds=10)
    evening.tv.bodies["GetCurrentEvent"] = (
        f"<LiveEvent><Name>Tagesschau</Name><Locator>{SAT_ERSTE['locator']}</Locator></LiveEvent>"
    )
    evening.tv.bodies["GetNextEvent"] = "<Value/>"
    await _select(evening.hass, FAV_SAT_ID, "1. Das Erste HD")
    await _poll(evening.hass, evening.coordinator)
    shown = evening.attributes
    assert (shown["media_channel"], shown["media_title"]) == ("Das Erste HD", "Tagesschau")
    assert (evening.state, shown["timeshift"]) == ("playing", False)


async def test_channel_changed_while_the_tv_still_reports_timeshift(evening):
    """The TV needs a moment to change; the poll right after must not take it for timeshift."""
    evening.tv.press("pause")
    await evening.later(seconds=10)
    go_live, evening.tv.go_live = evening.tv.go_live, lambda locator=None: None
    await _select(evening.hass, FAV_SAT_ID, "1. Das Erste HD")
    await _poll(evening.hass, evening.coordinator)
    assert evening.attributes["media_channel"] == "Das Erste HD"
    assert evening.attributes["timeshift"] is False

    go_live(SAT_ERSTE["locator"])
    await evening.later(seconds=10)
    assert evening.attributes["media_channel"] == "Das Erste HD"
    assert evening.attributes["timeshift"] is False


async def test_channel_changed_and_paused_within_one_poll(evening):
    evening.tv.press("pause")
    await evening.later(20)
    await _select(evening.hass, FAV_SAT_ID, "1. Das Erste HD")
    await evening.key("pause")
    await evening.later(seconds=20)
    assert evening.attributes["media_channel"] == "Das Erste HD"
    assert (evening.state, evening.attributes["timeshift_delay"]) == ("paused", 0)


async def test_channel_changed_and_paused_before_any_poll(evening, monkeypatch):
    """The programme of the channel before must not stay with the new one."""
    async def no_refresh() -> None:
        """A requested update comes up to 10 seconds later if there has just been one."""

    monkeypatch.setattr(evening.coordinator, "async_request_refresh", no_refresh)
    evening.tv.unanswered.add("CreateIterator")
    await _select(evening.hass, FAV_SAT_ID, "1. Das Erste HD")
    await evening.key("pause")
    await evening.later(seconds=1)
    shown = evening.attributes
    assert (shown["media_channel"], shown["media_title"]) == ("Das Erste HD", "Das Erste HD")
    assert (evening.state, shown["timeshift"]) == ("paused", True)


# ---------- The TV reports a change late ----------

async def test_state_is_read_again_after_a_recorder_key(evening, monkeypatch):
    """The TV goes on reporting live TV for a moment; the next poll is not waited for."""
    monkeypatch.setattr(coordinator_module, "KEY_CHECK_DELAY", 0.5)
    evening.tv.reports_timeshift_late = True
    await evening.key("pause")
    await evening.later(seconds=1)  # the card asks soon after the key
    evening.assert_live()
    evening.tv.settle()
    await until(lambda: evening.state == "paused")
    evening.assert_timeshift("paused")


async def test_several_recorder_keys_are_checked_once(evening, monkeypatch):
    monkeypatch.setattr(coordinator_module, "KEY_CHECK_DELAY", 0.2)
    polls = evening.tv.count("GetCurrentPlayback")
    await evening.key("pause", "pause", "fast_forward")
    await until(lambda: evening.tv.count("GetCurrentPlayback") > polls)
    await asyncio.sleep(0.4)
    assert evening.tv.count("GetCurrentPlayback") == polls + 1


async def test_no_check_after_the_integration_was_unloaded(evening, loewe_entry, monkeypatch):
    monkeypatch.setattr(coordinator_module, "KEY_CHECK_DELAY", 0.1)
    await evening.key("pause")
    await evening.hass.config_entries.async_unload(loewe_entry.entry_id)
    polls = evening.tv.count("GetCurrentStatus")
    await asyncio.sleep(0.3)
    assert evening.tv.count("GetCurrentStatus") == polls


# ---------- Telling timeshift from a recording ----------

async def test_finished_recording_started_on_the_tv(evening):
    evening.tv.start_recording()
    await evening.later(seconds=10)
    evening.assert_recording()
    evening.assert_no_position()
    evening.tv.go_live()
    await evening.later(seconds=10)
    evening.assert_live()


async def test_recording_started_during_timeshift(evening):
    evening.tv.press("pause")
    await evening.later(5)
    evening.tv.start_recording()
    await evening.later(seconds=10)
    evening.assert_recording()
    evening.assert_no_position()


@pytest.mark.parametrize("locator", ["", "[DR+ URI]"])
async def test_tv_without_the_two_fields(evening, locator):
    """It behaves as before: everything from the recorder is a recording."""
    evening.tv.reports_player = False
    await evening.later(seconds=10)
    evening.assert_live()
    evening.tv.mode, evening.tv.locator = "drplus", locator
    await evening.later(seconds=10)
    evening.assert_recording()

    await evening.player("media_pause")
    evening.assert_recording(state="paused")
    await evening.later(seconds=10)
    evening.assert_recording(state="paused")
    await evening.player("media_play")
    await evening.later(seconds=10)
    evening.assert_recording()


async def _poll_with_change(evening: Evening, key: str) -> None:
    """The TV gets a key after it was asked for its status, before it is asked what it plays."""
    held = evening.tv.held["GetCurrentPlayback"] = asyncio.Event()
    asked = evening.tv.count("GetCurrentPlayback")
    poll = evening.hass.async_create_task(evening.later(seconds=10))
    while evening.tv.count("GetCurrentPlayback") == asked:
        await asyncio.sleep(0)
    evening.tv.press(key)
    held.set()
    await poll
    del evening.tv.held["GetCurrentPlayback"]


async def test_timeshift_starts_during_a_poll(evening):
    evening.tv.requests.clear()
    await _poll_with_change(evening, "pause")
    evening.assert_timeshift("paused")
    assert evening.tv.count("GetCurrentStatus") == 2


async def test_timeshift_starts_during_a_poll_and_the_tv_does_not_say_so(evening):
    """The second question stays without an answer: nothing changes until the next poll."""
    request = evening.tv.request

    async def second_unanswered(action, body, **kwargs):
        answer = await request(action, body, **kwargs)
        return None if action == "GetCurrentStatus" and evening.tv.count(action) == 2 else answer

    evening.tv.requests.clear()
    evening.tv.request = second_unanswered
    await _poll_with_change(evening, "pause")
    evening.assert_live()
    await evening.later(seconds=10)
    evening.assert_timeshift("paused")


async def test_timeshift_ends_during_a_poll(evening):
    evening.tv.press("pause")
    await evening.later(seconds=10)
    evening.tv.requests.clear()
    await _poll_with_change(evening, "stop")
    evening.assert_live()
    assert evening.tv.count("GetCurrentStatus") == 1


async def test_a_normal_poll_sends_no_more_requests(evening):
    async def requests() -> list[str]:
        evening.tv.requests.clear()
        await evening.later(seconds=10)
        return evening.sent()

    assert await requests() == POLL
    evening.tv.press("pause")
    assert await requests() == [*POLL, "CreateIterator"]  # the guide, once
    assert await requests() == POLL
    evening.tv.press("play")
    assert await requests() == POLL
    evening.tv.start_recording()
    assert await requests() == POLL


# ---------- A recording that is still being made is a recording ----------

async def test_recording_in_progress_started_from_home_assistant(evening):
    _archive(evening.tv)
    _timers(evening.tv, ("Tatort", "Das Erste"))
    evening.tv.recordings_in_progress.add(TATORT)
    await evening.play_recording()
    evening.assert_recording("Tatort", channel="Das Erste")
    evening.assert_no_position()
    for _ in range(2):
        await evening.later(seconds=10)
        evening.assert_recording("Tatort", channel="Das Erste")
        evening.assert_no_position()


async def test_recording_in_progress_started_on_the_tv(evening):
    _timers(evening.tv, ("Tatort", "Das Erste"))
    evening.tv.start_recording(in_progress=True)
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste")
    evening.assert_no_position()

    evening.tv.press("pause")
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste", state="paused")
    evening.tv.press("play")
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste")

    evening.tv.go_live()
    await evening.later(seconds=10)
    evening.assert_live()


async def test_two_recordings_at_the_same_time(evening):
    _timers(evening.tv, ("Tatort", "Das Erste"), ("Karambolage", "arte HD"))
    evening.tv.start_recording(in_progress=True)
    await evening.later(seconds=10)
    evening.assert_recording()


@pytest.mark.parametrize("with_home_assistant", [True, False])
async def test_live_tv_paused_while_the_tv_records(evening, with_home_assistant):
    _timers(evening.tv, ("Tatort", "Das Erste"))
    if with_home_assistant:
        await evening.key("pause")
    else:
        evening.tv.press("pause")
    await evening.later(seconds=10)
    evening.assert_timeshift("paused")
    await evening.key("play")
    await evening.later(seconds=10)
    evening.assert_timeshift("playing")


async def test_paused_only_briefly_while_the_tv_records(evening):
    _timers(evening.tv, ("Tatort", "Das Erste"))
    await evening.key("pause", "play")
    await evening.later(seconds=10)
    evening.assert_timeshift("playing")


async def test_paused_briefly_just_before_a_poll_that_still_reads_live_tv(evening):
    """The TV reports a key up to about 3 seconds later; the next poll must still know of it."""
    _timers(evening.tv, ("Tatort", "Das Erste"))
    press, evening.tv.press = evening.tv.press, lambda key: None
    await evening.key("pause", "play")
    await evening.later(seconds=1)
    evening.assert_live()
    press("play")
    await evening.later(seconds=10)
    evening.assert_timeshift("playing")


async def test_home_assistant_started_while_a_recording_in_progress_plays(hass, before, loewe_entry):
    _timers(before.tv, ("Tatort", "Das Erste"))
    before.tv.start_recording(in_progress=True)
    before.coordinator = await _set_up(hass, loewe_entry)
    before.assert_recording("Tatort", channel="Das Erste")


async def test_timers_are_read_once_more_at_the_beginning_only(evening):
    _timers(evening.tv, ("Tatort", "Das Erste"))
    evening.tv.start_recording(in_progress=True)
    counts = []
    for _ in range(3):
        before = evening.tv.count("GetTimerList")
        await evening.later(seconds=10)
        counts.append(evening.tv.count("GetTimerList") - before)
    assert counts == [1, 0, 0]


# ---------- Paused as the TV reports it ----------

@pytest.mark.parametrize("recording", [True, False])
async def test_paused_with_the_tvs_remote(evening, recording):
    if recording:
        evening.tv.start_recording()
        await evening.later(seconds=10)
    evening.tv.press("pause")
    await evening.later(seconds=10)
    assert evening.state == "paused"
    evening.tv.press("play")
    await evening.later(seconds=10)
    assert evening.state == "playing"


async def test_pause_pressed_twice(evening):
    await evening.key("pause")
    await evening.later(seconds=8)
    assert evening.state == "paused"
    await evening.key("pause")
    await evening.later(seconds=2)
    assert evening.state == "playing"


async def test_earlier_poll_does_not_undo_the_pause(evening):
    _archive(evening.tv)
    await evening.play_recording()
    await evening.later(seconds=10)

    held = evening.tv.held["GetCurrentPlayback"] = asyncio.Event()
    asked = evening.tv.count("GetCurrentPlayback")
    poll = evening.hass.async_create_task(evening.later(seconds=10))
    while evening.tv.count("GetCurrentPlayback") == asked:
        await asyncio.sleep(0)
    await evening.player("media_pause")
    assert evening.state == "paused"
    held.set()
    await poll
    assert evening.state == "paused"
    await evening.later(seconds=10)
    assert evening.state == "paused"


# ---------- A recording keeps its title while paused ----------

async def test_recording_keeps_its_title_while_paused(evening):
    _archive(evening.tv)
    await evening.play_recording()
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste")
    await evening.player("media_pause")
    evening.assert_recording("Tatort", channel="Das Erste", state="paused")
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste", state="paused")


async def test_recording_that_the_tv_starts_slowly(evening):
    """It still shows the channel for a moment."""
    _archive(evening.tv)
    start, evening.tv.start_recording = evening.tv.start_recording, lambda in_progress: None
    await evening.play_recording()
    evening.assert_recording("Tatort", channel="Das Erste")
    start()
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste")


async def test_recording_that_does_not_start(evening):
    _archive(evening.tv)
    evening.tv.start_recording = lambda in_progress: None
    await evening.play_recording()
    await evening.later(seconds=10)
    evening.assert_live()


# ---------- The delay is worked out from the pauses ----------

@pytest.mark.parametrize("with_home_assistant", [True, False])
async def test_two_pauses(evening, with_home_assistant):
    async def press(key: str) -> None:
        if with_home_assistant:
            await evening.key(key)
        else:
            evening.tv.press(key)
        await evening.later()

    await press("pause")
    evening.assert_timeshift("paused", delay=0)
    await evening.later(2)
    evening.assert_timeshift("paused", delay=2)
    await evening.later(3)
    await press("play")
    evening.assert_timeshift("playing", delay=5)
    await evening.later(10)
    evening.assert_timeshift("playing", delay=5)
    await press("pause")
    await evening.later(3)
    evening.assert_timeshift("paused", delay=8)


async def test_delay_counts_from_the_key_not_from_the_poll(evening):
    await evening.key("pause")
    evening.wait(seconds=55)
    await evening.later(seconds=6)
    evening.assert_timeshift("paused", delay=1)
    evening.wait(seconds=58)
    await evening.key("play")
    await evening.later(seconds=9)
    evening.assert_timeshift("playing", delay=1)


async def test_paused_and_played_on_between_two_polls(evening):
    await evening.key("pause")
    evening.wait(seconds=61)
    await evening.key("play")
    await evening.later(seconds=30)
    evening.assert_timeshift("playing", delay=1)


async def test_key_that_the_tv_reports_late(evening):
    """The poll right after the key still reads `play`; the delay counts from the key all the same."""
    await evening.key("pause")
    evening.tv.speed = "play"
    await evening.later(seconds=1)
    evening.tv.speed = "pause"
    await evening.later(seconds=60)
    evening.assert_timeshift("paused", delay=1)


async def test_live_and_paused_again_between_two_polls(evening):
    await evening.key("pause")
    await evening.later(20)
    evening.assert_timeshift("paused", delay=20)
    await evening.key("stop")
    evening.wait(seconds=5)
    await evening.key("pause")
    await evening.later(seconds=5)
    evening.assert_timeshift("paused", delay=0)


# Keys sent to a Loewe Connect 32, at the same distance, and by how much the picture moved on
# beyond the time it played; "." is a break of 8 s
@pytest.mark.parametrize(("keys", "distance", "measured"), [
    ("f", 2, 122), ("ff", 1, 243), ("fff", 2, 369), ("ffff", 1, 599), ("ffff", 6.5, 612), ("fffff", 1, 844),
    ("fffffff", 1.5, 1555), ("ffffffff", 1.5, 2036), ("fff.f", 1, 489), ("fff.b", 1, 249),
    ("ffbb", 1, 122), ("ffffbbb", 1.5, 236), ("ffffffbbbbb", 1.5, 231), ("fffbf", 1.5, 327), ("fbfbf", 1.5, 80),
])
def test_jumps_as_measured(keys, distance, measured):
    clock, now = PictureClock(at=1000, moment=0, length=2178), 1003.0
    for key in keys:
        if key == ".":
            now += 8
            continue
        clock.follow_keys([(now, "fast_forward" if key == "f" else "rewind")])
        now += distance
    assert clock.moment_at(now) - (now - 1000) == pytest.approx(measured, abs=13)


@pytest.mark.parametrize(("key", "delay"), [("fast_forward", 8), ("rewind", 12)])
async def test_jump_during_timeshift(evening, key, delay):
    await evening.later(20)
    await evening.key("pause")
    await evening.later(10)
    await evening.key("play")
    await evening.later(5)
    assert evening.position == pytest.approx(55, abs=0.05)
    await evening.key(key)
    await evening.later(seconds=10)
    evening.assert_timeshift("playing", delay=delay)
    assert evening.position == pytest.approx(65 - delay, abs=0.2)
    await evening.key("pause")
    await evening.later(5)
    evening.assert_timeshift("paused", delay=delay + 5)


async def test_jumps_end_at_live_tv_and_where_timeshift_began(evening):
    await evening.later(20)
    await evening.key("pause")
    await evening.later(3)
    await evening.key("play")
    await evening.later(1)
    await evening.key("rewind", "rewind")
    await evening.later()
    evening.assert_timeshift("playing", delay=4)
    assert evening.position == pytest.approx(50, abs=0.05)
    await evening.key("fast_forward", "fast_forward", "fast_forward", "fast_forward")
    await evening.later()
    evening.assert_timeshift("playing", delay=0)


async def test_jump_into_the_next_programme(evening):
    await evening.later(50)
    await evening.key("pause")
    await evening.later(20)
    await evening.key("play")
    await evening.later(9)
    evening.assert_timeshift("playing", delay=20)
    await evening.key("fast_forward")
    await evening.later(seconds=10)
    evening.assert_timeshift("playing", "Folge 1", delay=18)


@pytest.mark.parametrize("key", ["rewind", "fast_forward"])
async def test_slow_motion_counts_as_paused(evening, key):
    """The same keys during a pause: the picture moves on slowly, until play is pressed."""
    await evening.key("pause")
    await evening.later(5)
    await evening.key(key)
    await evening.later(seconds=10)
    evening.assert_timeshift("paused", delay=5)
    assert evening.position == pytest.approx(30, abs=0.05)
    await evening.key("play")
    await evening.later(5)
    evening.assert_timeshift("playing", delay=5)


async def test_pause_during_slow_motion_is_sent(evening):
    await evening.key("pause", "fast_forward")
    await evening.later(seconds=10)
    evening.tv.accepted_keys.clear()
    await evening.player("media_pause")
    assert len(evening.tv.accepted_keys) == 1
    assert evening.state == "paused"


async def test_delay_not_known_after_a_key_was_held(evening):
    """Held, the key winds; the TV does not say how fast."""
    await evening.key("pause")
    await evening.later(5)
    await evening.key("play")
    await evening._call("remote.send_command", REMOTE, command="fast_forward", hold_secs=1)
    await evening.later(seconds=10)
    evening.assert_timeshift("playing", delay=None)
    evening.assert_no_position()
    await evening.key("fast_forward", "pause")
    await evening.later(5)
    evening.assert_timeshift("paused", delay=None)

    await evening.key("stop")
    await evening.later(seconds=10)
    evening.assert_live()
    await evening.key("pause")
    await evening.later(3)
    evening.assert_timeshift("paused", delay=3)


async def test_delay_not_known_after_winding_seen_by_a_poll(evening):
    evening.tv.press("pause")
    await evening.later(5)
    evening.tv.speed = "forw_fast_medium"
    await evening.later(seconds=10)
    evening.assert_timeshift("playing", delay=None)
    evening.tv.press("play")
    await evening.later(seconds=10)
    evening.assert_timeshift("playing", delay=None)
    evening.assert_no_position()


# ---------- Channel not known during timeshift ----------

async def test_home_assistant_started_during_timeshift(hass, before, loewe_entry):
    before.tv.press("pause")
    before.coordinator = await _set_up(hass, loewe_entry)
    for _ in range(2):
        shown = before.attributes
        assert (before.state, shown["media_title"], shown["source"]) == ("paused", "TV", "TV")
        assert shown.get("media_channel") is None
        assert (shown["media_content_type"], shown["timeshift"]) == ("channel", True)
        assert "timeshift_delay" not in shown
        before.assert_no_position()
        assert _state(hass, SERVICE) == "TV"
        assert _state(hass, FAV_SAT_ID) == "unknown"
        await before.later(5)

    before.tv.press("stop")
    await before.later(seconds=10)
    before.assert_live()


async def test_changed_from_an_input_within_one_poll(evening):
    evening.tv.locator = HDMI
    await evening.later(seconds=10)
    assert evening.attributes["source"] == "Apple TV"
    assert "timeshift" not in evening.attributes

    evening.tv.locator = SAT_ERSTE["locator"]
    evening.tv.press("pause")
    await evening.later(seconds=10)
    shown = evening.attributes
    assert (evening.state, shown["media_title"], shown["source"]) == ("paused", "TV", "TV")
    assert shown.get("media_channel") is None and "source_port" not in shown
    assert _state(evening.hass, SERVICE) == "TV"


async def test_network_drop_during_timeshift(evening):
    """The channel is forgotten while the TV does not answer, and with it the delay."""
    evening.tv.press("pause")
    await evening.later(5)
    evening.tv.reachable = False
    await evening.later(1)
    assert evening.state == "off"
    assert evening.attributes.get("source") != "Recording"
    assert "timeshift" not in evening.attributes
    evening.tv.reachable = True
    await evening.later(1)
    assert (evening.state, evening.attributes["media_title"]) == ("paused", "TV")
    assert "timeshift_delay" not in evening.attributes


# ---------- Timeshift can be recognised ----------

async def test_automation_on_the_attribute(evening):
    seen = []

    @callback
    def changed(event) -> None:
        if event.data["entity_id"] == PLAYER:
            value = event.data["new_state"].attributes.get("timeshift")
            if not seen or seen[-1] != value:
                seen.append(value)

    evening.hass.bus.async_listen("state_changed", changed)
    for key in ("pause", "play", "stop"):
        evening.tv.press(key)
        await evening.later(seconds=10)
    assert seen == [True, False]


async def test_no_timeshift_attribute_while_off(evening):
    evening.tv.press("pause")
    await evening.later(5)
    await evening.player("turn_off")
    assert evening.state == "off"
    assert "timeshift" not in evening.attributes and "timeshift_delay" not in evening.attributes


# ---------- The programme follows the picture ----------

async def test_still_paused_when_the_programme_on_air_ends(evening):
    await evening.later(55)
    await evening.key("pause")
    await evening.later(10)
    evening.assert_timeshift("paused", delay=10)


async def test_delayed_picture_reaches_the_next_programme(evening):
    await evening.later(30)
    await evening.key("pause")
    await evening.later(5)
    await evening.key("play")
    await evening.later(26)
    evening.assert_timeshift("playing", delay=5)
    await evening.later(5)
    evening.assert_timeshift("playing", "Folge 1", delay=5)
    assert evening.attributes["next_programme"] == "Folge 2"
    assert evening.attributes["media_duration"] == 25 * MINUTE
    assert evening.position == pytest.approx(1, abs=0.05)


async def test_several_programmes_later(evening):
    """The TV has dropped the programmes from its guide; it is read once per timeshift."""
    await evening.later(50)
    evening.tv.requests.clear()
    await evening.key("pause")
    await evening.later()
    await evening.later(120)
    evening.assert_timeshift("paused", delay=120)
    await evening.key("play")
    for title in ("Folge 1", "Folge 2", "Folge 3", "Folge 4"):
        await evening.later(25)
        evening.assert_timeshift("playing", title, delay=120)
    assert evening.tv.count("CreateIterator") == 1
    assert evening.tv.count("GetCurrentEvent") == 0

    await evening.key("stop")
    await evening.later(seconds=10)
    assert evening.attributes["media_title"] == "Folge 9"  # 270 minutes after the start


async def test_programme_is_kept_while_the_delay_is_not_known(evening):
    await evening.later(50)
    await evening.key("pause", "play")
    evening.tv.speed = "forw_fast_medium"
    await evening.later(20)
    evening.assert_timeshift("playing", delay=None)
    await evening.key("stop")
    await evening.later(seconds=10)
    evening.assert_live("Folge 1")


async def test_no_programme_information(evening):
    """The TV does not send its guide: after the next programme there is only the channel's name."""
    evening.tv.unanswered.add("CreateIterator")
    await evening.key("pause")
    await evening.later(1)
    await evening.key("play")
    await evening.later(62)
    evening.assert_timeshift("playing", "Folge 1", delay=1)
    await evening.later(25)
    evening.assert_timeshift("playing", "arte HD", delay=1)
    evening.assert_no_position()


# ---------- Position of what is on the screen ----------

async def test_position_during_timeshift(evening):
    await evening.later()
    assert evening.attributes["media_duration"] == 90 * MINUTE
    await evening.key("pause")
    for _ in range(3):
        await evening.later(3)
        assert evening.attributes["media_duration"] == 90 * MINUTE
        assert evening.position == pytest.approx(30, abs=0.05)
    await evening.later(1)
    await evening.key("play")
    await evening.later()
    assert evening.position == pytest.approx(30, abs=0.05)
    await evening.later(20)
    assert evening.position == pytest.approx(50, abs=0.05)


async def test_a_pause_writes_one_state_per_minute(evening):
    await evening.key("pause")
    await evening.later()
    written = []

    @callback
    def changed(event) -> None:
        if event.data["entity_id"] == PLAYER:
            written.append(event.data["new_state"])

    evening.hass.bus.async_listen("state_changed", changed)
    for _ in range(30):
        await evening.later(seconds=10)
    evening.assert_timeshift("paused", delay=5)
    assert len(written) == 5


async def test_position_of_a_recording(evening):
    """One that was never played, or was played to the end."""
    _archive(evening.tv)
    await evening.play_recording()
    await evening.later(10)
    assert evening.attributes["media_duration"] == 90 * MINUTE
    assert evening.position == pytest.approx(10, abs=0.05)
    await evening.later(10)
    await evening.player("media_pause")
    await evening.later(10)
    assert evening.position == pytest.approx(20, abs=0.05)
    await evening.player("media_play")
    await evening.later(5)
    assert evening.position == pytest.approx(25, abs=0.05)


@pytest.mark.parametrize(("action", "position"), [("media_next_track", 12), ("media_previous_track", 8)])
async def test_jump_in_a_recording(evening, action, position):
    _archive(evening.tv)
    await evening.play_recording()
    await evening.later(10)
    await evening.player(action)
    assert evening.position == pytest.approx(position, abs=0.05)
    await evening.later(seconds=30)
    evening.assert_recording("Tatort", channel="Das Erste")
    assert evening.position == pytest.approx(position + 0.5, abs=0.05)


@pytest.mark.parametrize("resume", [None, 20, 90])
async def test_no_position_without_a_usable_start(evening, resume):
    _archive(evening.tv, resume=resume)
    await evening.play_recording()
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste")
    evening.assert_no_position()


async def test_tv_slow_to_list_its_recordings(evening, monkeypatch):
    monkeypatch.setattr(coordinator_module, "ARCHIVE_TIMEOUT", 0.05)
    evening.tv.held["GetDRPlusArchive"] = asyncio.Event()
    await evening.play_recording()
    assert evening.tv.zaps() == [TATORT]
    await evening.later(seconds=10)
    evening.assert_recording()
    evening.assert_no_position()


async def test_no_position_for_a_tv_that_does_not_report_a_pause(evening):
    evening.tv.reports_player = False
    _archive(evening.tv)
    await evening.play_recording()
    await evening.later(seconds=10)
    evening.assert_recording("Tatort", channel="Das Erste")
    evening.assert_no_position()


# ---------- Playback controls ----------

async def test_controls_follow_what_is_shown(evening):
    def offered() -> int:
        return evening.attributes["supported_features"] & CONTROLS

    assert offered() == 0
    evening.tv.press("pause")
    await evening.later(seconds=10)
    assert offered() == CONTROLS
    evening.tv.press("stop")
    await evening.later(seconds=10)
    assert offered() == 0
    evening.tv.start_recording()
    await evening.later(seconds=10)
    assert offered() == CONTROLS
    evening.tv.go_live(HDMI)
    await evening.later(seconds=10)
    assert offered() == 0


async def test_stop_during_timeshift(evening):
    evening.tv.press("pause")
    await evening.later(5)
    await evening.player("media_stop")
    assert evening.tv.accepted_keys == ["54"]
    await evening.later(seconds=10)
    evening.assert_live()


@pytest.mark.parametrize("paused_by", ["media player", "TV's remote", "Home Assistant's remote"])
async def test_pause_while_already_paused(evening, paused_by):
    _archive(evening.tv)
    await evening.play_recording()
    await evening.later(seconds=10)
    if paused_by == "media player":
        await evening.player("media_pause")
    elif paused_by == "TV's remote":
        evening.tv.press("pause")
        await evening.later(seconds=10)
    else:
        await evening.key("pause")  # no poll has seen it yet
    sent = len(evening.tv.accepted_keys)
    await evening.player("media_pause")
    assert len(evening.tv.accepted_keys) == sent
    assert (evening.state, evening.tv.speed) == ("paused", "pause")


# ---------- A recording made during timeshift is of the programme on air ----------

async def test_recording_the_current_programme_when_the_paused_one_is_over(evening):
    await evening.key("pause")
    await evening.later(70)
    evening.assert_timeshift("paused", delay=70)
    evening.tv.bodies["ProgramTimer"] = "<Result>0</Result>"
    now = evening.now
    await evening.hass.services.async_call(
        "loewe", "record", {"entity_id": PLAYER, "programme": "current"}, blocking=True
    )
    [body] = [body for action, body in evening.tv.requests if action == "ProgramTimer"]
    start, duration = (int(body.split(f'{name}="')[1].split('"')[0]) for name in ("starttime", "duration"))
    assert start == pytest.approx(now, abs=2)
    assert start + duration == int(evening.start) + 85 * MINUTE  # the end of "Folge 1"
