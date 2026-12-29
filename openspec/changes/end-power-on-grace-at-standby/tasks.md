# Tasks

Failing test first, then the code. The tests use the `fake_tv`, `loewe_entry` and `clock` fixtures and check the entities' states.

## 1. Media player and remote stay off

- [x] 1.1 In `tests/test_power_off.py`, add tests for the scenarios of "A TV that has gone from on to standby stays off" that are not marked "(manual)". Verify that the first two fail because the media player goes back to on, and that the other two pass.
- [x] 1.2 End the power-on limit in the poll as in design decision 1, and extend the comment above `POWER_ON_GRACE`. Verify that all four tests pass, and that "Standby reported after the power-on key" fails when the condition is replaced by `switched_off`.
- [x] 1.3 README, "Switching off": say that in the first minute after a power-on from Home Assistant it can take up to about a minute until a switch-off with the TV's own remote shows. Verify that it matches proposal.md, "Out of scope".

## 2. Status

- [x] 2.1 In `tests/test_tv_status.py`, add a test for "TV stops answering shortly after it was on", with the real `RECONNECT_GRACE`. Verify that it fails with `standby`.
- [x] 2.2 End the limit for network drops in the poll as in design decision 2. Verify that the test passes and that the tests for "A short network drop is not a power-off" still do.

## 3. Checks

- [x] 3.1 Extend the "Modified in 2026 by quasipapa …" line of `coordinator.py`. Verify that every other changed file has its notice or copyright line.
- [x] 3.2 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; both pass.
- [ ] 3.3 List the manual checks on a real Loewe TV in the pull request, for the maintainer to carry out before the change is archived, with debug logging on, and record the results there and in design.md:
  - Switch the TV on from Home Assistant and off with its own remote less than 25 seconds later: once the media player is `off`, it stays `off` for two minutes, and Status goes from `standby` to `unreachable`. If no poll finds the TV in standby, repeat the check.
  - Switch the TV on from Home Assistant from standby: the media player shows it as on while it starts, without going back to `off`.
  - Switch the TV off from Home Assistant and on again about 5 seconds later: once the media player shows it as on, it stays so.

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issue #41 through the pull request ("Closes #41").
