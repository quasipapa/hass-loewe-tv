# Proposal

## Why

With `custom_components.loewe: debug` enabled, as the README suggests for troubleshooting, the integration writes identifiers of the user's home in clear text to the Home Assistant log: the TV's MAC address, the MAC address of the Home Assistant host (sent to the TV as `DeviceUUID`), and the session identifiers `ClientId` and `fcid` from pairing. The full SOAP request and response bodies carry all of them. Users paste these logs into public GitHub issues. CodeQL (alert `py/clear-text-logging-sensitive-data`) reported one of these log lines in `config_flow.py`. The diagnostics download already redacts the same values, so logs should not reveal what diagnostics hide.

## What Changes

- In every log message of the integration, at every level, MAC addresses (TV and Home Assistant host) and the session identifiers `ClientId` and `fcid` appear masked. Only a short ending stays readable, so two values can still be told apart while debugging (e.g. `***ee:ff`).
- SOAP request and response bodies in the debug log keep their structure; the text of the elements `fcid`, `ClientId`, `DeviceUUID`, `MAC-Address`, `MAC-Address-LAN`, `MAC-Address-WLAN`, `MAC-Address-BT`, `OwnVolumeId` and `Location` is masked. `OwnVolumeId` (in the TV's device data) is a version 1 UUID whose last block is the TV's MAC address; the check on a real TV found it.
- The diagnostics download redacts `OwnVolumeId` too; until now it showed it in full.
- Logged pairing results (the parsed `RequestAccess` answer, e.g. "RequestAccess never reached accepted state") show the same masked values.
- The values the integration stores and sends are unchanged: the config entry, the SOAP requests to the TV, Wake-on-LAN and the device's unique ID keep the full values.
- The README's "Logging (optional)" section says that identifiers are masked in the log and that the TV's IP address is not.

Out of scope:

- The TV's IP address and host name in log messages. Home Assistant integrations commonly log them, they are needed to tell which TV a message is about, and they are addresses of the private network.
- Programme titles, channel names and the device name in log messages.
- The diagnostics download beyond `OwnVolumeId`: it already redacts the other values.
- Log output of Home Assistant itself or of aiohttp.

## Capabilities

### New Capabilities
- `log-privacy`: which identifiers of the user's home the integration never writes to the Home Assistant log in full, and how they appear instead.

### Modified Capabilities

(none)

## Impact

- Code: a new module with the masking helpers (built on Home Assistant's `homeassistant.helpers.redact`, available since the minimum Home Assistant version); log calls in `soap.py`, `coordinator.py`, `config_flow.py`, `__init__.py` and `network.py`; `const.py` (`DeviceUUID` joins the keys to redact).
- No change to what is sent to the TV, stored in the config entry or shown in entities. No new dependencies.
- CodeQL: the open alert is expected to close with the first analysis of `main` after the merge.
