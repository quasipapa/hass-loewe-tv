# Proposal

## Why

**Recording** and **Scheduled Recordings** can be wrong for minutes, and in one case for hours (issues #46 and #39):

- A recording started or stopped early on the TV itself shows up to 5 minutes late.
- When the TV stops answering before its timer list has been read again, **Recording** stays on until the TV answers the next time, even if the recording ended long ago.
- After the computer running Home Assistant has started, **Scheduled Recordings** can stay unknown for up to 5 minutes although the TV answers.

Automations that wait for the end of a recording, for example to cut the TV's power, cannot rely on this.

## What Changes

- **Recording follows the TV within about a minute** while the TV answers, also in standby. So do the `recording_now` and `recordings` attributes of Scheduled Recordings.
- **The timers are read once more when the TV is switched off**, from Home Assistant or with its own remote, because the TV may stop answering within seconds.
- **Recording goes off when the TV has not answered for 45 seconds.** A TV that is recording keeps answering, also in standby; one that is silent has finished.
- **The timers are read with the first poll the TV answers** after it was silent, so Recording is right again at once after a network drop.
- **The same after a start of Home Assistant**, however recently the computer was started.

Out of scope:

- The poll interval of 10 seconds, which stays.
- The number in Scheduled Recordings while the TV does not answer: it stays the last one the TV reported, as before.
- Telling a network drop during a recording from its end: **Recording** is off in both cases until the TV answers again.
- Changing or cancelling timers, which the TV's API does not offer.

## Capabilities

### New Capabilities
- `recording-timers`: the recording timers of the TV's DR+ recorder in Home Assistant: how soon the entities follow the TV, and what they show while it does not answer.

### Modified Capabilities

None. `power-off` already says that Scheduled Recordings keeps its number after a power-off; that stays true.

## Impact

- Code: `coordinator.py` (when the timer list is read, and what remains of it while it cannot be read). The entities stay as they are.
- TV traffic: one short request a minute instead of one every 5 minutes, and one more at a switch-off. One read took about 0.1 s in a debug log.
- Automations: triggers on **Recording** fire earlier, and also fire when a recording ends while the TV does not answer.
- Config entry data and options: unchanged. No new dependencies.
- Docs: README, sections "Sensors" and "Binary sensors".
