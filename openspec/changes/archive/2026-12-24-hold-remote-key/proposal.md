# Proposal

## Why

A key cannot be held with Home Assistant's `remote.send_command`: `hold_secs` is ignored, and the README says the TV treats a held key as a single press. That is only true for the way the integration sends keys. Measurements on a Loewe Connect 32 (issue #34) show that the TV keeps moving the volume or the cursor when a key is sent with the `delayed` and `repeat` events the Remote API specifies for a long key press. The planned remote control card (#36) needs this for the volume and the d-pad.

## What Changes

- **`hold_secs` works.** `remote.send_command` with `hold_secs` greater than 0 sends each key as a held key: the TV gets one `repeat` event per 0.2 s of `hold_secs`, at least one, in a single request. On the volume and cursor keys, the press and each `repeat` count as one step, so `hold_secs: 1` moves six steps.
- **Upper limit.** A hold is sent as at most 10 seconds; a longer `hold_secs` is shortened, with a warning in the log.
- **Unchanged without `hold_secs`.** A key without `hold_secs`, or with 0, stays a single press. `num_repeats` and `delay_secs` work as before; with `hold_secs`, every repetition is held.
- **README and code comments** no longer say that holding is impossible. The README explains `hold_secs` with an example.

Out of scope:

- A hold of unknown length (a finger on a button). `remote.send_command` always gets its length up front. A card can send short holds one after the other while the finger is down and stop sending when it lifts; how it does that belongs to #36.
- Holding keys with the button entities or the media player's volume controls.
- Special treatment of single keys. Every key can be held; what a key does when held is up to the TV.
- Reporting that a key did not reach the TV (#35).
- Changing the README's dashboard example.

## Capabilities

### New Capabilities
- `remote-keys`: sending the TV's remote control keys with the `remote` entity: here, single and held presses, and how the hold combines with repetitions and pauses.

### Modified Capabilities

None. `volume-control` already says that `remote.send_command` sends volume and mute as TV keys; that stays true for held keys.

## Impact

- Code: `coordinator.py` (the key request), `remote.py` (`hold_secs`), `const.py` (rate and limit).
- Existing automations and dashboards that already pass a `hold_secs` greater than 0 get a held key instead of a single press. The release notes should mention it.
- TV traffic: still one request per key.
- Config entry data and options: unchanged. No new dependencies.
- Docs: README, section "Remote".
