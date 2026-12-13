# Tasks

All tests go in a new `tests/test_power_on.py` (licence header, docstring "Verifies openspec/specs/power-on."), offline with `aioclient_mock`. Magic packets are captured by patching `async_send_wol` where the coordinator imports it; nothing is sent on the network. Waits are tested with `WAKE_CHECK_INTERVAL` and `WAKE_TIMEOUT` patched to small values, or with Home Assistant's time helpers, never with real 90 s sleeps. Fixtures use made-up MACs only (`aa:bb:cc:00:00:01` LAN, `aa:bb:cc:00:00:02` WLAN, `aa:bb:cc:00:00:03` Bluetooth). Each task: failing test first, then the code, then `python -m pytest -q` green. Every changed file gets its "Modified in 2026 by quasipapa …" line (or has it extended); the new test module starts with the copyright and SPDX lines.

## 1. Wake MACs

- [x] 1.1 Add `parsers.wake_macs(device)` as design.md describes (`MAC-Address`, `MAC-Address-LAN`, `MAC-Address-WLAN`, distinct, in that order, without the Bluetooth address); `device_mac()` stays as it is. Verify with unit tests: WLAN device data gives `[…:02, …:01]`; LAN-only data gives `[…:01]`; `MAC-Address-BT` never appears; empty values and differently written duplicates (case, separators) are dropped; `device_mac()` still returns the LAN MAC for WLAN device data.
- [x] 1.2 Add `CONF_TV_WAKE_MACS` to `const.py`; store the list in the config flow at setup; the coordinator reads it at start and stores it again at a poll whose device data gives a different list. Verify with tests: a config flow with WLAN device data creates an entry with both MACs in `tv_wake_macs` and the LAN MAC as unique ID; a loaded entry from 1.6.2 (only `tv_mac`, LAN MAC as unique ID) gets `tv_wake_macs` after a poll with WLAN device data and keeps its unique ID (spec "Existing entry, TV on WLAN"); adding the same TV again over WLAN aborts with `already_configured` (spec "Same TV added again over WLAN").
- [x] 1.3 `async_power_on` sends one magic packet per wake MAC, falling back to `[tv_mac]` when the list is empty, and logs each target masked. Verify with tests for the spec scenarios "TV connected over WLAN", "TV reports only a LAN address", "Home Assistant restarted while the TV is in standby" (entry data only, TV not answering), "Entry from an earlier version" and "Bluetooth address"; and that the existing log-privacy test for the Wake-on-LAN message still passes (`***ee:ff`, no full MAC).

## 2. Power-on sequence

- [x] 2.1 Pass an optional `timeout` from `_safe_request` and `_send` through to `LoeweSoapClient.request()`. Verify with a test that a `GetCurrentStatus` with `timeout=3` hands that timeout to the request (existing calls keep 8 s).
- [x] 2.2 Replace the 1 s sleep and direct key in `async_power_on` with the background wake task from design.md (`WAKE_CHECK_INTERVAL` 3 s, `WAKE_TIMEOUT` 90 s, `GetCurrentStatus` with a 3 s timeout, `_power_on_at` and the follow-up started when the key is sent). Verify with tests: TV answering at once gets the key without waiting (spec "TV in standby and answering"); TV answering after several failed checks gets the key right after its first answer, and `media_player.turn_on` returned before that (spec "TV asleep, answers after a minute"); TV never answering gets no key and the log has a warning containing "TV einschalten über LAN" (spec "TV never answers"); `remote.turn_on` gives the same sequence (spec "remote.turn_on").
- [x] 2.3 A second `async_power_on` while the task runs only sends the packets; `async_power_off` cancels the task; unloading the entry cancels it. Verify with tests for "Turn-on pressed twice" (one key) and "Turned off while waking" (no key after the TV answers), and that unloading the entry during a wake leaves no pending task.
- [x] 2.4 Verify the media player state while waking with tests: with the TV not answering, the media player stays `off` across polls after `media_player.turn_on` (spec "Waking from standby"); after the key and a status answer reporting on, it leaves `off` through the follow-up refresh, before the next regular poll (spec "Switched on after the key"). Update the docstrings of `media_player.async_turn_on` and `remote.async_turn_on`.

## 3. Documentation and checks

- [x] 3.1 README: under the media player features, say that switching on from standby needs *TV einschalten über LAN* enabled on the TV (Multimedia/Netzwerk → Netzwerkeinstellungen), that the magic packet goes to the TV's LAN and WLAN addresses, and that over WLAN the TV takes about a minute to come on; replace "MAC address is captured for WOL" with why the TV must be on during setup (IP only, MAC addresses read then); say that an entry from 1.6.2 or earlier needs the TV on once before switching on over WLAN works. Verify that the README matches the spec.
- [x] 3.2 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.3.0 validate --all --strict`; both pass.
- [x] 3.3 Put the manual checks on a real Loewe TV into the pull request:
  - TV on WLAN with *TV einschalten über LAN* on, in standby for at least an hour, after a Home Assistant restart: `media_player.turn_on` switches it on with picture and sound within about 90 s; the media player stays `off` until then (spec "Switched on over WLAN from standby").
  - TV switched off a few seconds before: `media_player.turn_on` switches it on (over WLAN the TV is asleep within seconds of switching off, so this takes about 35 s; 1.6.2 did not switch it on at all).
  - Entry from 1.6.2, TV asleep after the update: `media_player.turn_on` gets no answer, the log has the warning after about 90 s; once the TV has been on, `tv_wake_macs` holds the WLAN address first.
  - The existing config entry keeps its unique ID and no second entry or device appears.
  - Debug log: the Wake-on-LAN targets appear masked only.

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- Close issue #6 through the pull request ("Fixes #6").
