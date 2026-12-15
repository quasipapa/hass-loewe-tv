# Tasks

All tests go in a new `tests/test_tv_setup.py` (licence header, docstring "Verifies openspec/specs/tv-setup."), offline with `aioclient_mock`. Discovery is started with `hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_DHCP}, data=DhcpServiceInfo(ip=..., hostname=..., macaddress=...))`; no DHCP traffic is involved. Fixtures use documentation addresses only (`192.0.2.x`) and made-up MACs (`aa:bb:cc:00:00:01` LAN, `aa:bb:cc:00:00:02` WLAN), as `tests/test_power_on.py` does. Each task: failing test first, then the code, then `python -m pytest -q` green. Every changed file gets its "Modified in 2026 by quasipapa …" line (or has it extended); the new test module starts with the copyright and SPDX lines.

## 1. Shared pairing and manual setup by host name

- [x] 1.1 Move the pairing loop, MAC capture and entry data out of `async_step_user` into one helper (design decision 6) that returns the entry data and LAN MAC or an error key. Verify that the existing config flow tests in `tests/test_power_on.py` and `tests/test_log_privacy.py` pass unchanged.
- [x] 1.2 Relabel the `user` step for "IP address or host name" in `translations/en.json` (title, description, `host` field). Verify with tests: ` 192.0.2.20 ` creates an entry with host `192.0.2.20` (spec "Setup by IP address"); `Loewe-Connect-32` creates an entry with that host and the SOAP request goes to `http://Loewe-Connect-32:905/...` (spec "Setup by host name").
- [x] 1.3 README: in installation and configuration, the TV is entered by IP address or host name (the one the router shows followed by `.local`, e.g. `Loewe-Connect-32.local`, which the TV answers itself over mDNS; the short name only where the router's DNS knows it), and the TV must be on while pairing. Verify that the README matches the spec requirement "The TV is set up by hand by IP address or host name".

## 2. Device MAC connections

- [x] 2.1 Add `connections` with `CONNECTION_NETWORK_MAC` for each address in `tv_wake_macs`, or `tv_mac` when the list is empty, to the coordinator's `DeviceInfo` (design decision 8). Verify with tests: after setup with LAN and WLAN addresses the device registry entry has both connections and no Bluetooth address (spec "TV with LAN and WLAN addresses"); an entry with only `tv_mac` gets that one connection.

## 3. DHCP discovery of a new TV

- [x] 3.1 Add `"dhcp": [{"hostname": "loewe*"}, {"registered_devices": true}]` to `manifest.json` and the `DhcpServiceInfo` import with fallback (design decision 9). Verify with a test that the manifest's matchers are these two, and that `tests` import the flow module on the pinned Home Assistant without error.
- [x] 3.2 Add `async_step_dhcp` for an unknown MAC: unique ID set to the formatted discovered MAC, `_abort_if_unique_id_configured()`, title placeholder with the host name, then `discovery_confirm` (design decisions 2 and 4); no request to the TV. Verify with tests: DHCP data for `Loewe-Connect-32` shows the `discovery_confirm` form naming it and `aioclient_mock` recorded no call (spec "TV not set up yet", "TV in standby when discovered"); a second DHCP init for the same MAC aborts `already_in_progress` (spec "Repeated DHCP requests"); after the user ignores the flow, a new DHCP init aborts (spec "Ignored discovery").
- [x] 3.3 Add `async_step_discovery_confirm`: the form asks to switch the TV on; on submit it pairs through the helper with the discovered IP and the default resource path; on `cannot_connect` / `pairing_not_accepted` it shows the form again with that error. Add the step, the error text "Cannot connect to the TV. Switch it on and try again." and the abort reasons to `translations/en.json`. Verify with tests for the spec scenarios "TV switched on" (entry with discovered host, LAN MAC as unique ID, `tv_wake_macs` stored), "TV in standby when confirmed" and "Second attempt after switching on".
- [x] 3.4 When an entry is created (manual or discovered), abort every other in-progress flow of the domain whose unique ID is one of the new entry's network MAC addresses (design decision 5). Verify with a test for the spec scenario "Discovered TV set up by hand": a discovery flow keyed by the WLAN MAC is gone after a manual setup that ends with the LAN MAC, and one entry exists.
- [x] 3.5 Verify with a test that a DHCP request with host name `livingroom-tv` does not match the manifest's host name pattern (spec "Other host name"): the matchers as Home Assistant's loader reads them, applied with the lowercased `fnmatch` rule of the DHCP watcher (the DHCP component itself needs `aiodhcpwatcher`, which the test environment lacks).

## 4. Following a known TV's IP address

- [x] 4.1 In `async_step_dhcp`, before the new-TV path, match the formatted MAC against each non-ignored entry's `unique_id`, `tv_mac` and `tv_wake_macs` (design decision 3); on a match abort `already_configured`, and when the entry's host is an IP address and differs, first update the host, update the title only if it is `Loewe TV (<old host>)`, and reload the entry. Verify with tests for the spec scenarios "TV on LAN gets a new address", "TV on WLAN gets a new address" (unique ID unchanged), "Same address" (no update, no reload), "Default title follows the address", "Title chosen by the user", "Entry set up by host name" (host kept, no reload, no offer) and "Recognised under another host name".
- [x] 4.2 Log the discovered MAC masked. Verify with a test that the debug log of a DHCP step contains `***00:02` and no full MAC (`log-privacy` spec).
- [x] 4.3 README: a section on discovery (where the TV appears, that it is offered also in standby but pairs only when on, that a new IP address is taken over automatically, that a host name entered by hand is never replaced), and when discovery cannot work (Home Assistant without host networking, a TV with a static IP address, a renamed host name before the first setup). Verify that the README matches the spec.

## 5. Checks

- [x] 5.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.3.0 validate --all --strict`; both pass.
- [x] 5.2 Put the manual checks on a real Loewe TV into the pull request (done on a Loewe Connect 32 on WLAN; results in the pull request):
  - Loewe entry removed, TV on: after the TV's next DHCP request (or a Home Assistant restart) it appears under *Discovered* with its host name; confirming pairs it (spec "Discovered on the home network").
  - Same with the TV in standby: it is offered; confirming shows the switch-on error; after switching on, the second attempt pairs it.
  - A new IP address given to the set-up TV in the router, TV reconnected: the entry's host follows and the entities become available without user action (spec "Integration unavailable after an address change").
  - Setup by host name as the router shows it: pairing works and the media player reports the TV's state (spec "Setup by host name on the home network").
  - The device page lists the TV's LAN and WLAN MAC addresses; the debug log shows MACs masked only.

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- Close issue #11 through the pull request ("Fixes #11").
