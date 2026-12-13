# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""MAC addresses and session identifiers appear in the log only masked.

Verifies openspec/specs/log-privacy.

The SOAP messages below have the structure a Loewe TV sends; every
identifier in them is made up.
"""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.loewe import parsers, redact
from custom_components.loewe.const import DOMAIN
from custom_components.loewe.coordinator import LoeweTVCoordinator
from custom_components.loewe.diagnostics import async_get_config_entry_diagnostics
from custom_components.loewe.soap import LoeweSoapClient

TV_MAC = "aa:bb:cc:dd:ee:ff"
TV_MAC_WLAN = "aa:bb:cc:dd:ee:fe"
TV_MAC_BT = "aa:bb:cc:dd:ee:fd"
HOST_MAC = "11:22:33:44:55:66"
CLIENT_ID = "LRemoteClient-3-1234567"
FCID = "98765432"
# The TV's volume ID is a version 1 UUID: its last block is the TV's MAC address
VOLUME_ID = "DCY0://12345678-9abc-11ea-8000-aabbccddeeff"
FULL_VALUES = (TV_MAC, TV_MAC_WLAN, TV_MAC_BT, HOST_MAC, CLIENT_ID, FCID, "aabbccddeeff")

HOST = "192.0.2.1"
PATH = "/loewe_tablet_0001"
URL = f"http://{HOST}:905{PATH}"


def _answer(action: str, body: str) -> str:
    return (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
        f'<SOAP-ENV:Body><m:{action}Response xmlns:m="urn:loewe.de:RemoteTV:Tablet">'
        f"<m:fcid>{FCID}</m:fcid><m:ClientId>{CLIENT_ID}</m:ClientId>{body}"
        f"</m:{action}Response></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )


DEVICE_DATA = _answer(
    "GetDeviceData",
    "<m:Chassis>SL320F</m:Chassis><m:SW-Version>5.4.6.0</m:SW-Version>"
    f"<m:MAC-Address>{TV_MAC}</m:MAC-Address>"
    f"<m:MAC-Address-LAN>{TV_MAC}</m:MAC-Address-LAN>"
    f"<m:MAC-Address-WLAN>{TV_MAC_WLAN}</m:MAC-Address-WLAN>"
    f"<m:MAC-Address-BT>{TV_MAC_BT}</m:MAC-Address-BT>"
    "<m:NetworkHostName>Loewe Connect 32</m:NetworkHostName>"
    f"<m:OwnVolumeId>{VOLUME_ID}</m:OwnVolumeId>",
)


def _access(state: str) -> str:
    return _answer("RequestAccess", f"<m:AccessStatus>{state}</m:AccessStatus>")


def _logged(caplog) -> str:
    return "\n".join(record.getMessage() for record in caplog.records)


def _assert_no_full_value(text: str) -> None:
    for value in FULL_VALUES:
        assert value not in text


@pytest.fixture(autouse=True)
def debug_log(caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.loewe")


# ---------- How a value is masked ----------

def test_mac_keeps_its_last_two_bytes():
    assert redact.mac(TV_MAC) == "***ee:ff"


def test_mac_without_separators_keeps_its_last_four_digits():
    assert redact.mac("aabbccddeeff") == "***eeff"


def test_session_identifier_keeps_its_last_four_characters():
    assert redact.ident(CLIENT_ID) == "***4567"
    assert redact.ident(FCID) == "***5432"


@pytest.mark.parametrize("value", ["1", "1234567", "", None])
def test_short_or_missing_value_is_masked_whole(value):
    masked = redact.ident(value)
    assert masked == "**REDACTED**"
    assert redact.mac(value) == "**REDACTED**"


def test_pairing_answer_masks_the_identifiers_and_keeps_the_state():
    answer = {"State": "Pending", "ClientId": CLIENT_ID, "fcid": FCID}
    assert redact.result(answer) == {"State": "Pending", "ClientId": "***4567", "fcid": "***5432"}
    assert answer["ClientId"] == CLIENT_ID  # the original is untouched


def test_missing_pairing_answer_stays_missing():
    assert redact.result(None) is None
    assert redact.result({}) == {}


@pytest.mark.parametrize("prefix", ["", "m:", "ltv:"])
def test_soap_message_masks_identifier_elements(prefix):
    xml = (
        f"<{prefix}GetCurrentStatus><{prefix}fcid>{FCID}</{prefix}fcid>"
        f"<{prefix}ClientId>{CLIENT_ID}</{prefix}ClientId>"
        f"<{prefix}DeviceUUID>{HOST_MAC}</{prefix}DeviceUUID></{prefix}GetCurrentStatus>"
    )
    assert redact.soap(xml) == (
        f"<{prefix}GetCurrentStatus><{prefix}fcid>***5432</{prefix}fcid>"
        f"<{prefix}ClientId>***4567</{prefix}ClientId>"
        f"<{prefix}DeviceUUID>***55:66</{prefix}DeviceUUID></{prefix}GetCurrentStatus>"
    )


def test_soap_message_keeps_everything_else():
    masked = redact.soap(DEVICE_DATA)
    _assert_no_full_value(masked)
    assert "<m:Chassis>SL320F</m:Chassis>" in masked
    assert "<m:MAC-Address-LAN>***ee:ff</m:MAC-Address-LAN>" in masked
    assert "<m:MAC-Address-WLAN>***ee:fe</m:MAC-Address-WLAN>" in masked
    assert "<m:MAC-Address-BT>***ee:fd</m:MAC-Address-BT>" in masked
    assert "<m:OwnVolumeId>***eeff</m:OwnVolumeId>" in masked
    assert masked.replace("***ee:ff", TV_MAC).replace("***ee:fe", TV_MAC_WLAN).replace(
        "***ee:fd", TV_MAC_BT
    ).replace("***eeff", VOLUME_ID).replace("***5432", FCID).replace(
        "***4567", CLIENT_ID
    ) == DEVICE_DATA


def test_soap_message_masks_location_whole():
    assert redact.soap("<m:Location>Living room</m:Location>") == "<m:Location>**REDACTED**</m:Location>"


@pytest.mark.parametrize("text", ["", "not xml", "<m:fcid>", None])
def test_text_that_is_no_soap_message_is_unchanged(text):
    assert redact.soap(text) == text


# ---------- Diagnostics keep redacting (unchanged behaviour) ----------

async def test_diagnostics_redact_the_identifiers(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": HOST,
            "client_id": CLIENT_ID,
            "fcid": FCID,
            "tv_mac": TV_MAC,
            "client_mac": HOST_MAC,
        },
    )
    entry.add_to_hass(hass)
    coordinator = LoeweTVCoordinator(hass, HOST, PATH, entry)
    coordinator._device_info = parsers.parse_device_data(DEVICE_DATA)
    entry.runtime_data = coordinator
    try:
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    finally:
        await coordinator.async_shutdown()
    _assert_no_full_value(repr(diagnostics))
    assert diagnostics["connection"]["client_id"] == "**REDACTED**"
    assert diagnostics["connection"]["tv_mac"] == "**REDACTED**"
    assert diagnostics["device_info"]["Chassis"] == "SL320F"


# ---------- SOAP messages in the log ----------

@pytest.fixture
async def client(hass, aioclient_mock) -> LoeweSoapClient:
    return LoeweSoapClient(hass, HOST, PATH)


def _sent(aioclient_mock) -> str:
    return "\n".join(bytes(call[2]).decode() for call in aioclient_mock.mock_calls)


async def test_request_with_session_identifiers_is_logged_masked(client, aioclient_mock, caplog):
    aioclient_mock.post(URL, text=_answer("GetCurrentStatus", "<m:Power>tv</m:Power>"))
    body = client.build_body(
        "GetCurrentStatus", fcid=FCID, client_id=CLIENT_ID, extra_xml="<ltv:Mode>1</ltv:Mode>"
    )
    await client.request("GetCurrentStatus", body)

    logged = _logged(caplog)
    _assert_no_full_value(logged)
    assert "<ltv:fcid>***5432</ltv:fcid><ltv:ClientId>***4567</ltv:ClientId>" in logged
    assert "<ltv:Mode>1</ltv:Mode>" in logged
    assert "<m:Power>tv</m:Power>" in logged
    # The TV gets the full values (spec: Requests to the TV)
    sent = _sent(aioclient_mock)
    assert f"<ltv:fcid>{FCID}</ltv:fcid>" in sent
    assert f"<ltv:ClientId>{CLIENT_ID}</ltv:ClientId>" in sent


async def test_device_data_response_is_logged_masked(client, aioclient_mock, caplog):
    aioclient_mock.post(URL, text=DEVICE_DATA)
    answer = await client.request("GetDeviceData", "<ltv:GetDeviceData/>")

    logged = _logged(caplog)
    _assert_no_full_value(logged)
    assert "<m:Chassis>SL320F</m:Chassis>" in logged
    assert "<m:MAC-Address-LAN>***ee:ff</m:MAC-Address-LAN>" in logged
    assert TV_MAC in answer  # what the integration reads is complete


async def test_error_response_is_logged_masked(client, aioclient_mock, caplog):
    aioclient_mock.post(URL, status=500, text=_answer("GetVolume", ""))
    await client.request("GetVolume", "<ltv:GetVolume/>")

    errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert "500" in errors[0]
    assert "<m:ClientId>***4567</m:ClientId>" in errors[0]
    _assert_no_full_value(_logged(caplog))


async def test_pairing_is_logged_masked(client, aioclient_mock, caplog, monkeypatch):
    async def host_mac(hass):
        return HOST_MAC

    monkeypatch.setattr("custom_components.loewe.soap.async_get_device_mac", host_mac)
    aioclient_mock.post(URL, text=_access("Accepted"))
    result = await client.request_access("HomeAssistant")

    logged = _logged(caplog)
    _assert_no_full_value(logged)
    assert "<DeviceUUID>***55:66</DeviceUUID>" in logged
    assert "Accepted" in logged
    assert result["ClientId"] == CLIENT_ID
    assert f"<DeviceUUID>{HOST_MAC}</DeviceUUID>" in _sent(aioclient_mock)


async def test_pairing_error_response_is_logged_masked(client, aioclient_mock, caplog, monkeypatch):
    async def host_mac(hass):
        return HOST_MAC

    monkeypatch.setattr("custom_components.loewe.soap.async_get_device_mac", host_mac)
    aioclient_mock.post(URL, status=500, text=_access("Denied"))
    assert await client.request_access("HomeAssistant") is None
    _assert_no_full_value(_logged(caplog))


# ---------- Session and Wake-on-LAN log lines of the coordinator ----------

@pytest.fixture
def paired_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": HOST,
            "resource_path": PATH,
            "client_id": CLIENT_ID,
            "fcid": FCID,
            "tv_mac": TV_MAC,
            "client_mac": HOST_MAC,
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def coordinator(hass, paired_entry, aioclient_mock) -> LoeweTVCoordinator:
    coordinator = LoeweTVCoordinator(hass, HOST, PATH, paired_entry)
    paired_entry.runtime_data = coordinator
    yield coordinator
    await coordinator.async_shutdown()


def _pairing_answers(coordinator, monkeypatch, *answers) -> None:
    remaining = list(answers)

    async def request_access(app_name):
        return remaining.pop(0) if len(remaining) > 1 else remaining[0]

    monkeypatch.setattr(coordinator.soap, "request_access", request_access)


async def test_established_session_is_logged_masked(coordinator, monkeypatch, caplog):
    _pairing_answers(coordinator, monkeypatch, {"State": "Accepted", "ClientId": CLIENT_ID, "fcid": FCID})
    await coordinator.async_request_access("HomeAssistant")

    logged = _logged(caplog)
    assert "***4567" in logged
    _assert_no_full_value(logged)
    assert coordinator.client_id == CLIENT_ID  # the session itself is complete


async def test_pairing_not_accepted_is_logged_masked(coordinator, monkeypatch, caplog):
    pending = {"State": "Pending", "ClientId": CLIENT_ID, "fcid": FCID}
    _pairing_answers(coordinator, monkeypatch, pending)
    assert not await coordinator._repair_session()

    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings
    assert all("Pending" in w and "***4567" in w and "***5432" in w for w in warnings)
    _assert_no_full_value(_logged(caplog))


async def test_requests_and_polls_are_logged_masked(coordinator, monkeypatch, caplog):
    async def unreachable(action, body, **kwargs):
        return None

    monkeypatch.setattr(coordinator.soap, "request", unreachable)
    await coordinator._send("GetVolume", "")
    await coordinator._async_update_data()

    logged = _logged(caplog)
    assert "***4567" in logged
    assert "***55:66" in logged
    _assert_no_full_value(logged)


async def test_wake_on_lan_is_logged_masked(coordinator, monkeypatch, caplog):
    woken: list[str] = []

    async def send_wol(hass, mac):
        woken.append(mac)
        raise OSError("no network in tests")  # skips the wait after the packet

    async def key(value, alphabet=None):
        return True

    monkeypatch.setattr("custom_components.loewe.coordinator.async_send_wol", send_wol)
    monkeypatch.setattr(coordinator, "async_inject_rc_key", key)
    monkeypatch.setattr(coordinator, "_entry", None)  # no follow-up polls
    await coordinator.async_power_on()

    logged = _logged(caplog)
    assert "Wake-on-LAN to ***ee:ff" in logged
    _assert_no_full_value(logged)
    assert woken == [TV_MAC]  # the packet goes to the full MAC


# ---------- Adding the TV ----------

@pytest.fixture
def tv_answers(monkeypatch):
    """A TV that answers pairing with `answers["access"]` and reports its device data."""
    answers = {"access": {"State": "Accepted", "ClientId": CLIENT_ID, "fcid": FCID}}

    async def request_access(self, device_name):
        return dict(answers["access"])

    async def request(self, action, inner_xml, **kwargs):
        return DEVICE_DATA.replace("<m:", "<").replace("</m:", "</")

    async def host_mac(hass):
        return HOST_MAC

    async def no_wait(seconds):
        return None

    async def setup_entry(hass, entry):
        return True

    monkeypatch.setattr(LoeweSoapClient, "request_access", request_access)
    monkeypatch.setattr(LoeweSoapClient, "request", request)
    monkeypatch.setattr("custom_components.loewe.config_flow.async_get_device_mac", host_mac)
    # Only the pairing retries in the config flow wait; skip their pause
    monkeypatch.setattr(
        "custom_components.loewe.config_flow.asyncio",
        SimpleNamespace(sleep=no_wait, TimeoutError=asyncio.TimeoutError),
    )
    monkeypatch.setattr("custom_components.loewe.async_setup_entry", setup_entry)
    monkeypatch.setattr("custom_components.loewe.async_unload_entry", setup_entry)
    return answers


async def _add_tv(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": HOST})


async def test_adding_the_tv_logs_its_mac_masked(hass, tv_answers, caplog):
    result = await _add_tv(hass)

    assert result["type"] == "create_entry"
    logged = _logged(caplog)
    assert "***ee:ff" in logged
    assert "***55:66" in logged
    _assert_no_full_value(logged)
    # Stored complete (spec: Masking does not change what the integration uses)
    entry = result["result"]
    assert entry.data["tv_mac"] == TV_MAC
    assert entry.data["client_mac"] == HOST_MAC
    assert entry.data["client_id"] == CLIENT_ID
    assert entry.data["fcid"] == FCID
    assert entry.unique_id == TV_MAC


async def test_pairing_never_accepted_is_logged_masked(hass, tv_answers, caplog):
    tv_answers["access"] = {"State": "Pending", "ClientId": CLIENT_ID, "fcid": FCID}
    result = await _add_tv(hass)

    assert result["errors"] == {"base": "pairing_not_accepted"}
    errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert any("Pending" in e and "***4567" in e for e in errors)
    _assert_no_full_value(_logged(caplog))


async def test_tv_mac_found_later_is_logged_masked(hass, caplog):
    from custom_components.loewe import _async_update_tv_identity

    entry = MockConfigEntry(domain=DOMAIN, data={"host": HOST}, unique_id=f"{DOMAIN}-{HOST}")
    entry.add_to_hass(hass)
    coordinator = LoeweTVCoordinator(hass, HOST, PATH, entry)
    coordinator.tv_mac = TV_MAC
    try:
        _async_update_tv_identity(hass, entry, coordinator)
    finally:
        await coordinator.async_shutdown()

    logged = _logged(caplog)
    assert "***ee:ff" in logged
    _assert_no_full_value(logged)
    assert entry.data["tv_mac"] == TV_MAC
    assert entry.unique_id == TV_MAC


# ---------- Wake-on-LAN with an unusable MAC ----------

def test_invalid_wake_on_lan_mac_is_logged_masked(caplog):
    from custom_components.loewe.network import send_wol

    send_wol("aabbccddeezz")  # twelve characters, two of them no hex digits

    logged = _logged(caplog)
    assert "***eezz" in logged
    assert "aabbccddeezz" not in logged


# ---------- Home Assistant's own MAC changed ----------

async def test_changed_host_mac_is_logged_masked(hass, paired_entry, monkeypatch, caplog):
    new_host_mac = "11:22:33:44:55:77"

    async def host_mac(hass):
        return new_host_mac

    async def tv_off(self, action, inner_xml, **kwargs):
        return None

    monkeypatch.setattr("custom_components.loewe.async_get_device_mac", host_mac)
    monkeypatch.setattr(LoeweSoapClient, "request", tv_off)
    assert await hass.config_entries.async_setup(paired_entry.entry_id)
    await hass.async_block_till_done()

    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("***55:66" in w and "***55:77" in w for w in warnings)
    logged = _logged(caplog)
    _assert_no_full_value(logged)
    assert new_host_mac not in logged
    assert paired_entry.data["client_mac"] == new_host_mac

    assert await hass.config_entries.async_unload(paired_entry.entry_id)
