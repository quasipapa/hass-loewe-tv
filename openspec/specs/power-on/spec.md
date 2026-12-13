# power-on Specification

## Purpose

Home Assistant switches the Loewe TV on from standby, whether the TV is connected over LAN or WLAN: Wake-on-LAN reaches the interface in use, and the power-on key follows once the TV answers.

## Requirements

### Requirement: Wake-on-LAN reaches the interface in use
When asked to switch the TV on, the integration SHALL send a Wake-on-LAN magic packet to each distinct network MAC address the TV has reported: `MAC-Address` first, then `MAC-Address-LAN` and `MAC-Address-WLAN`. The Bluetooth address SHALL NOT get one. The integration SHALL keep these addresses in the config entry, so they are known while the TV is not answering.

#### Scenario: TV connected over WLAN
- **WHEN** the TV reported `MAC-Address` and `MAC-Address-WLAN` as `aa:bb:cc:00:00:02` and `MAC-Address-LAN` as `aa:bb:cc:00:00:01`, and `media_player.turn_on` is called
- **THEN** magic packets go to `aa:bb:cc:00:00:02` and to `aa:bb:cc:00:00:01`, one each, `aa:bb:cc:00:00:02` first

#### Scenario: TV reports only a LAN address
- **WHEN** the TV reported only `MAC-Address-LAN`, and `media_player.turn_on` is called
- **THEN** one magic packet goes to that address

#### Scenario: Home Assistant restarted while the TV is in standby
- **WHEN** the TV reported its addresses while it was on, Home Assistant restarts while the TV does not answer, and `media_player.turn_on` is called
- **THEN** the magic packets go to the addresses reported before the restart

#### Scenario: Entry from an earlier version
- **WHEN** a config entry holds only the TV MAC stored by an earlier version, and `media_player.turn_on` is called before the TV has answered since the update
- **THEN** one magic packet goes to that stored MAC

#### Scenario: Bluetooth address
- **WHEN** the TV reported `MAC-Address-BT`
- **THEN** no magic packet goes to the Bluetooth address

#### Scenario: Switched on over WLAN from standby (manual)
- **WHEN** a Loewe TV connected over WLAN, with *TV einschalten über LAN* enabled, has been in standby for an hour and `media_player.turn_on` is called
- **THEN** the TV switches on with picture and sound

### Requirement: The power-on key follows once the TV answers
After the magic packets, the integration SHALL send the power-on key as soon as the TV answers the Remote API, checking at least every 3 seconds for up to 90 seconds. The turn-on action SHALL return without waiting for the TV. If the TV does not answer within 90 seconds, the integration SHALL send no key and SHALL log a warning that names the TV setting *TV einschalten über LAN* (switch TV on via LAN).

#### Scenario: TV in standby and answering
- **WHEN** the TV answers the Remote API in standby and `media_player.turn_on` is called
- **THEN** the power-on key is sent within a few seconds of the magic packets

#### Scenario: TV asleep, answers after a minute
- **WHEN** the TV does not answer the Remote API, `media_player.turn_on` is called, and the TV answers 60 seconds later
- **THEN** the action has already returned, and the power-on key is sent within 3 seconds of the TV answering

#### Scenario: TV never answers
- **WHEN** `media_player.turn_on` is called and the TV does not answer for 90 seconds
- **THEN** no power-on key is sent, and the log has a warning naming *TV einschalten über LAN*

#### Scenario: remote.turn_on
- **WHEN** `remote.turn_on` is called for the Loewe remote entity
- **THEN** the TV is switched on in the same way as by `media_player.turn_on`

### Requirement: A pending power-on is not repeated and can be cancelled
While the integration waits for the TV to answer after a turn-on, another turn-on SHALL send the magic packets again but SHALL NOT start a second wait or send a second power-on key. A turn-off SHALL end the wait, and no power-on key SHALL follow.

#### Scenario: Turn-on pressed twice
- **WHEN** `media_player.turn_on` is called twice, 10 seconds apart, and the TV answers 60 seconds after the first call
- **THEN** the power-on key is sent once

#### Scenario: Turned off while waking
- **WHEN** `media_player.turn_on` is called, then `media_player.turn_off` before the TV answers, and the TV answers later
- **THEN** no power-on key is sent

### Requirement: The media player stays off while the TV wakes
While the integration waits for the TV to answer after a turn-on, the Loewe media player SHALL show the state the TV last reported, `off` for a TV in standby. Once the power-on key has been sent, the media player SHALL follow the TV as it switches on.

#### Scenario: Waking from standby
- **WHEN** the media player is `off`, `media_player.turn_on` is called, and the TV does not answer for 60 seconds
- **THEN** the media player stays `off` during those 60 seconds

#### Scenario: Switched on after the key
- **WHEN** the power-on key has been sent and the TV then reports that it is on
- **THEN** the media player leaves `off` within a few seconds, without waiting for the next regular poll

### Requirement: The config entry's identity does not depend on the connection
The config entry's unique ID SHALL be the TV's `MAC-Address-LAN`, or `MAC-Address` when the TV reports no LAN address, whether the TV is connected over LAN or WLAN.

#### Scenario: Existing entry, TV on WLAN
- **WHEN** a config entry with the TV's LAN MAC as unique ID is loaded and the TV, connected over WLAN, reports a different `MAC-Address`
- **THEN** the entry's unique ID stays the LAN MAC

#### Scenario: Same TV added again over WLAN
- **WHEN** the TV is configured already and is added again through the config flow while connected over WLAN
- **THEN** the flow aborts as already configured, and no second entry is created
