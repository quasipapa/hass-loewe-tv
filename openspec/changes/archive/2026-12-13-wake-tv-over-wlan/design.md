# Design

## Context

One MAC address serves two purposes today (see proposal.md - Why):

- `parsers.device_mac()` returns `MAC-Address-LAN`, else `MAC-Address`. The coordinator keeps it as `tv_mac` (refreshed at every poll while the TV answers), the config flow and `_async_update_tv_identity` store it once as `CONF_TV_MAC` and use `format_mac()` of it as the config entry's unique ID.
- `coordinator.async_power_on()` sends one magic packet to `tv_mac` (to 255.255.255.255:9), sleeps 1 s and injects the `power_on` key. It sets `_power_on_at` first, so for `POWER_ON_GRACE` (60 s) a TV that does not answer is reported on, and starts `_async_follow_up_power_on` (a refresh every 3 s, ten times).

Measured on the Loewe Connect 32 on WLAN (issue #6): in deep standby the TV answers ARP only; TCP to port 905 times out without a reset. 56 s after a magic packet to its WLAN MAC the Remote API answers and `GetCurrentStatus` reports standby; the power-on key then switches it on within about 10 s, without the TV leaving the network. A TV that is in standby but still answering (switched off shortly before, or on LAN) takes the key at once and then drops off the network for about 30 s while it starts, which is what `POWER_ON_GRACE` covers.

`LoeweSoapClient.request()` takes a `timeout` (8 s by default).

## Goals / Non-Goals

**Goals:**
- Waking works whether the TV is connected over LAN or WLAN, and after a Home Assistant restart while the TV sleeps.
- The power-on key is sent when the TV can take it, without blocking the Home Assistant action.
- No change to existing config entries' identity, and no config entry migration.

**Non-Goals:**
- Detecting whether *TV einschalten über LAN* is enabled on the TV (the API does not report it as far as known).
- Changing how the TV is reported while it starts after the key (`POWER_ON_GRACE`, `RECONNECT_GRACE` stay as they are).

## Decisions

### Separate the identity MAC from the wake MACs

`parsers.device_mac()` keeps returning `MAC-Address-LAN`, else `MAC-Address`, and stays the source of `CONF_TV_MAC` and the unique ID. A new `parsers.wake_macs(device)` returns the distinct, normalised addresses of `MAC-Address`, `MAC-Address-LAN` and `MAC-Address-WLAN`, in that order, skipping empty values. `MAC-Address-BT` is never included.

Alternatives considered:

- *Make `device_mac()` prefer `MAC-Address`, as first written in issue #6.* The unique ID would then follow the connection: an existing entry would switch to the WLAN MAC, and a TV moved between LAN and WLAN would get a different unique ID each time, so adding it again through the config flow would no longer be recognised as a duplicate. Rejected.
- *Send the magic packet only to `MAC-Address`.* It is the interface in use when it was read, but the stored value goes stale when the user moves the TV from WLAN to LAN while it sleeps. Packets to an interface that is not connected are simply not received, so sending to all network interfaces costs nothing. Rejected.

### Keep the wake MACs in the config entry

A new entry data key `CONF_TV_WAKE_MACS` (`"tv_wake_macs"`, a list of strings) is written by the config flow at setup and by the coordinator at a poll whose device data gives a different list (as it already stores a renewed session). The coordinator reads it at start. `_async_update_tv_identity` runs only at setup, while the TV may still be asleep, so it is not the place for it. When the list is empty (an entry from an earlier version before the TV answered once), waking falls back to `[tv_mac]`, which is today's behaviour.

Alternatives considered:

- *Keep the list only in memory.* After a restart while the TV sleeps, only `CONF_TV_MAC` (the LAN MAC) would be known, which is exactly the case of issue #6. Rejected.
- *Replace `CONF_TV_MAC` with the list.* It would need a config entry migration and would mix identity and waking again. Rejected.

### Power on as a background task that waits for the TV

`async_power_on()`:

1. sends a magic packet to each wake MAC;
2. if a wake task is already running, returns (the packets are sent again, nothing else);
3. otherwise starts `_async_wake_and_power_on` with `entry.async_create_background_task` and returns.

`_async_wake_and_power_on` checks with `GetCurrentStatus` (through `_safe_request`, so an expired session is repaired, with a 3 s request timeout) at once and then every `WAKE_CHECK_INTERVAL` (3 s, counted from the start of the previous check) until `WAKE_TIMEOUT` (90 s) has passed. On the first answer it sets `_power_on_at`, starts `_async_follow_up_power_on` and injects the `power_on` key. On timeout it logs a warning: the TV did not answer within 90 s, and switching on from standby needs *TV einschalten über LAN* enabled on the TV. `async_power_off()` cancels a running wake task before it sends the power-off key.

`_safe_request` and `_send` get an optional `timeout` passed through to `LoeweSoapClient.request()`.

Alternatives considered:

- *Wait inside the action.* `media_player.turn_on` and `remote.turn_on` would block a script or automation for up to 90 s and leave the frontend's button busy. Rejected.
- *Keep sending the key 1 s after the packet and retry it a few times.* Each attempt against a sleeping TV waits for the full request timeout, and the number of retries would be a guess about the TV's start-up time. Waiting for an answer is what the TV actually needs. Rejected.
- *Use the coordinator's regular refresh as the check.* A refresh against a TV that answers would also fetch playback, device data and settings, and its grace logic would have to know about a pending wake. A single `GetCurrentStatus` is enough to know the TV can take a key. Rejected.
- *Check TCP port 905 instead of a SOAP request.* Cheaper, but an open port does not prove the session is valid; `_safe_request` repairs it on the way. Rejected.

### Report the TV as it is while it wakes; the grace starts with the key

`_power_on_at` is set when the key is sent, not when the action is called. Until then, polls report what the TV reports (or `off` while it does not answer), so the media player stays `off` for the minute a WLAN wake takes, instead of showing `on` for 60 s, dropping back to `off` when `POWER_ON_GRACE` ran out, and coming on again.

Alternative considered: *report `on` from the action on (optimistic).* It looks responsive, but with *TV einschalten über LAN* disabled the media player would show `on` for 90 s and fall back to `off` with nothing having happened. Rejected; the README says switching on over WLAN takes about a minute.

## Risks / Trade-offs

- [Other Loewe models may answer `GetCurrentStatus` before they accept keys] → The follow-up refresh shows the real state; a second turn-on sends the key again. Only the Connect 32 is tested by hand.
- [With the TV setting disabled, a turn-on waits 90 s for nothing] → Up to 30 small requests to an address that does not answer; the warning tells the user which setting to enable.
- [The action reports success before the TV is on] → Same as today: the media player follows the TV's real state at the next poll or follow-up refresh.
- [The task outlives the config entry] → `entry.async_create_background_task` cancels it on unload.
- [The SOAP client sends one request at a time, so a check can wait behind a regular poll to the sleeping TV (up to its 8 s timeout)] → The key may follow the TV's first answer a few seconds later than `WAKE_CHECK_INTERVAL` suggests; against a minute of waking this does not matter. `async_shutdown` cancels the task as well, for coordinators that are shut down without an unload.

## Migration Plan

No migration. Existing entries keep `CONF_TV_MAC` and their unique ID; `CONF_TV_WAKE_MACS` is added at the first poll with device data. Rolling back to 1.6.2 ignores the extra key.
