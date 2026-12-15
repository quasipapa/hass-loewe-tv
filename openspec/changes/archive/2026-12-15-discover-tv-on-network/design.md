# Design

## Context

The config flow has one step, `user`: it takes a host and a resource path, pairs with `RequestAccess`, reads `GetDeviceData` over the paired session and creates the entry with the TV's LAN MAC as unique ID (`power-on` spec) and all network MAC addresses in `tv_wake_macs`. The coordinator fills `tv_wake_macs` in on every poll, so entries from before 1.6.3 have it once the TV was on. The host goes unchecked into the SOAP URL; nothing reads it as an IP address. The device has `identifiers` only, no `connections`. Every SOAP call sends the session's `fcid` and `ClientId`, so the TV cannot be asked anything before pairing without first finding out what it answers unpaired.

Findings on a Loewe Connect 32 (SL320F, SW 5.4.6.0, WLAN): DHCP host name `Loewe-Connect-32`; the WLAN MAC prefix belongs to the WLAN module vendor (Liteon), not Loewe; Home Assistant already sees the TV over SSDP as a DLNA renderer, but its description XML was never read.

## Goals / Non-Goals

**Goals:**
- One code path for pairing, used by the manual and the discovery setup.
- Identity unchanged: the unique ID stays the LAN MAC; discovery maps a WLAN MAC to the entry through the stored addresses.

**Non-Goals:**
- A reconfigure flow for changing the host by hand.
- Updating the device registry's connections while the integration runs; they follow on the next entry load.

## Decisions

### 1. Matchers: host name `loewe*` plus `registered_devices`
`manifest.json` gets `"dhcp": [{"hostname": "loewe*"}, {"registered_devices": true}]`. Home Assistant lowercases host names before matching. `registered_devices` makes Home Assistant hand over DHCP data for any MAC listed as a connection of a device of this integration, so a TV renamed in the router is still followed once it is set up.

Rejected:
- *MAC prefix matcher*: the WLAN prefix is the module vendor's and matches unrelated devices; whether the LAN MAC carries a Loewe OUI is unchecked.
- *SSDP in this change*: no description XML read, so no reliable matcher (proposal, out of scope).

### 2. Offer the TV without contacting it; check at pairing
`async_step_dhcp` does not connect to the TV. It sets the title placeholders (host name) and goes to `discovery_confirm`, which pairs on submit and shows `cannot_connect` / `pairing_not_accepted` as errors on the same step.

Rejected: *check port 905 (or `GetDeviceData`) and abort quietly if it fails*, the first idea in issue #11. Home Assistant's DHCP watcher reports a device again only when its IP address or host name changes; a TV in standby at its first DHCP request would then stay hidden until the next address change or Home Assistant restart. The host name `loewe*` is specific enough that a false offer is unlikely, and pairing is the real check anyway. A check through `GetDeviceData` was also rejected because the TV may not answer it without a paired session.

### 3. Known TV: match against all stored MAC addresses
Before anything else, `async_step_dhcp` formats the discovered MAC and looks through the domain's entries (not ignored ones) for it in `unique_id`, `tv_mac` and `tv_wake_macs`. On a match it aborts with `already_configured`; if the entry's host is an IP address (`ipaddress.ip_address` accepts it) and differs, it first updates the host, the default title, and reloads the entry.

Rejected:
- *Only `async_set_unique_id` + `_abort_if_unique_id_configured(updates=...)`*: the unique ID is the LAN MAC, but over WLAN DHCP reports the WLAN MAC, so a WLAN TV would be offered again as new.
- *Switch the unique ID to the MAC in use*: changes the entry identity whenever the connection changes, against the `power-on` requirement.

### 4. Discovery flow's unique ID: the discovered MAC, replaced at pairing
After no entry matched, the flow sets its unique ID to the discovered MAC and calls `_abort_if_unique_id_configured()`. That gives Home Assistant's built-in handling: one flow per MAC (repeated DHCP requests abort as `already_in_progress`) and "Ignore" storing an ignored entry under that MAC, which later DHCP requests hit. At pairing the unique ID is set to the LAN MAC (`raise_on_progress=False`) exactly as in the manual step, so the duplicate check of the `power-on` spec still applies.

### 5. Manual setup removes a pending offer for the same TV
Home Assistant aborts other flows only when they have the same unique ID; a discovery flow keyed by the WLAN MAC would survive a manual setup that ends with the LAN MAC. When an entry is created, the flow aborts every other in-progress flow of the domain whose unique ID is one of the new entry's network MAC addresses.

### 6. One pairing helper for both steps
The pairing loop, the MAC capture and the entry data move from `async_step_user` into one helper that returns either the entry data and LAN MAC or an error key. `async_step_user` and `async_step_discovery_confirm` both call it. The discovery path uses the default resource path; a TV needing another path is set up by hand (the form keeps the field).

### 7. Host may be a host name
The `user` form's label and description say "IP address or host name". The value is stripped and stored as entered; it is resolved by aiohttp on every request, so a TV whose IP changes stays reachable without discovery. Discovery never overwrites a host name (decision 3). The default entry title remains `Loewe TV (<host>)`.

### 8. Device connections from the stored addresses
`DeviceInfo` gets `connections={(CONNECTION_NETWORK_MAC, mac) ...}` from `tv_wake_macs`, or from `tv_mac` when the list is empty. The device registry merges connections, so existing devices gain them on their next load; nothing is removed.

### 9. `DhcpServiceInfo` import
The class lives in `homeassistant.helpers.service_info.dhcp` in current Home Assistant and in `homeassistant.components.dhcp` in the minimum version (2024.6, `hacs.json`). Import from the helper module and fall back to the component module; the type is only used for annotation and attribute access (`ip`, `hostname`, `macaddress`).

### 10. Logging
The discovered MAC address is logged through `redact.mac` (`log-privacy` spec). Host names and IP addresses are logged as today.

## Risks / Trade-offs

- [Home Assistant not in the host network, e.g. a Docker container without `network_mode: host`, sees no DHCP requests] → manual setup by IP address or host name stays; README says so.
- [TV with a static IP address sends no DHCP requests] → manual setup; an IP change there is the user's own act.
- [Router or user renamed the TV's host name before the first setup] → not discovered; after a manual setup, `registered_devices` follows it by MAC.
- [A host name entered by hand is not resolvable from Home Assistant] → pairing fails with `cannot_connect`. On the Loewe Connect 32 the short name `Loewe-Connect-32` did not resolve, `Loewe-Connect-32.local` did (the TV answers mDNS); the README recommends the `.local` form.
- [Entries whose TV has not been on since 1.6.3 have no `tv_wake_macs`] → matching falls back to `unique_id` and `tv_mac`; a WLAN-connected TV is matched once the next poll has stored the addresses.
- [Reload on an address change while the user is watching] → only when the address actually changed; the entry was unreachable then anyway.

## Migration Plan

No data migration. Existing entries keep their keys; their devices gain MAC connections on the next load after the update. Rollback: installing the previous release removes the matchers and the steps; entries and their (possibly updated) hosts keep working.
