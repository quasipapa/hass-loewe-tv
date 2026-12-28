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

### Requirement: A key the TV did not accept is reported
When the TV does not answer a key or answers it with an error, the action that sent it SHALL fail with an error that names the key. This applies to `remote.send_command`, the button entities, `loewe.channel_up`, `loewe.channel_down`, and volume up, volume down and mute on the media player while the TV plays through an amplifier. The key SHALL be tried also when the TV did not answer the last poll.

#### Scenario: TV does not answer
- **WHEN** the TV cannot be reached and an automation sends `info` with `remote.send_command`
- **THEN** the action fails with an error that names `info`

#### Scenario: Key accepted
- **WHEN** the TV answers the key
- **THEN** the action succeeds, in standby too

#### Scenario: Button entity
- **WHEN** the TV cannot be reached and the user presses the button "Menu"
- **THEN** Home Assistant shows an error that names the key

#### Scenario: Channel up
- **WHEN** the TV cannot be reached and `loewe.channel_up` is called
- **THEN** the action fails with an error that names the key

#### Scenario: Volume key for an amplifier
- **WHEN** the TV is shown as on and plays through an amplifier, but does not answer the volume key, and `media_player.volume_up` is called
- **THEN** the action fails with an error that names the key

#### Scenario: TV reachable again before the next poll
- **WHEN** the last poll was not answered, the TV answers again, and a key is sent before the next poll
- **THEN** the TV receives the key and the action succeeds

### Requirement: A sequence stops at the first key the TV did not accept
When the TV does not accept a key of a `remote.send_command` with several keys or repetitions, the remaining presses SHALL NOT be sent.

#### Scenario: Connection lost during a sequence
- **WHEN** an automation sends `menu`, `down` and `ok`, and the TV answers `menu` but not `down`
- **THEN** the action fails with an error that names `down`, and `ok` is not sent

### Requirement: Switching off a TV that does not answer is no error
`media_player.turn_off` and `remote.turn_off` SHALL succeed also when the TV does not answer the power-off key.

#### Scenario: Everything off
- **WHEN** the TV cannot be reached and a script calls `media_player.turn_off` and then switches a light off
- **THEN** the script does not stop at the TV, and the light is switched off

### Requirement: A key that meets an expired session is sent again
When the TV answers a key without content because the session has expired, the integration SHALL renew the session and send the key once more. It SHALL NOT send the key again while the session is valid, nor after the TV gave no answer. If the session cannot be renewed, the key SHALL count as not accepted.

#### Scenario: Session expired
- **WHEN** the session has expired and an automation sends `info`
- **THEN** the session is renewed, the TV receives `info` with the new session, and the action succeeds

#### Scenario: Power-off with an expired session
- **WHEN** the TV is on, the session has expired, and `media_player.turn_off` is called
- **THEN** the TV receives the power-off key with the new session, and the media player is `off`

#### Scenario: Session renewed by a poll meanwhile
- **WHEN** a key meets an expired session, and a poll renews the session before the integration has checked it
- **THEN** the key is sent once more with the new session

#### Scenario: Empty answer although the session is valid
- **WHEN** a TV answers `vol_up` without content and its session is still valid
- **THEN** the key is not sent again, and the action succeeds

#### Scenario: Session cannot be renewed
- **WHEN** the session has expired and the TV does not accept a new one
- **THEN** the key is not sent again, and the action fails with an error that names the key

#### Scenario: No answer to the key
- **WHEN** the TV receives a key but its answer is lost
- **THEN** the key is not sent a second time

#### Scenario: Key with an unknown session (manual)
- **WHEN** a real Loewe TV that is on gets the key `info` with a client ID it does not know
- **THEN** the answer has no content and the TV does not show its info bar; the pull request records the answer
