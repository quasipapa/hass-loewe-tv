# Proposal

## Why

The integration shows whether the TV plays through its own speakers or through an HDMI-CEC amplifier (`sound_output` on the media player), but it cannot switch between them. That still means going through the TV's menu (*Ton über*) or switching the amplifier off. Measurements on a Loewe Connect 32 with a Denon AVR-X4000 (issue #33) show that the Remote API can switch the output while the amplifier stays on, although the specification does not list this setting.

## What Changes

- **New select entity "Sound output"** on the Loewe TV device. Its options are the TV speakers (`tv`, shown as "TV speakers") and the amplifier under the name the TV reports (e.g. `AVR-X4000`), the same values as the media player's `sound_output` attribute. Choosing an option switches the TV's sound; the select also follows a switch made in the TV's menu.
- **Checked switching.** The setting is undocumented, so the integration reads it back after writing. If the output did not change, the action fails with an error and the select keeps showing the actual output.
- **Only where there is a choice.** The select is added once the TV lists an amplifier. It is unavailable while the TV lists none, and while the TV is off.
- **Media player follows at once.** After a switch, `sound_output` and the volume controls change without waiting for the next poll.
- **README** describes the select, with an automation example.

Out of scope:

- Switching the amplifier itself on or off, or choosing its input.
- Outputs other than the TV speakers and an HDMI-CEC audio system (the TV's other "sound via" outputs).
- Switching the output while the TV is off, or remembering a choice until it is on.
- A sound mode list (`select_sound_mode`) on the media player.
- The remote control card (#36), which can show this select later.

## Capabilities

### New Capabilities
- `sound-output`: choosing where the TV's sound plays, between the TV speakers and an HDMI-CEC amplifier, from Home Assistant.

### Modified Capabilities

(none; `volume-control` keeps its rules on how the active output is detected, shown on the media player and used for volume)

## Impact

- Code: `parsers.py` (the list of outputs in `GetSettings`), `coordinator.py` (keep the list, switch and read back), `select.py` (new entity), `translations/en.json` (option and error texts).
- TV traffic: no extra request per poll, since `GetSettings` is already read. One `SetSetting` and one to three `GetSettings` requests per switch.
- Home Assistant: one new entity for TVs with an HDMI-CEC amplifier, none for others. No new dependencies or options.
- Other Loewe models or software versions may reject the setting; choosing an option then shows an error and nothing else changes.
