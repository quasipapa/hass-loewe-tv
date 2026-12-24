# Proposal

## Why

After the TV is switched off from Home Assistant, the media player reports `off` at once, but the channel selects, **Current Programme** and **Current Service** can show the last channel for up to about 45 seconds more (issue #30). Automations that read them right after switching off get the old value, and the `channel-selects` spec, which asks for an unknown state while the TV is off, is not met.

## What Changes

- **Everything changes to off together.** Once the TV has accepted the power-off key, the media player and the remote are `off`, the channel selects and Current Programme are unknown, and Current Service no longer names the channel. None of them waits for the next poll.
- **The same for every way to send the power-off key:** `media_player.turn_off`, `remote.turn_off`, and `remote.send_command` with `power_off`. Until now, only the media player's action showed `off` at once.
- **The TV stays off when it stops answering.** After a power-off, a TV that no longer answers is no longer taken for one that briefly lost its network connection. This also holds when it was switched on less than a minute before.
- **A poll that is running while the TV is switched off** no longer brings the channel back.
- **Unchanged:** a TV that drops off the network for a moment while it is on keeps its state, channel and programme.

Out of scope:

- Switching off in other ways: the TV's own remote, a sleep timer, or the `power` key, which toggles. Home Assistant does not know then that the TV was meant to go off, so the last state can still stay for up to about 45 seconds.
- Reporting that the power-off key did not reach the TV (#35). The state then stays as it is, as before.
- Which input Current Service and the media player's source name while the TV is off (for example "TV").

## Capabilities

### New Capabilities
- `power-off`: switching the TV off from Home Assistant: what the entities show from then on, and how a switched-off TV is told apart from one that briefly lost its network connection.

### Modified Capabilities

None. `channel-selects` already says that a select is unknown while the TV is off; this change makes that true right after a power-off. `power-on` stays as it is.

## Impact

- Code: `coordinator.py` (power-off, polling, programme data), `media_player.py` and `remote.py` (turn-off actions).
- Automations: a trigger on a channel select or on Current Programme fires at the power-off instead of up to 45 seconds later.
- TV traffic: one poll less per `remote.turn_off`, which no longer polls right after the key.
- Config entry data and options: unchanged. No new dependencies.
- Docs: README, sections "Remote" and "Choosing channels from a list".
