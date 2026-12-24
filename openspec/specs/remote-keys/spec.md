# remote-keys Specification

## Purpose

Automations, scripts and dashboards press the keys of the TV's remote control through Home Assistant's `remote` entity, as a short press or held down, so that everything the TV's own remote can do is available from Home Assistant.

## Requirements

### Requirement: A key without a hold is a single press
`remote.send_command` without `hold_secs`, or with a `hold_secs` of 0 or less, SHALL send each key to the TV as a `press` followed by a `release`, in one request.

#### Scenario: Key without hold_secs
- **WHEN** an automation sends `down` with `remote.send_command` and no `hold_secs`
- **THEN** the TV receives one request with `press` and `release` for the cursor-down key

#### Scenario: hold_secs of 0
- **WHEN** an automation sends `vol_up` with `hold_secs: 0`
- **THEN** the TV receives one request with `press` and `release` for the volume-up key

### Requirement: A key can be held
`remote.send_command` with a `hold_secs` greater than 0 SHALL send each key to the TV as a held key, in one request: `press`, `delayed`, one `repeat` per 0.2 s of `hold_secs` (rounded to a whole number, at least one), `release`. This applies to every key the action accepts, including the recorder keys.

#### Scenario: Cursor held for one second
- **WHEN** an automation sends `down` with `hold_secs: 1`
- **THEN** the TV receives one request for the cursor-down key with `press`, `delayed`, five `repeat` and `release`, in this order

#### Scenario: Very short hold
- **WHEN** an automation sends `down` with `hold_secs: 0.05`
- **THEN** the TV receives `press`, `delayed`, one `repeat` and `release`

#### Scenario: Recorder key held
- **WHEN** an automation sends `fast_forward` with `hold_secs: 1`
- **THEN** every event of the held key carries the recorder key alphabet `l2700-hdr`

#### Scenario: Cursor moves on while held (manual)
- **WHEN** the TV shows its channel list and the user sends `down` with `hold_secs: 1`
- **THEN** the cursor moves six entries down and then stays there

#### Scenario: Volume moves on while held (manual)
- **WHEN** the user sends `vol_down` with `hold_secs: 1`, once with the TV speakers and once with an amplifier connected over HDMI-CEC as the sound output
- **THEN** the volume goes down by several steps and then stays there

### Requirement: The length of a hold is limited
`remote.send_command` SHALL send a hold of more than 10 seconds as a hold of 10 seconds, and SHALL log a warning that names the limit.

#### Scenario: Hold longer than the limit
- **WHEN** an automation sends `vol_down` with `hold_secs: 60`
- **THEN** the TV receives the volume-down key with 50 `repeat` events, and the log has a warning that a key is held for 10 seconds at most

#### Scenario: Longest hold ends (manual)
- **WHEN** the TV shows a channel list with more than 51 entries and the user sends `down` with `hold_secs: 10`
- **THEN** the cursor moves on through the list, stops by itself, and the next single key press works as usual

### Requirement: A hold combines with repetitions and several keys
With `num_repeats` or several keys in one `remote.send_command`, `hold_secs` SHALL apply to every press. `delay_secs` SHALL stay the pause between two presses, and keys SHALL be sent in the same order as without a hold.

#### Scenario: Held key repeated
- **WHEN** an automation sends `down` with `hold_secs: 1` and `num_repeats: 2`
- **THEN** the TV receives two requests, each with the cursor-down key held for one second

#### Scenario: Several keys held
- **WHEN** an automation sends `down` and `right` with `hold_secs: 1`
- **THEN** the TV receives a request with the cursor-down key held for one second, then one with the cursor-right key held for one second
