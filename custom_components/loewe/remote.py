# Modified in 2026 by quasipapa (based on gadgetbazza/hass-loewetv-remoteapi): power-on over WLAN, held keys (hold_secs), no poll right after a power-off.
# Licensed under the Apache License 2.0; see LICENSE.
"""Remote platform for Loewe TV (to send RC keys)."""

from __future__ import annotations
import asyncio
import logging
from collections.abc import Iterable
from typing import Any

from homeassistant.components.media_player import MediaPlayerState
from homeassistant.components.remote import RemoteEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import HOLD_REPEATS_PER_SECOND, MAX_HOLD_SECS, rc_key
from .coordinator import LoeweConfigEntry, LoeweTVCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: LoeweConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Loewe TV remote entity from a config entry."""
    async_add_entities([LoeweTVRemote(entry.runtime_data, entry)])


class LoeweTVRemote(CoordinatorEntity[LoeweTVCoordinator], RemoteEntity):
    """Representation of Loewe TV Remote for sending RC keys."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = None  # like other HA TV remotes, the entity takes the device's name

    def __init__(self, coordinator: LoeweTVCoordinator, entry: LoeweConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_remote"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        """The remote is on when the TV is on (standby counts as off)."""
        if not self.coordinator.data:
            return None
        state = (self.coordinator.data.get("device") or {}).get("ha_state")
        return state == MediaPlayerState.ON

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Wake the TV: Wake-on-LAN, then the power-on key once the TV answers (in the background)."""
        await self.coordinator.async_power_on()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Put the TV into standby.

        No refresh here: right after the key the TV may still say that it is on.
        """
        await self.coordinator.async_power_off()

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """Send RC keys by name or alias (see LOEWE_RC_CODES / LOEWE_RC_ALIASES and
        the recorder keys LOEWE_HDR_CODES / LOEWE_HDR_ALIASES) or numeric l2700 code.

        Honours num_repeats, delay_secs (between key presses) and hold_secs,
        which holds every press: it sets the number of repeat events the TV
        gets, not how long this action takes.
        """
        num_repeats: int = kwargs.get("num_repeats", 1)
        delay_secs: float = kwargs.get("delay_secs", 0.5)
        hold_secs: float = kwargs.get("hold_secs", 0)

        if hold_secs > MAX_HOLD_SECS:
            _LOGGER.warning(
                "A key is held for %s seconds at most; hold_secs %s is shortened", MAX_HOLD_SECS, hold_secs
            )
            hold_secs = MAX_HOLD_SECS
        # At least one repeat event: without one it would be a single press
        repeat = max(1, round(hold_secs * HOLD_REPEATS_PER_SECOND)) if hold_secs > 0 else 0

        keys: list[tuple[str, tuple[str, int]]] = []
        for cmd in [command] if isinstance(command, str) else command:
            if (key := rc_key(cmd)) is None:
                _LOGGER.warning("Invalid RC key: %s", cmd)
                continue
            keys.append((cmd, key))

        # Each key is repeated num_repeats times before the next key (unchanged behaviour)
        presses = [key for key in keys for _ in range(num_repeats)]
        for index, (cmd, (alphabet, code)) in enumerate(presses):
            if index and delay_secs:
                await asyncio.sleep(delay_secs)
            _LOGGER.debug("LoeweTV: Sending RC key %s/%s (%s)", alphabet, code, cmd)
            await self.coordinator.async_inject_rc_key(code, alphabet, repeat)
