# Modified in 2026 by quasipapa (fork of gadgetbazza/hass-loewetv-remoteapi): media browser per channel list, logos and programme pictures, pictures from the image cache, volume through an HDMI-CEC amplifier, power-on over WLAN, recording thumbnails behind a reverse proxy, channel logos for the selects.
# Licensed under the Apache License 2.0; see LICENSE.
"""Media Player platform for Loewe TV."""

from __future__ import annotations
import asyncio
import hashlib
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import aiohttp

from homeassistant.components.media_player import (
    BrowseError,
    BrowseMedia,
    MediaClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import LOEWE_HDR_CODES, LOEWE_RC_CODES, RC_ALPHABET_HDR
from .coordinator import LoeweConfigEntry, LoeweTVCoordinator
from .parsers import channel_title

_LOGGER = logging.getLogger(__name__)

# Media browser folders, in display order (favourites first)
BROWSE_FAVOURITES = "favourites"
BROWSE_ALL_CHANNELS = "all_channels"
BROWSE_INPUTS = "inputs"
BROWSE_GUIDE = "guide"
BROWSE_RECORDINGS = "recordings"
BROWSE_FOLDERS = {
    BROWSE_FAVOURITES: "Favourites",
    BROWSE_ALL_CHANNELS: "All channels",
    BROWSE_INPUTS: "Inputs",
    BROWSE_GUIDE: "Guide",
    BROWSE_RECORDINGS: "Recordings",
}
# Recordings are played by their archive locator
RECORDING_LOCATOR = "drplus://"

# Media IDs below the Guide folder: guide/<channel key>[/<YYYY-MM-DD>[/<start>]],
# and the "Record" items, played to programme a recording:
# record/<channel key>/<start>/<end>
GUIDE_PREFIX = f"{BROWSE_GUIDE}/"
# One of the guide's channel lists, on a TV with several (e.g. DVB-T and satellite)
GUIDE_LIST_PREFIX = "guide_list/"
RECORD_PREFIX = "record/"
MEDIA_TYPE_RECORD = "loewe_record"
# Media type in the image proxy URLs of guide programmes
MEDIA_TYPE_PROGRAMME = "loewe_programme"
# Channel logos fitted to the browser's tiles go through the image proxy as logo/<channel key>
LOGO_PREFIX = "logo/"
MEDIA_TYPE_LOGO = "loewe_logo"
# Recording thumbnails go through the image proxy as recording/<key>, not by locator: some
# reverse proxies merge the double slash of "drplus://" in a path
RECORDING_PREFIX = "recording/"

BASE_FEATURES = (
    MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.SELECT_SOURCE
    | MediaPlayerEntityFeature.BROWSE_MEDIA
    | MediaPlayerEntityFeature.PLAY_MEDIA
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
)
# While a recording plays. HA has no fast-forward/rewind actions, so next and
# previous track send the recorder's FF and REW keys
RECORDING_FEATURES = (
    MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
)


async def async_setup_entry(
    hass: HomeAssistant, entry: LoeweConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Loewe TV media player from a config entry."""
    async_add_entities([LoeweTVMediaPlayer(entry.runtime_data, entry)])


class LoeweTVMediaPlayer(CoordinatorEntity[LoeweTVCoordinator], MediaPlayerEntity):
    """Representation of Loewe TV as a Media Player."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = None  # the entity takes the device's name

    def __init__(self, coordinator: LoeweTVCoordinator, entry: LoeweConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_media"
        self._attr_device_info = coordinator.device_info
        # Recording locator -> thumbnail URL (the programme artwork, else the TV's), from the last Recordings listing
        self._recording_images: dict[str, str] = {}
        self._recording_titles: dict[str, str] = {}
        self._recording_channels: dict[str, str] = {}
        # Key in a thumbnail's image proxy URL -> recording locator
        self._recording_locators: dict[str, str] = {}
        # Recordings whose TV thumbnail exists: the TV makes one on first playback, and keeps it
        self._tv_thumbnails: set[str] = set()
        # The amplifier media player followed for volume, and how to stop following it
        self._tracked_amplifier: str | None = None
        self._untrack_amplifier: CALLBACK_TYPE | None = None

    # ---------- Amplifier ----------
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._track_amplifier()
        self.async_on_remove(self._stop_tracking_amplifier)
        # The channel selects show the logos through this entity's image proxy
        self.coordinator.logo_thumbnail = self._logo_thumbnail
        self.async_on_remove(self._withdraw_logo_thumbnail)

    @callback
    def _withdraw_logo_thumbnail(self) -> None:
        self.coordinator.logo_thumbnail = None

    @callback
    def _handle_coordinator_update(self) -> None:
        self._track_amplifier()  # the chosen amplifier may have changed in the options
        super()._handle_coordinator_update()

    @callback
    def _track_amplifier(self) -> None:
        """Follow the chosen amplifier media player's state: its volume, mute, and being usable."""
        entity_id = self.coordinator.amplifier_entity
        if entity_id == self._tracked_amplifier:
            return
        self._stop_tracking_amplifier()
        self._tracked_amplifier = entity_id
        if entity_id:
            self._untrack_amplifier = async_track_state_change_event(
                self.hass, entity_id, self._async_amplifier_changed
            )

    @callback
    def _stop_tracking_amplifier(self) -> None:
        if self._untrack_amplifier:
            self._untrack_amplifier()
        self._untrack_amplifier = self._tracked_amplifier = None

    @callback
    def _async_amplifier_changed(self, event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @property
    def _amplifier_level(self) -> tuple[bool, float | None]:
        """(True, level) of the amplifier media player while the slider goes to it, else (False, None)."""
        if (entity_id := self.coordinator.volume_entity) is None:
            return False, None
        state = self.coordinator.hass.states.get(entity_id)
        return True, state.attributes.get("volume_level") if state else None

    # ---------- State ----------
    @property
    def _recording(self) -> bool:
        """True while the TV is on and playing a DR+ recording."""
        device = (self.coordinator.data or {}).get("device", {})
        return (
            device.get("ha_state") == MediaPlayerState.ON
            and self.coordinator.playback_mode == "drplus"
        )

    @property
    def state(self) -> str:
        """ON/OFF from the TV; PLAYING while it is on a TV channel or a recording.

        The TV doesn't report a paused recording, so PAUSED is what HA last sent.
        """
        device = (self.coordinator.data or {}).get("device", {})
        state = device.get("ha_state", STATE_UNKNOWN)
        if state == MediaPlayerState.ON and self._channel:
            return MediaPlayerState.PLAYING
        if self._recording:
            return MediaPlayerState.PAUSED if self.coordinator.recording_paused else MediaPlayerState.PLAYING
        return state

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        """Transport controls only while a recording plays; the slider only where it can go.

        With the TV playing through an amplifier, its volume keys reach the
        amplifier over HDMI-CEC but SetVolume doesn't: the slider needs the
        amplifier's own media player.
        """
        features = BASE_FEATURES
        if not self.coordinator.sound_output or self.coordinator.volume_entity:
            features |= MediaPlayerEntityFeature.VOLUME_SET
        return features | RECORDING_FEATURES if self._recording else features

    @property
    def volume_level(self) -> float | None:
        from_amplifier, level = self._amplifier_level
        if from_amplifier:
            return level
        device = (self.coordinator.data or {}).get("device", {})
        if (volume := device.get("volume")) is not None:
            level = volume / 1_000_000
            return max(0.0, min(level, 1.0))  # clamp to [0,1]
        return None

    @property
    def volume_step(self) -> float:
        """Override HA default step (0.1 → too big) to 0.01 (1%)."""
        return 0.01

    @property
    def is_volume_muted(self) -> bool | None:
        """As the TV reports it, also with an amplifier: the TV follows its mute over CEC."""
        device = (self.coordinator.data or {}).get("device", {})
        return device.get("mute")

    @property
    def source_list(self) -> list[str] | None:
        """Return the list of available inputs (plus TV tuner)."""
        sources = [src["name"] for src in self.coordinator.available_sources]
        if "TV" not in sources:
            sources.insert(0, "TV")
        return sources

    @property
    def source(self) -> str | None:
        """Return the currently active input."""
        return self.coordinator.current_source_name

    # ---------- Now playing ----------
    @property
    def _channel(self) -> dict[str, str] | None:
        return (self.coordinator.data or {}).get("channel")

    @property
    def _event(self) -> dict[str, Any]:
        return (self.coordinator.data or {}).get("event") or {}

    @property
    def media_content_type(self) -> str | None:
        if self._channel:
            return MediaType.CHANNEL
        return MediaType.EPISODE if self._recording else None

    @property
    def media_content_id(self) -> str | None:
        if self._channel:
            return self._channel["locator"]
        return self.coordinator.recording_locator if self._recording else None

    @property
    def media_channel(self) -> str | None:
        """The channel being watched, or the one a recording (started from HA) came from."""
        if self._channel:
            return self._channel["name"]
        return self.coordinator.recording_channel if self._recording else None

    @property
    def media_title(self) -> str | None:
        """Programme title on a TV channel (channel name if no EPG), else the input name."""
        if self.state not in (MediaPlayerState.ON, MediaPlayerState.PLAYING):
            return None
        if self._channel:
            return self._event.get("name") or self._channel["name"]
        if self.coordinator.playback_mode == "drplus" and self.coordinator.recording_title:
            return self.coordinator.recording_title
        return self.coordinator.current_source_name

    @property
    def media_image_url(self) -> str | None:
        """Programme artwork (TVmaze, or TMDB when set up), else the channel's logo."""
        if self.coordinator.playback_mode == "drplus":
            return self.coordinator.recording_artwork
        if not self._channel:
            return None
        return (self.coordinator.data or {}).get("artwork") or self.coordinator.channel_logo(self._channel)

    @property
    def media_duration(self) -> int | None:
        return self._event.get("duration") if self._channel else None

    # Position is reported as 0 at the programme's start time; HA extrapolates
    # from media_position_updated_at, so the attributes only change per programme.
    @property
    def media_position(self) -> int | None:
        return 0 if self._channel and self._event.get("start") is not None else None

    @property
    def media_position_updated_at(self) -> datetime | None:
        if self._channel and (start := self._event.get("start")) is not None:
            return datetime.fromtimestamp(start, tz=timezone.utc)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        # Stable id of the AV input showing (e.g. "hdmi3"): its name follows the
        # HDMI-CEC device plugged in, the port doesn't
        port = self.coordinator.current_source_port
        device = (self.coordinator.data or {}).get("device") or {}
        # The HDMI-CEC amplifier playing the sound, or "tv" for the TV's speakers
        sound = (
            {"sound_output": device.get("sound_output") or "tv"}
            if device.get("ha_state") == MediaPlayerState.ON
            else {}
        )
        if not self._channel:
            return {**({"source_port": port} if port else {}), **sound} or None
        nxt = (self.coordinator.data or {}).get("next_event") or {}
        return {
            **sound,
            "source_port": port,
            "channel_number": self._channel.get("number"),
            "programme_description": self._event.get("info") or None,
            "next_programme": nxt.get("name"),
            "next_programme_start": (
                datetime.fromtimestamp(nxt["start"], tz=timezone.utc).isoformat()
                if nxt.get("start") is not None
                else None
            ),
        }

    # ---------- Media browser ----------
    async def async_browse_media(
        self,
        media_content_type: str | None = None,
        media_content_id: str | None = None,
    ) -> BrowseMedia:
        """Browse favourites, all channels and AV inputs."""
        await self.coordinator.logos.async_load()  # nothing to do once loaded
        if not media_content_id:
            return BrowseMedia(
                title=self.name or "Loewe TV",
                media_class=MediaClass.DIRECTORY,
                media_content_id="",
                media_content_type="",
                can_play=False,
                can_expand=True,
                children=[self._browse_folder(folder) for folder in BROWSE_FOLDERS],
                children_media_class=MediaClass.DIRECTORY,
            )
        if media_content_id == BROWSE_GUIDE:
            return self._browse_guide_channels()
        if media_content_id == BROWSE_RECORDINGS:
            return await self._async_browse_recordings()
        if media_content_id.startswith(GUIDE_LIST_PREFIX):
            return self._browse_guide_list(media_content_id)
        if media_content_id.startswith(GUIDE_PREFIX):
            return await self._async_browse_guide(media_content_id[len(GUIDE_PREFIX):].split("/"))
        if media_content_id in BROWSE_FOLDERS:
            return self._browse_folder(media_content_id, with_children=True)
        folder, _, index = media_content_id.partition("/")
        lists_ = self._channel_lists(folder)
        if index.isdigit() and int(index) < len(lists_):
            lst = lists_[int(index)]
            return _directory(
                media_content_id, lst["name"], MediaClass.CHANNEL, self._channel_items(lst["channels"])
            )
        raise BrowseError(f"Unknown media folder: {media_content_id}")

    def _channel_lists(self, folder: str) -> list[dict[str, Any]]:
        """The TV's lists behind a folder: several for a TV with more than one tuner."""
        if folder == BROWSE_FAVOURITES:
            return self.coordinator.favourite_lists
        if folder == BROWSE_ALL_CHANNELS:
            return self.coordinator.channel_lists
        return [{"name": BROWSE_FOLDERS[BROWSE_INPUTS], "channels": self.coordinator.available_sources}]

    def _channel_items(self, items: list[dict[str, str]], logos: bool = True) -> list[BrowseMedia]:
        """Playable items for TV channels (with their logos) or, without logos, AV inputs."""
        return [
            BrowseMedia(
                title=channel_title(item),
                media_class=MediaClass.CHANNEL,
                media_content_id=item["locator"],
                media_content_type=MediaType.CHANNEL,
                can_play=True,
                can_expand=False,
                thumbnail=self._logo_thumbnail(item) if logos else None,
            )
            for item in items
        ]

    def _browse_folder(self, folder: str, with_children: bool = False) -> BrowseMedia:
        if folder in (BROWSE_GUIDE, BROWSE_RECORDINGS) and not with_children:
            children_class = MediaClass.CHANNEL if folder == BROWSE_GUIDE else MediaClass.EPISODE
            return _directory(folder, BROWSE_FOLDERS[folder], children_class)
        children = None
        children_class = MediaClass.CHANNEL
        if with_children:
            lists_ = self._channel_lists(folder)
            if len(lists_) > 1:
                # One sub-folder per TV list (e.g. DVB-T and satellite favourites)
                children = [
                    _directory(f"{folder}/{index}", lst["name"], MediaClass.CHANNEL)
                    for index, lst in enumerate(lists_)
                ]
                children_class = MediaClass.DIRECTORY
            else:
                children = self._channel_items(
                    lists_[0]["channels"] if lists_ else [], logos=folder != BROWSE_INPUTS
                )
        return BrowseMedia(
            title=BROWSE_FOLDERS[folder],
            media_class=MediaClass.DIRECTORY,
            media_content_id=folder,
            media_content_type="",
            can_play=False,
            can_expand=True,
            children=children,
            children_media_class=children_class,
        )

    # ---------- Programme guide ----------
    def _guide_lists(self) -> list[dict[str, Any]]:
        """Lists offered in the guide, with only their channels that have a guide:
        the favourites lists, or every full list if there are no favourites."""
        lists_ = self.coordinator.favourite_lists or self.coordinator.channel_lists
        guide_lists = [
            {**lst, "channels": [c for c in lst["channels"] if self.coordinator.dvb_triplet(c)]}
            for lst in lists_
        ]
        return [lst for lst in guide_lists if lst["channels"]]

    def _guide_channel_items(self, channels: list[dict[str, str]]) -> list[BrowseMedia]:
        return [
            _directory(
                f"{GUIDE_PREFIX}{self.coordinator.channel_key(channel)}",
                channel_title(channel),
                MediaClass.DIRECTORY,
                media_class=MediaClass.CHANNEL,
                thumbnail=self._logo_thumbnail(channel),
            )
            for channel in channels
        ]

    def _browse_guide_channels(self) -> BrowseMedia:
        lists_ = self._guide_lists()
        if len(lists_) > 1:
            # One sub-folder per TV list (e.g. DVB-T and satellite favourites)
            children = [
                _directory(f"{GUIDE_LIST_PREFIX}{index}", lst["name"], MediaClass.CHANNEL)
                for index, lst in enumerate(lists_)
            ]
            return _directory(BROWSE_GUIDE, BROWSE_FOLDERS[BROWSE_GUIDE], MediaClass.DIRECTORY, children)
        children = self._guide_channel_items(lists_[0]["channels"] if lists_ else [])
        return _directory(BROWSE_GUIDE, BROWSE_FOLDERS[BROWSE_GUIDE], MediaClass.CHANNEL, children)

    def _browse_guide_list(self, media_content_id: str) -> BrowseMedia:
        index = media_content_id[len(GUIDE_LIST_PREFIX):]
        lists_ = self._guide_lists()
        if not index.isdigit() or int(index) >= len(lists_):
            raise BrowseError(f"Unknown guide list: {media_content_id}")
        lst = lists_[int(index)]
        return _directory(
            media_content_id, lst["name"], MediaClass.CHANNEL, self._guide_channel_items(lst["channels"])
        )

    async def _async_browse_guide(self, parts: list[str]) -> BrowseMedia:
        """Guide pages: a channel's days, a day's programmes, or one programme's actions."""
        channel = self.coordinator.channel_by_key(parts[0])
        if not channel:
            raise BrowseError(f"Unknown channel in the guide: {parts[0]}")
        programmes = await self.coordinator.async_get_guide(channel)
        base = f"{GUIDE_PREFIX}{parts[0]}"
        today = dt_util.now().date()

        if len(parts) == 1:
            days = sorted({_local_date(p["start"], today) for p in programmes})
            children = [
                _directory(f"{base}/{day.isoformat()}", _day_title(day, today), MediaClass.EPISODE)
                for day in days
            ]
            return _directory(base, channel_title(channel), MediaClass.DIRECTORY, children)

        try:
            day = date.fromisoformat(parts[1])
        except ValueError as err:
            raise BrowseError(f"Bad guide date: {parts[1]}") from err
        on_day = [p for p in programmes if _local_date(p["start"], today) == day]
        day_id = f"{base}/{parts[1]}"

        if len(parts) == 2:
            children = [
                _directory(
                    f"{day_id}/{p['start']}",
                    self._programme_title(p),
                    MediaClass.DIRECTORY,
                    media_class=MediaClass.EPISODE,
                    # Looked up only when shown (async_get_browse_image)
                    thumbnail=self.get_browse_image_url(MEDIA_TYPE_PROGRAMME, f"{day_id}/{p['start']}"),
                )
                for p in on_day
            ]
            title = f"{channel_title(channel)}: {_day_title(day, today)}"
            return _directory(day_id, title, MediaClass.EPISODE, children)

        programme = next((p for p in on_day if str(p["start"]) == parts[2]), None)
        if not programme:
            raise BrowseError("That programme is no longer in the guide")
        return self._browse_programme(channel, parts[0], programme, f"{day_id}/{parts[2]}")

    def _programme_title(self, programme: dict[str, Any]) -> str:
        start = dt_util.as_local(dt_util.utc_from_timestamp(programme["start"]))
        title = f"{start:%H:%M} {programme['title']}"
        if programme["start"] <= dt_util.utcnow().timestamp():
            title += " (on now)"
        if self._is_scheduled(programme):
            title += " ●"
        return title

    def _is_scheduled(self, programme: dict[str, Any]) -> bool:
        """True if a recording timer overlaps this programme on its channel."""
        return any(
            timer["start"] is not None
            and timer["end"] is not None
            and timer["start"] < programme["end"]
            and timer["end"] > programme["start"]
            and timer.get("channel_id") == programme.get("channel_id")
            for timer in self.coordinator.timers or []
        )

    def _browse_programme(
        self, channel: dict[str, str], key: str, programme: dict[str, Any], media_id: str
    ) -> BrowseMedia:
        """A programme's page: Watch (while it's on) and Record."""
        children = []
        if programme["start"] <= dt_util.utcnow().timestamp():
            children.append(BrowseMedia(
                title=f"Watch {channel['name']}",
                media_class=MediaClass.CHANNEL,
                media_content_id=channel["locator"],
                media_content_type=MediaType.CHANNEL,
                can_play=True,
                can_expand=False,
            ))
        record_id = f"{RECORD_PREFIX}{key}/{programme['start']}/{programme['end']}"
        children.append(BrowseMedia(
            title="Scheduled to record ●" if self._is_scheduled(programme) else "Record",
            media_class=MediaClass.EPISODE,
            media_content_id=record_id,
            media_content_type=MEDIA_TYPE_RECORD,
            can_play=True,
            can_expand=False,
        ))
        if programme.get("description"):
            # The browser has no text field; a non-playable item shows the description
            children.append(BrowseMedia(
                title=programme["description"],
                media_class=MediaClass.DIRECTORY,
                media_content_id=f"{media_id}/info",
                media_content_type="",
                can_play=False,
                can_expand=False,
            ))
        return _directory(media_id, self._programme_title(programme), MediaClass.EPISODE, children)

    async def _async_record_from_guide(self, media_id: str) -> None:
        try:
            key, start, end = media_id[len(RECORD_PREFIX):].split("/")
            begin, finish = int(start), int(end)
        except ValueError as err:
            raise HomeAssistantError(f"Bad recording request: {media_id}") from err
        channel = self.coordinator.channel_by_key(key)
        if not channel:
            raise HomeAssistantError(f"Unknown channel: {key}")
        await self.coordinator.async_record(
            channel=channel["locator"],
            start=dt_util.utc_from_timestamp(begin),
            end=dt_util.utc_from_timestamp(finish),
        )
        # The media panel gives no feedback (and shows its cached page, without
        # the ●, on Back), so confirm on the phone of the person who asked
        programmes = await self.coordinator.async_get_guide(channel)
        title = next((p["title"] for p in programmes if p["start"] == begin), "Recording")
        start_at = dt_util.as_local(dt_util.utc_from_timestamp(begin))
        end_at = dt_util.as_local(dt_util.utc_from_timestamp(finish))
        tv = state.name if (state := self.hass.states.get(self.entity_id)) else "Loewe TV"
        await self._async_notify_requester(
            f"{tv}: recording set",
            f"{title}, {channel['name']}, {start_at:%a %d %b %H:%M}–{end_at:%H:%M}",
        )

    async def _async_notify_requester(self, title: str, message: str) -> None:
        """Push a message to the phone(s) the requesting user's person tracks with the
        companion app. Nothing is sent for automations or users without one."""
        user_id = self._context.user_id if self._context else None
        if not user_id:
            return
        registry = er.async_get(self.hass)
        services = set()
        for person in self.hass.states.async_all("person"):
            if person.attributes.get("user_id") != user_id:
                continue
            for tracker in person.attributes.get("device_trackers", []):
                entry = registry.async_get(tracker)
                if not entry or entry.platform != "mobile_app" or not entry.config_entry_id:
                    continue
                app = self.hass.config_entries.async_get_entry(entry.config_entry_id)
                if app and (name := app.data.get("device_name")):
                    services.add(f"mobile_app_{slugify(name)}")
        for service in services:
            if self.hass.services.has_service("notify", service):
                await self.hass.services.async_call(
                    "notify", service, {"title": title, "message": message}, blocking=False
                )
        if not services:
            _LOGGER.debug("No companion app phone found for user %s; recording not confirmed", user_id)

    # ---------- Recordings ----------
    async def _async_browse_recordings(self) -> BrowseMedia:
        children = []
        recordings = await self.coordinator.async_get_recordings()
        # Thumbnails go through HA's image proxy (async_get_browse_image), so
        # they also load when HA is used from outside the TV's network
        images = await asyncio.gather(*(self._async_recording_image(rec) for rec in recordings))
        self._recording_images = {
            rec["locator"]: image for rec, image in zip(recordings, images) if image
        }
        self._recording_titles = {rec["locator"]: rec["title"] for rec in recordings}
        self._recording_channels = {rec["locator"]: rec["channel"] for rec in recordings if rec["channel"]}
        self._recording_locators = {_recording_key(rec["locator"]): rec["locator"] for rec in recordings}
        for rec in recordings:
            details = [rec["channel"]]
            if rec["start"] is not None:
                details.append(f"{dt_util.as_local(dt_util.utc_from_timestamp(rec['start'])):%a %d %b %H:%M}")
            if rec["duration"]:
                details.append(f"{round(rec['duration'] / 60)} min")
            title = rec["title"]
            children.append(BrowseMedia(
                title=f"{title} ({', '.join(d for d in details if d)})",
                media_class=MediaClass.EPISODE,
                media_content_id=rec["locator"],
                media_content_type=MediaType.EPISODE,
                can_play=True,
                can_expand=False,
                thumbnail=(
                    self.get_browse_image_url(
                        MediaType.EPISODE, f"{RECORDING_PREFIX}{_recording_key(rec['locator'])}"
                    )
                    if rec["locator"] in self._recording_images
                    else None
                ),
            ))
        return _directory(BROWSE_RECORDINGS, BROWSE_FOLDERS[BROWSE_RECORDINGS], MediaClass.EPISODE, children)

    async def _async_recording_image(self, rec: dict[str, Any]) -> str | None:
        """Programme artwork for the title, else the TV's thumbnail if it has made one.

        The TV's thumbnail is a frame from the start of the recording (often an
        ident or black), made only on first playback, so the artwork is preferred.
        """
        if artwork := await self.coordinator.async_lookup_artwork(rec["title"]):
            return artwork
        locator, url = rec["locator"], rec["image"]
        if url and locator not in self._tv_thumbnails:
            try:
                async with async_get_clientsession(self.hass).get(
                    url, timeout=aiohttp.ClientTimeout(total=5)
                ) as resp:
                    if resp.status == 200:
                        self._tv_thumbnails.add(locator)
            except (aiohttp.ClientError, asyncio.TimeoutError):
                pass
        return url if url and locator in self._tv_thumbnails else None

    async def async_get_browse_image(
        self,
        media_content_type: str,
        media_content_id: str,
        media_image_id: str | None = None,
    ) -> tuple[bytes | None, str | None]:
        """Picture for HA's media proxy: a channel logo fitted to a tile, a guide programme's
        artwork (else its channel's logo), or a recording's thumbnail."""
        if media_content_id.startswith(LOGO_PREFIX):
            channel = self.coordinator.channel_by_key(media_content_id[len(LOGO_PREFIX):])
            return await self.coordinator.async_channel_logo_image(channel, tile=True)
        if media_content_id.startswith(GUIDE_PREFIX):
            parts = media_content_id[len(GUIDE_PREFIX):].split("/")
            image = await self.coordinator.async_programme_image(await self._async_guide_title(parts))
            if image[0]:
                return image
            # No artwork: the channel's logo
            return await self.coordinator.async_channel_logo_image(
                self.coordinator.channel_by_key(parts[0]), tile=True
            )
        if not media_content_id.startswith(RECORDING_PREFIX):
            return None, None
        locator = self._recording_locators.get(media_content_id[len(RECORDING_PREFIX):])
        if not locator:
            return None, None
        if title := self._recording_titles.get(locator):
            image = await self.coordinator.async_programme_image(title)
            if image[0]:
                return image
        # The TV's own thumbnail of the recording
        url = self._recording_images.get(locator)
        if not url:
            return None, None
        return await self._async_fetch_image(url)

    async def _async_guide_title(self, parts: list[str]) -> str | None:
        """The programme title of guide/<channel key>/<day>/<start>, or None."""
        channel = self.coordinator.channel_by_key(parts[0])
        if not channel or len(parts) != 3:
            return None
        programmes = await self.coordinator.async_get_guide(channel)  # cached
        programme = next((p for p in programmes if str(p["start"]) == parts[2]), None)
        return programme["title"] if programme else None

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        """The picture for media_image_url, from the image cache when it is there."""
        if self.coordinator.playback_mode == "drplus":
            if title := self.coordinator.recording_title:
                image = await self.coordinator.async_programme_image(title)
                if image[0]:
                    return image
            return await super().async_get_media_image()  # the TV's thumbnail
        if not self._channel:
            return None, None
        if title := self._event.get("name"):
            image = await self.coordinator.async_programme_image(title)
            if image[0]:
                return image
        return await self.coordinator.async_channel_logo_image(self._channel, tile=False)

    def _logo_thumbnail(self, channel: dict[str, str]) -> str | None:
        """Image proxy URL of a channel's logo fitted to a tile, or None if it has no logo."""
        if not self.coordinator.channel_logo(channel):
            return None
        key = self.coordinator.channel_key(channel)
        return self.get_browse_image_url(MEDIA_TYPE_LOGO, f"{LOGO_PREFIX}{key}")

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        """Switch to a channel/input given its locator, name or favourite number,
        or programme a recording picked in the guide."""
        if media_id.startswith(RECORD_PREFIX):
            await self._async_record_from_guide(media_id)
            return
        if media_id.startswith(GUIDE_PREFIX):
            # The programme description item: the media panel "plays" any item
            # that can't be opened, so a tap on it is ignored
            return
        item = self.coordinator.find_channel(media_id)
        locator = item["locator"] if item else media_id
        if not item and not media_id.startswith(("channel://", RECORDING_LOCATOR)):
            raise HomeAssistantError(f"Unknown Loewe channel or input: {media_id}")
        if not await self.coordinator.async_set_channel(locator):
            raise HomeAssistantError(f"Loewe TV did not switch to {media_id}")
        if locator.startswith(RECORDING_LOCATOR):
            # The TV reports only "a recording" while it plays; remember which
            self.coordinator.clear_recording()
            self.coordinator.recording_locator = locator
            self.coordinator.recording_title = self._recording_titles.get(locator)
            self.coordinator.recording_channel = self._recording_channels.get(locator)
            self.coordinator.recording_artwork = self._recording_images.get(locator)
            # Show it now rather than at the next poll; the mode only reads
            # "drplus" once the TV has switched, so publish an optimistic one
            self.coordinator.playback_mode = "drplus"
            self.async_write_ha_state()

    # ---------- Recording transport ----------
    async def _async_recorder_key(self, key: str) -> None:
        if not await self.coordinator.async_inject_rc_key(LOEWE_HDR_CODES[key], RC_ALPHABET_HDR):
            raise HomeAssistantError(f"Loewe TV did not accept {key}")

    async def async_media_play(self) -> None:
        await self._async_recorder_key("play")
        self.coordinator.recording_paused = False
        self.async_write_ha_state()

    async def async_media_pause(self) -> None:
        await self._async_recorder_key("pause")
        self.coordinator.recording_paused = True
        self.async_write_ha_state()

    async def async_media_stop(self) -> None:
        await self._async_recorder_key("stop")

    async def async_media_next_track(self) -> None:
        """Fast-forward (each press steps the speed up on the TV; play resumes normal speed)."""
        await self._async_recorder_key("fast_forward")

    async def async_media_previous_track(self) -> None:
        """Rewind (each press steps the speed up on the TV; play resumes normal speed)."""
        await self._async_recorder_key("rewind")

    # ---------- Commands ----------
    def _set_optimistic(self, **device_changes: Any) -> None:
        """Publish an optimistic device state (power/volume/mute) to all entities.

        Uses a copy of the coordinator data; the next poll replaces it with the TV's state.
        """
        data = self.coordinator.data or {}
        device = {**(data.get("device") or {}), **device_changes}
        self.coordinator.async_set_updated_data({**data, "device": device})

    async def async_turn_off(self) -> None:
        """Put the TV into standby (discrete power-off key)."""
        if await self.coordinator.async_power_off():
            self._set_optimistic(ha_state=MediaPlayerState.OFF)

    async def async_turn_on(self) -> None:
        """Wake the TV: Wake-on-LAN, then the discrete power-on key once the TV answers.

        Returns at once; over WLAN the TV takes about a minute. The state stays
        what the TV reports until then.
        """
        await self.coordinator.async_power_on()

    # With an amplifier (HDMI-CEC) playing the sound, SetVolume and SetMute only
    # change the TV's own value, but the TV passes its volume and mute keys on to
    # the amplifier. The slider goes to the amplifier's media player instead.
    async def async_set_volume_level(self, volume: float) -> None:
        if await self.coordinator.async_amplifier_set_volume(volume):
            return
        raw_value = int(volume * 1_000_000)
        if await self.coordinator.async_set_volume(raw_value):
            self._set_optimistic(volume=raw_value)

    async def _async_amplifier_key(self, key: str) -> None:
        """Send a volume key for the amplifier, then read the level and mute it reports back."""
        if await self.coordinator.async_inject_rc_key(LOEWE_RC_CODES[key]):
            await self.coordinator.async_request_refresh()

    async def async_volume_up(self) -> None:
        """A key step on the amplifier; on the TV speakers HA's default (level + volume_step)."""
        if self.coordinator.sound_output:
            await self._async_amplifier_key("vol_up")
        else:
            await super().async_volume_up()

    async def async_volume_down(self) -> None:
        if self.coordinator.sound_output:
            await self._async_amplifier_key("vol_down")
        else:
            await super().async_volume_down()

    async def async_mute_volume(self, mute: bool) -> None:
        if self.coordinator.sound_output:
            # The mute key toggles: only press it to change the state the TV reports
            if self.is_volume_muted != mute and await self.coordinator.async_inject_rc_key(
                LOEWE_RC_CODES["mute"]
            ):
                self._set_optimistic(mute=mute)
                await self.coordinator.async_request_refresh()
            return
        if await self.coordinator.async_set_mute(mute):
            self._set_optimistic(mute=mute)

    async def async_select_source(self, source: str) -> None:
        """Switch to an AV input, or to the TV tuner (last watched or first favourite channel)."""
        if source == "TV":
            locator = (
                self.coordinator.last_tv_locator
                or await self.coordinator.async_get_first_tv_channel()
            )
            if not locator:
                _LOGGER.warning("No TV channels available to zap to")
                return
        else:
            sources = self.coordinator.available_sources
            # By name, else by port id ("hdmi3"), which survives the TV renaming
            # the input after the device plugged into it
            locator = next((src["locator"] for src in sources if src["name"] == source), None) or next(
                (
                    src["locator"]
                    for src in sources
                    if self.coordinator.source_port(src["locator"]) == source.lower()
                ),
                None,
            )
            if not locator:
                _LOGGER.warning("Requested source %s not found", source)
                return

        if await self.coordinator.async_set_channel(locator):
            self.async_write_ha_state()
        else:
            _LOGGER.warning("Switching to %s (%s) failed", source, locator)


def _directory(
    media_id: str,
    title: str,
    children_class: MediaClass,
    children: list[BrowseMedia] | None = None,
    media_class: MediaClass = MediaClass.DIRECTORY,
    thumbnail: str | None = None,
) -> BrowseMedia:
    return BrowseMedia(
        title=title,
        media_class=media_class,
        media_content_id=media_id,
        media_content_type="",
        can_play=False,
        can_expand=True,
        children=children,
        children_media_class=children_class,
        thumbnail=thumbnail,
    )


def _recording_key(locator: str) -> str:
    """Key identifying a recording in a URL path, whatever characters its locator has."""
    return hashlib.sha256(locator.encode()).hexdigest()[:16]


def _local_date(timestamp: int, today: date) -> date:
    """The local date a programme starts on (one on now that began yesterday counts as today)."""
    return max(dt_util.as_local(dt_util.utc_from_timestamp(timestamp)).date(), today)


def _day_title(day: date, today: date) -> str:
    if day == today:
        return "Today"
    if day == today + timedelta(days=1):
        return "Tomorrow"
    return f"{day:%A} {day.day} {day:%B}"

