# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Mask MAC addresses and session identifiers before they reach the log.

Logs are shared in public issues; diagnostics already redact the same keys
(const.TO_REDACT). A short ending stays readable so two values can still be
told apart while debugging. Only log output is masked: the values that are
stored and sent to the TV stay complete.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Optional

from homeassistant.helpers.redact import REDACTED, partial_redact

from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_MAC,
    CONF_FCID,
    CONF_TV_MAC,
    TO_REDACT,
)

MAC_KEYS = frozenset({
    CONF_TV_MAC,
    CONF_CLIENT_MAC,
    "MAC-Address",
    "MAC-Address-LAN",
    "MAC-Address-WLAN",
    "MAC-Address-BT",
    "DeviceUUID",
    "unique_id",
})
# Masked like a session identifier: the TV's volume ID ends in its MAC address
IDENT_KEYS = frozenset({CONF_CLIENT_ID, "ClientId", CONF_FCID, "OwnVolumeId"})

# <prefix:Name attr="…">text</prefix:Name> for every key in TO_REDACT
_ELEMENT = re.compile(
    r"<(?P<tag>(?:[\w.-]+:)?(?P<name>"
    + "|".join(re.escape(key) for key in sorted(TO_REDACT, key=len, reverse=True))
    + r"))(?P<attrs>\s[^>]*)?>(?P<text>[^<]*)</(?P=tag)>"
)


def mac(value: Any) -> str:
    """A MAC address with only its last two bytes readable: aa:bb:cc:dd:ee:ff → ***ee:ff."""
    if isinstance(value, str) and not re.search(r"[:-]", value):
        return partial_redact(value, unmasked_prefix=0, unmasked_suffix=4)
    return partial_redact(value, unmasked_prefix=0, unmasked_suffix=5)


def ident(value: Any) -> str:
    """A ClientId, fcid or volume ID with only its last four characters readable."""
    return partial_redact(value, unmasked_prefix=0, unmasked_suffix=4)


def _mask(key: str, value: Any) -> Any:
    if key in MAC_KEYS:
        return mac(value)
    if key in IDENT_KEYS:
        return ident(value)
    return REDACTED


def result(data: Optional[Mapping[str, Any]]) -> Optional[dict[str, Any]]:
    """A copy of a parsed TV answer with every identifier masked."""
    if data is None:
        return None
    return {
        key: _mask(key, value) if key in TO_REDACT else value
        for key, value in data.items()
    }


def soap(xml: Optional[str]) -> Optional[str]:
    """A SOAP message with the text of every identifier element masked."""
    if not xml:
        return xml
    return _ELEMENT.sub(
        lambda m: (
            f"<{m['tag']}{m['attrs'] or ''}>{_mask(m['name'], m['text'])}</{m['tag']}>"
        ),
        xml,
    )
