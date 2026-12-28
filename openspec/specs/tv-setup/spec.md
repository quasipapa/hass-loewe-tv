# tv-setup Specification

## Purpose

How the Loewe TV gets into Home Assistant and stays reachable: Home Assistant finds it on the network by DHCP or the user enters its IP address or host name, and a known TV's new IP address is followed without setting it up again.

## Requirements

### Requirement: The TV is discovered by its DHCP host name
The integration SHALL let Home Assistant discover a device whose DHCP host name starts with `loewe` (any case) as a Loewe TV, and SHALL offer it under the discovered integrations with its host name. It SHALL offer the TV without contacting it first, also when the TV does not answer at that moment.

#### Scenario: TV not set up yet
- **WHEN** Home Assistant sees a DHCP request with host name `Loewe-Connect-32`, IP `192.0.2.20` and a MAC address that no Loewe config entry knows
- **THEN** a discovered "Loewe TV" naming `Loewe-Connect-32` is offered, and no request has been sent to the TV

#### Scenario: TV in standby when discovered
- **WHEN** the DHCP request of a TV not set up yet arrives while the TV does not answer on port 905
- **THEN** the TV is offered all the same

#### Scenario: Other host name
- **WHEN** Home Assistant sees a DHCP request with host name `livingroom-tv` from a MAC address no Loewe config entry knows
- **THEN** no Loewe TV is offered

#### Scenario: Discovered on the home network (manual)
- **WHEN** a Loewe TV that is not set up gets its IP address by DHCP from the router
- **THEN** Home Assistant offers it under *Settings → Devices & services → Discovered*

### Requirement: Setting up a discovered TV pairs it after confirmation
Confirming a discovered TV SHALL show a step that names the TV and asks to switch it on. Only after the user submits that step SHALL the integration pair with the TV at the discovered IP address, as the manual setup does. If the TV does not answer or does not accept the pairing, the step SHALL show an error and stay open for another attempt.

#### Scenario: TV switched on
- **WHEN** the user confirms a discovered TV at `192.0.2.20` and the TV accepts the pairing
- **THEN** a config entry is created with host `192.0.2.20`, the TV's LAN MAC as unique ID and its network MAC addresses stored

#### Scenario: TV in standby when confirmed
- **WHEN** the user submits the confirmation step while the TV does not answer
- **THEN** the step shows "Cannot connect to the TV. Switch it on and try again." and no config entry is created

#### Scenario: Second attempt after switching on
- **WHEN** the confirmation step showed that error, the user switches the TV on and submits the step again
- **THEN** the TV is paired and the config entry is created

### Requirement: A known TV's new IP address is followed
When DHCP reports, for a MAC address stored in a Loewe config entry as the TV's MAC or one of its network MAC addresses, an IP address different from the entry's host, and that host is an IP address, the integration SHALL replace the host with the new IP address and reload the entry. It SHALL offer no new TV for that MAC address.

#### Scenario: TV on LAN gets a new address
- **WHEN** an entry with host `192.0.2.20` stores LAN MAC `aa:bb:cc:00:00:01`, and DHCP reports `aa:bb:cc:00:00:01` with IP `192.0.2.30`
- **THEN** the entry's host becomes `192.0.2.30`, the entry is reloaded, and no TV is offered

#### Scenario: TV on WLAN gets a new address
- **WHEN** an entry with unique ID from LAN MAC `aa:bb:cc:00:00:01` stores network MAC addresses `aa:bb:cc:00:00:02` and `aa:bb:cc:00:00:01`, and DHCP reports WLAN MAC `aa:bb:cc:00:00:02` with IP `192.0.2.30`
- **THEN** the entry's host becomes `192.0.2.30` and its unique ID stays the LAN MAC

#### Scenario: Same address
- **WHEN** DHCP reports a known TV's MAC with the IP address the entry already holds
- **THEN** the entry is not changed and not reloaded

#### Scenario: Default title follows the address
- **WHEN** an entry titled `Loewe TV (192.0.2.20)` gets the new host `192.0.2.30`
- **THEN** its title becomes `Loewe TV (192.0.2.30)`

#### Scenario: Title chosen by the user
- **WHEN** an entry the user renamed to `Wohnzimmer` gets a new host
- **THEN** its title stays `Wohnzimmer`

#### Scenario: Integration unavailable after an address change (manual)
- **WHEN** the router gives the set-up TV a new IP address and the TV requests it by DHCP
- **THEN** the Loewe entities become available again without the user changing the entry

### Requirement: A host name entered by the user is kept
When a config entry's host is a host name, not an IP address, the integration SHALL NOT replace it with an IP address reported by DHCP.

#### Scenario: Entry set up by host name
- **WHEN** an entry with host `Loewe-Connect-32` stores MAC `aa:bb:cc:00:00:01`, and DHCP reports that MAC with IP `192.0.2.30`
- **THEN** the entry's host stays `Loewe-Connect-32`, the entry is not reloaded, and no TV is offered

### Requirement: The TV is set up by hand by IP address or host name
The manual setup SHALL accept the TV's IP address or host name in one field labelled for both, and SHALL store and use the value as entered, so a host name is resolved on every connection. Surrounding blanks SHALL be removed.

#### Scenario: Setup by IP address
- **WHEN** the user enters ` 192.0.2.20 ` and the TV accepts the pairing
- **THEN** the config entry's host is `192.0.2.20`

#### Scenario: Setup by host name
- **WHEN** the user enters `Loewe-Connect-32` and the TV accepts the pairing
- **THEN** the config entry's host is `Loewe-Connect-32` and the TV is reached under that name

#### Scenario: Setup by host name on the home network (manual)
- **WHEN** the user sets the TV up with the host name the router shows for it, followed by `.local` (e.g. `Loewe-Connect-32.local`)
- **THEN** pairing succeeds and the media player reports the TV's state

### Requirement: The TV device lists its MAC addresses
The Loewe TV device in Home Assistant SHALL list each network MAC address the TV has reported (the TV's MAC and its LAN and WLAN addresses, never the Bluetooth address) as a network MAC connection.

#### Scenario: TV with LAN and WLAN addresses
- **WHEN** the TV reported LAN MAC `aa:bb:cc:00:00:01` and WLAN MAC `aa:bb:cc:00:00:02`
- **THEN** the device has the connections `aa:bb:cc:00:00:01` and `aa:bb:cc:00:00:02`

#### Scenario: Recognised under another host name
- **WHEN** the TV's device lists `aa:bb:cc:00:00:02`, and DHCP reports that MAC with host name `wohnzimmer-tv` and a new IP address
- **THEN** the entry's host follows as for a known TV

### Requirement: A TV is offered at most once
The integration SHALL NOT offer a discovered TV that is already set up or whose discovery the user ignored, and SHALL NOT keep more than one offer per TV. When the user sets a TV up by hand while it is offered, the offer SHALL disappear.

#### Scenario: Ignored discovery
- **WHEN** the user ignored the discovered `Loewe-Connect-32`, and DHCP reports it again
- **THEN** it is not offered again

#### Scenario: Discovered TV set up by hand
- **WHEN** `Loewe-Connect-32` (WLAN MAC `aa:bb:cc:00:00:02`) is offered, and the user sets it up by hand with its IP address, the TV reporting LAN MAC `aa:bb:cc:00:00:01`
- **THEN** one config entry exists and the offer is gone

#### Scenario: Repeated DHCP requests
- **WHEN** a TV not set up yet sends several DHCP requests while its offer is open
- **THEN** one offer is shown

### Requirement: The device keeps its name while the TV does not answer
The Loewe TV device SHALL be called by the name the TV reports. When Home Assistant starts while the TV does not answer, the device SHALL keep the name it had, and new entities SHALL be named after it. Only a device that has never had a name from the TV SHALL be called like its config entry.

#### Scenario: Restart while the TV is in deep standby
- **WHEN** the TV reported the name "Loewe Connect 32" and Home Assistant is restarted while the TV does not answer
- **THEN** the device is still called "Loewe Connect 32"

#### Scenario: New entity after an update
- **WHEN** an update that brings the sensor "Status" is installed while the TV called "Loewe Connect 32" does not answer
- **THEN** the sensor is `sensor.loewe_connect_32_status`

#### Scenario: Name with an old IP address
- **WHEN** the device is called "Loewe TV (192.0.2.20)" after its config entry, the entry has since got the title "Loewe TV (192.0.2.30)", and Home Assistant is restarted while the TV does not answer
- **THEN** the device is called "Loewe TV (192.0.2.30)"

#### Scenario: TV renamed
- **WHEN** the TV reports another name than before when Home Assistant starts
- **THEN** the device has the new name
