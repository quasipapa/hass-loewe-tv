# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests go in a new `tests/test_playback.py` (copyright and SPDX lines, docstring "Verifies openspec/specs/playback."), those for the card in `tests/test_remote_card.py`, those for the selects in `tests/test_channel_selects.py`. Changed files from the original integration get their "Modified in 2026 by quasipapa …" line extended.

## 1. Reading the state

- [x] 1.1 With the maintainer, on a real TV with debug logging on: play, pause, wind and stop a finished recording and one that is still being made, started from Home Assistant and on the TV. Results of 2026-12-30 and 2026-12-31 are in design.md; design decisions 1 and 8 were updated.
- [x] 1.2 Let the fake TV in `tests/fake_tv.py` report `HdrPlayerState` and `HdrSpeed`, and leave them out if the test asks for it. Verify that the full suite still passes.
- [x] 1.3 Tell timeshift from a recording in the coordinator, with the second `GetCurrentStatus` (design decision 1). Verify with tests for live TV, timeshift and a recording, for a TV without the two fields, for timeshift that starts and one that ends during a poll, and that a normal poll sends no additional request.
- [x] 1.4 Tell a recording that is still being made from timeshift by how it began (design decision 1). Verify with tests for all scenarios of "A recording that is still being made is a recording" that are not marked "(manual)", for a start of Home Assistant in the middle, and that the timers are read once more at the beginning only.
- [x] 1.5 Take the pause from the TV (design decision 3). Verify with tests for all scenarios of "Paused as the TV reports it", holding the TV's answer to test the poll that began before the key.
- [x] 1.6 Keep the time of broadcast (design decision 8). Verify with tests, moving the clock instead of waiting, for all scenarios of "The delay is worked out from the pauses" that are not marked "(manual)", with keys from Home Assistant and with changes that only a poll sees.

## 2. Media player and other entities

- [x] 2.1 Keep the channel during timeshift (design decision 2). Verify with tests for "Timeshift stays live TV", including Current Programme and Current Service, for "Channel not known during timeshift", and for "Live TV paused" of `channel-selects`.
- [x] 2.2 Show the programme by the time of broadcast. Verify with tests for all scenarios of "The programme follows the picture", with a guide that drops programmes that are over, and that the guide is read once per timeshift at most.
- [x] 2.3 Add the attributes `timeshift` and `timeshift_delay`, duration and position, with the archive read before a recording is started (design decision 8), and keep the title of a paused recording. Verify with tests for "Timeshift can be recognised", "Position of what is on the screen" and "A recording keeps its title while paused", and that a pause of five minutes writes no more than one state per minute.
- [x] 2.4 Offer the playback controls during timeshift and send no pause while paused (design decision 4). Verify with tests for "Playback controls".
- [x] 2.5 Take the programmes from the guide when recording during timeshift (design decision 7). Verify with a test for "Paused programme is over".

## 3. Remote control card

- [x] 3.1 Add the progress bar (design decision 6). Verify with tests for all scenarios of "Progress bar", in light and dark mode, and with the text for screen readers.
- [x] 3.2 Show the note. Verify with tests for "Paused and time-shifted are shown", also for a recording, at 340 px and in three columns, and that "The card fits on a phone" still holds with bar and note.
- [x] 3.3 Name the stop key by what it does, and bring the state up to date after a playback key. Verify with tests for "The stop key says what it does", "The state follows playback keys quickly", that several keys lead to one update, and that no key moves when live TV is paused in any of the three layouts.
- [x] 3.4 Read the state again 4 s after the last recorder key (design decision 9, found in the manual checks). Verify with tests for "The TV reports the pause late" and "Several keys in a row", and that nothing is read after the integration was unloaded.
- [x] 3.5 Count jumps, keep the position during slow motion, and show a position for a recording only if it has no place to go on at (design decisions 8 and 11, found in the manual checks). Verify with the measured sequences of keys as test cases, and with tests for "Jump", "Winding", "Slow motion" and "Recording stopped before".

## 4. Documentation

- [x] 4.1 README: "Media Player" (timeshift, `paused` from the TV, attributes `timeshift` and `timeshift_delay`, that the delay is an estimate and when it is not known); in the key table the sentence that the TV reports the live channel during timeshift, which is wrong; "Remote control card" (progress bar, note, "Back to live"), with new screenshots, as the bar is always visible. Verify that every statement matches the specs.

## 5. Checks

- [x] 5.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [x] 5.2 Put the manual checks on a real Loewe TV into the pull request, for the maintainer to carry out. The change was archived with some of them open, as the maintainer decided (see "Not checked on a real TV" in the design):
  - Pause live TV on the card: channel, title and keys stay, the note "Paused" appears within a few seconds. Play on, then "Back to live". "Recording" never appears.
  - The same with the TV's own remote.
  - Press pause twice on the card: the note matches the picture.
  - Change the channel during timeshift, on the card and with the TV's remote.
  - Pause live TV for five minutes: the delay in the note matches the picture. Play on over the end of the programme: the title changes when the picture does.
  - Press fast forward and rewind during timeshift, on the card: bar, delay and title move with the picture. Hold fast forward: delay and bar disappear. Go back to live: the programme on air and the bar appear.
  - Play, pause and stop a recording, started from Home Assistant and on the TV, and one that is still being made: title and bar match.
  - Start a recording that has never been played from Home Assistant: the bar begins at the left, and moves with fast forward. One that was stopped half-way: no bar.

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- Close issue #51 through the pull request ("Closes #51").
- Release notes: timeshift stays live TV with its delay, a progress bar on the card, `paused` comes from the TV; breaking: the source "Recording" and the content type `episode` no longer stand for timeshift, use the attribute `timeshift`.
- Release together with the remote control card.
