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
The coordinator notes when the TV last answered a poll. With an unanswered poll `RECONNECT_GRACE` (45 s) or more after that, it clears the recording bit of every timer in its list. Both entities then follow without a change of their own.

An unanswered poll also marks the list as never read, so the first poll that the TV answers reads it, whatever the interval.

While the TV answers, its list alone counts: that it can be reached does not mean that it records, and it may record a margin after the planned end.

Rejected:
- *Recording off at the planned end while the TV does not answer*, as issue #46 suggests: a recording that was stopped early on the TV would stay on until then.
- *Both rules together*: once 45 s without an answer end a recording, the planned end adds nothing.
- *Recording off as soon as the Status sensor is `unreachable`*: in standby one unanswered poll is enough for that, and an automation that cuts the power after a recording could break off a running one.
- *Recording unknown while the TV does not answer*: the TV is silent for most of the day, and an automation that waits for "off" would never run.

### 4. Timers whose end has passed leave the list of a silent TV
The manual check in the night to 2026-12-29 showed that the first version of this change, which kept every timer, was wrong: the TV reported a finished recording in every list until it stopped answering, so Scheduled Recordings went on counting it (see "Results of the manual checks so far"). When the TV answered again, the timer was gone from its list.

The step of decision 3 therefore also drops every timer whose planned end has passed. It runs with every unanswered poll, so a timer that ends later in the silence is dropped as well. A recording stopped early in the last seconds before the silence stays until its planned end.

Only the end counts, not whether the TV had reported the timer as recording or whether it repeats: an entry with an end in the past is over either way. A repeating timer is missing until the TV reports it again, at the latest when it wakes up for the next recording: in the manual check it answered again about 16 minutes before the start.

Rejected:
- *Dropping only one-off timers*: a repeating timer would stay in the list with a date in the past.
- *Working out the next date of a repeating timer*: the TV decides that, and for `series` it cannot be worked out here.
- *Dropping them while the TV answers too*: the TV records for some minutes after the planned end, and its list says so.

### 5. "Never" is minus infinity
`time.monotonic()` counts from the start of the computer on Linux, so 0.0 is not "long ago" on one that has just started. `_timers_checked_at` starts at `float("-inf")`, as `_power_on_at` and `_power_off_at` already do.

Issue #39 asks to check the other times that start at 0.0:

| Attribute | Finding |
| --- | --- |
| `_last_on_at` | Affected: in the computer's first 45 s, a TV that has never been on counts as recently on, and the last state is kept. Changed too. |
| `_av_names_checked_at` | Not affected: set at the first power-on before it is compared. |
| `_av_names_refreshed_at` | Not affected: only compared for the input it was set for. |
| `_event_expires`, `_channel_changed_at`, `_timers_due_at` | Not affected: wall-clock time. |

## Risks / Trade-offs

- [Decision 3 rests on a few recordings on one TV model] → the manual checks covered a longer recording in standby and one that started in deep standby. If a TV falls silent while it records, decision 3 has to be revised.
- [The TV loses its network for more than 45 s during a recording] → Recording goes off although the TV records, and on again with the first poll it answers. An automation that cuts the TV's power after a recording should wait some minutes; the README says so.
- [The TV may not answer the timer list right after the power-off key] → the next standby poll tries again, and otherwise decision 3 applies. It did answer both times so far, while it was recording.
- [A repeating timer is not counted between its recording and the next time the TV answers] → accepted, see decision 4. The TV may also report the next date before it stops answering; not measured.
- [In the 60 s after a power-on, the last data is returned unchanged] → a recording that ends in that time goes off up to a minute late.
- [A TV without a recorder is asked every minute instead of every 5] → one short request, answered without a timer list, as today.

## Results of the manual checks so far

On a Loewe Connect 32 (software 5.4.6.0) with the first version of this change, in the night to 2026-12-29, from the debug log:

| Check | Result |
| --- | --- |
| Recording started on the TV | Recording on with the next regular read, no more than 68 s after the start |
| Timer list right after the power-off key | answered 0.3 s and 0.2 s after the key was accepted; the TV was recording both times |
| Recording that runs to its end in standby (planned end 01:05) | reported as recording in the list of 01:08:42; status answered, timer list HTTP 500 at 01:09:52; silent after that; Recording off at 01:10:49 |
| Recording that starts in deep standby (planned 09:00 to 09:05) | the TV answered from 08:43:34 on; reported as recording from the list of 08:59:21 on; last answer at 09:09:48; Recording off at 09:10:45 |

- The TV reported the second recording as running 38 s before its planned start, and both until it went silent, almost five minutes after the planned end. Recording shows that, and goes off about six minutes after the planned end.
- The TV never reported a list without the finished recording before it went silent. The first list after the silence, at 08:43:34, no longer had it. Decision 4 follows from this.
