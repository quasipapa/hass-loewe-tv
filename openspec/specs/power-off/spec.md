# power-off Specification

## Purpose

Home Assistant switches the Loewe TV off, and all of the TV's entities show that at once and together, while a TV that only loses its network connection for a moment keeps the state it had.

## Requirements

### Requirement: All entities show the TV as off once it has accepted the power-off key
When the TV has accepted a power-off key from Home Assistant, the Loewe media player and remote SHALL be `off`, and no entity SHALL show a channel or programme any more, without waiting for the next poll. This applies to `media_player.turn_off`, `remote.turn_off` and the key `power_off` in `remote.send_command`.

#### Scenario: Switched off with the media player
- **WHEN** the TV shows "arte HD" and `media_player.turn_off` is called
- **THEN** as soon as the action has finished, the media player and the remote are `off`, the channel selects and Current Programme are unknown, Current Programme has no channel or next programme in its attributes, and Current Service does not show "arte HD"

#### Scenario: Switched off with the remote
- **WHEN** the TV shows "arte HD" and `remote.turn_off` is called
- **THEN** the entities show the same as after `media_player.turn_off`

#### Scenario: Power-off key sent as a command
- **WHEN** the TV shows "arte HD" and `remote.send_command` is called with `power_off`
- **THEN** the entities show the same as after `media_player.turn_off`

#### Scenario: Recording timers
- **WHEN** the TV has two recording timers and is switched off from Home Assistant
- **THEN** Scheduled Recordings still shows two

#### Scenario: Switched off on a real TV (manual)
- **WHEN** a real Loewe TV shows a channel and is switched off, once with the media player and once with the remote
- **THEN** all entities change within a second of each other, and none shows the TV as on or the channel again in the following two minutes

### Requirement: A poll under way does not undo the power-off
A poll that started before the TV accepted the power-off key SHALL NOT make any entity show the TV as on, or a channel or programme, and SHALL NOT make the entities unavailable.

#### Scenario: Switched off during a poll
- **WHEN** a poll has already read that the TV is on, the TV is switched off from Home Assistant, and the poll then finishes
- **THEN** the media player is still `off` and the channel selects are still unknown

#### Scenario: Switched off while the programme is being read
- **WHEN** the TV is switched off from Home Assistant while the programme of a newly chosen channel is being read
- **THEN** the entities stay available, and Current Programme is unknown

### Requirement: A TV that stops answering after the power-off stays off
When the TV does not answer after it has accepted a power-off key, the entities SHALL go on showing it as off, also when it was switched on less than a minute before.

#### Scenario: TV stops answering
- **WHEN** the TV shows "arte HD", is switched off from Home Assistant, and answers none of the following polls
- **THEN** the media player stays `off` and the channel selects stay unknown the whole time

#### Scenario: Switched off shortly after switching on
- **WHEN** the TV is switched on from Home Assistant, is switched off from Home Assistant 20 seconds later, and does not answer after that
- **THEN** the media player stays `off`

### Requirement: A TV that reports on after the power-off is shown as on
When a poll that started after the power-off key finds the TV on, the entities SHALL show it as on again, with its channel and programme.

#### Scenario: Switched on again with the TV's own remote
- **WHEN** the TV was switched off from Home Assistant and is switched on again with its own remote
- **THEN** after the next poll that the TV answers, the media player leaves `off` and the select shows the channel

#### Scenario: Switched on again from Home Assistant
- **WHEN** the TV was switched off from Home Assistant, is switched on again from Home Assistant 10 seconds later, and stops answering for 30 seconds after the power-on key while it starts
- **THEN** the media player shows the TV as on during those 30 seconds

### Requirement: A power-off key the TV does not accept changes nothing
When the TV does not answer the power-off key, the entities SHALL keep the state, channel and programme they showed.

#### Scenario: Key not answered
- **WHEN** the TV shows "arte HD", does not answer the power-off key, and answers the next poll as on
- **THEN** the media player and the selects show "arte HD" before and after that poll

### Requirement: A short network drop is not a power-off
A TV that was on and stops answering SHALL keep its state, channel and programme until it was last seen on 45 seconds ago, unless it accepted a power-off key from Home Assistant in the last 45 seconds.

#### Scenario: Short drop while watching
- **WHEN** the TV shows "arte HD", does not answer for 20 seconds, and then answers again
- **THEN** the media player and the select show "arte HD" the whole time

#### Scenario: Long drop
- **WHEN** the TV shows "arte HD" and does not answer any more, without having been switched off from Home Assistant
- **THEN** with the first unanswered poll more than 45 seconds after the TV was last seen on, the media player changes to `off` and the select to unknown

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
