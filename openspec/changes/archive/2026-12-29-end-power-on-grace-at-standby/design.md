# Design

## Context

See proposal.md for the motivation. When the TV does not answer `GetCurrentStatus`, the poll in `coordinator.py` checks two time limits before it reports the TV as off:

1. Less than `POWER_ON_GRACE` (60 s) since `_power_on_at`: the TV is starting and is reported on.
2. Less than `RECONNECT_GRACE` (45 s) since `_last_on_at`, and no power-off key accepted in that time: the last state is kept, and `_reachable` stays true, so Status stays `standby` if that was the last state.

Neither looks at whether the TV has reported standby since. Only a power-off key from Home Assistant ends the first one (`_show_switched_off`).

From the debug log in issue #41, on a Loewe Connect 32: on 2 to 14 s after the power-on key, standby at 25 s, HTTP 500 at 36 s, silent at 55 s and 74 s.

## Goals / Non-Goals

**Goals:**
- What the TV has reported outranks what its silence might mean.

**Non-Goals:**
- Recognising a switch-off that no poll has seen.

## Decisions

### 1. Standby ends the power-on limit only if the TV was on since the key
When a poll finds the TV not on and `_last_on_at` is later than `_power_on_at`, `_power_on_at` goes back to minus infinity ("never"). The TV has then finished starting, so its silence no longer means that it is starting.

Rejected:
- *Ending it whenever the previous answered poll found the TV on* (`_was_on`), as issue #41 suggests: `_was_on` is only updated by polls, not by a power-off key. After off and on again from Home Assistant within one poll interval it is still true, so the first standby after the power-on key would end the limit although the TV is about to start. Tried out: the media player then shows `off` while the TV starts.
- *Resetting `_was_on` with the power-off key as well*: it also decides whether the timers are read again with the first standby poll after a power-off (`recording-timers`), and that second attempt would be lost.
- *Ending it with any standby*: the TV can still report standby right after the key.
- *Ending it as soon as the TV has reported on*: the TV can report on and then drop off the network while it starts; that is what the limit is for.

### 2. Standby ends the limit for network drops
The same poll sets `_last_on_at` to minus infinity, after the comparison in decision 1. That limit exists so that a TV that is on survives a short drop; once the TV has said standby there is no "on" left to keep. An unanswered poll then takes the normal path: `off`, and Status `unreachable`.

The end of a recording is not affected: it depends on `_answered_at`, not on `_last_on_at`.

Rejected:
- *Leaving this out*: the media player would be right, but Status would stay `standby` for up to 45 s, against its spec.
- *Setting `_reachable` to false where the last state is kept*: Status is not looked at while the TV is on, but the log line for a TV that does not respond would come with every short drop, or need a condition of its own.

## Risks / Trade-offs

- [The TV is switched off and on again from Home Assistant within a few seconds, and still reports on for a moment after the second key, then standby, then starts] → shown as off until it answers. Rare, and right again with the next answered poll.
- [A TV that reports standby for a moment while it starts, after it has reported on] → shown as off until it answers. Not seen in the logs so far.
- [Status changes to `unreachable` with a single unanswered poll after standby] → this is what the spec says and what already happens once the TV has been off for 45 s.

## Results of the manual checks

On a Loewe Connect 32 on 2026-12-29 from 13:34 to 13:41, from the debug log and the entities' states:

| Check | Result |
| --- | --- |
| Switched on from Home Assistant out of deep standby | Wake-on-LAN at 13:34:38, standby at 13:35:24, key sent, on at 13:35:27; on in every poll until the switch-off 23 s later. The TV did not drop off the network while it started |
| Switched off from Home Assistant and on again 5 s later | off at 13:35:51, standby and second key at 13:35:56, on at 13:35:59 and in the next poll at 13:36:13; switched off again at 13:36:15 |
| Switched on from Home Assistant, off with its own remote | key at 13:38:16, on at 13:38:19, standby at 13:38:30: media player and remote off, Status `standby`. No valid answer from 13:38:41 on, 25 s after the key: Status `unreachable`, and the media player and the remote stayed off for the following two minutes |

- In the third check the polls that ended at 13:38:41 and 13:39:00 fell into the 60 s after the key. Before this change they would have shown the TV as on again.
- In the second check no poll found the TV in standby after the second key; the TV reported on 3 s later. The case behind decision 1 is therefore covered by the automated test only.
