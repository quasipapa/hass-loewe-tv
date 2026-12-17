# channel-lists Specification

## Purpose
Support TVs with several tuners (for example DVB-T and satellite), each with its own favourites list and full channel list: the current programme is shown whichever list the TV is tuned from, and the media browser keeps the lists apart.

## Requirements

### Requirement: Every channel list is loaded
The integration SHALL load every favourites list (`favlist` views) and every full channel list (`fastscan` views) the TV reports, and SHALL leave out lists without channels. A list is named as the TV names it, or by its view name when it has none.

#### Scenario: TV with a DVB-T and a satellite tuner
- **WHEN** the TV reports a favourites list and a full list for each of two tuners
- **THEN** the integration loads two favourites lists and two full lists

#### Scenario: Empty list
- **WHEN** one of the TV's lists contains no channels
- **THEN** that list does not appear anywhere in the integration

### Requirement: The current channel is recognised in any list
The media player SHALL show the channel and its current programme whichever list the TV is tuned from. A channel is identified independently of the list it was tuned from; when it is in a favourites list, the favourites entry (name and number) is shown.

#### Scenario: Tuned from the second tuner's full list
- **WHEN** the TV plays a channel that is only in the satellite full list
- **THEN** the media player shows that channel's name and current programme

#### Scenario: Channel in favourites and in the full list
- **WHEN** the TV plays a channel that is in both a favourites list and a full list
- **THEN** the media player shows the favourites entry

### Requirement: Media browser folders per list
The media browser folders Favourites and All channels SHALL show the channels directly when there is one list of that kind, and one sub-folder per list, named after the list, when there are several.

#### Scenario: Two favourites lists
- **WHEN** the TV has a DVB-T and a satellite favourites list and the user opens Favourites
- **THEN** the media browser shows two sub-folders named after the two lists, each with its own channels

#### Scenario: One favourites list
- **WHEN** the TV has one favourites list and the user opens Favourites
- **THEN** the media browser shows its channels without a sub-folder

### Requirement: Guide per list
The Guide folder SHALL offer the favourites lists, or every full list when the TV has no favourites, containing only channels that have programme guide data (a DVB triplet). With several such lists it SHALL show one sub-folder per list; lists left without channels are not shown.

#### Scenario: Guide with two favourites lists
- **WHEN** the TV has two favourites lists and the user opens Guide
- **THEN** the media browser shows one sub-folder per favourites list

#### Scenario: No favourites
- **WHEN** the TV has no favourites lists
- **THEN** the Guide offers the full channel lists instead

#### Scenario: Channel without guide data
- **WHEN** a channel in a list has no DVB triplet
- **THEN** it does not appear in the Guide

### Requirement: Channel lists are kept across restarts
The integration SHALL store the favourites and full channel lists it last read completely, and use them after a restart until the TV's lists have been read again. The stored lists SHALL be independent of the image cache and its options, and SHALL be deleted when the TV is removed from Home Assistant.

#### Scenario: Restart while the TV is off
- **WHEN** Home Assistant has stored the lists and restarts while the TV cannot be reached
- **THEN** the media browser shows the channels under Favourites and All channels

#### Scenario: First setup
- **WHEN** no lists are stored and the TV cannot be reached
- **THEN** Favourites and All channels are empty until the TV's lists have been read

#### Scenario: Image cache turned off
- **WHEN** the image cache is turned off or cleared in the options and Home Assistant restarts while the TV is off
- **THEN** the channel lists are still there

#### Scenario: TV removed
- **WHEN** the user removes the Loewe TV from Home Assistant
- **THEN** its stored channel lists are deleted

### Requirement: Channel lists are read again when the TV is switched on
The integration SHALL read the channel lists again after each time the TV was switched on, in the background, without delaying the state updates of its entities. Changed lists SHALL be used at once and stored. The lists are also read at the first contact after a restart and by the `loewe.refresh_sources` action.

#### Scenario: Channel scan
- **WHEN** the TV's lists have changed and the TV is switched on
- **THEN** the media browser shows the new channels a few minutes later at most, without an action by the user

#### Scenario: TV back from deep sleep
- **WHEN** the TV stopped answering for several minutes and is switched on again
- **THEN** the lists are read again

#### Scenario: TV switched off again shortly after
- **WHEN** the TV is switched off before the lists have been read
- **THEN** the lists known so far stay in use

#### Scenario: Using the TV during the read (manual)
- **WHEN** the user changes channels and volume from Home Assistant in the first two minutes after switching the TV on
- **THEN** the TV reacts as quickly as it did before this change

### Requirement: A failed read keeps the known lists
When the TV does not answer every request of a read, or returns a list as empty that it reports channels for, the integration SHALL keep using the lists it knows and SHALL NOT store anything from that read.

#### Scenario: TV stops answering during the read
- **WHEN** lists are known and the TV answers for the first list but not for the second
- **THEN** every list keeps its channels from before, in use and in storage

#### Scenario: Incomplete first read
- **WHEN** no lists are known and only some of the TV's lists could be read
- **THEN** the lists that were read are used, but not stored

#### Scenario: List emptied by the user
- **WHEN** the TV answers every request and reports a list with no channels
- **THEN** that list no longer appears in the integration
