# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests go in a new `tests/test_recording_timers.py` (copyright and SPDX lines, docstring "Verifies openspec/specs/recording-timers."). They use the `fake_tv` and `loewe_entry` fixtures, check the entities' states, and move the coordinator's clock instead of waiting.

## 1. Reading the timers

- [x] 1.1 Move the `clock` fixture from `tests/test_power_off.py` to `tests/conftest.py`, with a way to start at a low uptime, so that both test modules can use it. Verify that the full suite still passes.
- [x] 1.2 Start `_timers_checked_at` and `_last_on_at` at minus infinity (design decision 5). Verify with tests for both scenarios of "The timers are read with the first poll the TV answers", at an uptime of 100 s, and with one that a TV in standby that stops answering at an uptime of 30 s is `unreachable` with the next poll.
- [x] 1.3 Read the timers every 60 s and correct the comment above `TIMERS_POLL_INTERVAL` (design decision 1). Verify with tests for the scenarios of "Recording timers follow the TV within about a minute" that are not marked "(manual)", and that polls 10 s apart ask for the timer list once a minute.

## 2. Switching off

- [x] 2.1 Read the timers in the background once the TV has accepted the power-off key, and publish them (design decision 2). Verify with tests for the two scenarios with a switch-off from Home Assistant and for "Timer list not answered during the switch-off", holding the TV's answer to `GetTimerList` until the action has returned.
- [x] 2.2 Read the timers with a poll that finds the TV newly in standby (design decision 2). Verify with a test for "Recording stopped, then TV switched off with its own remote", and that the next standby poll does not read them again.

## 3. TV that does not answer

- [x] 3.1 End recordings once the TV has not answered for 45 s (design decision 3). Verify with tests for the scenarios "Recording over, TV silent" and "Single missed poll", and for a TV that was on and drops off the network during a recording.
- [x] 3.2 Read the timers with the first poll that the TV answers after an unanswered one (design decision 3). Verify with a test for "Network drop during a recording", with less than 60 seconds between the last read and that poll.

- [x] 3.3 Leave out timers whose end has passed once the TV has not answered for 45 s (design decision 4). Verify with tests for the scenarios of "Timers that are over do not count while the TV is silent" that are not marked "(manual)".

## 4. Documentation

- [x] 4.1 README: "Scheduled Recordings" says "Read every 5 minutes"; change it to about once a minute, when the TV is switched off, and straight after `loewe.record`. "Recording": say how soon it follows the TV, that it goes off when the TV has not answered for 45 seconds, and that an automation that cuts the power afterwards should wait some minutes. Verify that both match the spec.
- [x] 4.2 Extend the "Modified in 2026 by quasipapa …" line of `coordinator.py`. Verify that every other changed file has its notice or copyright line.

- [x] 4.3 README: "Scheduled Recordings" says what happens to timers that are over while the TV does not answer. Verify that it matches the spec.

## 5. Checks

- [x] 5.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [ ] 5.2 List the manual checks on a real Loewe TV in the pull request, for the maintainer to carry out before the change is archived, with debug logging on, and record the results there and in design.md:
  - Start a recording on the TV, and stop it there a few minutes later: Recording follows within about 70 seconds each time.
  - Start a recording on the TV and switch the TV off from Home Assistant within 30 seconds: Recording is on within a few seconds. Record whether the log shows an answer to `GetTimerList` right after the key.
  - Stop that recording early on the TV, and switch the TV off from Home Assistant within 30 seconds: Recording is off and stays off.
  - The same, but switch off with the TV's own remote: record whether a poll still finds the TV in standby and reads the timers.
  - Let a recording of at least 30 minutes run to its end with the TV switched off from Home Assistant: Recording stays on until the TV stops answering and is off within about a minute after that, and Scheduled Recordings then no longer counts the recording. Record whether the TV answered every poll, and how long after the end it went silent.
  - Set a timer that starts when the TV has been in deep standby (white eye, Status `unreachable`) for a while: record when the TV begins to answer, and when Recording goes on.
  - Restart the computer running Home Assistant with the TV on: Scheduled Recordings has a number as soon as the media player shows the TV.

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issues #46 and #39 through the pull request ("Closes #46", "Closes #39").
