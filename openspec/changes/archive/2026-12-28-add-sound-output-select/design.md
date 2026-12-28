# Design

## Context

See proposal.md for the motivation and `specs/sound-output/spec.md` for the requirements.

- Each poll of a TV that is on already reads `GetSettings`. `parsers.parse_sound_output` returns only the active amplifier's name, or `None` for the TV speakers; the list of outputs is dropped. The result is kept as `data["device"]["sound_output"]`, used by the media player for its attribute and its volume route.
- `SoundViaCec` is an index into `SoundViaCecVec`. Entries that start with `#` are the TV's own text references (`#3002`, the TV speakers), the others are names of CEC audio systems.
- The SOAP client sends one request at a time, and a poll consists of several requests. A command can therefore run between two requests of a poll.
- `_safe_request` renews an expired session only for `Get*` calls. The poll does so at least every 10 s.

Measured on a Loewe Connect 32 with a Denon AVR-X4000 over HDMI ARC/CEC, 2026-12-24 (issue #33):

| `SetSetting` `SoundViaCec` | Answer | Effect |
| --- | --- | --- |
| `0` | `OK` | Sound on the TV speakers, `GetSettings` returned `0` for the 12 s of the test, amplifier stayed on |
| `1` | `OK` | `GetSettings` returned `1` again |

The amplifier stayed in `SoundViaCecVec` while the TV speakers were active. Remote API 1.0.47, 9.19, describes `SetSetting` with `Name` and `Value` and a `Result` of `OK`, but does not list `SoundViaCec` as a supported name. Not measured before the implementation: how soon `GetSettings` shows the change, and what happens while the amplifier is in standby.

Measured with the implementation on the same devices, 2026-12-28 (TV software 5.4.6.0):

- `GetSettings` showed the new output at the first read in all five switches from Home Assistant, less than a second after the request.
- The TV went on listing the amplifier while it was in standby. The first time the amplifier was chosen, it did not switch on, although the TV answered `OK` and reported it as the active output until the next switch 13 s later. After choosing the TV speakers and then the amplifier again, it switched on.

## Goals / Non-Goals

**Goals:**
- One reading of the TV's settings feeds the select, `sound_output` and the volume route, so they cannot contradict each other.
- The behaviour is right whichever way the unmeasured cases turn out.

**Non-Goals:**
- Changing how the active output is detected (`volume-control`).
- A general way to write TV settings.

## Decisions

### 1. A select entity
A `SelectEntity` in `select.py`, unique ID `<entry id>_sound_output`, enabled by default, without an entity category so that it appears on generated dashboards.

Rejected:
- *A switch "Sound via amplifier"*: does not show which device plays, and on/off suggests that the amplifier is switched.
- *Sound modes on the media player*: Home Assistant means presets such as "Movie" by them, and a dashboard cannot place them as a control of their own.
- *An action (`loewe.set_sound_output`)*: no state, and not usable on a dashboard without a script.

### 2. Option values equal the `sound_output` attribute
`tv` and the amplifier's name. `tv` gets the display text "TV speakers" through the entity's state translations; the amplifier's name has no translation and is shown as it is. Automations can use the same values for the select and the attribute.

Rejected: *"TV speakers" as the option value*: a second name for what the attribute calls `tv`, fixed in English.

### 3. The parser returns all outputs, with their index
A new parser result holds the options in the TV's order with their index in `SoundViaCecVec`, and the active one. The first `#` entry is `tv`; every named entry is an option; empty entries, further `#` entries and repeated names are left out. `parse_sound_output` keeps its meaning, including "TV speakers" for anything unreadable.

The value written is the index from the last reading, not a fixed 0 or 1, because another TV might order its entries differently. If the list changed since then, the read-back compares names and notices it.

### 4. Write, then read back
`SetSetting` counts as sent only if the answer has the `Result` `OK`; no answer or another result fails at once. After `OK`, `GetSettings` is read up to three times, one second apart, until the chosen output is active. If it is not after the third time, the action raises a `HomeAssistantError`. The last readable answer is used for the entities in both cases.

Rejected:
- *Trusting the `OK`*: the setting is undocumented, and a model that ignores it would show an output that is not playing until the next poll.
- *A single read right away*: whether the TV shows the change immediately was not measured.
- *Writing again when nothing changed*: more switching noise on the amplifier, with no sign that it would help.

### 5. The newest reading wins over a running poll
The coordinator keeps the latest reading of the outputs, and both the poll and the read-back update it. The poll takes the output from there when it builds its result, instead of from its own earlier request. As requests run one at a time, the latest reading is always the newest.

After a successful switch, the coordinator updates its data and listeners at once and requests a refresh for the volume level and mute state, which may belong to the other output. If the TV is switched off meanwhile, the read-back is discarded, as a poll's result is (`power-off` spec).

Rejected: *only requesting a refresh*: refreshes are debounced, so the select could show the old output for up to one poll interval.

### 6. Unavailable while the TV is off
Decided by the maintainer. The output can be neither read nor changed then, and after a restart with the TV off the entity is unavailable anyway, because its options are not known yet. Off, unreachable, settings not readable and no amplifier listed all lead to the same state: no list with both kinds of output, no choice. The outputs are cleared together with `sound_output` when the TV goes off.

Consequence: Home Assistant skips an action on an unavailable entity without an error. The README says that an automation has to wait until the TV is on.

Rejected:
- *State unknown with selectable options, like the channel selects*: those work in standby because a channel switches the TV on; here every choice would fail. The names would also have to be stored for restarts.
- *Keeping the last output*: may be out of date, and contradicts `sound_output`, which is absent while the TV is off.

### 7. Added when an amplifier first appears
The platform adds the entity through a coordinator listener, as it does for channel lists found later. It is never removed automatically: an amplifier that is unplugged, or not listed in standby, must not take the entity off the user's dashboards.

Rejected: *always creating it, unavailable without an amplifier*: a permanently dead entity for everyone who uses only the TV speakers.

## Risks / Trade-offs

- [Other models or software versions reject the setting] → error with nothing changed; the README names the tested model.
- [The TV may not list an amplifier in standby] → the select is unavailable then. The tested TV does list it.
- [The TV may report an amplifier in standby as the output although it does not switch on] → seen in the manual check. The read-back cannot notice it, because the TV itself reports the amplifier; the select shows what the TV reports. The README says to choose the TV speakers and then the amplifier again.
- [The TV may need longer than about two seconds to report the change] → a false error, corrected by the next poll. The tested TV needed one read of three; the number of reads is a constant.
- [One unreadable `GetSettings` answer while the TV is on] → the select is unavailable until the next poll, instead of showing a guess. The media player reports the TV speakers in this case, as before.

## Migration Plan

Nothing to migrate. After the update the select appears with the first poll in which the TV lists an amplifier. After a rollback to the previous release it stays as an unavailable entity that can be deleted.
