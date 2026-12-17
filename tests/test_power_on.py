# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Switching the TV on from standby, over LAN or WLAN.

Verifies openspec/specs/power-on.

Magic packets are captured, never sent; every MAC address is made up.
"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.loewe import _async_update_tv_identity, coordinator as coordinator_module, parsers
from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.soap import LoeweSoapClient

MAC_LAN = "aa:bb:cc:00:00:01"
MAC_WLAN = "aa:bb:cc:00:00:02"
MAC_BT = "aa:bb:cc:00:00:03"

HOST = "192.0.2.1"
PATH = "/loewe_tablet_0001"

WLAN_DEVICE = {
    "MAC-Address": MAC_WLAN,
    "MAC-Address-LAN": MAC_LAN,
    "MAC-Address-WLAN": MAC_WLAN,
    "MAC-Address-BT": MAC_BT,
}


# ---------- Which addresses get a magic packet ----------

def test_wake_macs_of_a_tv_on_wlan_start_with_the_interface_in_use():
    assert parsers.wake_macs(WLAN_DEVICE) == [MAC_WLAN, MAC_LAN]


def test_wake_macs_of_a_tv_reporting_only_its_lan_address():
    assert parsers.wake_macs({"MAC-Address-LAN": MAC_LAN}) == [MAC_LAN]


def test_wake_macs_never_include_the_bluetooth_address():
    assert MAC_BT not in parsers.wake_macs(WLAN_DEVICE)
    assert parsers.wake_macs({"MAC-Address-BT": MAC_BT}) == []


@pytest.mark.parametrize("written", ["AA:BB:CC:00:00:02", "aa-bb-cc-00-00-02", " aabbcc000002 "])
def test_wake_macs_drop_empty_values_and_duplicates_written_differently(written):
    device = {"MAC-Address": written, "MAC-Address-LAN": "", "MAC-Address-WLAN": MAC_WLAN}
    assert parsers.wake_macs(device) == [MAC_WLAN]


def test_identity_mac_stays_the_lan_address_on_wlan():
    assert parsers.device_mac(WLAN_DEVICE) == MAC_LAN


# ---------- A TV that answers like the Loewe Connect 32 ----------

def _answer(action: str, body: str) -> str:
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        f'<SOAP-ENV:Body><m:{action}Response xmlns:m="urn:loewe.de:RemoteTV:Tablet">'
        f"<m:fcid>1</m:fcid><m:ClientId>LRemoteClient-0-1</m:ClientId>{body}"
        f"</m:{action}Response></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


def _status(power: str) -> str:
    return _answer("GetCurrentStatus", f"<m:Power>{power}</m:Power><m:HdrPlayerState>idle</m:HdrPlayerState>")


def _device_data(device: dict[str, str]) -> str:
    macs = "".join(f"<m:{key}>{value}</m:{key}>" for key, value in device.items())
    return _answer(
        "GetDeviceData",
        f"<m:Chassis>SL320F</m:Chassis><m:SW-Version>5.4.6.0</m:SW-Version>{macs}"
        "<m:NetworkHostName>Loewe Connect 32</m:NetworkHostName>",
    )


STANDBY = _status("idle")
ON = _status("tv")


class FakeTV:
    """Answers SOAP actions like the TV and records every request.

    Asleep, it answers nothing; with `sleeps_for(n)` it answers again from
    the n+1st status check on. The power-on key switches it on.
    """

    def __init__(self) -> None:
        self.answers: dict[str, str | None] = {
            "GetCurrentStatus": STANDBY,
            "GetDeviceData": _device_data(WLAN_DEVICE),
            "InjectRCKey": _answer("InjectRCKey", ""),
        }
        self.requests: list[tuple[str, str, float | None]] = []
        self.awake = True
        self._checks_until_awake: int | None = None

    async def send(self, action: str, extra_xml: str, timeout: float | None = None) -> str | None:
        self.requests.append((action, extra_xml, timeout))
        if not self.awake:
            if action == "GetCurrentStatus" and self._checks_until_awake is not None:
                self._checks_until_awake -= 1
                self.awake = self._checks_until_awake < 0
            if not self.awake:
                return None
        if action == "InjectRCKey" and 'value="22"' in extra_xml:
            self.answers["GetCurrentStatus"] = ON
        answer = self.answers.get(action, _answer(action, "<m:Value>0</m:Value>"))
        # The SOAP client hands the coordinator answers without the "m:" prefix
        return answer.replace("<m:", "<").replace("</m:", "</") if answer else answer

    def asleep(self) -> None:
        """Deep standby: answers nothing until `wake()`."""
        self.awake = False
        self._checks_until_awake = None

    def sleeps_for(self, checks: int) -> None:
        """Answers nothing, then again from the status check after `checks` unanswered ones."""
        self.awake = False
        self._checks_until_awake = checks

    def wake(self) -> None:
        self.awake = True

    def actions(self) -> list[str]:
        return [action for action, _, _ in self.requests]

    def power_on_keys(self) -> int:
        return sum(1 for action, xml, _ in self.requests if action == "InjectRCKey" and 'value="22"' in xml)


@pytest.fixture
def tv() -> FakeTV:
    return FakeTV()


@pytest.fixture(autouse=True)
def short_waits(monkeypatch):
    """Seconds become hundredths, so a 90 s wait takes under a second."""
    monkeypatch.setattr(coordinator_module, "WAKE_CHECK_INTERVAL", 0.01)
    monkeypatch.setattr(coordinator_module, "WAKE_TIMEOUT", 0.3)
    monkeypatch.setattr(coordinator_module, "FOLLOW_UP_INTERVAL", 0.01)
    monkeypatch.setattr(coordinator_module, "CHANNEL_LISTS_DELAY", 0.01)


@pytest.fixture
def packets(monkeypatch) -> list[str]:
    """Magic packets the integration sends, by MAC address."""
    sent: list[str] = []

    async def send_wol(hass, mac):
        sent.append(mac)

    monkeypatch.setattr("custom_components.loewe.coordinator.async_send_wol", send_wol)
    return sent


def _entry(hass, **data) -> MockConfigEntry:
    """A config entry of this TV; by default as 1.6.2 left it (LAN MAC as unique ID)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": HOST, "resource_path": PATH, "tv_mac": MAC_LAN, **data},
        unique_id=MAC_LAN,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    return _entry(hass)


@pytest.fixture
async def coordinator(hass, entry, tv):
    coordinator = _make_coordinator(hass, entry, tv)
    yield coordinator
    await coordinator.async_shutdown()


def _make_coordinator(hass, entry, tv) -> LoeweTVCoordinator:
    coordinator = LoeweTVCoordinator(hass, HOST, PATH, entry)
    coordinator._send = tv.send
    coordinator._sources_loaded = True  # no channel lists in these tests
    coordinator._timers_checked_at = time.monotonic()
    entry.runtime_data = coordinator
    return coordinator


async def _poll(coordinator: LoeweTVCoordinator) -> dict:
    coordinator.async_set_updated_data(await coordinator._async_update_data())
    return coordinator.data


# ---------- The addresses are kept in the config entry ----------

async def test_poll_stores_the_wake_macs_and_keeps_the_unique_id(hass, entry, coordinator):
    await _poll(coordinator)
    _async_update_tv_identity(hass, entry, coordinator)

    assert entry.data["tv_wake_macs"] == [MAC_WLAN, MAC_LAN]
    assert entry.unique_id == MAC_LAN
    assert entry.data["tv_mac"] == MAC_LAN


async def test_unchanged_wake_macs_do_not_rewrite_the_entry(hass, entry, coordinator):
    await _poll(coordinator)
    updates = []
    entry.add_update_listener(lambda hass, entry: updates.append(entry))
    await _poll(coordinator)
    await hass.async_block_till_done()
    assert updates == []


@pytest.fixture
def adding_the_tv(monkeypatch):
    """The config flow against a TV on WLAN that accepts pairing."""

    async def request_access(self, device_name):
        return {"State": "Accepted", "ClientId": "LRemoteClient-0-1", "fcid": "1"}

    async def request(self, action, inner_xml, **kwargs):
        return _device_data(WLAN_DEVICE).replace("<m:", "<").replace("</m:", "</")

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


async def _add_tv(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": HOST})


async def test_adding_the_tv_over_wlan_stores_its_wake_macs(hass, adding_the_tv):
    result = await _add_tv(hass)

    assert result["type"] == "create_entry"
    entry = result["result"]
    assert entry.data["tv_wake_macs"] == [MAC_WLAN, MAC_LAN]
    assert entry.data["tv_mac"] == MAC_LAN
    assert entry.unique_id == MAC_LAN


async def test_same_tv_added_again_over_wlan_is_already_configured(hass, entry, adding_the_tv):
    result = await _add_tv(hass)

    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


# ---------- Which addresses get the magic packets ----------

async def test_tv_on_wlan_gets_packets_to_both_addresses_in_use_first(coordinator, packets):
    await _poll(coordinator)
    await coordinator.async_power_on()
    assert packets == [MAC_WLAN, MAC_LAN]
    assert MAC_BT not in packets


async def test_tv_reporting_only_its_lan_address_gets_one_packet(coordinator, packets, tv):
    tv.answers["GetDeviceData"] = _device_data({"MAC-Address-LAN": MAC_LAN})
    await _poll(coordinator)
    await coordinator.async_power_on()
    assert packets == [MAC_LAN]


async def test_addresses_survive_a_restart_while_the_tv_sleeps(hass, packets, tv):
    entry = _entry(hass, tv_wake_macs=[MAC_WLAN, MAC_LAN])
    tv.asleep()
    coordinator = _make_coordinator(hass, entry, tv)
    try:
        await _poll(coordinator)
        await coordinator.async_power_on()
    finally:
        await coordinator.async_shutdown()
    assert packets == [MAC_WLAN, MAC_LAN]


async def test_entry_from_an_earlier_version_wakes_its_stored_mac(coordinator, packets, tv):
    tv.asleep()
    await _poll(coordinator)
    await coordinator.async_power_on()
    assert packets == [MAC_LAN]


# ---------- The power-on key follows once the TV answers ----------

async def _finished(hass) -> None:
    """Let the background wake and follow-up run to their end."""
    await hass.async_block_till_done(wait_background_tasks=True)


def _status_checks(tv: FakeTV) -> list[float | None]:
    return [timeout for action, _, timeout in tv.requests if action == "GetCurrentStatus"]


async def test_status_check_hands_its_timeout_to_the_request(hass, entry, monkeypatch):
    coordinator = LoeweTVCoordinator(hass, HOST, PATH, entry)
    seen: list[dict] = []

    async def request(action, body, **kwargs):
        seen.append(kwargs)
        return None

    monkeypatch.setattr(coordinator.soap, "request", request)
    try:
        await coordinator._safe_request("GetCurrentStatus", timeout=3)
        await coordinator._safe_request("GetVolume")
    finally:
        await coordinator.async_shutdown()
    assert seen[0]["timeout"] == 3
    assert seen[1].get("timeout", 8.0) == 8.0  # every other request keeps the default


async def test_tv_answering_in_standby_gets_the_key_at_once(hass, coordinator, packets, tv):
    await coordinator.async_power_on()
    await _finished(hass)

    assert tv.power_on_keys() == 1
    first_check = tv.actions().index("GetCurrentStatus")
    assert tv.actions()[first_check + 1] == "InjectRCKey"  # no check before it went unanswered
    assert _status_checks(tv)[0] == 3


async def test_tv_asleep_gets_the_key_right_after_its_first_answer(hass, coordinator, packets, tv):
    tv.sleeps_for(5)
    await coordinator.async_power_on()
    assert tv.power_on_keys() == 0  # the action returned before the TV answered

    await _finished(hass)
    assert tv.power_on_keys() == 1
    actions = tv.actions()
    key = actions.index("InjectRCKey")
    assert actions[:key].count("GetCurrentStatus") == 6  # five unanswered, the sixth answered
    assert actions[key - 1] == "GetCurrentStatus"


async def test_tv_never_answering_gets_no_key_and_a_warning(hass, coordinator, packets, tv, caplog):
    tv.asleep()
    await coordinator.async_power_on()
    await _finished(hass)

    assert "InjectRCKey" not in tv.actions()
    assert len(_status_checks(tv)) > 1
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("TV einschalten über LAN" in w for w in warnings)


async def test_remote_turn_on_switches_the_tv_on_the_same_way(hass, entry, coordinator, packets, tv):
    from custom_components.loewe.remote import LoeweTVRemote

    tv.sleeps_for(2)
    await LoeweTVRemote(coordinator, entry).async_turn_on()
    await _finished(hass)

    assert packets == [MAC_LAN]  # entry as 1.6.2 left it, TV not answered yet
    assert tv.power_on_keys() == 1


# ---------- A pending power-on is not repeated and can be cancelled ----------

async def test_turn_on_pressed_twice_sends_the_key_once(hass, coordinator, packets, tv):
    tv.sleeps_for(10)
    await coordinator.async_power_on()
    await coordinator.async_power_on()
    await _finished(hass)

    assert packets == [MAC_LAN, MAC_LAN]  # the packets go out again
    assert tv.power_on_keys() == 1


async def test_turn_off_while_waking_cancels_the_key(hass, coordinator, packets, tv):
    tv.asleep()
    await coordinator.async_power_on()
    await coordinator.async_power_off()
    tv.wake()
    await _finished(hass)

    assert tv.power_on_keys() == 0


async def test_shutdown_while_waking_leaves_no_task(hass, coordinator, packets, tv):
    tv.asleep()
    await coordinator.async_power_on()
    await coordinator.async_shutdown()
    tv.wake()
    await _finished(hass)

    assert tv.power_on_keys() == 0


# ---------- The media player stays off while the TV wakes ----------

@pytest.fixture
def player(coordinator, entry):
    from custom_components.loewe.media_player import LoeweTVMediaPlayer

    return LoeweTVMediaPlayer(coordinator, entry)


async def test_media_player_stays_off_while_the_tv_wakes(hass, coordinator, player, packets, tv):
    await _poll(coordinator)
    assert player.state == "off"

    tv.asleep()
    await player.async_turn_on()
    for _ in range(3):
        await _poll(coordinator)
        assert player.state == "off"


async def test_media_player_follows_the_tv_after_the_key(hass, coordinator, player, packets, tv):
    await _poll(coordinator)
    assert player.state == "off"

    await player.async_turn_on()
    await _finished(hass)  # no regular poll in between, only the follow-up

    assert player.state != "off"
