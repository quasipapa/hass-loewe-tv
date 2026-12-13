# Tasks

All tests go in a new `tests/test_log_privacy.py` (licence header, docstring "Verifies openspec/specs/log-privacy."), offline with `aioclient_mock`, and check log output through pytest's `caplog` at debug level. Fixtures use the element structure of the TV's answers with made-up values only (MAC `aa:bb:cc:dd:ee:ff`, host MAC `11:22:33:44:55:66`, ClientId `LRemoteClient-3-1234567`, fcid `98765432`). Each task: failing test first, then the code, then `python -m pytest -q` green. Every changed file gets its "Modified in 2026 by quasipapa …" line (or has it extended); the new module starts with the copyright and SPDX lines.

## 1. Masking helpers

- [x] 1.1 Add `DeviceUUID` to `TO_REDACT` in `const.py`. Verify with a test that the diagnostics output still redacts the TV MAC, client MAC, ClientId and fcid (existing behaviour kept).
- [x] 1.2 Create `custom_components/loewe/redact.py` with `mac`, `ident`, `result` and `soap` as design.md describes, built on `homeassistant.helpers.redact.partial_redact`. Verify with unit tests: `mac("aa:bb:cc:dd:ee:ff")` is `***ee:ff`; `ident("LRemoteClient-3-1234567")` is `***4567`; a value shorter than eight characters and `None` give a mask with no part of the value; `result` masks ClientId and fcid and keeps `State`; `soap` masks the text of every element named in `TO_REDACT` with and without a namespace prefix (`<ltv:fcid>`, `<m:ClientId>`, `<fcid>`), keeps all other elements and the structure, and returns a string that is not XML unchanged.

## 2. Log calls

- [x] 2.1 `soap.py`: mask `build_body`, the request envelope, the response and the error body in `request`, and the `RequestAccess` envelope, response, error body and parsed result; mask bodies only when debug logging is enabled. Verify with tests (spec "SOAP messages in the log are masked", all three scenarios, and "Host MAC sent when pairing"): a `GetCurrentStatus` request with fcid and ClientId, a `GetDeviceData` response with all four MAC elements and a chassis, a 500 response whose body has a ClientId, and a `RequestAccess` round trip; the log has none of the full values. Also verify that the body aiohttp sent to the TV carries the full fcid and ClientId (spec "Requests to the TV").
- [x] 2.2 `coordinator.py`: mask "Session established", "RequestAccess failed or rejected", "Session repair … failed" and the Wake-on-LAN target. Verify with tests: an accepted `RequestAccess` logs `***4567` and not the full ClientId (spec "Session established"); a pending answer logs the state in full and ClientId and fcid masked (spec "Pairing not accepted"); turning on the media player while the TV is off logs the MAC as `***ee:ff` (spec "Wake-on-LAN").
- [x] 2.3 `config_flow.py` and `__init__.py`: mask the captured TV MAC, the captured client MAC, the stored TV MAC and the "never reached accepted state" result. Verify with a config-flow test that adds a TV with MAC `aa:bb:cc:dd:ee:ff`: the log contains `***ee:ff` and not the full MAC (spec "TV MAC captured during setup"), and the created config entry and unique ID hold the full MAC (spec "Masking does not change what the integration uses").
- [x] 2.4 `network.py`: the "Invalid MAC for WOL" error no longer repeats the full value. Verify with a test that calls `send_wol` with an invalid MAC of twelve characters and finds only the masked value in the log.
- [x] 2.5 Check that no log call is left that passes `mac`, `client_id`, `fcid`, a parsed `RequestAccess` answer or a SOAP body unmasked: `grep -nE "_LOGGER\.[a-z]+\(" -r custom_components/loewe` and review every hit against the spec. Record the result in the pull request.
- [x] 2.6 Mask `OwnVolumeId` (found in the log of the check on a real TV: a version 1 UUID ending in the TV's WLAN MAC): add it to `TO_REDACT` and mask it like a session identifier. Verify with tests: the logged `GetDeviceData` response and `redact.soap` show `***eeff` for a volume ID ending in the test MAC, and the diagnostics output contains no full MAC with device data that has a volume ID.

## 3. Documentation and checks

- [x] 3.1 README, section "Logging (optional)": add that MAC addresses and the pairing identifiers appear masked in the log, so a debug log can be shared in an issue, and that the TV's IP address does appear and can be removed by hand. Verify that the section matches the spec.
- [x] 3.2 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.3.0 validate --all --strict`; both pass.
- [x] 3.3 Put the manual checks on a real Loewe TV into the pull request:
  - With `custom_components.loewe: debug`, remove and add the TV again, then restart Home Assistant: setup and pairing work, and the log shows MAC addresses, ClientId and fcid only masked.
  - Put the TV into standby and turn on the Loewe media player: the TV wakes up (spec "Wake the TV after setup").
  - Channel change, volume and a remote key still work after a session repair (TV restarted from the mains).

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- After the merge, check that the CodeQL alert `py/clear-text-logging-sensitive-data` is closed on `main`; if not, dismiss it as a false positive with a link to the pull request (design.md, CodeQL).
