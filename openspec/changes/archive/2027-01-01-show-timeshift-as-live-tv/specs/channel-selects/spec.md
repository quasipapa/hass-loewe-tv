# Spec Delta

## MODIFIED Requirements

### Requirement: The select shows the channel being watched
A select's state SHALL be the option of the channel the TV is showing, also when the channel was chosen elsewhere, and also while that channel is paused or watched with a delay. Its state SHALL be unknown when that channel is not in its list, and while the TV shows an input, plays a recording or is off.

#### Scenario: Channel changed with the remote
- **WHEN** the user switches to "arte HD" in the satellite favourites with the TV's remote
- **THEN** the satellite favourites select shows "arte HD" after the next poll, and the DVB-T selects are unknown

#### Scenario: Channel in favourites and in the full list
- **WHEN** the channel being watched is in the satellite favourites and in the satellite full list
- **THEN** both selects show it, each with its number in that list

#### Scenario: HDMI input
- **WHEN** the TV shows an HDMI input
- **THEN** every select is unknown

#### Scenario: Live TV paused
- **WHEN** "arte HD" is paused
- **THEN** the selects that showed "arte HD" still show it
