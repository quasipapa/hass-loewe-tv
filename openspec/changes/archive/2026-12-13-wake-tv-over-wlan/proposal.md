# Proposal

## Why

A Loewe TV connected over WLAN does not switch on from Home Assistant when it is in standby (issue #6). The integration sends the Wake-on-LAN packet to `MAC-Address-LAN`, an interface that is not connected, and sends the power-on key one second later, while the TV has not answered yet. Tested on a Loewe Connect 32 (SW 5.4.6.0) on WLAN with *TV einschalten über LAN* (switch TV on via LAN) enabled: in standby it answers only ARP; a magic packet to its WLAN MAC (`MAC-Address`) brings the Remote API back after 56 s, with the TV still reporting standby and the screen dark; the power-on key over SOAP then switches it on within about 10 s.

## What Changes

- Wake-on-LAN goes to every network MAC address the TV reports (`MAC-Address` first, then `MAC-Address-LAN` and `MAC-Address-WLAN`), so it reaches the interface in use, whether the TV is on LAN or WLAN. The addresses are kept in the config entry, so waking works after a Home Assistant restart while the TV is in standby.
- `media_player.turn_on` and `remote.turn_on` send the power-on key once the TV answers the Remote API: at once if it already does, otherwise as soon as it answers after the magic packet, for up to 90 s. The action returns right after the magic packet; the key follows in the background.
- While the TV is waking, the Loewe media player stays `off`; it turns on when the TV reports on.
- If the TV does not answer within 90 s, no key is sent and a warning in the log names the TV setting that must be on.
- A second turn-on while the TV is waking starts no second wait; a turn-off cancels the pending power-on.
- The config entry's unique ID stays the TV's LAN MAC (else `MAC-Address`), independent of how the TV is connected. Existing entries keep theirs.
- README: the TV setting *TV einschalten über LAN* (Multimedia/Netzwerk → Netzwerkeinstellungen) is required for switching on from standby, and over WLAN switching on takes about a minute.

Out of scope:

- Turning the TV off, and the power keys sent through `remote.send_command` or the button entities (unchanged).
- Sending the magic packet to a directed broadcast address or a configurable address (it still goes to 255.255.255.255).
- Changing the TV's network settings from Home Assistant.
- Showing "switching on" as a state of its own in Home Assistant.

## Capabilities

### New Capabilities
- `power-on`: how the integration switches the TV on from standby: which MAC addresses get the Wake-on-LAN packet, when the power-on key is sent, what the media player shows meanwhile, and that the config entry's identity does not depend on the connection.

### Modified Capabilities

(none)

## Impact

- Code: `parsers.py` (MAC addresses for waking, separate from the identity MAC), `coordinator.py` (wake MACs, power-on sequence with wait, cancel on turn-off, grace and follow-up start with the key), `__init__.py` (store the wake MACs in the config entry), `const.py` (config key, timings), `media_player.py` and `remote.py` (unchanged calls, docstrings). `config_flow.py` stores the wake MACs at setup; its unique ID logic stays.
- TV traffic: up to 30 `GetCurrentStatus` requests (every 3 s for up to 90 s) after a turn-on while the TV is not answering; one to three magic packets instead of one.
- Config entry data: a new key with the list of the TV's network MAC addresses. No migration; existing entries fill it in at the next poll while the TV is on.
- Docs: README (power on/off, TV setting).
