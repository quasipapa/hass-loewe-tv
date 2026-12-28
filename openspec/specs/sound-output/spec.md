# sound-output Specification

## Purpose

Let the user choose from Home Assistant where the TV's sound plays, on the TV's own speakers or on an amplifier connected over HDMI-CEC, without the TV's menu and without switching the amplifier off.

## Requirements

### Requirement: A select for the sound output
The Loewe TV device SHALL have one select entity "Sound output" once the TV has listed both its own speakers and an HDMI-CEC amplifier as sound outputs. A TV that has never listed an amplifier SHALL NOT get the select.

#### Scenario: TV with an amplifier
- **WHEN** the TV is on and lists its speakers and the amplifier "AVR-X4000"
- **THEN** the device has the select "Sound output"

#### Scenario: TV without an amplifier
- **WHEN** the TV is on and lists only its own speakers, or no sound outputs at all
- **THEN** the device has no "Sound output" select

#### Scenario: Amplifier connected later
- **WHEN** the TV starts to list an amplifier while Home Assistant is running
- **THEN** the select is added after the next poll, without a restart

### Requirement: Options are the TV speakers and the amplifier
The select's options SHALL be `tv` for the TV speakers, shown as "TV speakers", and the amplifier's name as the TV reports it. These are the values of the media player's `sound_output` attribute.

#### Scenario: Options with an amplifier
- **WHEN** the TV lists its speakers and the amplifier "AVR-X4000"
- **THEN** the options are `tv` and `AVR-X4000`

#### Scenario: Another amplifier
- **WHEN** the amplifier is replaced and the TV lists "Soundbar" instead of "AVR-X4000"
- **THEN** after the next poll the options of the same select are `tv` and `Soundbar`

### Requirement: The select shows the active output
While the TV is on, the select's state SHALL be the active sound output, also when it was changed elsewhere, and SHALL equal the media player's `sound_output` attribute.

#### Scenario: Sound through the amplifier
- **WHEN** the TV plays through the amplifier "AVR-X4000"
- **THEN** the select shows `AVR-X4000`

#### Scenario: Output switched in the TV's menu
- **WHEN** the user switches the sound to the TV speakers in the TV's menu
- **THEN** the select shows `tv` after the next poll

### Requirement: Choosing an option switches the sound output
When an option is chosen, the integration SHALL ask the TV to switch to that output and SHALL read back which output is active. Once the TV reports the chosen output, the select and the media player's `sound_output` attribute SHALL show it without waiting for the next poll.

#### Scenario: To the TV speakers
- **WHEN** the TV plays through the amplifier and the user chooses `tv`
- **THEN** the TV is asked to switch to its speakers, and when the action has finished the select and `sound_output` show `tv`

#### Scenario: Back to the amplifier
- **WHEN** the TV plays through its speakers and the user chooses `AVR-X4000`
- **THEN** the TV is asked to switch to the amplifier, and when the action has finished the select and `sound_output` show `AVR-X4000`

#### Scenario: TV reports the change with a delay
- **WHEN** the TV accepts the switch and reports the chosen output one second later
- **THEN** the action succeeds and the select shows the chosen output

#### Scenario: Switched during a poll
- **WHEN** a poll has already read the old output, the output is switched from Home Assistant, and the poll then finishes
- **THEN** the select and `sound_output` still show the new output

#### Scenario: Volume controls after the switch
- **WHEN** no amplifier media player is chosen in the settings and the user switches from the amplifier to `tv`
- **THEN** when the action has finished, the Loewe media player offers the volume slider

#### Scenario: Audible switch (manual)
- **WHEN** a real Loewe TV plays through an amplifier that is on, and the user chooses the TV speakers and then the amplifier in the select
- **THEN** the sound moves to the TV and back, and the amplifier stays on

### Requirement: Failed switching is reported
When the TV does not answer the switch, rejects it, or does not report the chosen output after accepting it, choosing an option SHALL fail with an error that names the output, and the select SHALL show the output the TV last reported.

#### Scenario: TV rejects the setting
- **WHEN** the TV answers the switch with something other than OK
- **THEN** Home Assistant shows an error that the TV did not switch the sound output, and the select shows the same output as before

#### Scenario: Accepted without effect
- **WHEN** the TV answers the switch with OK but goes on reporting the previous output
- **THEN** Home Assistant shows the error, and the select shows the previous output

#### Scenario: TV does not answer
- **WHEN** the TV is shown as on but does not answer the switch
- **THEN** Home Assistant shows the error, and the select does not show the chosen output

#### Scenario: Amplifier in standby (manual)
- **WHEN** the amplifier of a real Loewe TV is in standby, the TV plays through its speakers, and the user chooses the amplifier if the select offers it
- **THEN** the select afterwards shows the output the TV actually uses, and the pull request records whether the TV lists the amplifier and whether the amplifier switches on

### Requirement: The select is unavailable without a choice
The select SHALL be unavailable while the TV is off, does not report its sound outputs, or lists no amplifier. It SHALL be available again under the same entity ID once the TV is on and lists an amplifier.

#### Scenario: Switched off from Home Assistant
- **WHEN** the TV is on and is switched off from Home Assistant
- **THEN** the select becomes unavailable together with the media player changing to `off`

#### Scenario: Restart while the TV is off
- **WHEN** Home Assistant restarts while the TV is off, and the TV is switched on later
- **THEN** the select is unavailable until the TV is on, and then shows the active output under the same entity ID

#### Scenario: Amplifier no longer listed
- **WHEN** the TV is on and stops listing the amplifier
- **THEN** the select is unavailable after the next poll, and available again once the TV lists it
