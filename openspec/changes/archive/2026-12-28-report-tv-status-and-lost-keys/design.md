# Design

## Context

See proposal.md for the motivation; requirements are in `specs/tv-status/spec.md` and `specs/remote-keys/spec.md`.

- The coordinator already knows whether the TV answered the last poll (`reachable`) and has a background task that waits up to 90 s for the TV after a turn-on. After the power-on key, or a channel chosen in standby, a second task polls every 3 s for about 30 s until the TV reports on. Neither is visible to entities.
- For 60 s after the power-on key, a TV that does not answer is reported on, because it is booting.
- The tested Loewe Connect 32 stops answering 10 to 20 s after it was switched off, and can answer again for a while later. `unreachable` is therefore a normal state while it is off, and cannot be told apart from a TV without power.
- Every key goes through one coordinator method, which returns `False` when the TV does not answer. The recording controls turn that into an error, the buttons into a log warning; all other callers ignore it.
- `_safe_request` renews the session when a `Get*` request is answered without content. Commands are left out, because some answer without content on success.

**What the TV answers.** From debug logs of the Loewe Connect 32 (2026-12-13 and 2026-12-24):

| Request | Session | Answer |
| --- | --- | --- |
| `InjectRCKey`, 29 answers | valid | `fcid` and `ClientId`, never empty |
| `GetCurrentStatus` | expired, after the TV was switched on | nothing inside the response element |
| `InjectRCKey`, `GetCurrentStatus` | client ID made up (2026-12-28) | nothing inside the response element |
| `GetCurrentEvent`, `GetNextEvent` | valid, no programme data | also nothing inside the response element |

No answer to a key with an expired session is in the logs. That it is the same as with a made-up client ID is an assumption, supported by `GetCurrentStatus` answering both alike; the Remote API 1.0.47 does not describe expired sessions. It does say that the delivery of a key cannot be confirmed (9.4.1).

## Goals / Non-Goals

**Goals:**
- A key is never pressed twice, on models that answer keys without content either.
- The status sensor never contradicts the media player.

**Non-Goals:**
- Telling deep standby from a TV without power or network.
- Making `unreachable` faster than the existing 45 s for a TV that vanishes while on.

## Decisions

### 1. A sensor of its own
An enum sensor `Status`, unique ID `<entry id>_status`, name and states from the translations, enabled by default, without an entity category so that it can be used on dashboards. Decided by the maintainer.

Rejected:
- *An attribute on the media player*: no new entity, but awkward as a trigger and in the history, and not usable as a tile.
- *A new media player state* (e.g. `standby` or `buffering`): breaks the `power-on` spec and Home Assistant's power toggle, which treats everything but `off` as on.
- *Binary sensors "Reachable" and "Starting"*: two entities whose combinations have to be interpreted.

### 2. The status is derived, not stored
The coordinator computes it from what it has, in this order:

1. no data yet: unknown
2. not off (`is_off`): `on`
3. a start is running: `starting`
4. the TV answered the last poll: `standby`
5. the last start failed: `start_failed`
6. otherwise: `unreachable`

As the first test is the one the media player uses, the two cannot disagree, including during the boot grace and short network drops. The effects of #41 show in both.

`start_failed` therefore always implies that the TV cannot be reached.

### 3. When a start begins and ends
A start begins with the turn-on action, before it returns, or with a channel accepted in standby. It ends when the TV is shown as on, when the 90 s are over (failed), when the follow-up polls end, or when the TV is switched off from Home Assistant. If two starts overlap, only the end of the newer one counts. Begin and end tell the entities at once, since there may be no poll for 10 s.

The failure is forgotten when the TV answers a poll, at the next start, and at a turn-off.

A TV that accepts the key and stays in standby ends as `standby`, not `start_failed`: that is what it reports, and the issue asks for the case in which it does not answer.

Rejected: *clearing `start_failed` after a fixed time*: a card can hide it itself, and an automation triggers on the change.

### 4. Which actions fail
All that send a key, except turning off. Decided by the maintainer. A script that switches everything off would otherwise stop at a TV that is off already. The key `power_off` in `remote.send_command` is a key like any other and does fail.

The key method keeps returning a bool for the internal callers (power on/off, recording controls). A second method on the coordinator sends a key and raises a translated `HomeAssistantError` (`key_not_accepted`, with the key's name); remote, buttons, channel actions and the amplifier keys use it. The error says that the TV did not accept the key and may be off or unreachable; it does not claim that the key had no effect, because an answer can get lost.

`loewe.channel_up` / `channel_down` for several TVs press the key on every one of them and then report the first error.

Rejected:
- *Only `remote.send_command`*: a dashboard button would still fail silently.
- *Only while the TV is on*: keys sent to a TV that is not awake yet stay lost without a trace.
- *An option to turn the errors off*: `continue_on_error` exists.

### 5. Always try the key
The channel selects refuse at once when the last poll was not answered. Keys are sent anyway: that information can be 10 s old, and a TV that has just woken up would reject keys it could take. The price is a wait of up to 8 s for the request to time out. Stopping the sequence at the first failure keeps it to one such wait.

### 6. An empty answer is checked before the key is sent again
After an answer without content:

1. Ask `GetCurrentStatus` through the existing path, which renews an expired session.
2. No usable answer: the key was not accepted.
3. The session was renewed since the key was sent, here or by a poll in between: send the key again, once. Any answer counts as accepted.
4. The session was valid all along: the empty answer was a success.

The coordinator counts its session renewals to answer 3; the IDs do not serve, as the TV may give out the same ones again.

This does not depend on what an empty answer to a key means on a given model. `GetCurrentStatus` always has content in a valid session.

Rejected:
- *Renew and send again after every empty answer*: right for the tested TV, but would press every key twice on a model that answers keys without content.
- *Take any answer without a `ClientId` for a failure*: every key would fail on such a model.
- *Check the session before each key*: one more request per key press.
- *The same for `ZapToMedia` and `SetVolume`*: not part of the issue, and the polls renew the session within 10 s.

### 7. The device's name comes from the device registry until the TV answers
Found when installing the change: the coordinator learns the TV's name only from its answer, and until then the device was called like the config entry, "Loewe TV (<address>)". Existing entities keep their IDs, but a new one takes its ID from that name, for everyone who updates while the TV is in deep standby. Home Assistant already stores the last name in the device registry, so that is used first. A name of the form "Loewe TV (…)" is ignored, because it is an entry title and its address may be out of date.

A device that already carries the entry's title gets its proper name with the next start or reload during which the TV answers, as before.

Rejected:
- *Storing the name in the config entry*: not there yet at the first start after the update, which is the start that matters.
- *A fixed entity ID for the sensor*: does not fit the user's other entities.

## Risks / Trade-offs

- [Existing scripts stop at a TV that is off] → intended. README with `continue_on_error` and a condition on the sensor; release notes; marked as breaking.
- [The TV may act on a key although the session has expired] → the key would take effect twice. Checked with a made-up client ID: the tested TV ignores such a key. Other models are not checked.
- [The TV may answer an unknown session as if it were valid] → the loss cannot be noticed, as before. The tested TV does not: its answer has no content.
- [Users take `unreachable` for a fault] → the README says that it is normal in deep standby.
- [Error messages in rapid succession when a dashboard button is pressed repeatedly] → accepted; it is the information asked for.

- [On a model that answers keys without content, a poll can renew a valid session, because it had no programme data, just while a key is on its way] → that key would be sent twice. No such model is known and the moment is short, so this is accepted.

## Migration Plan

The sensor appears after the update. After a rollback it stays as an unavailable entity that can be deleted. Nothing else is stored.

## Results of the manual checks

Loewe Connect 32 on WLAN, 2026-12-28, times from the debug log:

- **Key `info` with a made-up client ID, TV on**: the answer had no content, and the info bar did not appear. The TV ignores such a key, so sending it again after renewing the session cannot press it twice.
- **No power, switched on** (three times): `starting`, then `start_failed` after 90 s.
- **No power, key sent**: error naming the key after 3.1 s.
- **In standby and answering, key sent**: accepted after 0.4 s, no error.
- **Switched off**: `standby` when the TV had accepted the key, `unreachable` with the next poll 11 s later. About two minutes after the key the TV answered again, in standby and with an expired session.
- **Switched on from standby over WLAN**, three minutes after switching off: `starting` at once, power-on key after 30 s, `on` 46 s after the turn-on.
- **Network drop**: about 90 s after the power-on key the TV was off the network for about a minute while it was on. After 45 s the media player went to `off` and the sensor to `unreachable`, until the TV answered again. This is the existing behaviour for drops longer than 45 s.
- **Turned off while asleep**: `media_player.turn_off` while the sensor was `unreachable` ended without an error after 10 s, and the TV stayed off.
- **Switched on while the TV did not answer**, two and a half minutes after switching off: the TV answered 62 s after the turn-on, and the sensor was `on` after 66 s. A longer standby, such as the hour that was planned, was not tried.
- **Switched on while the TV had lost its WLAN login** (three times): `start_failed` after 90 s each time, and the TV was indeed off. It had to be connected to the WLAN again in its own menu.
- **Polling does not keep the TV awake for good**: after the tests without power it answered in standby for 24 minutes, then stopped although it was polled all the time.
