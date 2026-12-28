# Modified in 2026 by quasipapa (based on gadgetbazza/hass-loewetv-remoteapi): options menu with settings, image cache switch and cache clearing, amplifier media player, identifiers masked in the log, Wake-on-LAN addresses stored, DHCP discovery, setup by host name.
# Licensed under the Apache License 2.0; see LICENSE.
"""Config flow for Loewe TV integration."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

try:  # Home Assistant 2025.1 and later
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
except ImportError:  # the minimum version (hacs.json)
    from homeassistant.components.dhcp import DhcpServiceInfo

from .const import (
    DOMAIN,
    CONF_HOST,
    CONF_RESOURCE_PATH,
    CONF_CLIENT_ID,
    CONF_FCID,
    CONF_TV_MAC,
    CONF_TV_WAKE_MACS,
    CONF_CLIENT_MAC,
    CONF_TMDB_API_KEY,
    CONF_CACHE_DISABLED,
    CONF_AMPLIFIER_ENTITY,
    DEFAULT_RESOURCE_PATH,
)
from . import redact
from .coordinator import LoeweTVCoordinator
from .network import async_get_device_mac
from .parsers import device_mac, wake_macs
from .artwork import ProgrammeArtwork
from .logos import ChannelLogos
from .tmdb import TmdbArtwork, TmdbAuthError

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_RESOURCE_PATH, default=DEFAULT_RESOURCE_PATH): str,
    }
)


def _is_ip_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


class LoeweTVConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Loewe TV Remote API."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> LoeweTVOptionsFlow:
        return LoeweTVOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA, errors=errors)

        host = user_input[CONF_HOST].strip()
        resource_path = (
            user_input.get(CONF_RESOURCE_PATH, DEFAULT_RESOURCE_PATH) or DEFAULT_RESOURCE_PATH
        ).strip()

        # Avoid duplicates before pairing; the TV MAC (checked below) is the real unique ID
        self._async_abort_entries_match({CONF_HOST: host})

        data, error = await self._async_pair(host, resource_path)
        if error:
            errors["base"] = error
            return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA, errors=errors)
        return await self._async_create_tv_entry(data)

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> FlowResult:
        """A device with a Loewe host name, or a registered TV, asked for its IP address.

        Offered without contacting the TV: it may be in standby now, and Home
        Assistant reports it again only when its address or name changes.
        Pairing checks it once the user confirms.
        """
        mac = format_mac(discovery_info.macaddress)
        _LOGGER.debug(
            "DHCP discovery: host name %s, IP %s, MAC %s",
            discovery_info.hostname, discovery_info.ip, redact.mac(mac),
        )

        if entry := self._entry_of_tv(mac):
            self._async_follow_address(entry, discovery_info.ip)
            return self.async_abort(reason="already_configured")

        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured()

        self._discovered_host = discovery_info.ip
        self._discovered_name = discovery_info.hostname or discovery_info.ip
        self.context["title_placeholders"] = {"name": self._discovered_name}
        return await self.async_step_discovery_confirm()

    def _entry_of_tv(self, mac: str) -> config_entries.ConfigEntry | None:
        """The entry of the TV with this MAC address, LAN or WLAN.

        The unique ID is the LAN MAC; over WLAN, DHCP reports the WLAN MAC,
        which only the stored Wake-on-LAN addresses know.
        """
        for entry in self._async_current_entries(include_ignore=False):
            macs = {entry.unique_id, entry.data.get(CONF_TV_MAC)}
            macs.update(entry.data.get(CONF_TV_WAKE_MACS) or [])
            if mac in {format_mac(m) for m in macs if m}:
                return entry
        return None

    @callback
    def _async_follow_address(self, entry: config_entries.ConfigEntry, ip: str) -> None:
        """Take the TV's new IP address over, unless the user entered a host name."""
        host = entry.data.get(CONF_HOST, "")
        if host == ip or not _is_ip_address(host):
            return
        _LOGGER.info("Loewe TV moved from %s to %s; updating its entry", host, ip)
        title = entry.title
        if title == f"Loewe TV ({host})":
            title = f"Loewe TV ({ip})"
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_HOST: ip}, title=title
        )
        self.hass.config_entries.async_schedule_reload(entry.entry_id)

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Ask to switch the discovered TV on, then pair with it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, error = await self._async_pair(self._discovered_host, DEFAULT_RESOURCE_PATH)
            if not error:
                return await self._async_create_tv_entry(data)
            errors["base"] = error

        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"name": self._discovered_name},
            errors=errors,
        )

    async def _async_pair(
        self, host: str, resource_path: str
    ) -> tuple[dict[str, Any], str | None]:
        """Pair with the TV and read its MAC addresses.

        Returns the config entry data, or an error key for the form.
        """
        coordinator = LoeweTVCoordinator(self.hass, host=host, resource_path=resource_path)

        result: dict[str, Any] | None = None
        device_info: dict[str, Any] = {}
        try:
            for attempt in range(1, 7):
                _LOGGER.debug("RequestAccess attempt %s/6 (host=%s)", attempt, host)
                result = await coordinator.async_request_access("HomeAssistant")

                if result and result.get("State", "").lower() == "accepted":
                    if result.get("ClientId") and result.get("fcid"):
                        break

                await asyncio.sleep(1)

            # Read device data over the session we just paired (needed for the TV MAC)
            if coordinator.client_id and coordinator.fcid:
                device_info = await coordinator.async_get_device_data()

        except Exception as err:
            _LOGGER.error("RequestAccess failed: %s", err)
            return {}, "cannot_connect"

        if not result:
            _LOGGER.error("RequestAccess returned no result after all attempts")
            return {}, "cannot_connect"

        if result.get("State", "").lower() != "accepted":
            _LOGGER.error("RequestAccess never reached accepted state: %s", redact.result(result))
            return {}, "pairing_not_accepted"

        # ----------------------------
        # Build the initial config data
        # ----------------------------
        # Use the coordinator's IDs: GetDeviceData may have re-paired the session
        data = {
            CONF_HOST: host,
            CONF_RESOURCE_PATH: resource_path,
            CONF_CLIENT_ID: coordinator.client_id or result.get("ClientId"),
            CONF_FCID: coordinator.fcid or result.get("fcid"),
        }

        # ----------------------------
        # Capture the TV's MAC addresses: the LAN one identifies it, all of
        # its network interfaces get the Wake-on-LAN packet
        # ----------------------------
        if macs := wake_macs(device_info):
            data[CONF_TV_WAKE_MACS] = macs
        if tv_mac := device_mac(device_info):
            data[CONF_TV_MAC] = tv_mac
            _LOGGER.debug("Captured TV MAC during config flow: %s", redact.mac(tv_mac))

        # ----------------------------
        # Capture the HA client's MAC address (sent as DeviceUUID when pairing)
        # ----------------------------
        data[CONF_CLIENT_MAC] = await async_get_device_mac(self.hass)
        _LOGGER.debug(
            "Captured HA Client MAC during config flow: %s", redact.mac(data[CONF_CLIENT_MAC])
        )

        _LOGGER.debug(
            "Pairing success: ClientId=%s TV_MAC=%s CLIENT_MAC=%s State=%s",
            redact.ident(data.get(CONF_CLIENT_ID)),
            redact.mac(data.get(CONF_TV_MAC)),
            redact.mac(data.get(CONF_CLIENT_MAC)),
            result.get("State"),
        )
        return data, None

    async def _async_create_tv_entry(self, data: dict[str, Any]) -> FlowResult:
        """Create the entry of a paired TV, unless it is configured already."""
        host = data[CONF_HOST]
        if tv_mac := data.get(CONF_TV_MAC):
            # Same TV on a new IP address: update the existing entry instead of adding another
            await self.async_set_unique_id(format_mac(tv_mac), raise_on_progress=False)
            self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        else:
            _LOGGER.warning("Could not read TV MAC from GetDeviceData; it will be filled in on a later poll")
            await self.async_set_unique_id(f"{DOMAIN}-{host}", raise_on_progress=False)
            self._abort_if_unique_id_configured()

        self._async_abort_offers_of(data)
        return self.async_create_entry(title=f"Loewe TV ({host})", data=data)

    @callback
    def _async_abort_offers_of(self, data: dict[str, Any]) -> None:
        """Drop other flows of this TV, e.g. its discovery keyed by the WLAN MAC.

        Home Assistant drops only flows with the entry's own unique ID (the LAN MAC).
        """
        macs = {format_mac(mac) for mac in data.get(CONF_TV_WAKE_MACS) or []}
        if tv_mac := data.get(CONF_TV_MAC):
            macs.add(format_mac(tv_mac))
        for flow in self.hass.config_entries.flow.async_progress_by_handler(DOMAIN):
            if flow["flow_id"] != self.flow_id and flow["context"].get("unique_id") in macs:
                self.hass.config_entries.flow.async_abort(flow["flow_id"])


class LoeweTVOptionsFlow(config_entries.OptionsFlow):
    """Options: a menu of the settings (TMDB key, image cache on/off, amplifier media player) and clearing the image caches."""

    def _entry(self) -> config_entries.ConfigEntry:
        # The handler is the entry ID (works on HA versions before OptionsFlow.config_entry)
        return self.hass.config_entries.async_get_entry(self.handler)

    def _coordinator(self) -> LoeweTVCoordinator | None:
        return getattr(self._entry(), "runtime_data", None)

    def _own_media_player(self) -> list[str]:
        """The Loewe TV's own media player entity, if registered."""
        entity_id = er.async_get(self.hass).async_get_entity_id(
            "media_player", DOMAIN, f"{self.handler}_media"
        )
        return [entity_id] if entity_id else []

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return self.async_show_menu(
            step_id="init", menu_options=["settings", "clear_logos", "clear_artwork"]
        )

    async def async_step_clear_logos(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Delete the cached channel logos; they are fetched again when next shown."""
        if coordinator := self._coordinator():
            await coordinator.async_clear_logo_cache()
        else:  # integration not running: just the files
            await ChannelLogos(self.hass).async_clear()
        return self.async_abort(reason="logos_cleared")

    async def async_step_clear_artwork(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Delete the cached programme pictures; titles are looked up again when next shown."""
        if coordinator := self._coordinator():
            await coordinator.async_clear_artwork_cache()
        else:
            await ProgrammeArtwork(self.hass).async_clear()
        return self.async_abort(reason="artwork_cleared")

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """The TMDB API key, whether to keep pictures in the cache, and the amplifier media player."""
        entry = self._entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            api_key = (user_input.get(CONF_TMDB_API_KEY) or "").strip()
            if api_key:
                try:
                    await TmdbArtwork(self.hass, api_key).async_validate()
                except TmdbAuthError:
                    errors[CONF_TMDB_API_KEY] = "invalid_tmdb_key"
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    errors["base"] = "tmdb_cannot_connect"
            if not errors:
                options = {
                    **entry.options,
                    CONF_TMDB_API_KEY: api_key,
                    CONF_CACHE_DISABLED: bool(user_input.get(CONF_CACHE_DISABLED, False)),
                }
                # A cleared field is left out of the input: no amplifier then
                options.pop(CONF_AMPLIFIER_ENTITY, None)
                if amplifier := user_input.get(CONF_AMPLIFIER_ENTITY):
                    options[CONF_AMPLIFIER_ENTITY] = amplifier
                return self.async_create_entry(data=options)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_TMDB_API_KEY,
                    description={"suggested_value": entry.options.get(CONF_TMDB_API_KEY, "")},
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Optional(
                    CONF_CACHE_DISABLED, default=entry.options.get(CONF_CACHE_DISABLED, False)
                ): BooleanSelector(),
                vol.Optional(
                    CONF_AMPLIFIER_ENTITY,
                    description={"suggested_value": entry.options.get(CONF_AMPLIFIER_ENTITY)},
                ): EntitySelector(
                    # The TV's own media player can't be its amplifier
                    EntitySelectorConfig(domain="media_player", exclude_entities=self._own_media_player())
                ),
            }
        )
        return self.async_show_form(step_id="settings", data_schema=schema, errors=errors)
