# Spec Delta

## ADDED Requirements

### Requirement: A TV that has gone from on to standby stays off
When the TV has reported that it is on and then reports standby, the Loewe media player and remote SHALL be `off` and SHALL stay `off` while the TV does not answer, also when it was switched on from Home Assistant less than a minute before. A TV that has not yet reported on since the power-on key SHALL still be shown as on when it stops answering while it starts.

#### Scenario: Switched off with its own remote shortly after a power-on
- **WHEN** the TV is switched on from Home Assistant and reports on, is switched off with its own remote and reports standby 25 seconds after the power-on, and answers none of the following polls
- **THEN** the media player and the remote change to `off` once and stay `off`

#### Scenario: Channel chosen in standby, then switched off
- **WHEN** the TV is switched on by a channel chosen in a channel select and reports on, reports standby 25 seconds later, and answers none of the following polls
- **THEN** the media player stays `off` from the poll that found standby

#### Scenario: Standby reported after the power-on key
- **WHEN** the TV is on, is switched off from Home Assistant and on again 5 seconds later, still reports standby after the power-on key, and then stops answering while it starts
- **THEN** the media player shows the TV as on while it does not answer

#### Scenario: Switched on again from Home Assistant after its own remote
- **WHEN** the TV has gone from on to standby with its own remote, is switched on from Home Assistant, and stops answering for 30 seconds after the power-on key while it starts
- **THEN** the media player shows the TV as on during those 30 seconds

#### Scenario: Switched off with its own remote on a real TV (manual)
- **WHEN** a real Loewe TV is switched on from Home Assistant and switched off with its own remote less than 25 seconds later
- **THEN** once the media player is `off`, it stays `off` for the following two minutes
