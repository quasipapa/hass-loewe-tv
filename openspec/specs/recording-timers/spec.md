# recording-timers Specification

## Purpose

Show in Home Assistant which recordings are set on the Loewe TV's DR+ recorder and whether one is running, close enough to what the TV does for automations to rely on it, also when a recording is started or stopped on the TV or the TV no longer answers.

## Requirements

### Requirement: Recording timers follow the TV within about a minute
While the TV answers, on or in standby, Recording and Scheduled Recordings SHALL show a change to the TV's recording timers no later than the first poll that begins 60 seconds after the timers were last read.

#### Scenario: Recording started on the TV
- **WHEN** the TV has no timers and a recording is then started on the TV itself
- **THEN** with the first poll 60 seconds after the last read, Recording is on with the recording's title and channel, Scheduled Recordings is 1, and its `recording_now` is true

#### Scenario: Recording stopped early on the TV
- **WHEN** Recording is on and the recording is stopped on the TV before its planned end
- **THEN** Recording is off with the first poll 60 seconds after the last read

#### Scenario: TV in standby
- **WHEN** the TV is in standby, answers the polls, and one of its timers starts to record
- **THEN** Recording is on with the first poll 60 seconds after the last read

#### Scenario: Recording runs past its planned end
- **WHEN** the TV answers and still reports a recording as running after its planned end
- **THEN** Recording stays on

#### Scenario: Recording started and stopped on a real TV (manual)
- **WHEN** a recording is started on a real Loewe TV with its own remote, and stopped there a few minutes later
- **THEN** Recording goes on and off within about 70 seconds of each

### Requirement: The timers are read when the TV is switched off
When the TV has accepted a power-off key from Home Assistant, the timers SHALL be read at once, without delaying the action or the off state of the other entities. When a poll finds that a TV that was on is now in standby, the timers SHALL be read with that poll.

#### Scenario: Recording stopped, then TV switched off from Home Assistant
- **WHEN** Recording is on, the recording is stopped early on the TV, and the TV is switched off from Home Assistant 10 seconds later and answers no poll after that
- **THEN** Recording is off, although the planned end has not been reached

#### Scenario: Recording started, then TV switched off from Home Assistant
- **WHEN** a recording is started on the TV and the TV is switched off from Home Assistant 10 seconds later
- **THEN** Recording is on without waiting for a poll

#### Scenario: Recording stopped, then TV switched off with its own remote
- **WHEN** Recording is on, the recording is stopped early on the TV, and the next poll, less than 60 seconds after the timers were last read, finds the TV in standby
- **THEN** Recording is off after that poll

#### Scenario: Timer list not answered during the switch-off
- **WHEN** the TV accepts the power-off key but does not answer the request for its timers
- **THEN** the action finishes without an error and without waiting for that answer, the media player is `off`, and Scheduled Recordings keeps its number

#### Scenario: Switched off while recording on a real TV (manual)
- **WHEN** a recording is started on a real Loewe TV and the TV is switched off from Home Assistant within 30 seconds
- **THEN** Recording is on within a few seconds of the switch-off

### Requirement: A TV that stops answering is no longer recording
When the TV has answered no poll for 45 seconds, Recording SHALL be off, and `recording_now` and every `recording` in the attributes of Scheduled Recordings SHALL be false. Until then they SHALL stay as they were.

#### Scenario: Recording over, TV silent
- **WHEN** the TV is in standby, Recording is on, and the TV does not answer any more
- **THEN** Recording is off with the first unanswered poll 45 seconds or more after the last answered one, and `recording_now` is false

#### Scenario: Single missed poll
- **WHEN** the TV is in standby, Recording is on, and the TV leaves polls unanswered for 20 seconds and then answers again, still recording
- **THEN** Recording stays on the whole time

#### Scenario: Recording in standby on a real TV (manual)
- **WHEN** a real Loewe TV is switched off during a recording, and the recording then runs to its end
- **THEN** Recording stays on until the TV stops answering, and is off within about a minute after that

### Requirement: Timers that are over do not count while the TV is silent
When the TV has answered no poll for 45 seconds, Scheduled Recordings SHALL leave out every timer whose end has passed, repeating timers included, from its number and its `recordings`. The other timers SHALL stay as the TV last reported them. Once the TV answers again, its own list alone SHALL count.

#### Scenario: Recording finished in standby
- **WHEN** the TV has one timer that it reports as recording after its planned end and one for a later day, and then does not answer any more
- **THEN** Scheduled Recordings is 1 with the first unanswered poll 45 seconds or more after the last answered one, and lists only the later timer

#### Scenario: Timer ends while the TV does not answer
- **WHEN** the TV has not answered for more than 45 seconds and the end of one of its timers passes
- **THEN** Scheduled Recordings leaves that timer out with the next poll

#### Scenario: Recording not over yet
- **WHEN** the TV stops answering before the planned end of a recording
- **THEN** Scheduled Recordings keeps its number until that end has passed

#### Scenario: Repeating timer
- **WHEN** the TV stops answering after a daily timer has recorded, and has last reported that timer with the end that has passed
- **THEN** Scheduled Recordings leaves the timer out until the TV reports it again

#### Scenario: TV answers again
- **WHEN** Scheduled Recordings has left out a timer whose end has passed, and the TV answers again and still reports that timer
- **THEN** Scheduled Recordings counts it after that poll

#### Scenario: Recording finished on a real TV (manual)
- **WHEN** a recording runs to its end on a real Loewe TV in standby
- **THEN** Scheduled Recordings no longer counts it once Recording has gone off

### Requirement: The timers are read with the first poll the TV answers
The timers SHALL be read with the first poll that the TV answers after a start of Home Assistant, however recently the computer running Home Assistant was started, and with the first one it answers after an unanswered poll.

#### Scenario: Computer has just started
- **WHEN** the computer has been running for 100 seconds, Home Assistant sets the TV up, and the TV has two timers
- **THEN** Scheduled Recordings is 2 after the first poll

#### Scenario: TV does not answer at first
- **WHEN** the TV does not answer while Home Assistant starts, and answers a later poll
- **THEN** Scheduled Recordings is unknown until then, and shows the number of timers after that poll

#### Scenario: Network drop during a recording
- **WHEN** Recording has gone off because the TV did not answer, and the TV answers again and still reports the recording as running
- **THEN** Recording is on again after that poll

#### Scenario: Recording starts in deep standby on a real TV (manual)
- **WHEN** a real Loewe TV with a timer has been in deep standby, not answering, since well before the timer's start
- **THEN** Recording is on within about a minute after the recording has started
