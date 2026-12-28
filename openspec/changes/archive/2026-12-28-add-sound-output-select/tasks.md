# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests are offline and go in a new `tests/test_sound_output.py` (copyright and SPDX lines, docstring "Verifies openspec/specs/sound-output."). Files from the original integration (`coordinator.py`, `parsers.py`) get their "Modified in 2026 by quasipapa …" line extended.

## 1. Reading the outputs

- [x] 1.1 Add a parser for all sound outputs in `GetSettings`, with index and active output (design decision 3), sharing its code with `parse_sound_output`. Verify with tests for the measured answers of the Connect 32 (move `_settings` from `tests/test_volume_control.py` to where both test modules can use it), a list in another order, a repeated name, an empty entry, only the TV speakers and an unreadable answer, and that the existing volume tests pass unchanged.
- [x] 1.2 Keep the latest reading in the coordinator, build the poll's result from it, and clear it whenever the TV goes off: standby, not answering, and right after a power-off key (design decisions 5 and 6). Verify with tests that the outputs are in the coordinator's data while the TV is on and gone in each of the three cases, and that a poll sends no more requests than before.

## 2. Switching

- [x] 2.1 Teach `tests/fake_tv.py` the sound outputs: `GetSettings` lists them, and `SetSetting` switches, rejects, is accepted without effect, or takes effect only after a number of reads. Verify that the existing tests pass unchanged.
- [x] 2.2 Add the coordinator method that writes `SoundViaCec`, reads it back up to three times, updates all entities and requests a refresh (design decisions 4 and 5). Verify with tests: the request has the name `SoundViaCec` and the index of the chosen output, also with the list in another order; a rejected or unanswered switch is not read back; a read-back after a power-off is discarded; "Switched during a poll".

## 3. Select entity

- [x] 3.1 Add the "Sound output" select to `select.py` with options, state, availability and icon, added through a coordinator listener (design decisions 1, 2, 6 and 7), and the "TV speakers" text for `tv` in `translations/en.json`. Verify with tests that set the integration up as Home Assistant does, for all scenarios of "A select for the sound output", "Options are the TV speakers and the amplifier", "The select shows the active output" and "The select is unavailable without a choice", and that the channel select tests pass unchanged.
- [x] 3.2 Switch on selection and raise an error that names the output when it fails, with its text in `translations/en.json`. Verify through the `select.select_option` action with tests for the scenarios of "Choosing an option switches the sound output" and "Failed switching is reported" that are not marked "(manual)".
- [x] 3.3 README: add the select to "What this project adds" and "Features", and describe it in "External amplifier": options, unavailable while the TV is off or lists no amplifier, the error when a TV rejects the setting, tested on a Loewe Connect 32, and an automation that selects the TV speakers in the evening with the condition that the TV is on. Verify that it matches the spec, and that the example is valid YAML with entity and action names that exist.

## 4. Checks

- [x] 4.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [x] 4.2 Put the manual checks on a real Loewe TV with an HDMI-CEC amplifier into the pull request, for the maintainer to carry out before the change is archived:
  - Choose the TV speakers, then the amplifier: the sound moves audibly, the amplifier stays on, and the slider, volume keys and mute work on the active output each time (spec "Audible switch").
  - From the debug log, how many reads it took until the TV reported the change. If it needs all three, raise the number.
  - Switch the output in the TV's menu: the select follows within one poll.
  - Amplifier in standby, TV on its speakers: is the amplifier still listed? If so, choose it: does it switch on, is there sound, and what does the select show after 30 seconds (spec "Amplifier in standby")? Add the result to the README and design.
  - Switch the TV off and on: the select becomes unavailable and comes back with the actual output. Restart Home Assistant with the TV off: it comes back under the same entity ID.

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issue #33 through the pull request ("Closes #33") and mention the select in #36.
