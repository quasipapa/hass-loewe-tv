# tv-status Specification

## Purpose

Tell from Home Assistant whether the Loewe TV is on, in standby, starting, or cannot be reached. The media player is `off` in the last three cases, so automations and dashboards cannot tell them apart by it.

## Requirements

### Requirement: A sensor for the TV's status
The Loewe TV device SHALL have one sensor "Status", enabled by default, whose state is `on`, `standby`, `starting`, `start_failed` or `unreachable`. It SHALL be `on` exactly while the Loewe media player is not `off`. It SHALL NOT change when the media player is `on` or `off`.

#### Scenario: TV on
- **WHEN** the TV reports that it is on
- **THEN** the sensor is `on`

#### Scenario: Short network drop while watching
- **WHEN** the TV is on, does not answer for 20 seconds, and then answers again
- **THEN** the sensor is `on` the whole time, like the media player

#### Scenario: TV boots after the power-on key
- **WHEN** the TV has accepted the power-on key and then does not answer for 30 seconds while it boots
- **THEN** the sensor is `on` from the moment the media player shows the TV as on

### Requirement: Standby and unreachable are told apart
While the TV is off and Home Assistant is not starting it, the sensor SHALL be `standby` if the TV answered the last poll, and `unreachable` if it did not, unless the last start failed.

#### Scenario: TV in standby and answering
- **WHEN** the TV answers a poll and reports standby
- **THEN** the sensor is `standby`

#### Scenario: Switched off from Home Assistant
- **WHEN** the TV is on and accepts a power-off key from Home Assistant
- **THEN** the sensor changes to `standby` together with the media player changing to `off`

#### Scenario: TV stops answering in standby
- **WHEN** the sensor is `standby` and the TV does not answer the next poll
- **THEN** the sensor is `unreachable`

#### Scenario: Home Assistant restarted while the TV does not answer
- **WHEN** Home Assistant starts and the TV does not answer
- **THEN** the sensor is `unreachable`

#### Scenario: TV stops answering shortly after it was on
- **WHEN** the TV is on, is switched off with its own remote, reports standby in one poll, and does not answer the next poll 10 seconds later
- **THEN** the sensor is `standby` after the first of these polls and `unreachable` after the second

### Requirement: Starting is shown from the turn-on until the TV is on
When Home Assistant switches the TV on, the sensor SHALL be `starting` from then until the TV is shown as on, the start fails, or the TV is switched off from Home Assistant. This applies to `media_player.turn_on`, `remote.turn_on` and a channel chosen in standby.

#### Scenario: Waking over WLAN
- **WHEN** the TV does not answer, `media_player.turn_on` is called, and the TV answers 60 seconds later and switches on
- **THEN** the sensor is `starting` when the action returns, stays so while the media player is still `off`, and then changes to `on`

#### Scenario: remote.turn_on
- **WHEN** `remote.turn_on` is called while the TV is off
- **THEN** the sensor is `starting`

#### Scenario: Channel chosen in standby
- **WHEN** the TV is in standby and accepts a channel chosen in a channel select
- **THEN** the sensor is `starting` until the TV is shown as on

#### Scenario: Turned off while starting
- **WHEN** the sensor is `starting`, the TV does not answer, and `media_player.turn_off` is called
- **THEN** the sensor is `unreachable` when the action has finished

#### Scenario: Turn-on while the TV is on
- **WHEN** the TV is on and `media_player.turn_on` is called
- **THEN** the sensor stays `on`

#### Scenario: Key accepted, but the TV stays in standby
- **WHEN** the TV answers in standby, accepts the power-on key, and still reports standby 40 seconds later
- **THEN** the sensor is `standby`

#### Scenario: Switched on over WLAN (manual)
- **WHEN** a real Loewe TV on WLAN has been in standby for an hour and is switched on from Home Assistant
- **THEN** the sensor shows `starting` at once and `on` when the picture is there

### Requirement: A failed start is shown
When the TV has not answered within 90 seconds of a turn-on, the sensor SHALL be `start_failed`. It SHALL stay so until the TV answers a poll, is switched on again from Home Assistant, or is switched off from Home Assistant.

#### Scenario: TV never answers
- **WHEN** `media_player.turn_on` is called and the TV does not answer for 90 seconds
- **THEN** the sensor changes from `starting` to `start_failed` and is still `start_failed` after further unanswered polls

#### Scenario: TV answers late
- **WHEN** the sensor is `start_failed` and the TV answers a poll in standby
- **THEN** the sensor is `standby`

#### Scenario: Second attempt
- **WHEN** the sensor is `start_failed` and `media_player.turn_on` is called again
- **THEN** the sensor is `starting`

#### Scenario: Given up
- **WHEN** the sensor is `start_failed` and `media_player.turn_off` is called while the TV does not answer
- **THEN** the sensor is `unreachable`
