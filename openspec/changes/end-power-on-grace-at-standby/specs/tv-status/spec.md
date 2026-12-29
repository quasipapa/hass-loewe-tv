# Spec Delta

## MODIFIED Requirements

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
