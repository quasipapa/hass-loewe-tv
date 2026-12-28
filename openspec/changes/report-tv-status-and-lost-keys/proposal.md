# Proposal

## Why

The Loewe media player is `off` whether the TV is in standby, is starting, or cannot be reached. After switching on over WLAN it can stay `off` for up to 90 seconds, which looks as if nothing happened, and a failed start is only in the log. A key that never reaches the TV is reported as sent. Automations and the planned remote control card (#36) need to know the difference (issue #35).

## What Changes

- **New sensor "Status"** on the Loewe TV device, with the values `on`, `standby`, `starting`, `start_failed` (the TV has not answered within 90 seconds of a turn-on) and `unreachable`. The media player's state does not change.
- **BREAKING: lost keys are reported.** `remote.send_command`, the button entities, `loewe.channel_up` / `loewe.channel_down`, and volume up/down and mute on the media player while an amplifier plays the sound fail with an error when the TV did not accept the key. Until now they reported success. A script stops at such an error unless it uses `continue_on_error`.
- **`remote.send_command` stops at the first key the TV did not accept**, instead of sending the rest of the sequence.
- **A key pressed with an expired session is no longer lost.** The integration renews the session and sends the key once more. This also applies to the power keys.
- **The device keeps its name** when Home Assistant starts while the TV does not answer. Until now it was then called like the config entry, with the IP address in its name, and the new sensor would get an entity ID with that address if the update is installed while the TV is in deep standby.
- **README** describes the sensor and the errors, with examples.

Out of scope:

- The remote control card itself (#36).
- Changing when the media player is `on` or `off`, including #41.
- Errors from `media_player.turn_off` and `remote.turn_off`: they stay silent when the TV does not answer, so that a script that switches everything off does not stop at a TV that is off already.
- Volume level and mute on the TV's own speakers, and choosing a source: these are not key presses.
- Unknown key names in `remote.send_command`: still skipped with a warning in the log.
- Whether an accepted key had an effect. The TV does not say so.
- Trying longer, or sending Wake-on-LAN again, when a start fails.

## Capabilities

### New Capabilities
- `tv-status`: a sensor that tells whether the TV is on, in standby, starting, or cannot be reached.

### Modified Capabilities
- `remote-keys`: keys the TV did not accept are reported as errors, and a key that meets an expired session is sent again. Existing requirements stay as they are.
- `tv-setup`: the device keeps its name while the TV does not answer.

## Impact

- Code: `coordinator.py` (start state, key request), `sensor.py` (new entity), `remote.py`, `button.py`, `media_player.py`, `__init__.py` (errors), `translations/en.json`.
- Home Assistant: one new entity per TV. No new options or dependencies; config entry data unchanged.
- Existing automations: a script that sends keys to a TV that is off now stops there. The README shows how to avoid that, and the release notes have to mention it.
- TV traffic: unchanged, except for up to three extra requests after a key is answered without content.
