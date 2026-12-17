# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Select platform for Loewe TV: one drop-down list of channels per channel list."""

from __future__ import annotations
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import LoeweConfigEntry, LoeweTVCoordinator
from .parsers import channel_title


async def async_setup_entry(
    hass: HomeAssistant, entry: LoeweConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up a select for each channel list, also for lists that become known later."""
    coordinator = entry.runtime_data
    added: set[str] = set()

    @callback
    def add_new_lists() -> None:
        has_favourites = bool(coordinator.favourite_lists)
        new = [
            LoeweTVChannelSelect(coordinator, entry.entry_id, lst["view"], "Favourites", enabled=True)
            for lst in coordinator.favourite_lists
            if lst["view"] not in added
        ]
        # Whether full lists start enabled depends on the favourites, so wait until those are known
        if has_favourites or coordinator.channel_lists_complete:
            new += [
                LoeweTVChannelSelect(
                    coordinator, entry.entry_id, lst["view"], "All channels", enabled=not has_favourites
                )
                for lst in coordinator.channel_lists
                if lst["view"] not in added
            ]
        if new:
            added.update(select.view for select in new)
            async_add_entities(new)

    add_new_lists()
    entry.async_on_unload(coordinator.async_add_listener(add_new_lists))


class LoeweTVChannelSelect(CoordinatorEntity[LoeweTVCoordinator], SelectEntity):
    """The channels of one of the TV's lists; the option is the channel being watched."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:television"

    def __init__(
        self, coordinator: LoeweTVCoordinator, entry_id: str, view: str, kind: str, *, enabled: bool
    ) -> None:
        super().__init__(coordinator)
        self.view = view  # identifies the list, also when the user renames it
        self._kind = kind
        self._attr_unique_id = f"{entry_id}_channels_{view}"
        self._attr_entity_registry_enabled_default = enabled
        self._list: dict[str, Any] | None = None
        self._channels: dict[str, dict[str, str]] = {}  # option -> channel
        self._attr_options = []
        self._update()

    @property
    def device_info(self) -> DeviceInfo:
        return self.coordinator.device_info

    @property
    def available(self) -> bool:
        """Available while the TV has the list, also when the TV is off."""
        return super().available and self._list is not None

    @property
    def entity_picture(self) -> str | None:
        """The logo of the channel being watched."""
        channel = self._channels.get(self.current_option or "")
        if not channel or not self.coordinator.logo_thumbnail:
            return None
        return self.coordinator.logo_thumbnail(channel)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update()
        super()._handle_coordinator_update()

    def _update(self) -> None:
        lists_ = [*self.coordinator.favourite_lists, *self.coordinator.channel_lists]
        current = next((lst for lst in lists_ if lst["view"] == self.view), None)
        if current is not None and current is not self._list:
            self._attr_name = f"{self._kind} {current['name']}"
            self._channels = _options(current["channels"])
            self._attr_options = list(self._channels)
        self._list = current
        self._attr_current_option = self._watched_option()

    def _watched_option(self) -> str | None:
        """The option of the channel being watched, if it is in this list."""
        watched = self.coordinator.current_channel
        if not watched:
            return None
        key = self.coordinator.channel_key(watched)
        for option, channel in self._channels.items():
            if self.coordinator.channel_key(channel) == key:
                return option
        uuid = watched.get("uuid")
        return next((o for o, c in self._channels.items() if uuid and c.get("uuid") == uuid), None)

    async def async_select_option(self, option: str) -> None:
        """Switch the TV to the channel, by its entry in this list; in standby, it switches on."""
        if self.coordinator.is_off and not self.coordinator.reachable:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="tv_is_off")
        if not await self.coordinator.async_set_channel(self._channels[option]["locator"]):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="channel_not_switched",
                translation_placeholders={"channel": option},
            )


def _options(channels: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """The channels by option text; a repeated text gets a counter, e.g. "5. Test (2)"."""
    options: dict[str, dict[str, str]] = {}
    for channel in channels:
        title = option = channel_title(channel)
        count = 1
        while option in options:
            count += 1
            option = f"{title} ({count})"
        options[option] = channel
    return options
