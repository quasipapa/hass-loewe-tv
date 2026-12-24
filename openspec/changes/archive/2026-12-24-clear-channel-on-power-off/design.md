# Design

## Context

What the entities show comes from two places in the coordinator: the published data (`data["device"]["ha_state"]`, `channel`, `event`, …) and attributes such as `current_channel`, which the selects and Current Service read directly. `media_player.async_turn_off` changes only `ha_state` in the published data; `remote.async_turn_off` changes nothing and asks for a refresh.

`_async_update_data` handles a poll without an answer in this order: within `POWER_ON_GRACE` (60 s) of a power-on the TV is reported on; within `RECONNECT_GRACE` (45 s) of the last poll that found it on, the last data is returned unchanged; otherwise `_clear_now_playing()` runs and the TV is reported off. The second step is what keeps the channel after a power-off.

What a Loewe Connect 32 on WLAN does after the power-off key, from debug logs of 2026-12-13 (two presses that were accepted, 1.6.x):

| Time after the key | What |
| --- | --- |
| 0.4 s | key answered |
| 10 to 11 s | first poll: HTTP 500, "returned no envelope" |
| from 20 s | no answer (timeout) |

It never reported standby in between. The next poll came about 10 s after the key, so what the TV answers in the first seconds is not known.

A poll takes 1 to 4 seconds and consists of several requests. The SOAP client sends one request at a time, but a key can get in between two requests of a poll.

## Goals / Non-Goals

**Goals:**
- One place decides what "switched off from Home Assistant" means, whichever entity sent the key.
- The existing protection against short network drops stays as it is for a TV that is on.

**Non-Goals:**
- Guessing whether a TV that stopped answering was switched off some other way.
- Speeding up polling after a power-off.

## Decisions

### 1. The coordinator publishes the off state when the power-off key was accepted
`async_inject_rc_key` recognises the power-off key (code 25 in the alphabet `l2700`) and, after an answer from the TV, runs one method that

1. notes the time of the power-off and ends `POWER_ON_GRACE`,
2. clears the now-playing attributes with `_clear_now_playing()`,
3. publishes a copy of the data with `ha_state` off, no channel, programme, artwork or sound output, and everything else as it was (timers, volume, mute).

`async_set_updated_data` in step 3 updates all entities in one go and schedules the next poll 10 s later. `media_player.async_turn_off` no longer publishes a state of its own.

Rejected:
- *Clearing in `async_power_off` only*: `remote.send_command` with `power_off` goes straight to `async_inject_rc_key` and would keep the old behaviour.
- *Clearing in the two entities' turn-off methods*: the same logic twice, and the grace period belongs to the coordinator anyway.
- *Making the selects and sensors check `is_off`*: hides the channel but leaves it in the data, and in the entities' attributes; every new entity would have to repeat the check.
- *Treating the `power` key the same way*: it toggles, so its effect depends on a state Home Assistant may have wrong.

### 2. No reconnect grace for 45 s after a power-off
The grace period applies only if no power-off key was accepted in the last `RECONNECT_GRACE` seconds. Every poll that found the TV on before the power-off is out of the grace period by then, so no further state has to be reset.

Rejected:
- *Resetting `_last_on_at` at the power-off*: a poll that still finds the TV on shortly after the key sets it again, and the 45 s start over.
- *A flag that is cleared once the TV reports on*: has the same gap.
- *Taking the HTTP 500 "returned no envelope" as the sign that the TV is switching off*: it would also cover the TV's own remote, and the logs show it at each of the three times the TV went off. But that is one TV model, and it is not known whether the TV also answers like this while it is on or starting. Worth an issue of its own.

### 3. A poll that started before the power-off is discarded
After its last request, or if it fails, a poll compares its start time with the time of the power-off. If the power-off came later, the poll clears the now-playing attributes again and returns the published off data.

A poll that started after the key counts: if the TV says it is on, it is shown as on.

Rejected:
- *Ignoring "on" for some seconds after the key*: hides that the TV was switched on again or did not react, and there is no measurement for a suitable length. With decision 4, no poll normally runs in those seconds.
- *Cancelling the running poll*: Home Assistant's coordinator marks a cancelled update as failed, which makes the entities unavailable.

### 4. `remote.turn_off` no longer polls right after the key
The refresh would run less than a second after the key, when the TV may still say that it is on, and undo the off state. The regular poll 10 s later is what the media player has always relied on.

For the same reason, the polls that follow a power-on (every 3 s, up to 30 s) end when the TV is switched off.

Rejected: *keeping the refresh when the key was not accepted*: a TV that did not answer the key rarely answers a poll right after it, and the media player does not do it either.

### 5. Reading the programme copes with a cleared channel
`_async_update_events` waits for the TV several times and uses `self.current_channel` in between. If the power-off clears it meanwhile, the method fails with a `TypeError`, and the coordinator marks all entities unavailable. It therefore keeps the channel it started with, and drops its result when that is no longer the current one. The follow-up after a channel change, which publishes the programme on its own, then has nothing to publish.

If the channel changed because another one was chosen, the programme known so far belongs to the channel before and is forgotten as well, so that a running poll does not publish the new channel with it.

This situation could arise before, when a poll found the TV unreachable while the follow-up was running; the power-off just makes it likely.

## Risks / Trade-offs

- [The TV answers the key but stays on, for example with an expired session, whose empty answer counts as accepted] → the entities show off until the next poll about 10 s later, then on again. The media player's state already behaves like this today; recognising such answers is part of #35.
- [The TV is switched off from Home Assistant, switched on again with its own remote, and then loses the network, all within 45 s] → it is shown as off until it answers again. Rare, and it corrects itself.
- [A user action such as a volume key triggers a poll in the first seconds after the power-off, and the TV still says it is on] → the entities show on until the next poll, at most about 20 s if that one has to run into a timeout. The manual checks record what the TV answers in these seconds.
- [Tests set `RECONNECT_GRACE` to 0 by default, which hides this bug] → the tests for this change set it to 45.

## Result of the manual checks

The maintainer ran the manual checks on a Loewe Connect 32 with Home Assistant 2026.12.3 on 2026-12-24 and reported that everything works. The debug log of the session adds:

| Switched off with | Answer to `GetCurrentStatus` |
| --- | --- |
| Home Assistant, four times (11 to 47 s after a power-on) | once standby (`idle`) after 10 s; three times HTTP 500 "returned no envelope" after 11 s |
| the TV's own remote | standby, then HTTP 500 in the poll 11 s later |

- The TV can report standby before it stops answering, unlike in the logs of 2026-12-13 above.
- The HTTP 500 also comes after the TV's own remote, as decision 2 suspected.
- What the TV answers in the first seconds after the key is still not known: the log has no poll in that time.
- Switched off with its own remote less than 25 s after a power-on from Home Assistant, the TV reported standby and was then shown as on again for 38 s, because `POWER_ON_GRACE` was still running. This change does not cover the TV's own remote; ending the grace period once the TV has reported on and then standby would be a change of its own.
