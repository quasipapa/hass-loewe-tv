# Proposal

## Why

When live TV is paused, the media player stops showing the channel and the programme and reports "Recording" (issue #51). That is what happens inside the TV, which plays from its recorder from then on, but not what the user did: they paused a programme. The new remote control card makes it obvious: the title disappears, the channel is no longer selected, and the playback keys jump up just when they are needed.

The TV itself tells paused or time-shifted live TV (timeshift) from a recording, and also reports whether playback is paused. The integration does not read either yet.

## What Changes

**Media player**

- **Timeshift stays live TV.** While live TV is paused or watched with a delay, the media player keeps the channel, the programme with its description and picture, the source "TV" and the content type `channel`. The channel selects, Current Programme and Current Service keep their values too.
- **`paused` comes from the TV.** The state is `paused` when the TV says so, also after a pause with the TV's own remote, for timeshift and for recordings. A paused recording keeps its title.
- **The programme follows the picture.** The integration works out how far behind live TV the picture is. When the delayed picture reaches the next programme, title, description and picture change to it, not when it starts on air.
- **Position during timeshift and for recordings.** Duration and position belong to what is on the screen, so the progress bar of any media player card is right and stands still during a pause. This includes recordings started from Home Assistant.
- **Playback controls during timeshift:** play, pause, stop, fast forward and rewind, as for a recording. Stop returns to live TV.
- **New attributes** on TV channels: `timeshift`, `true` while live TV is paused or watched with a delay, else `false`; and `timeshift_delay`, the delay in minutes while it is known.

**Remote control card**

- **One progress bar for everything that has a position:** live TV, timeshift and recordings. During timeshift it also shows how far live TV has got.
- The programme stays, with a note such as "Paused · 12 min behind live".
- The playback keys stay in their place. They only move up for a recording, as now.
- During timeshift the stop key is called "Back to live".
- After a playback key, the card brings the state up to date instead of waiting for the next poll.

**BREAKING:** automations that recognise timeshift by the source "Recording" or the content type `episode` have to use the attribute `timeshift` instead. Both remain as they are for recordings.

Out of scope:

- The exact delay, and the position after winding: the TV reports neither. The delay is worked out from the pauses and jumps, so it is unknown after rewind or fast forward was held, and if Home Assistant was started during timeshift. There is no progress bar then, and the programme stays as it is until the TV is back on live TV.
- Moving to a position with the progress bar: the TV has no working command for it.
- Pausing live TV with the media player's own pause control. The card and `remote.send_command` do it already.
- Naming a finished recording that was started on the TV itself: the TV does not say which one it is. One that is still being made gets its title from the timer.

## Capabilities

### New Capabilities
- `playback`: what the media player shows and offers while the TV plays from its recorder: paused or time-shifted live TV, and recordings.

### Modified Capabilities
- `remote-control-card`: a progress bar; the programme shows whether it is paused or time-shifted, and by how much; the playback keys stay in place during timeshift, stop is called "Back to live", and the state is brought up to date after a playback key.
- `channel-selects`: a select keeps its channel during timeshift.

## Impact

- Code: `coordinator.py` (reading the state, delay, channel and programme), `media_player.py`, `frontend/loewe-remote-card.js`.
- TV traffic: no new requests in a normal poll. Additional ones: one status request if the TV changes over during a poll, and one for the timers if playback begins without a pause (design decision 1), the guide of the channel when timeshift begins unless it was read in the last ten minutes, the recorder's archive before a recording is started from Home Assistant, and one poll after a playback key on the card.
- Config entry data, options and dependencies: unchanged.
- Docs: README, sections "Media Player", "Remote" (key table) and "Remote control card".
