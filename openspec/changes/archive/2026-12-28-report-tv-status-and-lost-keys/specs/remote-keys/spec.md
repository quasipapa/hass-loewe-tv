# Spec Delta

## ADDED Requirements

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
