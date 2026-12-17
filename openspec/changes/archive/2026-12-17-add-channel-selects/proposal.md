# Proposal

## Why

Switching to a channel from a dashboard today means opening the media browser or writing a `media_player.play_media` button per channel. Users want a drop-down list of channels on their own cards, one per channel list, because a TV with several tuners has several favourites and full lists. Such lists must also be there after a Home Assistant restart while the TV is off; today the channel lists are only known once the TV has answered.

## What Changes

- **One select entity per channel list.** Every favourites list and every full channel list the TV reports becomes a `select` entity of the Loewe TV device, named after the list (e.g. "Favourites Fernsehen SAT", "All channels DVB-T"). Its options are the list's channels as "<number>. <name>", in the TV's order, as in the media browser. Choosing an option switches the TV to that entry of that list. In standby, the TV switches on with that channel, as it does when a channel is played through the media player; if it does not answer at all, Home Assistant shows an error.
- **Current channel.** Each select shows the channel being watched if it is in its list, with the channel's logo as entity picture; otherwise its state is unknown.
- **Full lists are disabled by default** (they can hold hundreds of channels) and can be enabled in the entity settings. On a TV without favourites they are enabled.
- **Channel lists are stored.** Home Assistant keeps the last known channel lists, so the selects and the media browser's Favourites and All channels folders are filled right after a restart, also while the TV is off.
- **Channel lists follow the TV.** They are read again each time the TV is switched on, in the background, so a channel scan or edited favourites arrive without calling `loewe.refresh_sources`. A failed read keeps the lists known so far.
- **README.** A section describes the selects with example cards and an action example.

Out of scope:

- Logos next to every entry of the drop-down list: Home Assistant's select entity has text options only. A card of this integration's own, with logos and a search field, is a possible later change.
- Two linked drop-downs (list, then channel).
- Waking a TV that does not answer (deep standby, off at the mains) by choosing a channel; `media_player.turn_on` does that.
- Selects for AV inputs (the media player's source list covers them), and storing the AV inputs.
- Hiding unnamed or placeholder channels (e.g. "." or "NO NAME") that a channel scan finds.

## Capabilities

### New Capabilities
- `channel-selects`: one select entity per channel list for use on dashboards: which lists get one, option texts, switching, the channel shown, and the entity's picture and availability.

### Modified Capabilities
- `channel-lists`: the lists are stored across restarts and read again when the TV is switched on (added requirements; the existing ones stay as they are).

## Impact

- Code: new `select.py`; `const.py` (platform), `coordinator.py` (list identity, storage, reading again at power-on), `__init__.py` (loading the stored lists, removing them with the entry), `media_player.py` (channel title and logo address shared with the selects).
- Home Assistant APIs: `select` platform, storage helper (a file per entry in `.storage`, included in Home Assistant backups).
- TV traffic: one extra read of all channel lists per switch-on (about 10 to 16 s of requests in the background for about 600 channels, measured on a Loewe Connect 32).
- Config entry data and options: unchanged. No migration.
- Docs: README features, services and a new section with examples.
