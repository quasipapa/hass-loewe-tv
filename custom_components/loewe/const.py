# Modified in 2026 by quasipapa (based on gadgetbazza/hass-loewetv-remoteapi): image cache option, amplifier media player option, identifiers masked in the log, Wake-on-LAN to the LAN and WLAN addresses, select platform, rate and limit of held keys, values of the status sensor.
# Licensed under the Apache License 2.0; see LICENSE.
"""Constants for Loewe TV integration."""

from enum import StrEnum

from homeassistant.const import Platform
from typing import Final, Set

DOMAIN = "loewe"

CONF_HOST = "host"
CONF_RESOURCE_PATH = "resource_path"
CONF_CLIENT_ID = "client_id"
CONF_FCID = "fcid"
CONF_TV_MAC = "tv_mac"
# The TV's network MAC addresses for Wake-on-LAN, the interface in use first
CONF_TV_WAKE_MACS = "tv_wake_macs"
CONF_CLIENT_MAC = "client_mac"

# Options
CONF_TMDB_API_KEY = "tmdb_api_key"
CONF_CACHE_DISABLED = "cache_disabled"
# Media player of the HDMI-CEC amplifier: volume goes there while the TV plays through it
CONF_AMPLIFIER_ENTITY = "amplifier_entity"

DEFAULT_RESOURCE_PATH = "/loewe_tablet_0001"
DEFAULT_POLL_INTERVAL = 10

# Channel lists are fetched in pages of this size, up to MAX_CHANNELS per list
CHANNEL_PAGE_SIZE = 50
MAX_CHANNELS = 2000

# Remote control key codes (based on Loewe RC spec)
LOEWE_RC_CODES: dict[str, int] = {
    "pip": 10,
    "menu": 11,
    "power": 12,      # ON_OFF
    "mute": 13,
    "epg": 15,
    "right": 16,
    "left": 17,
    "vol_down": 20,
    "vol_up": 21,
    "power_on": 22,
    "prog_down": 23,
    "prog_up": 24,
    "power_off": 25,
    "green": 26,
    "red": 27,
    "up": 32,
    "down": 33,
    "pic": 35,
    "ok": 38,
    "blue": 40,
    "yellow": 43,
    "media": 49,      # Home
    "radio": 53,
    "ttx": 60,
    "end": 63,        # Back
    "sound": 64,
    "back": 65,
    "tv_mode": 72,     # TV_MODE_ON
    "radio_mode": 73,  # RADIO_MODE_ON
    "epg_star": 78,
    "info": 79,
    "pip_hash": 88,
    "aspect": 90,
    "timer": 91,
    "recordings": 92,  # DR_ARCHIVE
    "av1": 114,
    "av2": 115,
    "av3": 116,
    "avs": 117,
    "vga": 118,
    "hdmi1": 119,
    "comp": 120,
    "hdmi2": 121,
    "hdmi3": 122,
    "hdmi4": 123,
    "video": 124,
    "spdif_in": 125,
}

# Friendlier names accepted by remote.send_command (digits 0-9 are sent as-is)
LOEWE_RC_ALIASES: dict[str, str] = {
    "on_off": "power",
    "volume_up": "vol_up",
    "volume_down": "vol_down",
    "channel_up": "prog_up",
    "channel_down": "prog_down",
    "guide": "epg",
    "select": "ok",
    "enter": "ok",
    "home": "media",
    "exit": "end",
    "text": "ttx",
    "teletext": "ttx",
    "dr_archive": "recordings",
}


RC_ALPHABET = "l2700"

# Recorder (DR+) and player keys: a separate alphabet in the Remote API spec
# (9.4.1.2), so they can't be sent as l2700 codes
RC_ALPHABET_HDR = "l2700-hdr"
LOEWE_HDR_CODES: dict[str, int] = {
    "pause": 41,
    "rewind": 50,
    "fast_forward": 52,
    "play": 53,
    "stop": 54,
    "record": 55,
}
LOEWE_HDR_ALIASES: dict[str, str] = {
    "rew": "rewind",
    "ff": "fast_forward",
    "fastforward": "fast_forward",
    "rec": "record",
}

# A held key (hold_secs of remote.send_command): repeat events per second, each
# one step on the volume and cursor keys, and the longest hold sent, because a
# hold is one request that can't be cancelled
HOLD_REPEATS_PER_SECOND = 5
MAX_HOLD_SECS = 10


def rc_code(name: str) -> int | None:
    """Return the l2700 key code for a key name, alias or numeric string, else None."""
    key = name.strip().lower()
    key = LOEWE_RC_ALIASES.get(key, key)
    if key in LOEWE_RC_CODES:
        return LOEWE_RC_CODES[key]
    return int(key) if key.isdigit() else None


def rc_key(name: str) -> tuple[str, int] | None:
    """Return (alphabet, code) for any key name or alias, l2700 or recorder, else None."""
    key = name.strip().lower()
    key = LOEWE_HDR_ALIASES.get(key, key)
    if key in LOEWE_HDR_CODES:
        return RC_ALPHABET_HDR, LOEWE_HDR_CODES[key]
    code = rc_code(name)
    return (RC_ALPHABET, code) if code is not None else None


class TVStatus(StrEnum):
    """What the TV is doing, finer than the media player's on and off."""

    ON = "on"
    STANDBY = "standby"
    STARTING = "starting"
    START_FAILED = "start_failed"  # not answering since a turn-on 90 s or more ago
    UNREACHABLE = "unreachable"  # not answering: deep standby, no power or no network


# Platforms supported by this integration
PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.MEDIA_PLAYER,
    Platform.REMOTE,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.SENSOR,
]

# SOAP core constants
SOAP_PORT = 905
SOAP_BASE_URL = "http://{host}:{port}{path}"
SOAP_SERVICE = "urn:loewe.de:RemoteTV:Tablet"
SOAP_PREFIX = "ltv"

# Fields that should never be exposed in plain text (diagnostics redact them, logs mask them)
TO_REDACT: Final[Set[str]] = {
    CONF_CLIENT_ID,
    "ClientId",  # Loewe API variant
    CONF_FCID,
    CONF_TV_MAC,
    CONF_CLIENT_MAC,
    "MAC-Address",
    "MAC-Address-LAN",
    "MAC-Address-WLAN",
    "MAC-Address-BT",
    "DeviceUUID",  # the Home Assistant host's MAC, sent when pairing
    "Location",
    "OwnVolumeId",  # a version 1 UUID: its last block is the TV's MAC
    "unique_id",  # the TV's MAC
    CONF_TMDB_API_KEY,
}
