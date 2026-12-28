# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Getting the TV into Home Assistant and keeping it reachable.

Verifies openspec/specs/tv-setup.

No request reaches a network: the TV's SOAP answers are faked and
discovery is started with made-up DHCP data. Addresses are documentation
addresses (192.0.2.x); every MAC address is made up.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from homeassistant.helpers import device_registry as dr

from custom_components.loewe.const import DOMAIN
from custom_components.loewe.soap import LoeweSoapClient

from .test_channel_lists import _restart, _set_up

MAC_LAN = "aa:bb:cc:00:00:01"
MAC_WLAN = "aa:bb:cc:00:00:02"
MAC_BT = "aa:bb:cc:00:00:03"

HOST = "192.0.2.20"
NEW_HOST = "192.0.2.30"
HOST_NAME = "Loewe-Connect-32"

WLAN_DEVICE = {
    "MAC-Address": MAC_WLAN,
    "MAC-Address-LAN": MAC_LAN,
    "MAC-Address-WLAN": MAC_WLAN,
    "MAC-Address-BT": MAC_BT,
}


def _device_data(device: dict[str, str]) -> str:
    macs = "".join(f"<{key}>{value}</{key}>" for key, value in device.items())
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        '<SOAP-ENV:Body><GetDeviceDataResponse xmlns="urn:loewe.de:RemoteTV:Tablet">'
        "<fcid>1</fcid><ClientId>LRemoteClient-0-1</ClientId>"
        f"<Chassis>SL320F</Chassis><SW-Version>5.4.6.0</SW-Version>{macs}"
        "<NetworkHostName>Loewe Connect 32</NetworkHostName>"
        "</GetDeviceDataResponse></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


class FakeTV:
    """Answers pairing and GetDeviceData like a Loewe Connect 32 on WLAN.

    Switched off, it answers nothing. Records the URL of every request.
    """

    def __init__(self) -> None:
        self.on = True
        self.urls: list[str] = []


@pytest.fixture
def tv(monkeypatch) -> FakeTV:
    tv = FakeTV()

    async def request_access(self, device_name):
        tv.urls.append(self.url)
        if not tv.on:
            return None
        return {"State": "Accepted", "ClientId": "LRemoteClient-0-1", "fcid": "1"}

    async def request(self, action, inner_xml, **kwargs):
        tv.urls.append(self.url)
        return _device_data(WLAN_DEVICE) if tv.on else None

    async def host_mac(hass):
        return "11:22:33:44:55:66"

    async def no_wait(seconds):
        return None

    async def setup_entry(hass, entry):
        return True

    monkeypatch.setattr(LoeweSoapClient, "request_access", request_access)
    monkeypatch.setattr(LoeweSoapClient, "request", request)
    monkeypatch.setattr("custom_components.loewe.config_flow.async_get_device_mac", host_mac)
    monkeypatch.setattr(
        "custom_components.loewe.config_flow.asyncio",
        SimpleNamespace(sleep=no_wait, TimeoutError=asyncio.TimeoutError),
    )
    monkeypatch.setattr("custom_components.loewe.async_setup_entry", setup_entry)
    monkeypatch.setattr("custom_components.loewe.async_unload_entry", setup_entry)
    return tv


async def _add_by_hand(hass, host: str):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": host})


# ---------- Setup by hand: IP address or host name ----------

async def test_setup_by_ip_address_strips_blanks(hass, tv):
    result = await _add_by_hand(hass, f" {HOST} ")

    assert result["type"] == "create_entry"
    assert result["result"].data["host"] == HOST


async def test_setup_by_host_name_keeps_and_uses_the_name(hass, tv):
    result = await _add_by_hand(hass, HOST_NAME)

    assert result["type"] == "create_entry"
    assert result["result"].data["host"] == HOST_NAME
    assert tv.urls and all(url.startswith(f"http://{HOST_NAME}:905/") for url in tv.urls)


async def test_setup_form_asks_for_ip_address_or_host_name(hass):
    from homeassistant.helpers.translation import async_get_translations

    translations = await async_get_translations(hass, "en", "config", [DOMAIN])
    label = translations[f"component.{DOMAIN}.config.step.user.data.host"]
    assert label == "IP address or host name"


# ---------- The device lists the TV's MAC addresses ----------

def _registered_device(hass, entry_data: dict):
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant.common import MockConfigEntry

    from custom_components.loewe.coordinator import LoeweTVCoordinator

    entry = MockConfigEntry(domain=DOMAIN, data={"host": HOST, **entry_data}, unique_id=MAC_LAN)
    entry.add_to_hass(hass)
    coordinator = LoeweTVCoordinator(hass, HOST, "/loewe_tablet_0001", entry)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **coordinator.device_info.as_dict()
    )


async def test_device_lists_the_lan_and_wlan_addresses(hass):
    from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC

    device = _registered_device(hass, {"tv_mac": MAC_LAN, "tv_wake_macs": [MAC_WLAN, MAC_LAN]})

    assert device.connections == {(CONNECTION_NETWORK_MAC, MAC_WLAN), (CONNECTION_NETWORK_MAC, MAC_LAN)}


async def test_device_of_an_entry_with_only_the_tv_mac_lists_that_one(hass):
    from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC

    device = _registered_device(hass, {"tv_mac": "AA:BB:CC:00:00:01"})

    assert device.connections == {(CONNECTION_NETWORK_MAC, MAC_LAN)}


# ---------- DHCP discovery of a TV not set up yet ----------

def _manifest() -> dict:
    import json
    from pathlib import Path

    import custom_components.loewe as loewe

    return json.loads((Path(loewe.__file__).parent / "manifest.json").read_text())


def test_manifest_discovers_loewe_host_names_and_registered_devices():
    assert _manifest()["dhcp"] == [{"hostname": "loewe*"}, {"registered_devices": True}]


def _dhcp(ip: str = HOST, hostname: str = HOST_NAME.lower(), mac: str = MAC_WLAN):
    from custom_components.loewe.config_flow import DhcpServiceInfo

    # Home Assistant hands the MAC over without separators
    return DhcpServiceInfo(ip=ip, hostname=hostname, macaddress=mac.replace(":", ""))


async def _discover(hass, **kwargs):
    from homeassistant.config_entries import SOURCE_DHCP

    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=_dhcp(**kwargs)
    )


async def test_tv_not_set_up_is_offered_without_contacting_it(hass, tv):
    result = await _discover(hass)

    assert result["type"] == "form"
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"]["name"] == HOST_NAME.lower()
    flow = hass.config_entries.flow.async_get(result["flow_id"])
    assert flow["context"]["title_placeholders"]["name"] == HOST_NAME.lower()
    assert tv.urls == []


async def test_tv_in_standby_is_offered_all_the_same(hass, tv):
    tv.on = False

    result = await _discover(hass)

    assert result["type"] == "form"
    assert result["step_id"] == "discovery_confirm"
    assert tv.urls == []


async def test_repeated_dhcp_requests_give_one_offer(hass, tv):
    await _discover(hass)
    result = await _discover(hass)

    assert result["type"] == "abort"
    assert result["reason"] == "already_in_progress"
    offers = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [offer["context"]["unique_id"] for offer in offers] == [MAC_WLAN]


async def test_ignored_discovery_is_not_offered_again(hass, tv):
    from homeassistant.config_entries import SOURCE_IGNORE

    offer = await _discover(hass)
    await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IGNORE},
        data={"unique_id": hass.config_entries.flow.async_get(offer["flow_id"])["context"]["unique_id"], "title": HOST_NAME},
    )
    await hass.async_block_till_done()

    result = await _discover(hass)

    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN)[0].unique_id == MAC_WLAN


async def _confirm(hass, offer):
    return await hass.config_entries.flow.async_configure(offer["flow_id"], {})


async def test_confirmed_tv_is_paired_at_the_discovered_address(hass, tv):
    result = await _confirm(hass, await _discover(hass))

    assert result["type"] == "create_entry"
    entry = result["result"]
    assert entry.data["host"] == HOST
    assert entry.unique_id == MAC_LAN
    assert entry.data["tv_wake_macs"] == [MAC_WLAN, MAC_LAN]
    assert tv.urls and all(url.startswith(f"http://{HOST}:905/loewe_tablet_0001") for url in tv.urls)


async def test_tv_in_standby_when_confirmed_shows_the_switch_on_error(hass, tv):
    tv.on = False

    result = await _confirm(hass, await _discover(hass))

    assert result["type"] == "form"
    assert result["step_id"] == "discovery_confirm"
    assert result["errors"] == {"base": "cannot_connect"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_second_attempt_after_switching_on_pairs_the_tv(hass, tv):
    tv.on = False
    offer = await _discover(hass)
    await _confirm(hass, offer)

    tv.on = True
    result = await _confirm(hass, offer)

    assert result["type"] == "create_entry"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_confirm_texts_ask_to_switch_the_tv_on(hass):
    from homeassistant.helpers.translation import async_get_translations

    translations = await async_get_translations(hass, "en", "config", [DOMAIN])
    prefix = f"component.{DOMAIN}.config"
    assert "{name}" in translations[f"{prefix}.step.discovery_confirm.description"]
    assert translations[f"{prefix}.error.cannot_connect"] == (
        "Cannot connect to the TV. Switch it on and try again."
    )
    assert "{name}" in translations[f"{prefix}.flow_title"]


async def test_discovered_tv_set_up_by_hand_loses_its_offer(hass, tv):
    await _discover(hass)  # keyed by the WLAN MAC

    result = await _add_by_hand(hass, HOST)  # ends with the LAN MAC as unique ID
    await hass.async_block_till_done()

    assert result["type"] == "create_entry"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def _loewe_host_name_patterns(hass) -> list[str]:
    from homeassistant.loader import async_get_dhcp

    return [m["hostname"] for m in await async_get_dhcp(hass) if m["domain"] == DOMAIN and "hostname" in m]


@pytest.mark.parametrize(
    ("hostname", "offered"),
    [("Loewe-Connect-32", True), ("LOEWE-bild-5", True), ("livingroom-tv", False), ("my-loewe", False)],
)
async def test_only_loewe_host_names_are_discovered(hass, hostname, offered):
    from fnmatch import fnmatch

    # Home Assistant's DHCP watcher matches the lowercased host name with fnmatch
    patterns = await _loewe_host_name_patterns(hass)

    assert patterns == ["loewe*"]
    assert any(fnmatch(hostname.lower(), pattern) for pattern in patterns) is offered


# ---------- A known TV's new IP address is followed ----------

def _known_tv(hass, host: str = HOST, title: str | None = None, **data):
    from pytest_homeassistant.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title or f"Loewe TV ({host})",
        data={"host": host, "resource_path": "/loewe_tablet_0001", "tv_mac": MAC_LAN, **data},
        unique_id=MAC_LAN,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def reloads(hass, monkeypatch) -> list[str]:
    reloaded: list[str] = []
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", reloaded.append)
    return reloaded


async def test_tv_on_lan_gets_its_new_address(hass, tv, reloads):
    entry = _known_tv(hass)

    result = await _discover(hass, ip=NEW_HOST, mac=MAC_LAN)

    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == NEW_HOST
    assert reloads == [entry.entry_id]
    assert tv.urls == []


async def test_tv_on_wlan_gets_its_new_address_and_keeps_its_identity(hass, tv, reloads):
    entry = _known_tv(hass, tv_wake_macs=[MAC_WLAN, MAC_LAN])

    result = await _discover(hass, ip=NEW_HOST, mac=MAC_WLAN)

    assert result["reason"] == "already_configured"
    assert entry.data["host"] == NEW_HOST
    assert entry.unique_id == MAC_LAN
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def test_same_address_changes_nothing(hass, tv, reloads):
    entry = _known_tv(hass, tv_wake_macs=[MAC_WLAN, MAC_LAN])
    before = dict(entry.data)

    result = await _discover(hass, ip=HOST, mac=MAC_WLAN)

    assert result["reason"] == "already_configured"
    assert dict(entry.data) == before
    assert reloads == []


async def test_default_title_follows_the_address(hass, tv, reloads):
    entry = _known_tv(hass)

    await _discover(hass, ip=NEW_HOST, mac=MAC_LAN)

    assert entry.title == f"Loewe TV ({NEW_HOST})"


async def test_title_chosen_by_the_user_stays(hass, tv, reloads):
    entry = _known_tv(hass, title="Wohnzimmer")

    await _discover(hass, ip=NEW_HOST, mac=MAC_LAN)

    assert entry.title == "Wohnzimmer"
    assert entry.data["host"] == NEW_HOST


async def test_host_name_entered_by_the_user_is_kept(hass, tv, reloads):
    entry = _known_tv(hass, host=HOST_NAME)

    result = await _discover(hass, ip=NEW_HOST, mac=MAC_LAN)

    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == HOST_NAME
    assert reloads == []
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def test_tv_recognised_under_another_host_name(hass, tv, reloads):
    entry = _known_tv(hass, tv_wake_macs=[MAC_WLAN, MAC_LAN])

    result = await _discover(hass, ip=NEW_HOST, hostname="wohnzimmer-tv", mac=MAC_WLAN)

    assert result["reason"] == "already_configured"
    assert entry.data["host"] == NEW_HOST


# ---------- Logging ----------

async def test_discovered_mac_is_logged_masked(hass, tv, caplog):
    import logging

    caplog.set_level(logging.DEBUG, logger="custom_components.loewe")

    await _discover(hass)

    assert "***00:02" in caplog.text
    assert MAC_WLAN not in caplog.text.lower()
    assert MAC_WLAN.replace(":", "") not in caplog.text.lower()


# ---------- The device's name ----------

def _device(hass, entry) -> dr.DeviceEntry:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device


async def test_device_keeps_its_name_after_a_restart_without_the_tv(hass, fake_tv, loewe_entry):
    fake_tv.bodies["GetDeviceData"] = "<NetworkHostName>Loewe Connect 32</NetworkHostName>"
    await _set_up(hass, loewe_entry)
    assert _device(hass, loewe_entry).name == "Loewe Connect 32"

    fake_tv.reachable = False
    await _restart(hass, loewe_entry)

    assert _device(hass, loewe_entry).name == "Loewe Connect 32"
    assert hass.states.get("media_player.loewe_connect_32").name == "Loewe Connect 32"


async def test_new_entity_is_named_after_the_tv_that_does_not_answer(hass, fake_tv, loewe_entry):
    """An update brings a new entity while the TV is in deep standby."""
    dr.async_get(hass).async_get_or_create(
        config_entry_id=loewe_entry.entry_id,
        identifiers={(DOMAIN, loewe_entry.entry_id)},
        name="Loewe Connect 32",
    )
    fake_tv.reachable = False
    await _set_up(hass, loewe_entry)
    assert hass.states.get("sensor.loewe_connect_32_status").state == "unreachable"


async def test_device_without_a_known_name_is_called_like_the_entry(hass, fake_tv, loewe_entry):
    fake_tv.reachable = False
    await _set_up(hass, loewe_entry)
    assert _device(hass, loewe_entry).name == "Loewe TV"


async def test_name_with_an_old_ip_address_is_not_kept(hass, fake_tv, loewe_entry):
    fake_tv.reachable = False
    hass.config_entries.async_update_entry(loewe_entry, title=f"Loewe TV ({HOST})")
    await _set_up(hass, loewe_entry)
    hass.config_entries.async_update_entry(loewe_entry, title=f"Loewe TV ({NEW_HOST})")
    await _restart(hass, loewe_entry)
    assert _device(hass, loewe_entry).name == f"Loewe TV ({NEW_HOST})"


async def test_new_name_of_the_tv_is_taken_over(hass, fake_tv, loewe_entry):
    fake_tv.bodies["GetDeviceData"] = "<NetworkHostName>Loewe Connect 32</NetworkHostName>"
    await _set_up(hass, loewe_entry)
    fake_tv.bodies["GetDeviceData"] = "<NetworkHostName>Lounge</NetworkHostName>"
    await _restart(hass, loewe_entry)
    assert _device(hass, loewe_entry).name == "Lounge"
