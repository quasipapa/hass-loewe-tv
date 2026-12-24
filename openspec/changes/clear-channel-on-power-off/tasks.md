# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests go in a new `tests/test_power_off.py` (copyright and SPDX lines, docstring "Verifies openspec/specs/power-off."). They use the `fake_tv` and `loewe_entry` fixtures and Home Assistant's own actions, and set `coordinator.RECONNECT_GRACE` back to 45, because the fixture sets it to 0. Every changed file gets its "Modified in 2026 by quasipapa …" line extended.

## 1. Switching off

- [x] 1.1 Let the fake TV in `tests/fake_tv.py` react to the power-off key: go to standby, stop answering, or leave the key unanswered, as the test chooses, without changing the existing tests. Verify that the full suite still passes.
- [x] 1.2 Publish the off state in the coordinator when the TV has accepted the power-off key (design decision 1), and remove the media player's own optimistic state from `async_turn_off`. Verify with tests for all scenarios of "All entities show the TV as off once it has accepted the power-off key" that are not marked "(manual)", and for "Key not answered".
- [x] 1.3 Remove the refresh from `remote.async_turn_off`, and end the polls that follow a power-on when the TV is switched off (design decision 4). Verify with tests that the TV gets no `GetCurrentStatus` right after `remote.turn_off`, and none from the follow-up after a power-on followed by a power-off.

## 2. Polls after the power-off

- [x] 2.1 Leave out the reconnect grace period for 45 s after a power-off, and end the power-on grace period with it (design decisions 1 and 2). Correct the comment above `RECONNECT_GRACE`, which says that a switched-off TV stays reachable. Verify with tests for the scenarios of "A TV that stops answering after the power-off stays off", "A TV that reports on after the power-off is shown as on" and "A short network drop is not a power-off", moving `time.monotonic` forward instead of waiting, and for a poll that still finds the TV on 2 s after the key, followed by polls without an answer: the TV is off with the first of them.
- [x] 2.2 Keep the channel in `_async_update_events` and drop the result when the channel has changed meanwhile (design decision 5). Verify with a test for "Switched off while the programme is being read" that holds the TV's answer to `GetCurrentEvent` until the TV has been switched off.
- [x] 2.3 Discard a poll that started before the power-off, also when it fails (design decision 3). Verify with a test for "Switched off during a poll", and with one in which the running poll gets an empty status: the entities stay available and off.

## 3. README

- [x] 3.1 Section "Remote": say that `turn_off` and the `power_off` key show the TV as off at once in all entities, and that after `power` (toggle) or the TV's own remote it can take up to about 45 seconds. Section "Choosing channels from a list", at "Unknown": link to it instead of repeating it. Verify that both match the spec and that the link works.

## 4. Checks

- [x] 4.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [x] 4.2 Put the manual checks on a real Loewe TV into the pull request, for the maintainer to carry out before the change is archived, with debug logging on:
  - Watching a channel, switch off with the media player, then the same with the remote: all entities change together and stay off for two minutes (spec "Switched off on a real TV").
  - Send `remote.send_command` with `power_off`: the same.
  - Switch on, then off again within 30 seconds: stays off.
  - Switch off and press volume down in Home Assistant within 3 seconds: record what `GetCurrentStatus` answers, and whether the entities go back to on for a moment.
  - Switch off, then on again from Home Assistant after 10 seconds: the media player shows the TV as on while it starts, then the channel.
  - Switch off with the TV's own remote: record whether the log again shows HTTP 500 "returned no envelope" (input for a possible follow-up issue, design decision 2).

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issue #30 through the pull request ("Closes #30").
