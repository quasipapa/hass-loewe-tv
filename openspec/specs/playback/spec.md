# playback Specification

## Purpose

Show what the user is watching while the TV plays from its recorder: live TV that was paused or is watched with a delay (timeshift) stays live TV, and a recording is a recording.

## Requirements

### Requirement: Timeshift stays live TV
While live TV is paused or watched with a delay, the media player SHALL keep showing the channel and the programme on the screen with its description and picture, with the source "TV" and the content type `channel`. Current Programme and Current Service SHALL show the same channel and programme.

#### Scenario: Live TV paused
- **WHEN** the TV shows "Festkonzert" on "ZDF HD" and live TV is paused
- **THEN** the media player still shows "ZDF HD" and "Festkonzert", and its source is "TV", not "Recording"

#### Scenario: Watched with a delay
- **WHEN** playback goes on after the pause
- **THEN** the media player shows the same channel and programme and is `playing`

#### Scenario: Back to live TV
- **WHEN** timeshift ends after the paused programme is over
- **THEN** the media player shows the programme that is on air

#### Scenario: Another channel
- **WHEN** another channel is chosen during timeshift and the TV shows it live
- **THEN** the media player shows the new channel and its programme

#### Scenario: Paused on a real TV (manual)
- **WHEN** live TV is paused on a real TV, played on and stopped
- **THEN** channel and programme stay visible the whole time, and "Recording" never appears

### Requirement: The programme follows the picture
While the delay is known, the media player SHALL show the programme that was on air when the picture on the screen was broadcast. If the delay is not known, it SHALL keep the programme it showed last. If there is no programme information, it SHALL show the channel's name.

#### Scenario: Still paused when the programme on air ends
- **WHEN** live TV was paused at 20:55 in a programme that ends at 21:00, and it is 21:05
- **THEN** the media player still shows the paused programme

#### Scenario: The delayed picture reaches the next programme
- **WHEN** live TV was paused from 20:30 to 20:35, and the programme ends at 21:00
- **THEN** the media player shows the next programme from 21:05 on, not from 21:00

#### Scenario: Several programmes later
- **WHEN** the delay is two hours and programmes last 25 minutes
- **THEN** the media player shows the programme from two hours ago, although it is no longer in the TV's guide

#### Scenario: Delay not known
- **WHEN** fast forward was held during timeshift, and the programme shown ends
- **THEN** the media player keeps this programme until the TV is back on live TV

### Requirement: The delay is worked out from the pauses
During timeshift the media player SHALL have an attribute `timeshift_delay` with the delay in whole minutes. It SHALL grow while playback is paused and stay the same while it plays at normal speed. It SHALL be absent on live TV, and after winding or a start of Home Assistant during timeshift until the TV is back on live TV.

#### Scenario: Two pauses
- **WHEN** live TV is paused for 5 minutes, played for 10 minutes and paused for 3 minutes
- **THEN** `timeshift_delay` is 5 while it plays, and 8 after the second pause

#### Scenario: Paused with the TV's remote
- **WHEN** live TV is paused and played on with the TV's own remote
- **THEN** the delay differs from the actual one by no more than about one poll interval for each key

#### Scenario: Winding
- **WHEN** fast forward is held in Home Assistant, or a poll sees the TV wind
- **THEN** `timeshift_delay` is absent until the TV is back on live TV

#### Scenario: Delay on a real TV (manual)
- **WHEN** live TV on a real TV is paused for 5 minutes and played on
- **THEN** the picture is as far behind live TV as `timeshift_delay` says, within a minute

### Requirement: Jumps are counted
A press of rewind or fast forward from Home Assistant while the TV plays from its recorder SHALL move delay and position by the distance that the TV jumps: at most to live TV or the end of the recording, and back to where timeshift or the recording began.

#### Scenario: Jump
- **WHEN** live TV is watched 10 minutes behind, and fast forward is pressed once in Home Assistant
- **THEN** `timeshift_delay` is 8, and position and programme are those of the picture after the jump

#### Scenario: Several jumps
- **WHEN** fast forward is pressed 4 times in a row, and then rewind once
- **THEN** the jumps count as 2, 2, 2, 4 and -2 minutes, as on the TV

### Requirement: Channel not known during timeshift
If Home Assistant does not know the channel that was paused, the media player SHALL show the source and title "TV" and no channel, and SHALL NOT show another channel or input instead.

#### Scenario: Home Assistant started during timeshift
- **WHEN** Home Assistant starts while live TV is paused
- **THEN** the media player is `paused` with the title "TV", until the TV is back on live TV

#### Scenario: Changed from an input within one poll
- **WHEN** the TV showed HDMI 1 at the last poll, and is switched to a channel and paused before the next one
- **THEN** the media player shows neither HDMI 1 nor the channel watched before

### Requirement: Timeshift can be recognised
While the TV is on a TV channel, live or in timeshift, the media player SHALL have an attribute `timeshift` that is `true` during timeshift, else `false`. For inputs and recordings, and while the TV is off, the attribute SHALL be absent.

#### Scenario: Automation
- **WHEN** live TV is paused
- **THEN** `timeshift` changes from `false` to `true`, and back to `false` when the TV is on live TV again

#### Scenario: Recording
- **WHEN** a recording plays
- **THEN** there is no attribute `timeshift`

### Requirement: Paused as the TV reports it
During timeshift and recordings the media player SHALL be `paused` while the TV reports a pause or slow motion, else `playing`, whoever paused it. If the TV does not report it, the state SHALL follow the last play or pause sent through the media player. About 4 seconds after the last recorder key that the TV has accepted from Home Assistant, its state SHALL be read again, without waiting for the next poll.

#### Scenario: Paused with the TV's remote
- **WHEN** a recording or live TV is paused with the TV's own remote
- **THEN** the media player is `paused` after the next poll

#### Scenario: Pause pressed twice
- **WHEN** the TV goes on playing because its pause key was pressed a second time
- **THEN** the media player is `playing` after the next poll

#### Scenario: Slow motion
- **WHEN** rewind or fast forward is pressed during a pause, which starts slow motion
- **THEN** the media player stays `paused` and the position stands still until the TV plays on

#### Scenario: Paused from Home Assistant
- **WHEN** the TV accepts a pause sent with the media player
- **THEN** the media player is `paused` at once, and a poll that began before does not change it back

#### Scenario: The TV reports the pause late
- **WHEN** live TV is paused with a key from Home Assistant, and the TV still reports live TV when it is asked a second later
- **THEN** the media player is `paused` about 4 seconds after the key

#### Scenario: Several keys in a row
- **WHEN** several recorder keys are sent one after the other
- **THEN** the state is read again once, after the last one

### Requirement: A recording keeps its title while paused
While a recording plays or is paused, the media player SHALL show the recording's title, or "Recording" if it is not known, with the content type `episode`.

#### Scenario: Recording paused
- **WHEN** the recording "Tatort", started from Home Assistant, is paused
- **THEN** the media player is `paused` and still shows "Tatort"

#### Scenario: Recording started on the TV
- **WHEN** a recording is started on the TV itself
- **THEN** the media player shows "Recording"

### Requirement: Playback controls
During timeshift and recordings the media player SHALL offer play, pause, stop, and fast forward and rewind as next and previous track. Pause SHALL leave a TV paused that is already paused, and SHALL be sent during slow motion. On live TV and inputs these controls SHALL NOT be offered.

#### Scenario: Stop during timeshift
- **WHEN** the media player's stop is used during timeshift
- **THEN** the TV gets its stop key, and the media player shows live TV once the TV has returned to it

#### Scenario: Pause while already paused
- **WHEN** the media player is `paused` and an automation uses pause
- **THEN** the TV gets no key, because its pause key would resume playback

### Requirement: Position of what is on the screen
Duration and position SHALL belong to the programme or recording on the screen. The position SHALL stand still while paused. Both SHALL be absent whenever the position or the length is not known, in particular during timeshift without a known delay, after winding in a recording, for a recording started on the TV, for one that the TV might go on with where it was stopped, and for one that is still being made. Jumps SHALL move the position as they do during timeshift.

#### Scenario: Timeshift
- **WHEN** live TV is paused 30 minutes into a programme of 90 minutes, and played on 10 minutes later
- **THEN** the position is 30 minutes during the whole pause, and then goes on from there

#### Scenario: Recording from Home Assistant
- **WHEN** a finished recording of 90 minutes that was never played is started from Home Assistant and paused after 20 minutes
- **THEN** the duration is 90 minutes, and the position is 20 minutes

#### Scenario: Jump in a recording
- **WHEN** fast forward is pressed once in Home Assistant 10 minutes into such a recording
- **THEN** the position is 12 minutes

#### Scenario: Recording stopped before
- **WHEN** a recording is stopped after 20 minutes, and started again from Home Assistant
- **THEN** there is neither duration nor position, because the TV goes on at 20 minutes with some recordings and begins again with others

#### Scenario: TV slow to list its recordings
- **WHEN** a recording is started from Home Assistant, and the TV does not send its recordings within 3 seconds
- **THEN** the recording is started all the same, without duration and position

#### Scenario: Recording started on the TV
- **WHEN** a recording is started on the TV itself
- **THEN** there is neither duration nor position, because the TV does not say which recording it is

### Requirement: A recording that is still being made is a recording
A recording that is played while the TV is still recording it SHALL be shown as a recording, not as live TV. If it was started on the TV, it SHALL be recognised by playback that begins without a pause, and without a pause or play key from Home Assistant, while one of the TV's timers is recording. It SHALL then have the title and channel of that timer, or the title "Recording" and no channel if several timers are recording.

#### Scenario: Started from Home Assistant
- **WHEN** a recording that is still being made is started from Home Assistant
- **THEN** the media player shows its title with the content type `episode`, and has no attribute `timeshift`

#### Scenario: Started on the TV
- **WHEN** the TV records "Tatort" on "Das Erste" while "ZDF HD" is watched, and this recording is started from the TV's list
- **THEN** the media player shows "Tatort" with the content type `episode`, not "ZDF HD", and has neither the attribute `timeshift` nor `timeshift_delay`

#### Scenario: Paused later
- **WHEN** a recording that is still being made was recognised and is then paused
- **THEN** the media player is `paused` and still shows the recording

#### Scenario: Two recordings at the same time
- **WHEN** two timers are recording, and one of the recordings is started from the TV's list
- **THEN** the media player shows "Recording", and no channel

#### Scenario: Live TV paused while the TV records
- **WHEN** a timer is recording, and live TV is paused, in Home Assistant or, seen by a poll, with the TV's own remote
- **THEN** the media player keeps the channel and programme, and `timeshift` is `true`

#### Scenario: Paused only briefly from Home Assistant
- **WHEN** a timer is recording, and live TV is paused and played on from Home Assistant before the next poll
- **THEN** the media player keeps the channel and programme, and `timeshift` is `true`

#### Scenario: On a real TV (manual)
- **WHEN** a recording that is still being made is started on a real TV, with the keys of Home Assistant and with the TV's own remote
- **THEN** the media player shows the recording's title

### Requirement: A recording made during timeshift is of the programme on air
Recording the current or the next programme without naming a channel SHALL work during timeshift. It SHALL use the programmes on air on that channel at that time, not the paused one.

#### Scenario: Paused programme is over
- **WHEN** live TV was paused in a programme that ended ten minutes ago, and the current programme is recorded
- **THEN** the timer runs from now to the end of the programme that is on air now
