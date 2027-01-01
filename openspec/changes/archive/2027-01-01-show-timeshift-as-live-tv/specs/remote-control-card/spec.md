# Spec Delta

## ADDED Requirements

### Requirement: Progress bar
The programme element SHALL show how far the programme or recording on the screen has got, in the same progress bar for live TV, timeshift and recordings. During timeshift the bar SHALL also show how far live TV has got. If the media player reports no position, there SHALL be no bar. The bar SHALL only show, not control.

#### Scenario: Live TV
- **WHEN** a programme of 60 minutes started 15 minutes ago
- **THEN** a quarter of the bar is filled, and it goes on filling without a change of the media player's state

#### Scenario: Timeshift
- **WHEN** a programme of 60 minutes is paused after 15 minutes, and 15 minutes have passed since
- **THEN** a quarter of the bar is filled, and a second part in another shade reaches to half of it

#### Scenario: The programme is over on live TV
- **WHEN** live TV has reached the next programme and the delayed picture has not
- **THEN** the part for live TV reaches to the end of the bar

#### Scenario: Recording
- **WHEN** a recording of 90 minutes, started from Home Assistant, is paused after 45 minutes
- **THEN** half of the bar is filled and it stands still

#### Scenario: Jump
- **WHEN** fast forward is pressed while live TV is watched with a delay
- **THEN** the bar stays and moves on with the picture

#### Scenario: Position not known
- **WHEN** fast forward was held during timeshift
- **THEN** there is no bar, and title and note are still shown

### Requirement: Paused and time-shifted are shown
The programme element SHALL show the note "Paused" while live TV or a recording is paused, and "Time-shifted" while live TV is watched with a delay. A known delay of at least one minute SHALL follow it, as in "Paused · 12 min behind live". On live TV and for a recording that plays there SHALL be no note.

#### Scenario: Live TV paused
- **WHEN** "Festkonzert" on "ZDF HD" has been paused for 12 minutes
- **THEN** the card shows title and channel as before, and the note "Paused · 12 min behind live"

#### Scenario: Played on
- **WHEN** play is pressed after the pause
- **THEN** the note changes to "Time-shifted · 12 min behind live"

#### Scenario: Delay not known
- **WHEN** fast forward was held during timeshift
- **THEN** the note is "Time-shifted" without a delay

#### Scenario: Back on live TV
- **WHEN** the TV is on live TV again
- **THEN** there is no note

#### Scenario: Nothing moves
- **WHEN** live TV is paused and played on, on a card with one column
- **THEN** no key changes its place when note and bar change

### Requirement: The stop key says what it does
During timeshift the stop key SHALL be named "Back to live", in its tooltip and for screen readers; otherwise "Stop". It SHALL send the same key in both cases.

#### Scenario: Back to live
- **WHEN** live TV is paused and "Back to live" is pressed
- **THEN** the TV receives the recorder key `stop`, and the key is named "Stop" again once the TV is on live TV

### Requirement: The state follows playback keys quickly
After a playback key was used on the card, the card SHALL have the state of the TV read again, instead of waiting for the next poll.

#### Scenario: Pause pressed on live TV
- **WHEN** pause is pressed on a TV channel and nothing else is pressed
- **THEN** the TV's state is read again about a second later, and the note "Paused" appears as soon as the TV reports the pause, within about 5 seconds

## MODIFIED Requirements

### Requirement: Playback keys
The playback keys rewind, play, pause, stop and fast forward SHALL work for recordings and for live TV. While a recording plays, they SHALL stand directly below the programme, if both are shown. During timeshift they SHALL stay in their place.

#### Scenario: Recording starts
- **WHEN** a recording starts to play while the card is open in one column
- **THEN** the playback keys move from their place to directly below the programme, and back when it ends

#### Scenario: Pausing a recording
- **WHEN** pause is pressed while a recording plays
- **THEN** the recording pauses on the TV and the media player shows `paused`

#### Scenario: Pausing live TV
- **WHEN** pause is pressed on a TV channel
- **THEN** the TV receives the recorder key `pause`, and no key on the card moves
