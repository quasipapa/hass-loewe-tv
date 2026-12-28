# Design

## Context

See proposal.md for the motivation. The coordinator polls the TV every 10 s. Within a poll that the TV answers, `GetTimerList` is read when

- `TIMERS_POLL_INTERVAL` (300 s, `time.monotonic`) has passed since `_timers_checked_at`, or
- 30 s have passed since the start or end of a known timer (`_timers_due_at`, wall-clock time).

`loewe.record` reads the list as well. The result is in `self.timers` and is published as `data["timers"]`, from which both entities take the TV's "recording" bit of each timer. If there is no answer, the list stays as it was.

Observed on a Loewe Connect 32 (software 5.4.6.0), in the debug logs behind issue #46 and the archived `clear-channel-on-power-off`:

- Reading the timer list took about 0.1 s.
- After a power-off without a recording, the TV answers the key in 0.4 s, sometimes reports standby in the poll about 10 s later, more often answers it with HTTP 500, and is silent from about 20 s on.
- Switched off with its own remote, it reported standby in one poll and HTTP 500 in the next.
- Switched off while recording, it reported standby and answered every one of the 14 polls in the 2.5 minutes until it was switched on again. Switched off five minutes later, after the recording had been stopped on the TV, it no longer answered after 11 s.

## Goals / Non-Goals

**Goals:**
- One place decides whether a recording still counts, so that the two entities cannot disagree.

**Non-Goals:**
- Telling a TV that lost its network during a recording from one that has finished.

## Decisions

### 1. Read the timers every 60 s
`TIMERS_POLL_INTERVAL` becomes 60. The extra read after a known start or end stays: it finds the change 30 to 40 s after the edge, not up to 70 s.

A timer that the TV calls "Recording" gets its title from the guide, which is cached for 10 minutes, so the shorter interval does not cause a guide request each minute unless the guide cannot be read.

Rejected:
- *Every poll (10 s)*: six times the requests for something that changes a few times a week.
- *Only read more often while a recording is running*: does not help with a recording that starts on the TV, which is the case first reported.

### 2. Read the timers at a switch-off
- **From Home Assistant:** `_show_switched_off` starts a background task of the config entry that reads the timers and then updates only `timers` in the published data, without moving the next poll. In the background, because the SOAP timeout is 8 s and the action must not wait for a TV that is going off.
- **In any other way** (own remote, `power` key, sleep timer): a poll that finds the TV off after the previous answer said on reads the timers regardless of the interval. After a switch-off from Home Assistant this is also a second attempt, if the TV reports standby.

Rejected:
- *Reading the timers before sending the power-off key*: the TV certainly answers then, but every power-off waits for it, up to 8 s if the network has a problem.
- *Leaving it to the next poll*: enough for Recording, because a TV that records goes on answering. But when a recording was stopped on the TV just before, the TV often answers that poll with HTTP 500, and Scheduled Recordings would keep a timer that is gone until the TV is on again.

### 3. No answer for 45 s ends a recording
The coordinator notes when the TV last answered a poll. With an unanswered poll `RECONNECT_GRACE` (45 s) or more after that, it clears the recording bit of every timer in its list. Both entities then follow without a change of their own, and the timers stay in the list, so the number does not change.

An unanswered poll also marks the list as never read, so the first poll that the TV answers reads it, whatever the interval.

While the TV answers, its list alone counts: that it can be reached does not mean that it records, and it may record a margin after the planned end.

Rejected:
- *Recording off at the planned end while the TV does not answer*, as issue #46 suggests: a recording that was stopped early on the TV would stay on until then.
- *Both rules together*: once 45 s without an answer end a recording, the planned end adds nothing.
- *Recording off as soon as the Status sensor is `unreachable`*: in standby one unanswered poll is enough for that, and an automation that cuts the power after a recording could break off a running one.
- *Recording unknown while the TV does not answer*: the TV is silent for most of the day, and an automation that waits for "off" would never run.

### 4. "Never" is minus infinity
`time.monotonic()` counts from the start of the computer on Linux, so 0.0 is not "long ago" on one that has just started. `_timers_checked_at` starts at `float("-inf")`, as `_power_on_at` and `_power_off_at` already do.

Issue #39 asks to check the other times that start at 0.0:

| Attribute | Finding |
| --- | --- |
| `_last_on_at` | Affected: in the computer's first 45 s, a TV that has never been on counts as recently on, and the last state is kept. Changed too. |
| `_av_names_checked_at` | Not affected: set at the first power-on before it is compared. |
| `_av_names_refreshed_at` | Not affected: only compared for the input it was set for. |
| `_event_expires`, `_channel_changed_at`, `_timers_due_at` | Not affected: wall-clock time. |

## Risks / Trade-offs

- [Decision 3 rests on one recording of a few minutes on one TV model] → the manual checks cover a longer recording in standby and one that starts in deep standby. If a TV falls silent while it records, decision 3 has to be revised.
- [The TV loses its network for more than 45 s during a recording] → Recording goes off although the TV records, and on again with the first poll it answers. An automation that cuts the TV's power after a recording should wait some minutes; the README says so.
- [The TV may not answer the timer list right after the power-off key; not measured yet] → the next standby poll tries again, and otherwise decision 3 applies. A manual check records what the TV answers.
- [In the 60 s after a power-on, the last data is returned unchanged] → a recording that ends in that time goes off up to a minute late.
- [A TV without a recorder is asked every minute instead of every 5] → one short request, answered without a timer list, as today.
