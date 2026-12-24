# Design

## Context

`LoeweTVRemote.async_send_command` resolves key names and calls `coordinator.async_inject_rc_key(value, alphabet)` once per press. That method builds one `InjectRCKey` request with a `press` and a `release` event. Button entities, the media player and power on/off use the same method.

Constraints:

- The SOAP client sends one request at a time and pauses 0.1 s after each, so a key waits for a running poll.
- `InjectRCKey` has no result that says whether the key had an effect, and the request is not repeated when it fails (`_safe_request` only repairs `Get*` calls). A timeout therefore cannot send a hold twice.
- Remote API 1.0.47, 9.4.1: a long key press needs at least one `repeat` and one `delayed` event between `press` and `release`; several events can go into one message; the release must always be sent. It gives no timing and no maximum.

Measured on a Loewe Connect 32, 2026-12-24 (issue #34), one request each:

| Events | Channel list, cursor down | Volume down (through an amplifier) |
| --- | --- | --- |
| `press`, `release` | 1 entry | 39 → 38 |
| `press`, `delayed`, 5 × `repeat`, `release` | 6 entries | 38 → 35 |

Returning from 35 to 39 took seven single presses, one for the short and six for the long press. So the press and each `repeat` count as one step, although the amplifier's display showed fewer. How fast the TV works through the events was not measured.

## Goals / Non-Goals

**Goals:**
- A hold can never leave a key pressed on the TV.
- The number of steps for a given `hold_secs` is predictable.

**Non-Goals:**
- Matching the repeat rate of the TV's own remote exactly.
- Making a hold last exactly `hold_secs` on the screen.

## Decisions

### 1. The whole hold in one request
`press`, `delayed`, the `repeat` events and `release` go into one `InputEventSequence`. This is the sequence that was measured, it takes one place in the request queue, and the release cannot get lost separately.

Rejected:
- *`press` first, `repeat` events in real time, `release` at the end, each in its own request*: a poll can get in between, each request adds at least 0.1 s, and a lost release leaves the key pressed. It would allow a hold of unknown length, but `remote.send_command` has no way to end one.
- *Several single presses instead of a hold*: one request per step, which is the problem #34 describes. `num_repeats` already does that.

### 2. `hold_secs` is turned into steps: 5 `repeat` events per second
The number of `repeat` events is `round(hold_secs * 5)`, at least 1, because the specification asks for at least one. The rate is a constant in `const.py`.

`hold_secs` thereby sets how far a key moves, not how long the TV takes. One second gives exactly the measured sequence. Five steps per second is an assumption: slow enough to be safe for the volume, fast enough for lists. The manual checks compare it with the TV's own remote (task 3.2). If another rate fits clearly better, the constant, the spec and the README change together before the change is archived.

Rejected:
- *An option for the rate*: one more setting for something `hold_secs` already controls.
- *Counting the press as one of the five steps*: `hold_secs: 0.2` would then be the same as a single press, and the measured sequence would need `hold_secs: 1.2`.

### 3. At most 10 seconds
Home Assistant's action form allows up to 60 s. That would be 300 steps in one request that cannot be cancelled, with volume up as the worst case. A longer hold is shortened to 10 s (50 `repeat` events) with a warning. So far only 5 `repeat` events in one request have been tried on a TV; the limit itself is a manual check.

Rejected:
- *No limit*: see above.
- *An error for longer holds*: until now any `hold_secs` was accepted, so existing automations would fail.
- *Splitting a longer hold into several requests*: brings back the interruptions of decision 1 for a case nobody has asked for.

### 4. All keys, no list of keys that may be held
The hold applies to every key the action accepts. The TV decides what a held key does, as with its own remote. A held toggle key such as `mute` or `power` might switch more than once; only someone who sets `hold_secs` for it is affected.

Rejected: *`hold_secs` only for cursor and volume keys*: other keys, such as channel up or rewind, may have a use for it, and a list would have to be kept up to date by trial on each TV model.

### 5. `async_inject_rc_key` gets the number of `repeat` events
The coordinator method takes an optional number of repeats, 0 by default, and adds `delayed` only when it is greater than 0. The remote entity turns seconds into repeats, including the limit and the warning. All other callers stay as they are and send the same request as before.

The warning is logged once per action call, not once per press.

### 6. The action does not wait for `hold_secs`
It returns when the TV has answered the request, as for a single press. `delay_secs` is the pause after that answer. If the manual checks show that the TV drops the next key while it still works through a hold, the README recommends a longer `delay_secs`.

Rejected: *sleeping for `hold_secs` after the request*: only useful if the TV spreads the events over time, which is not known, and it would slow down a card that sends short holds one after the other.

### A hold of unknown length
Not part of this change, but #36 depends on it: a card sends short holds (for example `hold_secs: 0.4`) while the finger is down and stops when it lifts. It then overshoots by one short hold at most, provided it waits for each action to finish before sending the next. The manual checks record how long such a request takes, as input for #36.

## Risks / Trade-offs

- [The TV may limit the number of events per request] → `hold_secs: 10` is a manual check; if fewer work, the limit is lowered in constant, spec and README before archiving.
- [Volume jumps on a loud amplifier] → 5 steps per second and 10 s at most; the README states the number of steps and suggests trying a short hold first.
- [Other Loewe models may ignore `repeat`] → then a held key is presumably a single press, as today. Only the Connect 32 can be checked; the README names the tested model.
- [Automations that pass `hold_secs` today get different behaviour] → intended; mentioned in the release notes.

## Result of the manual checks

The maintainer ran the manual checks on a Loewe Connect 32 (SL320F, software 5.4.6.0) on 2026-12-24 and found nothing unusual. The rate of 5 `repeat` events per second and the 10-second limit stay as decided. No durations were recorded.
