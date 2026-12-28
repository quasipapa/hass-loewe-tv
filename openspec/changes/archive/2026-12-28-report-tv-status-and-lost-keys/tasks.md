# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. New tests are offline, use `FakeTV` from `tests/fake_tv.py` where the whole integration is set up, and carry the copyright and SPDX lines and a docstring naming the spec. Every changed file from the original integration gets its "Modified in 2026 by quasipapa …" line extended, or added if it has none (`sensor.py` and `button.py` have none).

## 1. Status sensor

- [x] 1.1 Track in the coordinator whether a start is running and whether the last one failed, derive the status, and tell the entities when a start begins or ends (design decisions 2 and 3). Verify in a new `tests/test_tv_status.py` with the status after: turn-on without an answer, 90 s without an answer, a late answer, a second turn-on, a turn-off while starting and after a failure, a channel chosen in standby, the key accepted without the TV switching on, and two overlapping starts.
- [x] 1.2 Add the enum sensor "Status" with name and state texts in `translations/en.json` (design decision 1). Verify with tests for all scenarios of the `tv-status` spec that are not marked "(manual)", through Home Assistant's state machine, and that sensor and media player change in the same update after a power-off.
- [x] 1.3 README: the sensor under "Sensors", its values in "Switching on from standby" (including that `unreachable` is normal in deep standby), and an example automation that notifies on `start_failed`. Verify that the example is valid YAML and the values match the spec.

## 2. Expired session

- [x] 2.1 Let `FakeTV` expire its session: `Get*` requests and keys are answered without content and keys have no effect until `RequestAccess`; add a switch for a TV that answers keys without content in a valid session. Verify that the existing suite passes unchanged.
- [x] 2.2 Check the session after an empty answer to a key and send the key again only if the session was renewed (design decision 6). Verify with tests for all scenarios of "A key that meets an expired session is sent again" that are not marked "(manual)", counting the keys the TV received.

## 3. Lost keys are reported

- [x] 3.1 Add the coordinator method that raises `key_not_accepted`, and use it in `remote.send_command`, which stops at the first failure (design decisions 4 and 5). Verify in `tests/test_remote_keys.py` through the `remote.send_command` action: error with the key's name, rest of the sequence not sent, unknown key names still skipped, key tried after an unanswered poll.
- [x] 3.2 Use it in the buttons, `loewe.channel_up` / `channel_down` and the amplifier's volume and mute keys. Verify with one test per action, one for `channel_up` on two TVs of which the first does not answer, and that `media_player.turn_off` and `remote.turn_off` succeed without an answer.
- [x] 3.3 README: a section "When a key does not arrive" under "Remote" with the error, which actions report it, `continue_on_error` and a condition on the sensor, and that `power_on` as a key does not wake a sleeping TV while `remote.turn_on` does. Include a table of what the Status sensor can show when a key fails, and why (`unreachable`, `starting`, `start_failed`, `standby` until the next poll, `on` for up to about 45 s after the connection is lost, or longer while the TV boots), and say that the error itself does not change the sensor, so a condition on it prevents most errors but not all. Verify that the examples are valid YAML and that the table matches the `tv-status` spec.

## 4. Name of the device

- [x] 4.1 Use the name in the device registry while the TV has not answered since the start (design decision 7). Verify in `tests/test_tv_setup.py` with one test per scenario of the `tv-setup` delta, and one for a device without any name from the TV.

## 5. Checks

- [x] 5.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [x] 5.2 Put the manual checks on a real Loewe TV into the pull request, for the maintainer to carry out before the change is archived, and record the results there and in the design:
  - TV on, `info` sent once with a made-up client ID, outside the integration: is the answer empty, and does the info bar stay away? (design, Risks)
  - Switch on over WLAN from standby, also while the TV no longer answers: `starting` at once, `on` with the picture. (Planned after an hour in standby; done after a few minutes.)
  - *TV einschalten über LAN* off, or the TV without power: `start_failed` after 90 s.
  - Switch off: `standby`, then `unreachable`; how long that takes.
  - TV asleep: a dashboard button and `remote.send_command` show the error; how long that takes.
  - `media_player.turn_off` with the TV asleep: no error.

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issue #35 through the pull request ("Closes #35").
- Mention in the release notes that actions sending keys can now fail.
