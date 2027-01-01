# Modified in 2026 by quasipapa (based on gadgetbazza/hass-loewetv-remoteapi): several channel lists per tuner, TVmaze artwork, channel logos, image cache, volume through an HDMI-CEC amplifier, identifiers masked in the log, Wake-on-LAN over WLAN, MAC addresses as device connections, channel lists stored and read again at power-on, switching on with a channel, held remote control keys, every entity off at once after a power-off, choosing the sound output, status of the TV, lost keys reported, the device keeps its name while the TV does not answer, recording timers read more often and at a switch-off, finished ones dropped while the TV does not answer, a TV that has reported standby stays off when it stops answering, paused or time-shifted live TV told from a recording, with its delay and programme.
# Licensed under the Apache License 2.0; see LICENSE.
"""Coordinator for Loewe TV integration (stateless single-source session)."""

from __future__ import annotations
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any, Optional
from xml.sax.saxutils import escape
from .soap import LoeweSoapClient
from . import parsers, redact
from .const import (
    DOMAIN,
    SOAP_PREFIX,
    DEFAULT_POLL_INTERVAL,
    CHANNEL_PAGE_SIZE,
    MAX_CHANNELS,
    CONF_TV_MAC,
    CONF_TV_WAKE_MACS,
    CONF_CLIENT_MAC,
    CONF_CLIENT_ID,
    CONF_FCID,
    CONF_TMDB_API_KEY,
    CONF_CACHE_DISABLED,
    CONF_AMPLIFIER_ENTITY,
    LOEWE_HDR_CODES,
    LOEWE_RC_CODES,
    RC_ALPHABET,
    RC_ALPHABET_HDR,
    TVStatus,
    rc_key,
)
from .network import async_send_wol
from .artwork import ProgrammeArtwork
from .logos import ChannelLogos
from .playback import HELD, JUMP_KEYS, START_KEYS, PictureClock
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HassJob, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo, format_mac
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.components.media_player import (
    ATTR_MEDIA_VOLUME_LEVEL,
    DOMAIN as MEDIA_PLAYER_DOMAIN,
    SERVICE_VOLUME_SET,
    MediaPlayerState,
)

import logging
import asyncio
import time

_LOGGER = logging.getLogger(__name__)

# Waking from standby, the TV drops off the network for ~30 s while it boots
# (picture already on). Within POWER_ON_GRACE of the power-on key, a lost
# connection means it is booting and it is reported on; a TV that was just on
# keeps its state through a drop of up to RECONNECT_GRACE. A TV that is switched
# off can stop answering too, within about 20 s and without ever reporting
# standby, so there is no such grace for as long after a power-off from here.
# Once it has gone from on to standby, neither applies any more.
RECONNECT_GRACE = 45
POWER_ON_GRACE = 60

# In deep standby the TV answers nothing; a magic packet brings its Remote API
# back (on WLAN after about a minute), still in standby. The power-on key is
# sent once GetCurrentStatus answers: checked every WAKE_CHECK_INTERVAL, each
# check waiting at most WAKE_CHECK_TIMEOUT, for up to WAKE_TIMEOUT seconds.
WAKE_CHECK_INTERVAL = 3
WAKE_CHECK_TIMEOUT = 3
WAKE_TIMEOUT = 90
# After the key, refresh this often until the TV reports on (ten times)
FOLLOW_UP_INTERVAL = 3

# Loaded while the TV is still starting up, AV inputs come back with
# placeholder names (e.g. "#3055 1" for an input named "Apple TV"). Such a
# list is fetched again, every AV_NAMES_RETRY seconds while the TV is on, up
# to AV_NAMES_ATTEMPTS times (an input might genuinely keep such a name).
# The count starts again at each power-on: once a round had run out, a list
# with placeholders stayed that way through later power-ons until a restart.
AV_NAMES_RETRY = 30
AV_NAMES_ATTEMPTS = 10
# The TV names an AV input after the HDMI-CEC device on it, so the name changes
# when the device is swapped (an Xbox for a Switch on HDMI 3). While an AV input
# is showing, its names are read again when the input changes and then every
# AV_NAMES_REFRESH seconds (one GetChannelList call).
AV_NAMES_REFRESH = 60

# The channel lists are read again this long after each power-on, in the
# background: the TV is slow while it boots, and reading ~600 channels takes
# it 10 to 16 s.
CHANNEL_LISTS_DELAY = 60

# Recording timers change from the TV's menu, or from our own record action,
# which refreshes them at once. They are read this often, plus just after a
# timer is due to start or end, when the TV is switched off, and as soon as it
# answers again after an unanswered poll.
TIMERS_POLL_INTERVAL = 60
TIMERS_EDGE_DELAY = 30

# A channel's guide (a week of programmes) is read in one request and kept this long
GUIDE_CACHE_SECONDS = 600
# ...from this long ago, so a timer still in the TV's post-recording margin
# can be named after a programme that has just ended
GUIDE_PAST_SECONDS = 3 * 3600
GUIDE_MAX_PROGRAMMES = 1000

# After switching the sound output, GetSettings is read up to this many times, this
# many seconds apart, until the TV reports the new one. SoundViaCec is not among the
# settings that the Remote API documents for SetSetting, so its OK alone doesn't count.
SOUND_OUTPUT_READS = 3
SOUND_OUTPUT_READ_INTERVAL = 1

# After a recorder key, a change of channel or the start of a recording, the TV can go on
# reporting what was before for this many seconds (3.3 s at most were observed)
TV_SETTLES = 5
# The state is read again this many seconds after the last recorder key. Less than TV_SETTLES:
# if the TV reports the change later still, the next poll can tell which key made it.
KEY_CHECK_DELAY = 4
# Timeshift that a poll finds has begun since the poll before. If that one is longer ago than
# this many seconds, the TV did not answer in between and the beginning is not known.
TIMESHIFT_START_KNOWN = 30
# A recording is started without its position if the TV does not list its recordings in time
ARCHIVE_TIMEOUT = 3

# ProgramTimer's repeatDays is documented as a weekday bitmask, but the TV
# (SL420, SW 5.4) only turns it into its own types: weekdays alone give
# "Mon-Fri", any weekend day gives "Daily". Its Weekly and Series types can't
# be set through the API (tested 2026-10-18).
REPEAT_DAYS = {"weekdays": 0x3E, "daily": 0x7F}

type LoeweConfigEntry = ConfigEntry[LoeweTVCoordinator]

CHANNEL_STORE_VERSION = 1


def channel_store(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict[str, Any]]:
    """Where an entry's channel lists are kept, for when the TV can't be asked."""
    return Store(hass, CHANNEL_STORE_VERSION, f"{DOMAIN}.channels.{entry.entry_id}")


class LoeweTVCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Manages Loewe TV session, state, and polling."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        resource_path: str,
        entry: ConfigEntry | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="Loewe TV Coordinator",
            update_interval=timedelta(seconds=DEFAULT_POLL_INTERVAL),
        )
        self._entry = entry
        self.soap = LoeweSoapClient(hass, host, resource_path)

        # Cached and runtime state
        self.available_sources: list[dict[str, str]] = []
        self.current_locator: Optional[str] = None
        self.last_tv_locator: Optional[str] = None
        # GetCurrentPlayback's Mode ("drplus" while the TV plays from its recorder: a
        # recording or timeshift, see is_timeshift), whether that is paused, and the
        # recording's locator/title/channel/artwork when HA started it (the TV
        # doesn't say which) or when it is still being made (title and channel only)
        self.playback_mode: Optional[str] = None
        self.playback_paused = False
        self.recording_locator: Optional[str] = None
        self.recording_title: Optional[str] = None
        self.recording_channel: Optional[str] = None
        self.recording_artwork: Optional[str] = None
        # Its length from the archive, final once the TV has said that it plays a finished one
        self._recording_length: Optional[int] = None
        self._recording_finished = False
        self._recording_started_at = float("-inf")
        # Whether the recorder plays timeshift, decided when it begins; None: not decided
        self._timeshift: Optional[bool] = None
        self._clock: Optional[PictureClock] = None
        # The channel's guide as it was when timeshift began
        self._timeshift_guide: Optional[list[dict[str, Any]]] = None
        # Recorder keys that the TV has accepted and no poll has dealt with yet, as (time, name)
        self._recorder_keys: list[tuple[float, str]] = []
        self._key_check: Optional[CALLBACK_TYPE] = None
        self._paused_or_played_at = float("-inf")
        self._zapped_at = float("-inf")
        self._playback_read_at = float("-inf")
        self._device_info: dict[str, Any] = {}
        self.device_name: Optional[str] = None
        self._reachable = True

        # Channel lists (loaded with the AV sources) and the now-playing cache.
        # *_lists keep each TV list ({"view", "name", "channels"}); *_channels are all of them in one
        self.favourite_lists: list[dict[str, Any]] = []
        self.channel_lists: list[dict[str, Any]] = []
        self.favourite_channels: list[dict[str, str]] = []
        self.all_channels: list[dict[str, str]] = []
        self._channels_by_uuid: dict[str, dict[str, str]] = {}
        self._channels_by_key: dict[str, dict[str, str]] = {}
        # Every list of the TV is known (False after an incomplete first read)
        self.channel_lists_complete = False
        # Address of a channel's logo tile, set by the media player that serves it
        self.logo_thumbnail: Optional[Callable[[dict[str, str]], Optional[str]]] = None
        self._sources_loaded = False
        self._channel_store = channel_store(hass, entry) if entry else None
        self._stored_lists: Optional[dict[str, Any]] = None
        self._lists_lock = asyncio.Lock()  # one read of the lists at a time
        self._lists_task: Optional[asyncio.Task] = None
        self._avlist_view: Optional[str] = None
        self._av_names_attempts = 0
        self._av_names_checked_at = 0.0
        self._av_names_refreshed_at = 0.0
        self._av_names_locator: Optional[str] = None
        self._was_on = False
        self.current_channel: Optional[dict[str, str]] = None
        self.current_event: dict[str, Any] = {}
        self.next_event: dict[str, Any] = {}
        self._event_locator: Optional[str] = None
        self._event_expires = 0.0
        self._channel_changed_at = 0.0
        # Times of time.monotonic, which may have started only seconds ago: "never" is -inf
        self._last_on_at = float("-inf")
        self._answered_at = float("-inf")  # the TV last answered a poll
        # The latest reading of the sound outputs (None: off, or not read), by a poll or
        # after switching; entities use the one in `data`
        self._sound_outputs: Optional[dict[str, Any]] = None
        self._power_on_at = float("-inf")
        self._power_off_at = float("-inf")  # the TV last accepted the power-off key
        self._wake_task: Optional[asyncio.Task] = None
        # Switching on from Home Assistant: the number of the latest start, whether it
        # is still running, and whether the TV failed to answer it
        self._start = 0
        self._starting = False
        self._start_failed = False
        self._session_renewals = 0
        self.artwork: Optional[str] = None
        # Recording timers (None until read; kept while the TV is unreachable)
        self.timers: Optional[list[dict[str, Any]]] = None
        self._timers_checked_at = float("-inf")
        self._timers_due_at = 0.0  # wall-clock time of the next timer start/end
        # Programme guide per channel key: (fetched at, programmes)
        self._guides: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        # Programme artwork: TVmaze always, TMDB as well when a key is set in the options
        self.artwork_source = ProgrammeArtwork(hass)
        self.logos = ChannelLogos(hass)
        # The amplifier's own media player (options), for volume while the TV plays through it
        self.amplifier_entity: Optional[str] = None
        self.apply_options(entry.options if entry else {})

        # Session IDs and MACs persisted in the config entry (none during the config flow)
        data = entry.data if entry else {}
        self.client_id: Optional[str] = data.get(CONF_CLIENT_ID)
        self.fcid: Optional[str] = data.get(CONF_FCID)
        self.tv_mac: Optional[str] = data.get(CONF_TV_MAC)
        # Wake-on-LAN targets: every network interface, the one in use first
        self.wake_macs: list[str] = list(data.get(CONF_TV_WAKE_MACS) or [])
        self.client_mac: Optional[str] = data.get(CONF_CLIENT_MAC)

    # ---------------------- Polling ----------------------

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll the TV, unless it is switched off meanwhile: then the poll says nothing
        about the TV any more, whether it succeeds or fails, and the off state stays."""
        started = time.monotonic()
        try:
            data = await self._async_poll(started)
        except Exception:
            if not self._switched_off_since(started):
                raise
        else:
            if not self._switched_off_since(started):
                return data
        _LOGGER.debug("Loewe TV was switched off during the poll; discarding its result")
        self._clear_now_playing()
        return self.data

    def _switched_off_since(self, moment: float) -> bool:
        """The TV has accepted a power-off key after `moment` (time.monotonic)."""
        return self._power_off_at > moment

    async def _async_poll(self, started: float) -> dict[str, Any]:
        """Poll TV for current state and cache derived values."""
        _LOGGER.debug(
            "Polling Loewe TV (ClientId=%s, FCID=%s, UUID=%s)",
            redact.ident(self.client_id),
            redact.ident(self.fcid),
            redact.mac(self.client_mac),
        )

        # --- Step 1: status first (determines power/session validity).
        # _safe_request repairs the session itself if the reply comes back empty.
        read_at = time.time()
        status_resp = await self._safe_request("GetCurrentStatus")
        if status_resp is None:
            self._timers_checked_at = float("-inf")  # read them as soon as it answers again
        if status_resp is None and self.data is not None:
            if time.monotonic() - self._power_on_at < POWER_ON_GRACE:
                # Asked to power on and now off the network: it is booting
                # (picture on, control not ready yet). Report it on.
                _LOGGER.debug("Loewe TV not answering after power-on; reporting it on while it boots")
                device = {**(self.data.get("device") or {}), "ha_state": MediaPlayerState.ON}
                return {**self.data, "device": device}
            if (
                time.monotonic() - self._last_on_at < RECONNECT_GRACE
                and time.monotonic() - self._power_off_at >= RECONNECT_GRACE
            ):
                _LOGGER.debug("Loewe TV briefly not answering; keeping the last state")
                return self.data
        if status_resp is None:
            # TV in deep sleep or network unreachable -> report OFF
            if self._reachable:
                _LOGGER.info("Loewe TV at %s is not responding; treating it as off", self.soap.host)
                self._reachable = False
            self._was_on = False  # answering again, it has been switched on
            self._clear_now_playing()
            if time.monotonic() - self._answered_at >= RECONNECT_GRACE:
                self._drop_finished_timers()
            return {
                "status": {"ha_state": MediaPlayerState.OFF},
                "playback": {},
                "device": {
                    "ha_state": MediaPlayerState.OFF,
                    "volume": None,
                    "mute": None,
                    **self._sound_data(),
                },
                "timers": self.timers,
            }

        if not self._reachable:
            _LOGGER.info("Loewe TV at %s is responding again", self.soap.host)
            self._reachable = True
        self._start_failed = False
        self._answered_at = time.monotonic()

        status = parsers.parse_status(status_resp)
        if not status:
            raise UpdateFailed("Loewe TV returned an empty status, even after re-pairing")
        is_on = status.get("ha_state") == MediaPlayerState.ON
        switched_on = is_on and not self._was_on
        switched_off = self._was_on and not is_on
        if is_on:
            self._last_on_at = time.monotonic()
            if switched_on:
                # Each power-on is a fresh boot that can hand out placeholder
                # names again: give the retries a new round, the first one
                # AV_NAMES_RETRY after it came on
                self._av_names_attempts = 0
                self._av_names_checked_at = time.monotonic()
        else:
            # Not answering after this, the TV is off. If it has not been on since the
            # power-on key, it is still to start, and only then POWER_ON_GRACE goes on
            # (_was_on cannot tell: a power-off from here leaves it as it was).
            if self._last_on_at > self._power_on_at:
                self._power_on_at = float("-inf")
            self._last_on_at = float("-inf")
        self._was_on = is_on

        # After status is valid, ensure we have sources and channels
        if not self._sources_loaded:
            try:
                await self.async_refresh_sources()
            except Exception as e:
                _LOGGER.debug("Unable to refresh sources: %s", e)
        elif is_on:
            if switched_on:
                self._schedule_channel_lists_read()
            await self._async_retry_av_names()

        # Timers are readable in standby too, but unless it is recording, the TV
        # stops answering soon after it was switched off
        if (
            switched_off
            or time.monotonic() - self._timers_checked_at >= TIMERS_POLL_INTERVAL
            or (self._timers_due_at and time.time() >= self._timers_due_at)
        ):
            await self.async_refresh_timers()

        # --- Step 2: remaining calls only if status was valid
        playback_resp = await self._safe_request("GetCurrentPlayback")
        device = await self.async_get_device_data()
        volume_resp = await self._safe_request("GetVolume")
        mute_resp = await self._safe_request("GetMute")
        if is_on:
            self._sound_outputs = parsers.parse_sound_outputs(await self._safe_request("GetSettings"))

        playback = parsers.parse_playback(playback_resp)
        volume = parsers.parse_volume(volume_resp)
        mute = parsers.parse_mute(mute_resp)

        # Remember the last TV channel (not an AV input, nor a recording, whose
        # locator reads "[DR+ URI]" while it plays)
        if playback and (locator := playback.get("Locator")):
            if locator.startswith("channel://") and not self._is_av_locator(locator):
                if locator != self.last_tv_locator:
                    _LOGGER.debug("Updating last TV locator to %s", locator)
                    self.last_tv_locator = locator
        settled = await self._async_follow_playback(status, playback, read_at, started)

        # --- Step 3: update cached state
        # GetCurrentStatus carries no locator; the active one comes from GetCurrentPlayback
        if settled and not self.is_timeshift:  # which leaves the channel as it was
            self.current_locator = playback.get("Locator") or self.current_locator
        if status.get("ha_state") == MediaPlayerState.ON:
            await self._async_refresh_av_names_on_input()

        # Now playing: only while the TV is actually on (standby still answers playback)
        if status.get("ha_state") == MediaPlayerState.ON and not self._switched_off_since(started):
            if settled and not self.is_timeshift:
                self.current_channel = self.lookup_channel(
                    playback.get("Locator"), playback.get("MediaItemUuid")
                )
            await self._async_update_events()
        else:
            self._clear_now_playing()
        self._device_info = device or self._device_info
        self.device_name = device.get("NetworkHostName") or self.device_name

        if tvmac := parsers.device_mac(device):
            self.tv_mac = tvmac
        if (macs := parsers.wake_macs(device)) and macs != self.wake_macs:
            self.wake_macs = macs
            self._persist_wake_macs()

        data = {
            "status": status,
            "playback": playback,
            "channel": self.current_channel,
            "event": self.current_event,
            "next_event": self.next_event,
            "artwork": self.artwork,
            "device": {
                "ha_state": status.get("ha_state", "unknown"),
                "volume": volume,
                "mute": mute,
                **self._sound_data(),  # may be newer than this poll's own reading
            },
            "timers": self.timers,
        }

        return data

    @property
    def _registered_name(self) -> Optional[str]:
        """The TV's name as Home Assistant knows it from an earlier start, for as long as the
        TV has not answered; None if that is only an entry's default title, "Loewe TV (<host>)"."""
        devices = dr.async_entries_for_config_entry(dr.async_get(self.hass), self._entry.entry_id)
        name = next((d.name for d in devices if (DOMAIN, self._entry.entry_id) in d.identifiers), None)
        return None if name and name.startswith("Loewe TV (") else name

    @property
    def device_info(self) -> DeviceInfo:
        """Device registry info shared by all of this TV's entities."""
        device = self._device_info or {}
        # The TV's network MAC addresses: the device page shows them, and DHCP
        # discovery recognises the TV by them under any host name
        macs = self.wake_macs or ([self.tv_mac] if self.tv_mac else [])
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            connections={(CONNECTION_NETWORK_MAC, format_mac(mac)) for mac in macs},
            name=self.device_name or self._registered_name or self._entry.title or "Loewe TV",
            manufacturer="Loewe",
            model=device.get("Chassis") or "TV",
            sw_version=device.get("SW-Version") or None,
        )

    # ---------------------- Session Management ----------------------

    async def async_request_access(self, app_name: str) -> dict[str, Any] | None:
        """Pair with the TV and store session IDs."""
        result = await self.soap.request_access(app_name)
        if result and result.get("State", "").lower() == "accepted":
            self.client_id = result.get("ClientId")
            self.fcid = result.get("fcid")
            _LOGGER.debug(
                "Session established: ClientId=%s, FCID=%s",
                redact.ident(self.client_id), redact.ident(self.fcid),
            )
            self._persist_session()
        else:
            _LOGGER.warning("RequestAccess failed or rejected: %s", redact.result(result))
        return result

    async def _repair_session(self) -> bool:
        """Re-request pairing if the TV invalidates current session."""
        _LOGGER.debug("Attempting session repair (RequestAccess)")
        result = await self.async_request_access("HomeAssistant")

        # If initial result is pending, wait briefly and retry once
        if result and result.get("State", "").lower() == "pending":
            _LOGGER.debug("Session repair returned 'Pending' – waiting to retry")
            await asyncio.sleep(0.5)
            result = await self.async_request_access("HomeAssistant")

        ok = bool(result and result.get("State", "").lower() == "accepted")
        self._session_renewals += ok
        _LOGGER.debug("Session repair %s", "successful" if ok else f"failed: {redact.result(result)}")
        return ok

    def _persist_wake_macs(self) -> None:
        """Store the Wake-on-LAN addresses, needed while the TV does not answer."""
        if self._entry and self._entry.data.get(CONF_TV_WAKE_MACS) != self.wake_macs:
            self.hass.config_entries.async_update_entry(
                self._entry, data={**self._entry.data, CONF_TV_WAKE_MACS: self.wake_macs}
            )

    def _persist_session(self) -> None:
        """Store a renewed ClientId/fcid so it survives a restart."""
        if not self._entry:
            return
        if (
            self._entry.data.get(CONF_CLIENT_ID) == self.client_id
            and self._entry.data.get(CONF_FCID) == self.fcid
        ):
            return
        self.hass.config_entries.async_update_entry(
            self._entry,
            data={**self._entry.data, CONF_CLIENT_ID: self.client_id, CONF_FCID: self.fcid},
        )

    async def _send(
        self, action: str, extra_xml: str, timeout: Optional[float] = None
    ) -> Optional[str]:
        """Send one SOAP action using the current session IDs (`timeout`: the client's default)."""
        _LOGGER.debug(
            "SOAP request(%s): using ClientId=%s, FCID=%s",
            action, redact.ident(self.client_id), redact.ident(self.fcid)
        )
        body = self.soap.build_body(
            action,
            fcid=self.fcid,
            client_id=self.client_id,
            extra_xml=extra_xml,
        )
        if timeout is None:
            return await self.soap.request(action, body)
        return await self.soap.request(action, body, timeout=timeout)

    async def _safe_request(
        self, action: str, *, extra_xml: str = "", timeout: Optional[float] = None
    ) -> Optional[str]:
        """Perform a SOAP call, re-pairing once if a Get* call returns an empty reply.

        The TV answers Get* calls made with an expired ClientId with an empty
        <XXXResponse>. Commands are not retried because some of them (e.g.
        ZapToMedia) legitimately reply with an empty body; for keys see
        _async_send_key. Network failures
        (None) are not retried either: the TV is simply off or unreachable.
        """
        options = {} if timeout is None else {"timeout": timeout}
        resp = await self._send(action, extra_xml, **options)
        if action.startswith("Get") and parsers.is_empty_response(resp):
            _LOGGER.debug("SOAP %s returned an empty response; attempting session repair", action)
            if await self._repair_session():
                resp = await self._send(action, extra_xml, **options)
        return resp

    async def async_get_device_data(self) -> dict[str, Any]:
        """Return parsed GetDeviceData (chassis, software version, MACs, host name)."""
        return parsers.parse_device_data(await self._safe_request("GetDeviceData"))

    @staticmethod
    def source_port(locator: str) -> Optional[str]:
        """Port id of an AV input from its locator ("channel://3:hdmi3:sl..." -> "hdmi3").

        The TV renames an input after the HDMI-CEC device on it (an Xbox shows as
        "XBOX"), so the name changes when the device is swapped; the port doesn't.
        """
        parts = locator.removeprefix("channel://").split(":")
        return parts[1].lower() if len(parts) >= 3 and parts[1] else None

    @property
    def current_source_port(self) -> Optional[str]:
        """Port id of the active AV input (e.g. "hdmi3"), or None when not on an AV input."""
        loc = self.current_locator
        if not loc or self.playback_mode == "drplus":
            return None
        if any(src["locator"] == loc for src in self.available_sources):
            return self.source_port(loc)
        return None

    @property
    def current_source_name(self) -> Optional[str]:
        """Name of the active input: an AV source name, "TV", "Recording", or None if unknown."""
        if self.is_recording:
            return "Recording"
        if self.is_timeshift:
            return "TV"
        loc = self.current_locator
        if not loc:
            return None
        for src in self.available_sources:
            if src["locator"] == loc:
                return src["name"]
        if loc == self.last_tv_locator:
            return "TV"
        return None

    # ---------------------- Volume / Mute / Remote ----------------------

    async def async_set_volume(self, raw_value: int) -> bool:
        """Send volume set command to Loewe TV."""
        _LOGGER.debug("Setting volume to %s", raw_value)
        extra_xml = f"<{SOAP_PREFIX}:Value>{raw_value}</{SOAP_PREFIX}:Value>"
        resp = await self._safe_request("SetVolume", extra_xml=extra_xml)
        ok = resp and "<SetVolumeResponse" in resp
        _LOGGER.debug("SetVolume success=%s", ok)
        return bool(ok)

    async def async_set_mute(self, mute: bool) -> bool:
        """Send mute toggle to Loewe TV."""
        _LOGGER.debug("Setting mute to %s", mute)
        value = "1" if mute else "0"
        extra_xml = f"<{SOAP_PREFIX}:Value>{value}</{SOAP_PREFIX}:Value>"
        resp = await self._safe_request("SetMute", extra_xml=extra_xml)
        ok = resp and "<SetMuteResponse" in resp
        _LOGGER.debug("SetMute success=%s", ok)
        return bool(ok)

    @property
    def sound_output(self) -> Optional[str]:
        """The HDMI-CEC amplifier the TV plays through (last poll), or None for its own speakers."""
        return ((self.data or {}).get("device") or {}).get("sound_output")

    @property
    def sound_outputs(self) -> Optional[dict[str, Any]]:
        """The sound outputs the TV lists and the active one (see parsers.parse_sound_outputs),
        or None while the TV is off or they can't be read."""
        return ((self.data or {}).get("device") or {}).get("sound_outputs")

    def _sound_data(self) -> dict[str, Any]:
        """The latest reading of the sound outputs, for `data["device"]`."""
        return {
            "sound_output": parsers.active_amplifier(self._sound_outputs),
            "sound_outputs": self._sound_outputs,
        }

    async def async_select_sound_output(self, output: str) -> bool:
        """Switch the sound to one of the TV's `sound_outputs`; True once the TV reports it."""
        index = (self.sound_outputs or {"options": {}})["options"].get(output)
        if index is None:
            return False
        started = time.monotonic()
        _LOGGER.debug("Switching the sound output to %s (%s)", output, index)
        extra_xml = (
            f"<{SOAP_PREFIX}:Name>SoundViaCec</{SOAP_PREFIX}:Name>"
            f"<{SOAP_PREFIX}:Value>{index}</{SOAP_PREFIX}:Value>"
        )
        resp = await self._safe_request("SetSetting", extra_xml=extra_xml)
        if not parsers.is_result_ok(resp):
            _LOGGER.debug("The TV did not accept the sound output %s", output)
            return False

        switched = False
        for read in range(1, SOUND_OUTPUT_READS + 1):
            if read > 1:
                await asyncio.sleep(SOUND_OUTPUT_READ_INTERVAL)
            outputs = parsers.parse_sound_outputs(await self._safe_request("GetSettings"))
            if self.is_off or self._switched_off_since(started):
                _LOGGER.debug("Loewe TV was switched off meanwhile; discarding its sound output")
                return False
            if outputs:
                self._sound_outputs = outputs
                if switched := outputs["active"] == output:
                    break
        _LOGGER.debug("Sound output %s after %s reads: switched=%s", output, read, switched)

        device = {**(self.data.get("device") or {}), **self._sound_data()}
        self.async_set_updated_data({**self.data, "device": device})
        if switched:
            await self.async_request_refresh()  # the volume level and mute state may be the other output's
        return switched

    @property
    def volume_entity(self) -> Optional[str]:
        """The media player that the volume slider goes to instead of the TV, if any.

        That is the chosen amplifier media player, while the TV plays through an
        amplifier and the entity is usable. The TV can't set the amplifier's level
        (SetVolume only changes the TV's own value); its volume and mute keys do
        reach the amplifier over HDMI-CEC.
        """
        if not (self.sound_output and self.amplifier_entity):
            return None
        state = self.hass.states.get(self.amplifier_entity)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, STATE_OFF):
            return None
        return self.amplifier_entity

    async def async_amplifier_set_volume(self, volume_level: float) -> bool:
        """Set the amplifier media player's volume; False if the slider goes to the TV."""
        if (entity_id := self.volume_entity) is None:
            return False
        _LOGGER.debug("Volume via the amplifier: %s set to %s", entity_id, volume_level)
        await self.hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_VOLUME_SET,
            {ATTR_ENTITY_ID: entity_id, ATTR_MEDIA_VOLUME_LEVEL: volume_level},
            blocking=True,
        )
        return True

    async def async_inject_rc_key(
        self, value: int, alphabet: str = RC_ALPHABET, repeat: int = 0
    ) -> bool:
        """Send a remote control key to the TV, as a single press or held down.

        `alphabet` is "l2700" for the remote's keys, "l2700-hdr" for the
        recorder and player keys. With `repeat` greater than 0 the key is held:
        the TV gets that many repeat events between press and release, and on
        the volume and cursor keys each one counts as a further step. The whole
        sequence is one request, so the release can't get lost separately.
        """
        _LOGGER.debug("Sending RC key %s (%s), %s repeat events", value, alphabet, repeat)
        held = ["delayed", *["repeat"] * repeat] if repeat > 0 else []
        events = "".join(
            f'<ltv:RCKeyEvent alphabet="{alphabet}" value="{value}" mode="{mode}"/>'
            for mode in ("press", *held, "release")
        )
        extra = f"<ltv:InputEventSequence>{events}</ltv:InputEventSequence>"
        success = await self._async_send_key(extra)
        _LOGGER.debug("InjectRCKey %s", "succeeded" if success else "failed")
        if success and (alphabet, value) == (RC_ALPHABET, LOEWE_RC_CODES["power_off"]):
            self._show_switched_off()
        if success and alphabet == RC_ALPHABET_HDR:
            self._note_recorder_key(value, held=repeat > 0)
        return success

    async def _async_send_key(self, extra: str) -> bool:
        """Send an InjectRCKey request; again if it met an expired session.

        The TV answers a key in an expired session without content. Another model might
        answer every key like that, and a key must not be pressed twice. So the session
        is checked first, with a request that always has content in a valid one.
        """
        renewals = self._session_renewals
        resp = await self._safe_request("InjectRCKey", extra_xml=extra)
        if not parsers.is_empty_response(resp):
            return bool(resp)
        status = await self._safe_request("GetCurrentStatus")  # renews an expired session
        if not status or parsers.is_empty_response(status):
            return False
        if self._session_renewals == renewals:
            return True
        _LOGGER.debug("The session had expired; sending the key again")
        return bool(await self._safe_request("InjectRCKey", extra_xml=extra))

    async def async_press_key(self, name: str, repeat: int = 0) -> None:
        """Send a key by its name or code (see const.rc_key); an error if the TV doesn't accept it."""
        alphabet, code = rc_key(name)
        if not await self.async_inject_rc_key(code, alphabet, repeat):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="key_not_accepted",
                translation_placeholders={"key": name},
            )

    # ---------------------- Recordings and timeshift ----------------------

    @property
    def is_timeshift(self) -> bool:
        """Live TV is paused, or watched with a delay."""
        return self.playback_mode == "drplus" and self._timeshift is True

    @property
    def is_recording(self) -> bool:
        """A recording plays, or is paused."""
        return self.playback_mode == "drplus" and not self._timeshift

    @property
    def timeshift_delay(self) -> Optional[int]:
        """How far the picture is behind live TV, in whole minutes; None on live TV or if not known."""
        delay = self._clock.delay(time.time()) if self.is_timeshift and self._clock else None
        return None if delay is None else int(delay // 60)

    def media_progress(self, event: dict[str, Any]) -> Optional[tuple[int, int, float]]:
        """Length and position in seconds of the recording, or of the programme `event`, that is
        on the screen, and the Unix time of the position; None if one of them is not known.

        The position is the one at the last change (played on, paused, next programme), so
        that it stays the same between two of them.
        """
        clock = self._clock
        if self.is_recording:
            if not (self._recording_finished and self._recording_length and clock and clock.moment is not None):
                return None
            return self._recording_length, round(clock.moment), clock.at
        if _event_end(event) is None:
            return None
        start, duration = event["start"], event["duration"]
        if not self.is_timeshift:
            return duration, 0, start
        if not clock or clock.moment is None:
            return None
        if clock.moment >= start or clock.paused:
            return duration, max(0, round(clock.moment - start)), clock.at
        return duration, 0, clock.at + start - clock.moment  # it has begun since the last change

    def _forget_playback(self) -> None:
        """What the recorder played is over."""
        self._timeshift = self._clock = self._timeshift_guide = None
        self.playback_paused = False
        self.recording_locator = self.recording_title = None
        self.recording_channel = self.recording_artwork = self._recording_length = None
        self._recording_finished = False

    def _note_recorder_key(self, code: int, *, held: bool) -> None:
        now = time.time()
        key = next((name for name, value in LOEWE_HDR_CODES.items() if value == code), "")
        self._recorder_keys.append((now, HELD if held and key in JUMP_KEYS else key))
        if key in START_KEYS:
            self._paused_or_played_at = now
        self._cancel_key_check()
        self._key_check = async_call_later(
            self.hass, KEY_CHECK_DELAY, HassJob(self._async_check_key, cancel_on_shutdown=True)
        )

    async def _async_check_key(self, _now: datetime) -> None:
        """Read the state again, now that the TV knows of the last recorder key.

        Not with async_request_refresh: that would wait until 10 s after the last request.
        """
        self._key_check = None
        await self.async_refresh()

    def _cancel_key_check(self) -> None:
        if self._key_check:
            self._key_check()
            self._key_check = None

    def _follow_recorder_keys(self, until: float) -> None:
        """Let the clock follow the keys sent up to a time, unless the recorder was left with one."""
        keys = [key for key in self._recorder_keys if key[0] <= until]
        if self._clock and not any(name == "stop" for _, name in keys):
            self._clock.follow_keys(keys)
            self._recorder_keys = self._recorder_keys[len(keys):]

    async def async_recorder_key(self, name: str) -> None:
        """Send a recorder key for the media player, which shows a pause at once.

        Pause leaves the TV paused if it is already: its key would resume playback.
        """
        if name == "pause":
            self._follow_recorder_keys(time.time())
            slow = self._clock and self._clock.slow
            if not slow and (self.playback_paused or (self._clock and self._clock.paused)):
                self.playback_paused = True
                self.async_update_listeners()
                return
        await self.async_press_key(name)
        self._follow_recorder_keys(time.time())
        if name in START_KEYS:
            self.playback_paused = name == "pause"
        self.async_update_listeners()

    async def _async_follow_playback(
        self, status: dict[str, Any], playback: dict[str, Any], read_at: float, started: float
    ) -> bool:
        """Tell live TV, timeshift and recordings apart, from the answers of a poll that began at
        `read_at` (`started`: the same as time.monotonic).

        False if this cannot be told, or the TV still reports what was before a change made
        from Home Assistant: then everything stays as it is.
        """
        if not playback:
            return True  # not answered
        mode = playback.get("Mode")
        if mode == "drplus" and status.get("HdrPlayerState") == "idle":
            # Live TV at the first request, and no longer at the second: ask what it is now
            if self._timeshift:
                self._forget_playback()
            read_at = time.time()
            now = parsers.parse_status(await self._safe_request("GetCurrentStatus"))
            if not now:
                return False  # the next poll will tell
            status = {**status, **{field: now[field] for field in ("HdrPlayerState", "HdrSpeed") if field in now}}
        player, speed = status.get("HdrPlayerState"), status.get("HdrSpeed")
        settled_at = read_at - TV_SETTLES

        if self._recording_started_at > settled_at and player != "playback":
            return False
        if mode == "drplus" and self._zapped_at > settled_at and not self._start_keys():
            return False
        if mode != "drplus":
            self.playback_mode = mode
            self._forget_playback()
            self._recorder_keys = [key for key in self._recorder_keys if key[0] > settled_at]
            self._playback_read_at = read_at
            return True

        self._leave_recorder_with_keys(player, read_at, settled_at)
        if player == "timeshift_playback":
            if self._timeshift is None:
                recording = await self._async_is_recording_in_progress(speed, started)
                if self._zapped_at > read_at or self._recording_started_at > read_at:
                    return False
                if recording:
                    self._timeshift = False
                else:
                    self._begin_timeshift(speed, read_at)
            if not self._timeshift:
                self._recording_length = None  # it grows
        else:
            if self._timeshift:
                self._forget_playback()
            self._timeshift = None
            self._recording_finished = player == "playback"
        self.playback_mode = mode
        self._playback_read_at = read_at
        if not self._clock:
            self._clock = PictureClock(read_at, None, speed == "pause")
        self._follow_recorder_keys(read_at)
        self._follow_speed(speed, read_at, settled_at)
        return True

    def _follow_speed(self, speed: Optional[str], read_at: float, settled_at: float) -> None:
        """Take the pause from the TV, unless a key was sent after it was asked."""
        slow = speed is not None and "_slow" in speed  # such as "forw_slow_medium"
        if not slow and speed not in ("play", "pause"):
            # Winding, or a TV that does not report a pause with its own remote either
            self._clock.lose()
        if speed and self._paused_or_played_at <= read_at:
            paused = slow or speed == "pause"
            self._clock.follow_tv(paused, read_at, settled_at)
            self._clock.slow = slow
            self.playback_paused = paused

    def _start_keys(self) -> list[tuple[float, str]]:
        return [key for key in self._recorder_keys if key[1] in START_KEYS]

    def _leave_recorder_with_keys(self, player: Optional[str], read_at: float, settled_at: float) -> None:
        """Playback that was stopped from Home Assistant and began again since the last poll is a new one."""
        stop = next((key for key in reversed(self._recorder_keys) if key[1] == "stop" and key[0] <= read_at), None)
        if not stop:
            return
        after = self._recorder_keys[self._recorder_keys.index(stop) + 1:]
        if any(name in START_KEYS for _, name in after):
            if player == "timeshift_playback":
                self._forget_playback()
            else:
                self._clock = None  # play goes on with the recording that was stopped
            self._recorder_keys = after
        elif stop[0] <= settled_at:
            self._recorder_keys = after  # the TV has not left the recorder

    async def _async_is_recording_in_progress(self, speed: Optional[str], started: float) -> bool:
        """Whether `timeshift_playback`, which has just begun, is a recording that is still being made.

        The TV reports the same for both. Timeshift begins with the pause or play key, a
        recording from the TV's list does not. If one timer is recording, it is that one.
        """
        if self.recording_locator:
            return True
        if speed == "pause" or self._start_keys():
            return False
        if self._timers_checked_at < started:
            await self.async_refresh_timers()
        recording = [t for t in self.timers or [] if t["attributes"] & parsers.TIMER_ATTR_RECORDING]
        if len(recording) == 1:
            self.recording_title, self.recording_channel = recording[0]["title"], recording[0]["channel"]
        return bool(recording)

    def _begin_timeshift(self, speed: Optional[str], read_at: float) -> None:
        """Live TV was paused: with the first key sent since the last poll, else at this poll."""
        self._forget_playback()
        self._timeshift = True
        if not self.current_channel:
            self.current_locator = None  # an input, which is not on the screen any more
        if keys := self._start_keys():
            at, key = keys[0]
            self._clock = PictureClock(at, at, key == "pause", key_at=at)
            if any(key[0] < at for key in self._recorder_keys):
                self._clock.lose()  # wound before that
            self._recorder_keys = [key for key in self._recorder_keys if key[0] > at]
        else:
            known = read_at - self._playback_read_at <= TIMESHIFT_START_KNOWN
            self._clock = PictureClock(read_at, read_at if known else None, speed == "pause")

    async def async_play_recording(
        self, locator: str, title: Optional[str], channel: Optional[str], artwork: Optional[str]
    ) -> bool:
        """Play a recording of the TV's archive.

        With some the TV goes on where they were stopped last, with others it begins again,
        and it does not say which. So the position is only known for one without such a place.
        """
        recording: dict[str, Any] = {}
        try:
            async with asyncio.timeout(ARCHIVE_TIMEOUT):
                recordings = await self.async_get_recordings()
            recording = next((rec for rec in recordings if rec["locator"] == locator), {})
        except (TimeoutError, HomeAssistantError) as err:
            _LOGGER.debug("Playing the recording without its position: %r", err)

        def begin() -> None:
            # The TV reports only "a recording" while it plays; remember which. Shown now
            # rather than at the next poll: the mode only reads "drplus" once it has switched.
            now = time.time()
            self._forget_playback()
            self._recorder_keys = []
            self.playback_mode = "drplus"
            self.recording_locator = locator
            self.recording_title = recording.get("title") or title
            self.recording_channel = recording.get("channel") or channel
            self.recording_artwork = artwork
            self._recording_started_at = now
            self._zapped_at = float("-inf")
            length, position = recording.get("duration"), recording.get("resume")
            if position == 0 and length and not self.is_off:
                self._recording_length = length
                self._clock = PictureClock(now, 0, length=length)
            _LOGGER.debug("Recording of %s s started at %s s", length, position)

        if not await self._async_zap(locator, begin):
            return False
        self.async_update_listeners()
        return True

    def _show_switched_off(self) -> None:
        """Show the TV as off in every entity at once, now that it has accepted the power-off key."""
        self._reachable = True
        self._starting = self._start_failed = False
        self._power_off_at = time.monotonic()
        self._power_on_at = float("-inf")  # not answering no longer means that it is starting up
        self._clear_now_playing()
        data = self.data or {}
        device = {**(data.get("device") or {}), "ha_state": MediaPlayerState.OFF, **self._sound_data()}
        self.async_set_updated_data(
            {**data, "device": device, "channel": None, "event": {}, "next_event": {}, "artwork": None}
        )
        if self._entry:
            self._entry.async_create_background_task(
                self.hass, self._async_read_timers_at_switch_off(), "loewe_timers_at_switch_off"
            )

    async def _async_read_timers_at_switch_off(self) -> None:
        """Read the timers while the TV still answers, without waiting for the next poll."""
        await self.async_refresh_timers()
        if self.data is not None:
            self.data = {**self.data, "timers": self.timers}
            self.async_update_listeners()

    async def async_power_off(self) -> bool:
        """Put the TV into standby with the discrete power-off key.

        A power-on still waiting for the TV to answer is cancelled.
        """
        self._cancel_wake()
        if self._starting or self._start_failed:
            self._starting = self._start_failed = False
            self.async_update_listeners()
        return await self.async_inject_rc_key(LOEWE_RC_CODES["power_off"])

    def _cancel_wake(self) -> None:
        if self._wake_task and not self._wake_task.done():
            _LOGGER.debug("Cancelling the pending power-on")
            self._wake_task.cancel()
        self._wake_task = None

    async def async_shutdown(self) -> None:
        """Cancel a pending power-on, key check or read of the channel lists, then shut the coordinator down."""
        self._cancel_wake()
        self._cancel_key_check()
        if self._lists_task:
            self._lists_task.cancel()
        await super().async_shutdown()

    def _begin_start(self) -> int:
        """The TV is being switched on from here; returns the number of this start."""
        self._start += 1
        self._starting = True
        self._start_failed = False
        self.async_update_listeners()
        return self._start

    def _end_start(self, start: int, *, failed: bool = False) -> None:
        """The TV is on, or it is no use waiting any longer; ignored for all but the latest start."""
        if start != self._start or not self._starting:
            return
        self._starting = False
        self._start_failed = failed
        self.async_update_listeners()

    @property
    def tv_status(self) -> Optional[TVStatus]:
        """What the TV is doing; ON whenever the media player is not off."""
        if not self.data:
            return None
        if not self.is_off:
            return TVStatus.ON
        if self._starting:
            return TVStatus.STARTING
        if self._reachable:
            return TVStatus.STANDBY
        return TVStatus.START_FAILED if self._start_failed else TVStatus.UNREACHABLE

    async def _async_follow_up_power_on(self, start: int) -> None:
        """Poll every 3 s for up to ~30 s after a power-on until the TV reports on or is
        switched off, instead of waiting for the next regular poll."""
        await self._async_poll_until_on()
        self._end_start(start)

    async def _async_poll_until_on(self) -> None:
        started = time.monotonic()
        for _ in range(10):
            await asyncio.sleep(FOLLOW_UP_INTERVAL)
            if self._switched_off_since(started):
                return
            await self.async_refresh()
            device = (self.data or {}).get("device", {})
            if device.get("ha_state") == MediaPlayerState.ON:
                return

    async def _async_send_wake_packets(self) -> None:
        """Send a magic packet to each of the TV's network interfaces.

        The TV may be on LAN or WLAN; a packet to an interface that is not
        connected is simply not received. Entries from earlier versions know only
        the LAN address until the TV has answered once.
        """
        macs = self.wake_macs or ([self.tv_mac] if self.tv_mac else [])
        if not macs:
            _LOGGER.debug("No TV MAC address known; skipping Wake-on-LAN")
            return
        for mac in macs:
            try:
                _LOGGER.debug("Sending Wake-on-LAN to %s", redact.mac(mac))
                await async_send_wol(self.hass, mac)
            except OSError as err:
                _LOGGER.warning("Failed to send Wake-on-LAN packet: %s", err)

    async def async_power_on(self) -> bool:
        """Wake the TV: Wake-on-LAN, then the discrete power-on key once the TV answers.

        Returns right after the magic packets; the wait and the key run in the
        background. A turn-on while one is pending only sends the packets again.
        """
        await self._async_send_wake_packets()
        if not self._entry:
            return False  # only the config flow's coordinator has no entry
        if self._wake_task and not self._wake_task.done():
            _LOGGER.debug("Power-on already pending; sent the Wake-on-LAN packets again")
            return True
        start = self._begin_start()
        self._wake_task = self._entry.async_create_background_task(
            self.hass, self._async_wake_and_power_on(start), "loewe_power_on"
        )
        return True

    async def _async_wake_and_power_on(self, start: int) -> None:
        """Wait until the TV answers the Remote API, then send the power-on key."""
        deadline = time.monotonic() + WAKE_TIMEOUT
        while True:
            started = time.monotonic()
            if await self._safe_request("GetCurrentStatus", timeout=WAKE_CHECK_TIMEOUT) is not None:
                break
            if time.monotonic() >= deadline:
                _LOGGER.warning(
                    "Loewe TV did not answer within %s s after Wake-on-LAN. Switching it on "
                    "from standby needs 'TV einschalten über LAN' (switch TV on via LAN) "
                    "enabled in the TV's network settings",
                    WAKE_TIMEOUT,
                )
                self._end_start(start, failed=True)
                return
            await asyncio.sleep(max(0.0, started + WAKE_CHECK_INTERVAL - time.monotonic()))

        self._follow_power_on(start)
        await self.async_inject_rc_key(LOEWE_RC_CODES["power_on"])

    def _follow_power_on(self, start: int) -> None:
        """Follow the TV as it switches on: from here on, dropping off the network means
        that it is starting up (POWER_ON_GRACE)."""
        self._power_on_at = time.monotonic()
        if self._entry:
            self._entry.async_create_background_task(
                self.hass, self._async_follow_up_power_on(start), "loewe_power_on_follow_up"
            )

    # ---------------------- Sources / Channels ----------------------

    async def async_get_channel_lists(self) -> list[dict[str, Any]]:
        """Retrieve available channel/input lists from the TV."""
        extra = """
            <ltv:QueryParameters>
                <ltv:Range startIndex="0" maxItems="50"/>
            </ltv:QueryParameters>
        """
        resp = await self._safe_request("GetListOfChannelLists", extra_xml=extra)
        return parsers.parse_channel_lists(resp)

    async def async_get_channel_list(self, view_id: str) -> Optional[list[dict[str, str]]]:
        """Retrieve all items of a channel list (AV inputs or TV channels), page by page.

        None if the TV didn't answer for every page. Some TVs ignore the requested
        range and return the whole list in one reply, so duplicate items are
        dropped and a page adding nothing ends the loop.
        """
        items: list[dict[str, str]] = []
        seen: set[str] = set()
        total: Optional[int] = None
        while len(items) < MAX_CHANNELS:
            extra = f"""
                <ltv:ChannelListView>{escape(view_id)}</ltv:ChannelListView>
                <ltv:QueryParameters>
                    <ltv:Range startIndex="{len(items)}" maxItems="{CHANNEL_PAGE_SIZE}" />
                    <ltv:MediaItemInformation>true</ltv:MediaItemInformation>
                    <ltv:MediaItemClass></ltv:MediaItemClass>
                </ltv:QueryParameters>
            """
            resp = await self._safe_request("GetChannelList", extra_xml=extra)
            expected = total
            page, total = parsers.parse_channel_list_page(resp)
            if resp is None or (expected is not None and total is None):
                return None
            new = [item for item in page if item["locator"] not in seen]
            seen.update(item["locator"] for item in new)
            items.extend(new)
            if not new or total is None or len(items) >= total:
                break
        return items

    async def async_get_first_tv_channel(self) -> Optional[str]:
        """Return the locator of the first TV channel (favourites first, then the full list)."""
        if not self._sources_loaded:
            await self.async_refresh_sources()
        for channel in (self.favourite_channels or self.all_channels)[:1]:
            _LOGGER.debug("Using first TV channel: %s", channel["name"])
            return channel["locator"]
        _LOGGER.debug("No TV channels available to zap to")
        return None

    async def async_refresh_sources(self) -> None:
        """
        (Re)load the AV inputs and the TV channel lists.

        View names are prefixed by type (per the API spec): "avlist" for AV
        inputs, "favlist" for favourites and "fastscan" for the full network
        lists. The first AV list is used. A TV with several tuners (e.g. DVB-T
        and satellite) has a favourites list and a full list per tuner, and can
        be tuned from any of them, so every one of those is loaded.
        """
        async with self._lists_lock:
            lists_ = await self.async_get_channel_lists()
            if not lists_:
                _LOGGER.debug("No channel lists available; will retry on the next poll")
                return

            # The AV list is historically named '#3051'; fall back to the view prefix
            avlist = next((c for c in lists_ if c.get("name") == "#3051"), None) or next(
                iter(_lists_of_type(lists_, "avlist")), None
            )

            self._avlist_view = avlist["view"] if avlist else None
            self.available_sources = (await self.async_get_channel_list(avlist["view"]) or []) if avlist else []
            self._av_names_attempts = 0
            self._av_names_checked_at = time.monotonic()
            await self._async_read_channel_lists(lists_)
            self._sources_loaded = True
            await self.logos.async_load()
            _LOGGER.info(
                "Loaded %d AV sources, %d favourite channels, %d channels in total",
                len(self.available_sources), len(self.favourite_channels), len(self.all_channels),
            )

    async def _async_read_channel_lists(self, lists_: list[dict[str, Any]]) -> None:
        """Read the favourites and full lists, and use and store them if every one was read.

        After an incomplete read the lists known so far stay in use. With none
        known, what was read is used, but not stored.
        """
        favourite_views = _lists_of_type(lists_, "favlist")
        channel_views = _lists_of_type(lists_, "fastscan")
        favourites, favourites_complete = await self._async_get_channel_lists_of(favourite_views)
        channels, channels_complete = await self._async_get_channel_lists_of(channel_views)
        # An overview without any TV channel list is no answer either
        complete = bool(favourite_views or channel_views) and favourites_complete and channels_complete
        if not complete:
            _LOGGER.debug("The TV did not answer for all channel lists")
            if self.favourite_lists or self.channel_lists:
                return
        self._use_channel_lists(favourites, channels)
        self.channel_lists_complete = complete
        if complete:
            await self._async_store_channel_lists()

    async def _async_get_channel_lists_of(
        self, lists_: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], bool]:
        """Load the given channel lists as [{"view", "name", "channels"}], leaving out empty
        ones; and whether the TV gave all of them."""
        loaded = []
        complete = True
        for lst in lists_:
            if channels := await self.async_get_channel_list(lst["view"]):
                loaded.append({"view": lst["view"], "name": lst.get("name") or lst["view"], "channels": channels})
            elif channels is None or lst.get("total"):  # not answered, or empty against the overview
                complete = False
        return loaded, complete

    def _use_channel_lists(
        self, favourites: list[dict[str, Any]], channels: list[dict[str, Any]]
    ) -> None:
        self.favourite_lists = favourites
        self.channel_lists = channels
        self.favourite_channels = [c for lst in favourites for c in lst["channels"]]
        self.all_channels = [c for lst in channels for c in lst["channels"]]
        self._index_channels()

    async def _async_store_channel_lists(self) -> None:
        """Keep the lists for the next start, if they changed."""
        lists_ = {"favourites": self.favourite_lists, "all_channels": self.channel_lists}
        if self._channel_store and lists_ != self._stored_lists:
            await self._channel_store.async_save(lists_)
            self._stored_lists = lists_

    async def async_load_stored_channel_lists(self) -> None:
        """Use the lists of the last complete read until the TV has been asked."""
        if not self._channel_store:
            return
        try:
            stored = await self._channel_store.async_load()
        except HomeAssistantError as err:  # e.g. written by a later version
            _LOGGER.warning("Could not read the stored channel lists: %s", err)
            return
        if not stored:
            return
        self._stored_lists = stored
        self._use_channel_lists(stored["favourites"], stored["all_channels"])
        self.channel_lists_complete = True
        await self.logos.async_load()

    def _schedule_channel_lists_read(self) -> None:
        """Read the channel lists again in the background, now that the TV was switched on."""
        if self._entry and (self._lists_task is None or self._lists_task.done()):
            self._lists_task = self._entry.async_create_background_task(
                self.hass, self._async_read_channel_lists_again(), "loewe_channel_lists"
            )

    async def _async_read_channel_lists_again(self) -> None:
        await asyncio.sleep(CHANNEL_LISTS_DELAY)
        if not self._was_on:
            return
        async with self._lists_lock:
            await self._async_read_channel_lists(await self.async_get_channel_lists())
        self.async_update_listeners()

    async def _async_refresh_av_names_on_input(self) -> None:
        """Re-read the AV input names while one is showing (CEC renames, see AV_NAMES_REFRESH)."""
        loc = self.current_locator
        if not self._avlist_view or not loc or not self._is_av_locator(loc):
            self._av_names_locator = None
            return
        if loc == self._av_names_locator and time.monotonic() - self._av_names_refreshed_at < AV_NAMES_REFRESH:
            return
        self._av_names_locator = loc
        self._av_names_refreshed_at = time.monotonic()
        sources = await self.async_get_channel_list(self._avlist_view)
        # Keep the old list if the read failed or came back with boot placeholders
        if sources and not self._has_placeholder_names(sources):
            if [s["name"] for s in sources] != [s["name"] for s in self.available_sources]:
                _LOGGER.debug("AV input names changed: %s", [s["name"] for s in sources])
            self.available_sources = sources

    @staticmethod
    def _has_placeholder_names(sources: list[dict[str, str]]) -> bool:
        return any(src["name"].startswith("#") for src in sources)

    async def _async_retry_av_names(self) -> None:
        """Fetch the AV inputs again if they were loaded with placeholder names."""
        if (
            not self._avlist_view
            or self._av_names_attempts >= AV_NAMES_ATTEMPTS
            or time.monotonic() - self._av_names_checked_at < AV_NAMES_RETRY
            or not self._has_placeholder_names(self.available_sources)
        ):
            return
        self._av_names_attempts += 1
        self._av_names_checked_at = time.monotonic()
        sources = await self.async_get_channel_list(self._avlist_view)
        if sources:
            self.available_sources = sources
            _LOGGER.debug("Reloaded AV source names: %s", [src["name"] for src in sources])

    # ---------------------- Channel lookup / Now playing ----------------------

    def channel_key(self, channel: dict[str, str]) -> str:
        """Key identifying a cached TV channel, e.g. in media browser IDs."""
        return self._channel_key(channel["locator"])

    def channel_by_key(self, key: str) -> Optional[dict[str, str]]:
        return self._channels_by_key.get(key)

    @staticmethod
    def _channel_key(locator: str) -> str:
        """Key identifying a channel independent of the list it was tuned from.

        Locators look like "channel://<pos>:<channel id>:<list id>"; the middle
        part identifies the channel itself.
        """
        parts = locator.split(":")
        return parts[2] if len(parts) > 2 else locator

    def _index_channels(self) -> None:
        """Rebuild the channel lookup tables from the cached lists."""
        self._channels_by_uuid = {}
        self._channels_by_key = {}
        # Favourites last so their entries (and numbering) win
        for channel in [*self.all_channels, *self.favourite_channels]:
            if channel.get("uuid"):
                self._channels_by_uuid[channel["uuid"]] = channel
            self._channels_by_key[self._channel_key(channel["locator"])] = channel

    def _is_av_locator(self, locator: str) -> bool:
        return any(src["locator"] == locator for src in self.available_sources)

    def lookup_channel(
        self, locator: Optional[str], uuid: Optional[str] = None
    ) -> Optional[dict[str, str]]:
        """Return the cached TV channel for a locator/mediaItemUuid, or None (e.g. an AV input)."""
        if not locator or self._is_av_locator(locator):
            return None
        if uuid and (channel := self._channels_by_uuid.get(uuid)):
            return channel
        return self._channels_by_key.get(self._channel_key(locator))

    def find_channel(self, query: str) -> Optional[dict[str, str]]:
        """Find a TV channel or AV input by locator, name (case-insensitive) or favourite number."""
        query = query.strip()
        everything = [*self.favourite_channels, *self.all_channels, *self.available_sources]
        for item in everything:
            if item["locator"] == query:
                return item
        folded = query.casefold()
        for item in everything:
            if item["name"].casefold() == folded:
                return item
        return next((c for c in self.favourite_channels if c.get("number") == query), None)

    def apply_options(self, options: Mapping[str, Any]) -> bool:
        """Use the options (TMDB key, cache on/off, amplifier); True if the artwork source changed."""
        enabled = not options.get(CONF_CACHE_DISABLED, False)
        self.artwork_source.cache.enabled = self.logos.cache.enabled = enabled
        amplifier = options.get(CONF_AMPLIFIER_ENTITY) or None
        if amplifier != self.amplifier_entity:
            self.amplifier_entity = amplifier
            if self.data is not None:
                self.async_update_listeners()  # entities pick up the new volume route
        return self.set_tmdb_key(options.get(CONF_TMDB_API_KEY))

    def set_tmdb_key(self, api_key: Optional[str]) -> bool:
        """Use TMDB for artwork as well (an API key) or not (None/empty); True if changed."""
        if not self.artwork_source.set_tmdb_key(api_key):
            return False
        self.artwork = None
        self._event_expires = 0.0  # look the current programme up on the next poll
        return True

    async def async_programme_image(self, title: Optional[str]) -> tuple[Optional[bytes], Optional[str]]:
        """A programme title's picture (from the image cache, else online), or (None, None)."""
        return await self.artwork_source.async_image(title)

    async def async_channel_logo_image(
        self, channel: Optional[dict[str, str]], tile: bool
    ) -> tuple[Optional[bytes], Optional[str]]:
        """A channel's logo as published, or fitted to a 2:3 browser tile: (PNG, type) or (None, None)."""
        url = self.channel_logo(channel)
        content = await self.logos.async_image(url, tile) if url else None
        return (content, "image/png") if content else (None, None)

    async def async_clear_logo_cache(self) -> None:
        """Delete the cached channel logos; they are fetched again when next shown."""
        await self.logos.async_clear()
        await self.logos.async_load()

    async def async_clear_artwork_cache(self) -> None:
        """Delete the cached programme pictures; titles are looked up again when next shown."""
        await self.artwork_source.async_clear()
        self.artwork = None
        self._event_expires = 0.0  # look the current programme up on the next poll

    async def async_flush_caches(self) -> None:
        """Write the image caches' indexes (last-use times) to disk."""
        await self.artwork_source.cache.async_flush()
        await self.logos.cache.async_flush()

    def channel_logo(self, channel: Optional[dict[str, str]]) -> Optional[str]:
        """Logo URL for a TV channel (matched by name), or None."""
        return self.logos.url_for(channel.get("name")) if channel else None

    async def async_lookup_artwork(self, title: Optional[str]) -> Optional[str]:
        """Artwork for a programme title (TVmaze, and TMDB if set up), or None."""
        return await self.artwork_source.async_lookup(title)

    def _clear_now_playing(self) -> None:
        """Forget what is only known while the TV is on: channel, programme, sound outputs."""
        self._sound_outputs = None
        self.current_channel = None
        self.current_event = {}
        self.next_event = {}
        self.artwork = None
        self._event_locator = None
        self._event_expires = 0.0
        if self.is_timeshift:
            self.playback_mode = None
        self._forget_playback()
        self._recorder_keys = []

    async def _async_update_events(self) -> None:
        """Fetch current/next programme when the channel changes or the programme ends.

        The channel can change while the TV is being asked (another one chosen, the TV
        switched off); what was read is then dropped.
        """
        channel, locator = self.current_channel, self.current_locator
        if not channel:
            self.current_event = {}
            self.next_event = {}
            self.artwork = None
            self._event_locator = None
            return
        if self.is_timeshift:
            await self._async_update_delayed_events(channel)
            return

        now = time.time()
        if locator != self._event_locator:
            self._channel_changed_at = now
        elif now < self._event_expires:
            return

        player = f"<{SOAP_PREFIX}:Player>0</{SOAP_PREFIX}:Player>"
        current = parsers.parse_event(await self._safe_request("GetCurrentEvent", extra_xml=player))
        following = parsers.parse_event(await self._safe_request("GetNextEvent", extra_xml=player))
        # Straight after a channel change the TV can still answer with the
        # previous channel's programme; treat that as "no EPG yet" so it is retried.
        tuned = self._channel_key(locator or "")
        for event in (current, following):
            if event.get("locator") and self._channel_key(event["locator"]) != tuned:
                _LOGGER.debug(
                    "EPG answered for %s, not the tuned channel; retrying", event["locator"]
                )
                current, following = {}, {}
                break
        if not current:
            # The TV's now/next calls sometimes answer empty for a while (seen
            # after playing a recording); the guide still has the programmes
            current, following = await self._async_events_from_guide(channel)
        if self._left_channel(channel):
            return
        self.current_event, self.next_event = current, following
        self._event_locator = locator
        artwork = await self.async_lookup_artwork(current.get("name"))
        if self._left_channel(channel):
            return
        self.artwork = artwork

        end = _event_end(current)
        if end and end > now:
            # Re-check just after the programme ends
            self._event_expires = end + 5
        elif now - self._channel_changed_at < 60:
            # Right after a channel change the TV may not have the EPG yet: retry next poll
            self._event_expires = now
        else:
            self._event_expires = now + 60
        _LOGGER.debug(
            "Now playing on %s: %s (next: %s)",
            channel["name"],
            current.get("name"),
            following.get("name"),
        )

    async def _async_update_delayed_events(self, channel: dict[str, str]) -> None:
        """The programme that was on air when the picture on the screen was broadcast.

        The TV's own now and next are about live TV. The guide is copied once, when timeshift
        begins: the TV may drop programmes that are over.
        """
        if self._timeshift_guide is None:
            self._timeshift_guide = []
            try:
                guide = await self.async_get_guide(channel, include_ended=True)
            except HomeAssistantError as err:
                _LOGGER.debug("Timeshift without a guide: %s", err)
            else:
                if self._left_channel(channel) or not self.is_timeshift:
                    return
                self._timeshift_guide = guide
        moment = self._clock.moment_at(time.time()) if self._clock else None
        if moment is not None:
            current, following = self._programmes_at(moment, channel)
        else:
            current, following = self.current_event, self.next_event
        if self._event_expires and (current, following) == (self.current_event, self.next_event):
            return
        artwork = await self.async_lookup_artwork(current.get("name"))
        if self._left_channel(channel):
            return
        self.current_event, self.next_event, self.artwork = current, following, artwork
        self._event_locator = self.current_locator
        # Back on live TV, a programme that is over is read again
        self._event_expires = _event_end(current) or time.time()

    def _programmes_at(
        self, moment: float, channel: dict[str, str]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """The programme on air at a time and the one after it, from those known and the guide's copy."""
        current, following = self.current_event, self.next_event
        if self._event_locator != self.current_locator:
            current = following = {}  # still those of the channel before
        end = _event_end(current)
        if end and current["start"] <= moment < end:
            return current, following
        on_air, after = _events_at(moment, self._timeshift_guide or [], channel)
        end = _event_end(following)
        if end and following["start"] <= moment < end:
            return following, after
        if current and not _event_end(current) and not on_air:
            return current, following  # the TV does not say when it ends
        return on_air, after

    def _left_channel(self, channel: dict[str, str]) -> bool:
        """The TV has left the channel whose programme was being read.

        The programme known so far is then forgotten too, unless it is already
        the new channel's.
        """
        if self.current_channel == channel:
            return False
        if self._event_locator != self.current_locator:
            self.current_event, self.next_event, self.artwork = {}, {}, None
        return True

    @property
    def current_service_name(self) -> Optional[str]:
        """Channel name when watching TV, otherwise the AV input name."""
        if self.current_channel:
            return self.current_channel["name"]
        return self.current_source_name

    @property
    def is_off(self) -> bool:
        """The TV was off at the last poll: in standby, or not answering (see `reachable`)."""
        device = (self.data or {}).get("device") or {}
        return device.get("ha_state") == MediaPlayerState.OFF

    @property
    def reachable(self) -> bool:
        """The TV answered the last poll; off and reachable is standby."""
        return self._reachable

    async def async_set_channel(self, locator: str) -> bool:
        """Switch the TV to a channel or input; from standby, it switches on with it."""

        def leave_recorder() -> None:
            self._zapped_at = time.time()
            self._recording_started_at = float("-inf")
            self._recorder_keys = []
            if self.playback_mode == "drplus":
                self.playback_mode = None
            self._forget_playback()

        return await self._async_zap(locator, leave_recorder)

    async def _async_zap(self, locator: str, accepted: Callable[[], None]) -> bool:
        """Switch the TV to a locator via ZapToMedia; `accepted` is called once it has agreed."""
        extra = f"""
            <ltv:Player>0</ltv:Player>
            <ltv:Locator>{escape(locator)}</ltv:Locator>
        """
        resp = await self._safe_request("ZapToMedia", extra_xml=extra)

        ok = bool(resp)  # ZapToMedia gives an empty but syntactically valid response on success
        if ok:
            accepted()
        if ok and self.is_off:
            # Nothing to show until the TV reports on; the polls find the channel then
            self._follow_power_on(self._begin_start())
        elif ok:
            # Optimistic update; the next poll fetches the programme for the new channel
            self.current_locator = locator
            self.current_channel = self.lookup_channel(locator)
            if self.current_channel:
                self.last_tv_locator = locator  # remember last TV channel
                self._show_channel(self.current_channel)
            self._event_locator = None
            await self.async_request_refresh()
            if self._entry:
                self._entry.async_create_background_task(
                    self.hass, self._async_follow_up_events(locator), "loewe_epg_follow_up"
                )
        else:
            _LOGGER.debug("ZapToMedia failed for locator %s", locator)

        return ok

    def _show_channel(self, channel: dict[str, str]) -> None:
        """Show the new channel in every entity at once, its programme with the next poll."""
        if self.data is None or self.data.get("channel") == channel:
            return
        self.data = {**self.data, "channel": channel, "event": {}, "next_event": {}, "artwork": None}
        self.async_update_listeners()

    async def _async_follow_up_events(self, locator: str) -> None:
        """After a zap from HA, re-check the programme a few times until the EPG has it.

        The immediate refresh after ZapToMedia usually finds no EPG data yet, and
        coordinator refresh requests are debounced to one per poll interval, so
        only the event calls are repeated here.
        """
        elapsed = 0
        for delay in (2, 2, 3, 3):  # ~2, 4, 7 and 10 s after the zap
            await asyncio.sleep(delay)
            elapsed += delay
            if self.current_locator != locator or not self.current_channel or self.current_event:
                return
            self._event_expires = 0.0  # force a fetch for the same channel
            await self._async_update_events()
            if self.current_event and self.data is not None:
                _LOGGER.debug("Programme found ~%ss after channel change", elapsed)
                self.async_set_updated_data(
                    {
                        **self.data,
                        "event": self.current_event,
                        "next_event": self.next_event,
                        "artwork": self.artwork,
                    }
                )
                return

    async def async_channel_up(self) -> None:
        await self.async_press_key("prog_up")

    async def async_channel_down(self) -> None:
        await self.async_press_key("prog_down")

    # ---------------------- Recording timers ----------------------

    async def async_refresh_timers(self) -> None:
        """Re-read the TV's recording timers (left as they were if the TV doesn't answer)."""
        self._timers_checked_at = time.monotonic()
        timers = parsers.parse_timer_list(await self._safe_request("GetTimerList"))
        if timers is not None:
            await self._async_name_timers(timers)
            self.timers = timers
        now = time.time()
        edges = [
            edge + TIMERS_EDGE_DELAY
            for timer in self.timers or []
            for edge in (timer["start"], timer["end"])
            if edge is not None and edge + TIMERS_EDGE_DELAY > now
        ]
        self._timers_due_at = min(edges, default=0.0)

    def _drop_finished_timers(self) -> None:
        """What is left of the last known timers while the TV is silent.

        None is recording: a TV that records keeps answering, also in standby.
        It goes silent without a list that leaves out the recording it has just
        finished, so timers whose end has passed are dropped here.
        """
        now = time.time()
        self.timers = self.timers and [
            {**timer, "attributes": timer["attributes"] & ~parsers.TIMER_ATTR_RECORDING}
            for timer in self.timers
            if timer["end"] is None or timer["end"] > now
        ]

    async def _async_events_from_guide(
        self, channel: dict[str, str]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """The current and next programme on a channel from the guide, as parse_event dicts."""
        try:
            programmes = await self.async_get_guide(channel)
        except HomeAssistantError:
            return {}, {}
        return _events_at(time.time(), programmes, channel)

    async def _async_name_timers(self, timers: list[dict[str, Any]]) -> None:
        """Give timers the TV left as "Recording" the title of the programme they cover.

        The TV is meant to take the title from the guide, but timers set through
        the API keep the default name (and no EPG event ID).
        """
        for timer in timers:
            if timer["title"] not in (None, "Recording") or timer["start"] is None or timer["end"] is None:
                continue
            channel = self._channels_by_key.get(timer.get("channel_id") or "")
            if not channel:
                continue
            try:
                programmes = await self.async_get_guide(channel, include_ended=True)
            except HomeAssistantError:
                continue

            def overlap(programme: dict[str, Any]) -> int:
                return min(programme["end"], timer["end"]) - max(programme["start"], timer["start"])

            best = max(programmes, key=overlap, default=None)
            if best and overlap(best) > 0:
                timer["title"] = best["title"]

    async def async_record(
        self,
        *,
        programme: Optional[str] = None,
        channel: Optional[str] = None,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        duration: Optional[timedelta] = None,
        repeat: Optional[str] = None,
    ) -> None:
        """Programme a recording on the TV's DR+ recorder.

        Either `programme` ("current" or "next" on the tuned channel, timed from
        the EPG) or `start` plus `end` or `duration` (on `channel`, default the
        tuned one), optionally repeating on weekdays or daily. The TV titles
        such timers "Recording" (async_refresh_timers names them from the
        guide); the archived recording gets the programme's title. Raises ServiceValidationError for bad input and
        HomeAssistantError if the TV refuses or doesn't answer.
        """
        if not programme and start is None:
            raise ServiceValidationError("Give a programme (current or next) or a start time")
        if channel:
            if not self._sources_loaded:
                await self.async_refresh_sources()
            found = self.find_channel(channel)
            tv_channel = self.lookup_channel(found["locator"]) if found else None
            if not tv_channel:
                raise ServiceValidationError(f"No TV channel called {channel!r} on the Loewe TV")
        else:
            tv_channel = self.current_channel
            if not tv_channel:
                raise ServiceValidationError(
                    "The Loewe TV isn't showing a TV channel; give a channel to record"
                )

        now = time.time()
        if programme:
            # During timeshift, the programme on the screen can be over
            if tv_channel is self.current_channel and self.current_event and not self.is_timeshift:
                current, nxt = self.current_event, self.next_event
            else:
                current, nxt = await self._async_events_from_guide(tv_channel)
            event = current if programme == "current" else nxt
            if event.get("start") is None or not event.get("duration"):
                raise ServiceValidationError(f"The TV has no programme information for the {programme} programme")
            begin = event["start"]
            finish = begin + event["duration"]
            if programme == "current":
                # Already started: record from now to the end of the programme
                begin = int(now)
        else:
            if (end is None) == (duration is None):
                raise ServiceValidationError("Give either an end time or a duration")
            begin = int(dt_util.as_timestamp(_local_datetime(start)))
            finish = (
                int(dt_util.as_timestamp(_local_datetime(end)))
                if end is not None
                else begin + int(duration.total_seconds())
            )
            begin = max(begin, int(now))  # already under way: record the rest
        if finish <= max(begin, now):
            raise ServiceValidationError("That recording would already have ended")

        repeat_bits = REPEAT_DAYS.get(repeat or "", 0)

        # The TV quietly accepts a timer it already has (and keeps just one), so
        # check first and say so rather than appear to set it again
        await self.async_refresh_timers()
        channel_id = self._channel_key(tv_channel["locator"])
        for timer in self.timers or []:
            if (
                timer.get("channel_id") == channel_id
                and timer["start"] is not None
                and timer["end"] is not None
                and timer["start"] < finish
                and timer["end"] > begin
            ):
                start_at = dt_util.as_local(dt_util.utc_from_timestamp(timer["start"]))
                raise ServiceValidationError(
                    f"Already set to record: {timer['title']} "
                    f"({tv_channel['name']}, {start_at:%a %d %b %H:%M})"
                )

        extra = (
            f"<{SOAP_PREFIX}:Device>PVR</{SOAP_PREFIX}:Device>"
            f"<{SOAP_PREFIX}:RecordingType>default</{SOAP_PREFIX}:RecordingType>"
            f"<{SOAP_PREFIX}:Locator>{escape(tv_channel['locator'])}</{SOAP_PREFIX}:Locator>"
            f'<{SOAP_PREFIX}:Timer starttime="{begin}" duration="{finish - begin}" repeatDays="{repeat_bits}"/>'
        )
        _LOGGER.debug(
            "Programming a recording on %s from %s for %s s (repeat %s)",
            tv_channel["name"], begin, finish - begin, repeat or "none",
        )
        resp = await self._safe_request("ProgramTimer", extra_xml=extra)
        result = parsers.parse_result(resp)
        if resp is None:
            raise HomeAssistantError("The Loewe TV didn't answer the recording request")
        if result is None:
            # An empty reply: the TV rejected the request without an error code
            raise HomeAssistantError("The Loewe TV refused the recording")
        if result != 0:
            raise HomeAssistantError(f"The Loewe TV refused the recording (error {result})")

        # "Accepted" doesn't guarantee the timer exists (a conflict can need
        # confirming on the TV), so show what the TV now actually has.
        await self.async_refresh_timers()
        if self.data is not None:
            self.async_set_updated_data({**self.data, "timers": self.timers})

    # ---------------------- Programme guide ----------------------

    @staticmethod
    def dvb_triplet(channel: dict[str, str]) -> Optional[tuple[int, int, int]]:
        """(original network ID, transport stream ID, service ID) of a TV channel.

        A channel's mediaItemUuid ends in them as 4 hex digits each, with
        "ffff" between the network and transport stream IDs, e.g.
        "chl0:00-0002233affff104410bf" -> (0x233a, 0x1044, 0x10bf).
        """
        uuid = channel.get("uuid") or ""
        digits = uuid.rsplit("-", 1)[-1]
        if not uuid.startswith("chl") or len(digits) < 16:
            return None
        try:
            return int(digits[-16:-12], 16), int(digits[-8:-4], 16), int(digits[-4:], 16)
        except ValueError:
            return None

    async def async_get_guide(
        self, channel: dict[str, str], *, include_ended: bool = False
    ) -> list[dict[str, Any]]:
        """Programmes on a channel from the one on now to the end of the TV's guide (about a week);
        with include_ended, also those that ended in the last GUIDE_PAST_SECONDS.

        Read from the TV's own EPG table with an iterator; cached for GUIDE_CACHE_SECONDS.
        Raises HomeAssistantError if the channel has no DVB IDs or the TV doesn't answer.
        """
        key = self._channel_key(channel["locator"])
        now = time.time()
        cached = self._guides.get(key)
        if cached and now - cached[0] < GUIDE_CACHE_SECONDS:
            return cached[1] if include_ended else [p for p in cached[1] if p["end"] > now]

        triplet = self.dvb_triplet(channel)
        if not triplet:
            raise HomeAssistantError(f"No guide available for {channel['name']}")
        onid, tsid, sid = triplet

        def selection(field: int, condition: int, value: int) -> str:
            return (
                f"<{SOAP_PREFIX}:Selection><{SOAP_PREFIX}:Field>{field}</{SOAP_PREFIX}:Field>"
                f"<{SOAP_PREFIX}:Condition>{condition}</{SOAP_PREFIX}:Condition>"
                f"<{SOAP_PREFIX}:Value>{value}</{SOAP_PREFIX}:Value></{SOAP_PREFIX}:Selection>"
            )

        fields = "".join(f"<{SOAP_PREFIX}:Field>{f}</{SOAP_PREFIX}:Field>" for f in parsers.EPG_FIELDS)
        # Condition 1 is "equals"; seeking to the first programme whose end
        # (2008) is after a time (condition 5) starts the list there.
        extra = (
            f"<{SOAP_PREFIX}:TableName>de.loewe.sl2.epg</{SOAP_PREFIX}:TableName>"
            f"<{SOAP_PREFIX}:Type>0</{SOAP_PREFIX}:Type>"
            f"<{SOAP_PREFIX}:Selections>{selection(2002, 1, onid)}{selection(2000, 1, sid)}"
            f"{selection(2001, 1, tsid)}</{SOAP_PREFIX}:Selections>"
            f"<{SOAP_PREFIX}:Fields>{fields}</{SOAP_PREFIX}:Fields>"
            f"<{SOAP_PREFIX}:Orders><{SOAP_PREFIX}:Order><{SOAP_PREFIX}:Field>2007</{SOAP_PREFIX}:Field>"
            f"<{SOAP_PREFIX}:Direction>1</{SOAP_PREFIX}:Direction></{SOAP_PREFIX}:Order></{SOAP_PREFIX}:Orders>"
            f"<{SOAP_PREFIX}:NotifyUpdate>NO</{SOAP_PREFIX}:NotifyUpdate>"
            f'<{SOAP_PREFIX}:QueryParameters><{SOAP_PREFIX}:Range startIndex="0" maxItems="{GUIDE_MAX_PROGRAMMES}"/>'
            f"</{SOAP_PREFIX}:QueryParameters>"
            f"<{SOAP_PREFIX}:SeekToContentParameters><{SOAP_PREFIX}:Selections>{selection(2008, 5, int(now) - GUIDE_PAST_SECONDS)}"
            f"</{SOAP_PREFIX}:Selections><{SOAP_PREFIX}:Which>0</{SOAP_PREFIX}:Which>"
            f"<{SOAP_PREFIX}:Offset>0</{SOAP_PREFIX}:Offset><{SOAP_PREFIX}:WindowSize>0</{SOAP_PREFIX}:WindowSize>"
            f"</{SOAP_PREFIX}:SeekToContentParameters>"
        )
        programmes = parsers.parse_guide(await self._safe_request("CreateIterator", extra_xml=extra))
        if programmes is None:
            raise HomeAssistantError(f"The Loewe TV didn't send the guide for {channel['name']}")
        programmes = [{**p, "channel_id": key} for p in programmes if p["end"] > now - GUIDE_PAST_SECONDS]
        self._guides[key] = (now, programmes)
        _LOGGER.debug("Guide for %s: %d programmes", channel["name"], len(programmes))
        return programmes if include_ended else [p for p in programmes if p["end"] > now]


    # ---------------------- Recordings archive ----------------------

    async def async_get_recordings(self) -> list[dict[str, Any]]:
        """The DR+ recorder's recordings, newest first. Raises HomeAssistantError if no answer."""
        extra = (
            f"<{SOAP_PREFIX}:QueryParameters>"
            f'<{SOAP_PREFIX}:Range startIndex="0" maxItems="1000"/>'
            f"</{SOAP_PREFIX}:QueryParameters>"
        )
        recordings = parsers.parse_recordings(await self._safe_request("GetDRPlusArchive", extra_xml=extra))
        if recordings is None:
            raise HomeAssistantError("The Loewe TV didn't send its recordings")
        return recordings


def _event_end(event: dict[str, Any]) -> Optional[int]:
    """When a programme ends, as Unix time; None if the TV does not say."""
    start, duration = event.get("start"), event.get("duration")
    return start + duration if start is not None and duration else None


def _events_at(
    moment: float, programmes: list[dict[str, Any]], channel: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The programme of a guide that is on air at a time and the one after it, as parse_event dicts."""

    def event(programme: Optional[dict[str, Any]]) -> dict[str, Any]:
        if not programme:
            return {}
        return {
            "name": programme["title"],
            "info": programme["description"] or "",
            "start": programme["start"],
            "duration": programme["end"] - programme["start"],
            "locator": channel["locator"],
        }

    on_air = next((p for p in programmes if p["start"] <= moment < p["end"]), None)
    after = next((p for p in programmes if p["start"] >= (on_air["end"] if on_air else moment)), None)
    return event(on_air), event(after)


def _local_datetime(value: datetime) -> datetime:
    """Treat a naive date/time (as service calls usually give) as HA's local time."""
    return value if value.tzinfo else value.replace(tzinfo=dt_util.get_default_time_zone())


def _lists_of_type(lists_: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
    """The TV's lists whose view name starts with `prefix`."""
    return [c for c in lists_ if c["view"].lower().startswith(prefix)]
