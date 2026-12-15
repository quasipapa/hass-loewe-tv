# Proposal

## Why

Adding the Loewe TV needs its IP address, and the entry keeps that address for good: when the router later gives the TV a different one, the integration cannot reach the TV and stays unavailable until the user adds the TV again (issue #11). Home Assistant already sees the TV on the network: it requests its address by DHCP with a host name that starts with `Loewe` (e.g. `Loewe-Connect-32`).

## What Changes

- **DHCP discovery.** The manifest declares a DHCP matcher for host names starting with `loewe` and for devices already registered by this integration. A TV that is not set up yet appears under *Settings → Devices & services → Discovered* as "Loewe TV" with its host name. It is always offered, also while it is in standby; nothing is checked before.
- **Confirming the discovered TV** shows a step that asks to switch the TV on and starts the same pairing as the manual setup. If the TV does not answer (standby, off), the step says so and the user can try again; the offer stays.
- **A known TV on a new IP address.** When the DHCP data of an existing entry's TV (matched by any of its stored network MAC addresses, LAN or WLAN) shows a new IP address, the entry's host is replaced by it and the integration reloads. An entry whose host is a host name is left unchanged. The entry title follows only while it is still the default `Loewe TV (<address>)`.
- **Device MAC addresses.** The Loewe TV device in Home Assistant lists the TV's network MAC addresses as connections, so the device page shows them and DHCP recognises the TV even under another host name.
- **Manual setup by IP address or host name.** The setup form's field becomes "IP address or host name"; a host name is kept as entered and resolved on every connection.
- **No duplicate offers.** A TV that is already set up, or whose discovery the user ignored, is not offered again; setting a discovered TV up by hand removes its pending offer.
- README: discovery, the manual fallback with IP address or host name, and that the TV must be on to pair.

Out of scope:

- SSDP/UPnP discovery (the TV's DLNA description has not been read yet; a later change).
- Zeroconf/mDNS, and checking the TV model before it is offered (it is unknown whether `GetDeviceData` answers without a paired session).
- Pairing without the TV switched on, and switching the TV on from the discovery step.
- Changing an entry's host from a host name to an IP address or back after setup (the user removes and adds the TV).

## Capabilities

### New Capabilities
- `tv-setup`: how the TV gets into Home Assistant and stays reachable: DHCP discovery and its confirmation, manual setup by IP address or host name, following the TV's new IP address, the device's MAC connections, and no duplicate offers.

### Modified Capabilities

(none) — the `power-on` requirement on the entry's unique ID (the TV's LAN MAC) stays as it is; discovery matches the WLAN MAC through the stored wake addresses instead of changing the identity.

## Impact

- Code: `manifest.json` (`dhcp` matchers), `config_flow.py` (DHCP step, confirmation step, matching against stored MAC addresses, host update, field label), `coordinator.py` (`DeviceInfo.connections`), `translations/en.json` (new steps, errors, abort reasons).
- Home Assistant APIs: DHCP discovery (`DhcpServiceInfo`, whose import path moved between the minimum Home Assistant version and current ones), device registry connections.
- Config entry data: unchanged keys; `host` may now hold a host name. No migration.
- TV traffic: none at discovery; pairing as today once the user confirms.
- Docs: README installation and configuration sections.
