# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests go in a new `tests/test_remote_keys.py` (copyright and SPDX lines, docstring "Verifies openspec/specs/remote-keys."). They are offline and check the events in the `InjectRCKey` request, with `coordinator._send` replaced as in `tests/test_volume_control.py`. Every changed file gets its "Modified in 2026 by quasipapa …" line extended, or added if it has none.

## 1. Held keys

- [x] 1.1 Let `coordinator.async_inject_rc_key` take an optional number of `repeat` events and put `delayed` and the `repeat` events between `press` and `release` (design decisions 1 and 5); correct its docstring, which says holding is not possible. Verify with tests that 0 repeats gives the same request as before, that 5 repeats give `press`, `delayed`, 5 × `repeat`, `release` in one request, and that the existing button, volume and power-on tests pass unchanged.
- [x] 1.2 Add the rate (5 per second) and the limit (10 s) to `const.py` and honour `hold_secs` in `remote.async_send_command` (design decisions 2 to 4); correct its docstring. Verify with tests for all scenarios of the `remote-keys` spec that are not marked "(manual)", for a negative `hold_secs`, and that a hold over the limit with `num_repeats: 2` logs one warning. At least one test calls the `remote.send_command` action through Home Assistant instead of the entity method.

## 2. README

- [x] 2.1 In the section "Remote", replace the statement that `hold_secs` is not supported: what `hold_secs` does, five `repeat` events per second plus the press (so 1 s is six steps on cursor and volume keys), the 10-second limit, that it applies to each repetition, that other keys react as the TV decides, and that it was tested on a Loewe Connect 32. Add an example that holds `vol_down`. Verify that it matches the spec, that the example is valid YAML, and that `grep -rn "single press\|not possible" README.md custom_components/loewe` finds no statement that keys cannot be held.

## 3. Checks

- [x] 3.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [ ] 3.2 Put the manual checks on a real Loewe TV into the pull request, for the maintainer to carry out before the change is archived:
  - Channel list open, `down` with `hold_secs: 1`: six entries (spec "Cursor moves on while held").
  - `vol_down` with `hold_secs: 1` with the TV speakers and with the amplifier (spec "Volume moves on while held").
  - `down` with `hold_secs: 10` in a long channel list: moves about 51 entries, stops by itself, the next single key works (spec "Longest hold ends"). If fewer events arrive, lower the limit.
  - Compare one second with holding the key on the TV's own remote: is five steps per second a sensible rate? If not, change constant, spec, design and README together.
  - How long the TV keeps moving after `hold_secs: 1` and `hold_secs: 10`, and how long the action takes. Whether a second key sent right afterwards (`delay_secs: 0`) arrives.
  - `down` with `hold_secs: 0.4` sent several times in a row: moves steadily, and stops within one short hold (input for #36).
  - What `ok`, `prog_up`, `mute` and, during a recording, `fast_forward` do when held; note anything surprising in the README.

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issue #34 through the pull request ("Closes #34") and add the measurements to #36.
- Mention in the release notes that `hold_secs` now has an effect.
