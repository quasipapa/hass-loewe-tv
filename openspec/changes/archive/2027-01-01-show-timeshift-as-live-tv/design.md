# Design

## Context

See proposal.md for the reason. The integration takes `Mode` = `drplus` in `GetCurrentPlayback` for a recording, and shows a pause only if it has sent it through the media player. `GetCurrentStatus`, which every poll reads first, has two more fields that are parsed but not used: `HdrPlayerState` and `HdrSpeed`.

Observed on a Loewe Connect 32 (2026-12-30 and 2026-12-31, debug log):

| Situation | `Mode` | `Locator` | `HdrPlayerState` | `HdrSpeed` |
| --- | --- | --- | --- | --- |
| Live TV, HDMI input | `tv` | channel or input | `idle` | `play` |
| Live TV paused | `drplus` | absent | `timeshift_playback` | `pause` |
| Watched with a delay | `drplus` | absent | `timeshift_playback` | `play` |
| Finished recording | `drplus` | `[DR+ URI]` | `playback` | `play` |
| Finished recording paused | `drplus` | `[DR+ URI]` | `playback` | `pause` |
| Recording still being made | `drplus` | absent | `timeshift_playback` | `play` |

The recordings were started in the TV's own menus, once with the keys of the card and once with the TV's remote, with the same result. A recording started from the media browser reports the same as the finished recording above.

Also observed:

- The play key on live TV starts timeshift too.
- `timeshift_playback` means, in Loewe's API description, "playback active of a file, which is currently recording". That is timeshift, and also a recording that is watched while it is still being made: the TV reports exactly the same for both.
- A short press of rewind or fast forward, as the card sends it, makes the picture jump; the polls after it read `HdrSpeed` = `play`. How far it jumps is described in decision 11. Fast forward held for one second (`hold_secs: 1`) winds until another key is pressed, and the TV then reports `forw_fast_medium`, or `forw_fast_max` when it winds faster. A jump can therefore not be seen in the TV's answers, but winding can, if a poll falls into it. The polls during the test with the TV's own remote read `play` throughout.
- The play key about 18 s after a recording was stopped played this recording again (`playback`), not timeshift, and from where it had been stopped.
- A second pause key about 8 s after the first left the TV playing.
- After the stop key the TV was back on live TV with the next poll.
- The TV reported a pause at the latest 3.3 s after the key.

## Goals / Non-Goals

**Goals:**
- One place decides between live TV, timeshift and recording; all entities and the card follow it.
- A TV that does not send the two fields behaves as before.

**Non-Goals:**
- Estimating the position after winding (rewind or fast forward held). `HdrSpeed` only gives names for the speeds, and a poll every 10 s misses when they change.
- A position to the second. Minutes are enough for the note and the bar.

## Decisions

### 1. Timeshift = `drplus` and `timeshift_playback`, unless it began like a recording; every other `drplus` is a recording
The coordinator gets one property for each of the two, and everything that compares `playback_mode` with `drplus` today uses them. A finished recording is recognised without relying on the value `playback`, so that TVs without the field behave as before.

The two fields come from two requests, one after the other. If timeshift starts in between, the poll reads `idle` and then `drplus`, and "Recording" would show until the next poll. In exactly this combination the coordinator asks for `GetCurrentStatus` once more. If timeshift ends in between, `Mode` is `tv` already, and `Mode` decides.

A recording that is still being made reports exactly the same as timeshift (see the table). It is told apart by how it began:
- Started from Home Assistant: the coordinator remembers which recording it started until `Mode` is no longer `drplus`. As long as it does, this is a recording.
- Started on the TV: timeshift begins with the pause or play key, a recording from the TV's list does not. The coordinator decides once, in the first poll that reads `drplus` with `timeshift_playback`. It is a recording if all of this is true, else it is timeshift:
  - `HdrSpeed` is not `pause`.
  - Home Assistant has not sent a pause or play key since the poll before, neither through the media player nor through the remote.
  - One of the TV's timers is recording now. The timers are read again for this, because the last reading can be a minute old.

The decision holds until `Mode` is no longer `drplus`, also when the recording is paused later. If exactly one timer is recording, its title and channel are shown, else "Recording" without a channel. The same rule applies if Home Assistant is started in the middle.

Rejected:
- *`drplus` without a `Locator` as the only sign of timeshift*: known from one TV only, while `HdrPlayerState` is documented.
- *Remembering that a pause key was sent, as the only sign of timeshift*: misses the TV's own remote.
- *Comparing the recording's channel with the channel watched*: they are often the same, as when the programme on the screen is being recorded.
- *Deciding in the card*: other cards, the selects and automations would go on showing "Recording".

### 2. Keep the channel; the programme by the time of broadcast
During timeshift a poll leaves the current channel alone. The selects, Current Programme and Current Service take their values from the coordinator and need no change.

The channel is only kept from the last poll or from a channel chosen in Home Assistant since. If there is none, the media player shows "TV". The last channel watched before an input is not used, because it may be the wrong one. If the channel is changed on the TV and paused within one poll interval (10 s), the previous channel stays until timeshift ends. This cannot be told apart from an ordinary pause.

The programme is the one that was on air at the *time of broadcast* of the picture on the screen (decision 8). The TV's own answers for now and next are not asked for, as they are about live TV. The first change uses the next programme, which is already known. For everything after that the coordinator takes the channel's guide when timeshift begins and keeps this copy until it ends: it covers about a week, while the TV may drop programmes that are over, just when a long delay needs them.

Back on live TV, a programme that is over is read anew, as in any poll.

Rejected:
- *Keeping the programme of the moment of the pause*: wrong for the whole rest of the evening if live TV was paused only once for five minutes.
- *The programme on air*: the user is not watching it yet.

### 3. `paused` from `HdrSpeed`, with what Home Assistant sent as a bridge
A poll sets the pause from `HdrSpeed`: `pause` and slow motion (`forw_slow…`, `back_slow…`) are paused, any other value is not. If the field is missing, the value stays as it is. The media player's play and pause go on setting it at once.

A poll that began before the key was sent must not set it back. The coordinator notes the time of the key and ignores `HdrSpeed` from an older poll, as it does for a power-off during a poll.

The TV's pause key toggles, but Home Assistant's pause action does not mean "toggle". While the media player is `paused`, pause sends nothing.

### 4. Playback controls also during timeshift, not on live TV
A media player that is `paused` without a play control would be a dead end. Offering pause on live TV as well would be a new feature that changes every media player card. It can follow separately.

### 5. Attribute `timeshift` instead of another state or content type
The states of a media player are fixed, and `playing` is right for a delayed programme. A content type of its own would make other cards treat the channel as something unknown. The attribute is present on every TV channel, so that a trigger from `false` to `true` works.

`timeshift_delay` is in whole minutes, so that a pause writes one new state per minute to the database, not one per poll.

### 6. The card
- Title, bar, note, description: all in the programme element. During timeshift the playback keys stand elsewhere, and a line that appears below them would push the keys under it away. In the programme element the shortened description gives way to the note, so the height of the element stays the same and the card stays within its 640 px on a phone.
- The bar is there on live TV too. It is the same bar with the same meaning in all three cases, and it does not appear only when pause is pressed.
- The bar is computed from the media player's standard attributes `media_duration`, `media_position` and `media_position_updated_at`, the part for live TV from `timeshift_delay` on top. The card moves it on by itself every few seconds while playing or, for the live part, during timeshift.
- For screen readers the bar is a `progressbar` with a text in minutes. The two parts differ in brightness, not only in colour.
- The note is text with an icon.
- `_recording` already reads the content type. With decision 2 it is false during timeshift, so the keys stay where they are and are sent with `remote.send_command`.
- The stop key keeps its icon, like the key on the TV's remote. Only its name changes.
- After a playback key the card calls `homeassistant.update_entity` with the same delay as after the volume keys. Several keys in a row lead to one update. The coordinator allows one requested update at once and the next after 10 s, so after a second key within 10 s the note can be late by one poll; pause and play through the media player show at once.

Rejected: *a refresh in the integration after every recorder key*: costs a poll for every step of rewinding in scripts, too.

### 7. Recording during timeshift
"Current" and "next" are taken from the guide while in timeshift, because the programme shown can be over. The guide is already the source when the TV's own answer is empty.

### 8. One clock for the time of broadcast
The coordinator keeps the *time of broadcast* of the picture on the screen instead of adding up pauses:

| Situation | Time of broadcast |
| --- | --- |
| Timeshift begins | the time of the key or poll with which it began |
| Paused | stands still |
| Playing | runs along with the clock, by the delay behind it |
| Jump (decision 11) | moves by the distance of the jump |
| Slow motion | stands still, as it hardly moves |
| Winding, or timeshift found after a start of Home Assistant | unknown until the TV is back on live TV |

Everything else follows from it: delay = now − time of broadcast, the programme (decision 2), and the position = time of broadcast − start of the programme. Position and `media_position_updated_at` only change when playback is paused or played on or the programme changes, as for live TV today.

A change of state is dated to the last playback key that Home Assistant sent since the poll before, else to the poll that saw it. So keys of the TV's own remote are off by one poll interval at most. Winding is recognised by a key that was held, or by a value of `HdrSpeed` other than `play`, `pause` and slow motion.

For a recording started from Home Assistant, the same clock counts from the position at which the TV begins to play, with the length from the recorder's archive. The archive also gives a `ResumePos`, "the current playback position in milliseconds from the beginning". The TV only updates it when the recording is stopped, and sends 0 for one that was never played. With one recording the TV began there at every start from Home Assistant, with another it began at 0 every time, whatever `ResumePos` said (2026-12-31 and 2027-01-01). Nothing in the archive tells the two apart. So the position is only known if `ResumePos` is 0.

`ResumePos` changes with every stop, so a list that was read before can be out of date. The archive is therefore read once right before the recording is started. This took about a second on a TV with 59 recordings. After 3 seconds without an answer the recording is started anyway, without duration and position. A recording that is still being made has no final length and therefore no position.

Rejected:
- *Reading the archive after the start*: `ResumePos` stays as it was while the recording plays, is paused or jumps.
- *Beginning at `ResumePos`*: it was wrong by several minutes for one of two recordings.
- *Asking for the archive in every poll to read `ResumePos`*: a list of all recordings every 10 s, and nothing for timeshift.
- *Asking the TV for the position*: no answer has one. The TV's interface lists player commands with a position (`PlayerSeekTo`), but Loewe's description says "not yet implemented" for them and for notifications, and they need an ID that only playback started with them has. The TV does not answer to UPnP.

### 9. The TV reports a change a moment late
The TV reported a pause up to 3.3 s after the key, and the card asks about a second after it. For 5 seconds after a change made from Home Assistant, an answer that still describes the time before is therefore not final:
- After a change of channel or the start of a recording, a poll that still finds the old state leaves everything as it is.
- A key counts as sent "since the poll before" also if it was sent up to 5 s before that poll.
- If the first poll after a pause or play key contradicts the key and the next one confirms it, the change is dated to the key.

In the manual checks the read after one second came too early for most pauses of live TV: 1.2 to 2.7 s after the key the TV reported `HdrSpeed` `pause`, but still `tv` and `idle`. Home Assistant allows a requested update only every 10 s, so the note appeared 12 to 15 s after the key. The coordinator therefore reads the state once more, 4 s after the last recorder key, with an update that does not wait for those 10 s. It does this for every recorder key from Home Assistant, so the media player's own controls and automations gain from it too. 4 s is more than the 3.3 s observed, and less than the 5 s above, so that the key is still remembered if the TV is later still.

Rejected: *taking `HdrSpeed` `pause` with `idle` for a pause*: right after a change of channel during a pause, the TV reported the same for the new channel, which was not paused.

If playback is stopped from Home Assistant and live TV is paused again before the next poll, this is a new timeshift with a delay of its own. Timeshift that is found more than 30 s after the last answer has no known beginning, and therefore no delay.

The archive names title and channel too. A recording started by an automation, without the media browser, gets them from there.

A recording has a position only once the TV reports `playback`, because the archive does not say whether a recording is still being made. If `ResumePos` is missing, the position is not known.

### 10. Room for bar and note in two and three columns
There the whole description is shown, so it cannot give way to the note. The note stands below the description, directly above the playback keys, and it and the bar keep their place while they are empty.

Rejected: *the note next to the bar in one line*: in three columns it would leave about 60 px for the bar.

### 11. Jumps are counted
Without this, one press of fast forward would hide the bar until the return to live TV, in the most usual case, skipping advertisements. The maintainer found that in the manual checks.

A short press of rewind or fast forward while the TV plays is a jump of a fixed distance. It was measured with a recording: started at 0, keys sent, stopped, `ResumePos` read.

- The first jump is 120 s, in either direction.
- After every third jump in the same direction the distance doubles: 3 × 120 s, 3 × 240 s, then 480 s.
- After a change of direction it halves, and the count begins again.
- After 8.4 s without a key it starts at 120 s again, after 6.5 s it does not. The limit is set to 7.5 s.

15 sequences of 1 to 11 keys came within 13 s of this rule; they are the test cases. One sequence did not fit: 8 keys one second apart moved the picture only as far as 6, while 8 keys 1.5 s apart fitted. The TV probably lost two of them; the bar is then wrong until the return to live TV. After a jump the picture cannot be before the beginning of timeshift or after live TV, nor outside the recording.

During a pause the same keys start slow motion. Held, they wind. Jumps with the TV's own remote are still not noticed.

Rejected: *hiding the bar after several jumps*: the rule holds for them too.

## Risks / Trade-offs

- [While the TV is recording, live TV is paused with the TV's own remote and played on before the next poll] → shown as the recording until the TV is back on live TV. Accepted by the maintainer: it needs a pause shorter than one poll interval during a recording.
- [A recording that is still being made is started from the TV's list with the play key of Home Assistant instead of OK] → shown as timeshift until the TV is back on live TV.
- [A jump with the TV's own remote, or winding that begins and ends between two polls, is not noticed, and delay and position are wrong by that much] → ends with the return to live TV; the README says that the delay is an estimate.
- [The jumps were measured with recordings on one model, not during timeshift] → accepted: not compared during timeshift before the archive; other models can differ, and the README calls the position an estimate.
- [After winding there is no bar, and the title can be outdated] → the note "Time-shifted" stays; the README explains it.
- [Programmes start later than the guide says] → the same as on live TV.
- [Automations use the source "Recording" or the content type `episode` for timeshift] → named as breaking in the release notes, with the attribute to use instead.
- [Other models may not send `HdrPlayerState`] → they behave as before.

## Not checked on a real TV

The maintainer accepted the change on 2027-01-01 without these checks; the tests cover them only against a simulated TV:

- the note "Paused" about 5 s after a pause from the card (decision 9);
- jumps and winding during timeshift (decision 11);
- the change of title when the delayed picture passes the end of a programme;
- a recording started from Home Assistant, never played before or stopped half-way;
- a recording that is still being made.
