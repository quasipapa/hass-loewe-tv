# channel-selects Specification

## Purpose

Let the user pick a TV channel from a drop-down list on a Home Assistant dashboard: one select entity per channel list of the TV, which switches the TV and shows the channel being watched.

## Requirements

### Requirement: One select entity per channel list
The Loewe TV device SHALL have one select entity for each favourites list and each full channel list that has channels. It SHALL be named after its list, with "Favourites" or "All channels" in front, so that lists of both kinds can be told apart.

#### Scenario: TV with a DVB-T and a satellite tuner
- **WHEN** the TV reports the favourites lists "Fernsehen DVB-T" and "Fernsehen SAT" and the full list "DVB-T"
- **THEN** the device has the selects "Favourites Fernsehen DVB-T", "Favourites Fernsehen SAT" and "All channels DVB-T"

#### Scenario: Empty list
- **WHEN** one of the TV's lists contains no channels
- **THEN** there is no select for it

#### Scenario: AV inputs
- **WHEN** the TV reports its list of AV inputs
- **THEN** there is no select for it

### Requirement: Full lists are disabled by default
Selects for favourites lists SHALL be enabled when they are first added. Selects for full channel lists SHALL be added disabled, unless the TV has no favourites list. A user's own choice SHALL be kept.

#### Scenario: TV with favourites
- **WHEN** a TV with a favourites list and a full list is added
- **THEN** the favourites select is enabled and the select for the full list is disabled

#### Scenario: TV without favourites
- **WHEN** a TV that has only full channel lists is added
- **THEN** the selects for the full lists are enabled

#### Scenario: Full list enabled by the user
- **WHEN** the user has enabled the select of a full list and Home Assistant restarts
- **THEN** the select is still enabled

### Requirement: Options show number and name
A select's options SHALL be the channels of its list in the TV's order, each as "<number>. <name>", or the name alone for a channel without a number. Options SHALL be unique within a select: a repeated text gets a counter in brackets.

#### Scenario: Favourites list
- **WHEN** a list holds "Das Erste HD" at number 1 and "arte HD" at number 11
- **THEN** the options are "1. Das Erste HD" and "11. arte HD"

#### Scenario: Same name at two numbers
- **WHEN** a list holds "MTV" at number 610 and at number 743
- **THEN** the options are "610. MTV" and "743. MTV"

#### Scenario: Same number for TV and radio
- **WHEN** a list holds the TV channel "Das Erste HD" and the radio channel "NRJ", both at number 1
- **THEN** the options are "1. Das Erste HD" and "1. NRJ"

#### Scenario: Same number and name
- **WHEN** a list holds two different channels called "Test" at number 5
- **THEN** the options are "5. Test" and "5. Test (2)", and each switches to its own channel

### Requirement: Choosing an option switches the channel
When an option is chosen while the TV is on, the TV SHALL be switched to that entry of that list. After the TV has accepted the switch, the selects and the media player SHALL show the new channel without waiting for the next poll.

#### Scenario: Channel in several lists
- **WHEN** "Das Erste HD" is in the DVB-T and the satellite favourites and the user chooses it in the satellite select
- **THEN** the TV is asked to switch to the entry of the satellite favourites list

#### Scenario: Switching from a dashboard (manual)
- **WHEN** the TV is on and the user chooses a channel in a select on a dashboard
- **THEN** the TV shows that channel, and channel up and down on the remote step through the list it was chosen from

### Requirement: Choosing a channel in standby switches the TV on
When an option is chosen while the TV is in standby and answers, the TV SHALL be asked to switch to that channel, which switches it on, and the action SHALL NOT fail. The select and the media player SHALL show the TV as it switches on, without waiting for the next regular poll, and the channel once the TV reports that it is on.

#### Scenario: TV in standby
- **WHEN** the TV is in standby and answers, and the user chooses "11. arte HD" in the satellite select
- **THEN** the TV is asked to switch to that channel, no error is shown, and once the TV is on the select shows "11. arte HD"

#### Scenario: TV off the network while it boots
- **WHEN** the TV has accepted the channel in standby and then does not answer for 30 seconds while it boots
- **THEN** the media player shows the TV as on during that time, and the select shows the channel after it

#### Scenario: Switched on with the chosen channel (manual)
- **WHEN** a real Loewe TV is in standby and the user chooses a channel in a select
- **THEN** the TV switches on and shows that channel

### Requirement: Failed switching is reported
When the TV does not answer, or does not accept the switch, choosing an option SHALL fail with an error that says why, and the select SHALL keep showing the actual state.

#### Scenario: TV cannot be reached
- **WHEN** the TV is off and did not answer the last poll, and the user chooses a channel
- **THEN** Home Assistant shows an error that the TV is off and does not answer, and the TV receives no request to switch

#### Scenario: TV on but not answering
- **WHEN** the TV is shown as on but does not answer the switch
- **THEN** Home Assistant shows an error, and the select does not show the chosen channel

#### Scenario: Standby but not answering
- **WHEN** the TV is in standby and does not answer the switch
- **THEN** Home Assistant shows an error, and the select stays unknown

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

### Requirement: Logo of the current channel as picture
While a select shows a channel that has a logo, the select's entity picture SHALL be that logo, served through Home Assistant. Otherwise the select SHALL have no entity picture and show its icon.

#### Scenario: Channel with a logo
- **WHEN** a select shows "ZDF HD" and there is a ZDF logo
- **THEN** its entity picture is the ZDF logo

#### Scenario: No channel
- **WHEN** a select is unknown
- **THEN** it has no entity picture

#### Scenario: Picture on a tile card (manual)
- **WHEN** a tile card shows a select with its entity picture enabled
- **THEN** the tile shows the whole logo of the channel being watched

### Requirement: Selects follow the TV's lists
When the channel lists change while Home Assistant runs, the selects SHALL change with them without a restart: new options for a changed list, a new select for a new list, and an unavailable select for a list that is gone or empty. A list renamed on the TV SHALL keep its entity ID.

#### Scenario: Favourites edited on the TV
- **WHEN** a channel was added to a favourites list and the lists are read again
- **THEN** that list's select offers the new channel

#### Scenario: Lists first known after setup
- **WHEN** Home Assistant starts with no stored lists while the TV is off, and the TV is switched on later
- **THEN** the selects are added once the lists have been read

#### Scenario: List removed on the TV
- **WHEN** a list is gone from the TV and the lists are read again
- **THEN** its select becomes unavailable, and is available again if the list comes back

#### Scenario: List renamed on the TV
- **WHEN** a favourites list was renamed and the lists are read again
- **THEN** its select keeps its entity ID and offers the list's channels as before

#### Scenario: Channel scan (manual)
- **WHEN** the user runs a channel scan on the TV
- **THEN** the pull request records whether the selects keep their entity IDs

### Requirement: Selects are available while the TV is off
A select whose list is known SHALL be available with all its options while the TV is off or cannot be reached.

#### Scenario: Home Assistant restarted while the TV is off
- **WHEN** Home Assistant has stored the channel lists and restarts while the TV cannot be reached
- **THEN** the selects are available with their options, and their state is unknown
