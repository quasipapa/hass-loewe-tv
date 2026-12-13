# log-privacy Specification

## Purpose

Logs of the Loewe integration can be shared, for example in a public issue, without revealing the MAC addresses of the user's devices or the session identifiers of the pairing with the TV.

## Requirements

### Requirement: MAC addresses are masked in the log
The integration SHALL NOT write a full MAC address of the TV or of the Home Assistant host to the Home Assistant log, at any log level, also not as part of another value. Where a log message names such a MAC address, it SHALL show only its last two bytes, with the rest masked.

#### Scenario: TV MAC captured during setup
- **WHEN** the TV with MAC address `aa:bb:cc:dd:ee:ff` is added through the config flow with debug logging enabled
- **THEN** the log contains `***ee:ff`
- **AND** the log does not contain `aa:bb:cc:dd:ee:ff`

#### Scenario: Wake-on-LAN
- **WHEN** the integration sends a Wake-on-LAN packet to the TV with debug logging enabled
- **THEN** the log message about it names the TV's MAC address only as `***ee:ff`

#### Scenario: Host MAC sent when pairing
- **WHEN** the integration pairs with the TV and sends the Home Assistant host's MAC address as the device UUID, with debug logging enabled
- **THEN** the logged request does not contain the host's full MAC address

### Requirement: Session identifiers are masked in the log
The integration SHALL NOT write the full `ClientId` or `fcid` of a session with the TV to the Home Assistant log, at any log level. Where a log message names one of them, it SHALL show at most its last four characters, with the rest masked, or only a mask when the value is too short to keep part of it.

#### Scenario: Session established
- **WHEN** the TV accepts pairing with the ClientId `LRemoteClient-3-1234567` and debug logging is enabled
- **THEN** the log contains `***4567`
- **AND** the log does not contain `LRemoteClient-3-1234567`

#### Scenario: Pairing not accepted
- **WHEN** the TV answers pairing without accepting it, and the answer carries a ClientId and an fcid
- **THEN** the logged answer shows its state in full and the ClientId and fcid masked

### Requirement: SOAP messages in the log are masked
When the integration logs a SOAP request to the TV or the TV's response, it SHALL mask the text of the elements `fcid`, `ClientId`, `DeviceUUID`, `MAC-Address`, `MAC-Address-LAN`, `MAC-Address-WLAN`, `MAC-Address-BT`, `OwnVolumeId` and `Location` as the requirements above describe, and log the rest of the message unchanged. `OwnVolumeId` SHALL show at most its last four characters.

#### Scenario: Request with session identifiers
- **WHEN** the integration sends a request that carries the session's fcid and ClientId, with debug logging enabled
- **THEN** the logged request shows the action and its other parameters in full and the fcid and ClientId masked

#### Scenario: Device data response
- **WHEN** the TV answers a device data request with its MAC addresses, its chassis and a volume ID whose last block is its MAC address, with debug logging enabled
- **THEN** the logged response shows the chassis in full and every MAC address and the volume ID masked

#### Scenario: Error response
- **WHEN** the TV answers a request with an HTTP error and a body that carries the session's ClientId
- **THEN** the logged error shows the status and the body with the ClientId masked

### Requirement: Masking does not change what the integration uses
Masking SHALL apply to log output only. The integration SHALL keep sending the full identifiers to the TV, store them in full in the config entry, and use the full TV MAC address for Wake-on-LAN and the device's unique ID.

#### Scenario: Requests to the TV
- **WHEN** the integration sends a request to the TV with debug logging enabled
- **THEN** the request the TV receives carries the full fcid and ClientId

#### Scenario: Wake the TV after setup (manual)
- **WHEN** the TV is in standby and the user turns on the Loewe media player in Home Assistant
- **THEN** the TV wakes up as before
