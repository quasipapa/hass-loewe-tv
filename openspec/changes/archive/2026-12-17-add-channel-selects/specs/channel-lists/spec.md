# Spec Delta

## ADDED Requirements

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
