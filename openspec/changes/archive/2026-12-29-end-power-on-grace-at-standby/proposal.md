# Proposal

## Why

When the TV is switched on from Home Assistant and, within a minute, off with its own remote, the media player and the remote go to `off`, back to `on` for up to a minute, and then to `off` for good (issue #41). Automations triggered by the TV switching on or off fire once too often.

In the same situation, and whenever the TV reports standby shortly after it was on, the **Status** sensor stays `standby` for up to about 45 seconds after the TV has stopped answering. The spec `tv-status` asks for `unreachable` with the next poll.

## What Changes

- **A TV that has been on and then reports standby stays off** in Home Assistant when it stops answering, also in the first minute after a power-on from Home Assistant. This applies to the media player, the remote and Status.
- **Status changes to `unreachable`** with the first unanswered poll after the TV has reported standby, however recently it was on.
- Unchanged: a TV that still reports standby after the power-on key and then stops answering is shown as on while it starts.

Out of scope:

- A TV that is switched off with its own remote and stops answering before a poll has found it in standby. It cannot be told from one that is starting or has lost its network, and is shown as on until the existing time limits have passed.
- The length of these limits (60 s after a power-on, 45 s after the TV was last seen on) and the poll interval of 10 seconds.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `power-off`: new requirement for a TV that reports standby without having been switched off from Home Assistant, and then stops answering.
- `tv-status`: the requirement that tells standby and unreachable apart gets a scenario for a TV that was on shortly before.

## Impact

- Code: the poll in `coordinator.py`. The entities stay as they are.
- Automations: no more extra "switched on" and "switched off" in this situation. Triggers on Status `unreachable` fire up to about 45 seconds earlier after a switch-off with the TV's own remote.
- TV traffic, config entry data, options and dependencies: unchanged.
- Docs: README, section "Switching off".
