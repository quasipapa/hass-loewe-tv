# Spec Delta

## ADDED Requirements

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
