# Design

## Context

The coordinator reads the channel lists once, in the first poll the TV answers, into `favourite_lists` and `channel_lists` (`{"name", "channels"}`, without the TV's view ID); `loewe.refresh_sources` reads them again. Until then they are empty. A failed list request and an empty list look the same to the caller. `current_channel` is the channel being watched; a channel is recognised across lists by the channel ID in its locator (`channel://<position>:<channel id>:<list id>`).

Findings on a Loewe Connect 32 (SL320F, SW 5.4.6.0) from a debug log:

| List | View | Channels |
|---|---|---|
| Fernsehen DVB-T | `favlist…` | 18 |
| Fernsehen SAT | `favlist…` | 24 |
| DVB-T | `fastscan…` | 48 |
| ASTRA1 19,2°E | `fastscan…` | 519 |
| ASTRA LCN | `fastscan…` | 0 |

- In the satellite list, seven names occur more than once ("." 30 times, "NO NAME" 14 times, "MTV" twice), and 85 numbers do too (TV and radio are numbered separately: 1 is "Das Erste HD" and "NRJ"). Number and name together are unique in all four lists.
- A channel has the same channel ID in a tuner's favourites and full list, and different IDs on different tuners.
- The lists' `Hash` is always 4294967295, so it does not tell whether a list changed.
- Reading all lists took 10 to 16 s.

## Goals / Non-Goals

**Goals:**
- One source for the lists: selects, media browser and guide all use the coordinator's lists, whether they come from the TV or from storage.
- The selects never block or slow down polling.

**Non-Goals:**
- Reading the lists faster, or only the changed ones.
- Changing how AV inputs are read.

## Decisions

### 1. One select per list
Each list maps to one `SelectEntity`.

Rejected:
- *One select for the list and one for the channel*: the chosen list would be shared by all dashboards and users, and an automation would have to set two entities in the right order.
- *One select with all channels*: hundreds of options, and the same channel from several tuners and lists in one drop-down.
- *Channels in the media player's `source_list`*: mixes them with the AV inputs and changes an attribute existing cards and automations use.

### 2. Identity: the TV's view ID
The loaded lists keep their view ID; the select's unique ID is `<entry id>_channels_<view>`. Renaming a list on the TV changes the entity's name, not its entity ID.

Rejected: *the list's name or position* — both change when the user edits lists on the TV, and names need not be unique.

### 3. Option text "<number>. <name>"
The text the media browser already shows, from one shared helper. It is unique in every list seen, but not by guarantee, so a repeated text gets " (2)", " (3)" in list order. The select maps option text to the list entry, so switching always uses that entry's locator, never a search by name.

Rejected:
- *Name only, number added to duplicates*: nicer to read, but 55 of the satellite list's 519 channels would need it, and which ones changes with every scan.
- *"<number> - <name>"*: the same information in a second format beside the media browser's.

Consequence: renumbering a channel changes its option text. The README recommends `media_player.play_media` with the channel name for automations.

### 4. Full lists disabled by default
Favourites selects are enabled. Full-list selects are created disabled in the entity registry, as the integration's buttons are, unless the TV has no favourites list when they are first created. Home Assistant only uses this default when an entity is first registered, so a user's own choice stays.

### 5. Current option from the current channel
The option is the list entry with the same channel ID as `current_channel` (media item UUID as fallback). An input, a recording, a channel of another list or a TV that is off give no option (state unknown). After a successful switch, the select notifies the coordinator's listeners so all selects and the media player change at once.

### 6. In standby, the channel request switches the TV on
A TV in standby that still answers takes the same request (`ZapToMedia`) and switches on with the chosen channel; `media_player.play_media` already relies on it (seen on the Loewe Connect 32). The select therefore sends the request whenever the TV answers, also when it is off. Only when the TV did not answer the last poll, or does not accept the request, the action raises a `HomeAssistantError`, so the dashboard shows why nothing happened.

After such a request the TV boots and can drop off the network for about 30 s. The coordinator treats it like the power-on key: the grace time for a booting TV applies, and it polls every 3 s until the TV reports on. The channel is not shown before that, because the TV still reports standby. This is in the shared switching code, so it also applies to `play_media`.

Rejected:
- *An error in standby*, the first version of this change: it assumed that the TV accepts the request and stays dark. The manual check showed otherwise.
- *Sending the power-on key as well*: not needed, and two commands could get in each other's way while the TV boots.
- *Waking a TV that does not answer* with Wake-on-LAN and switching once it answers: takes up to a minute, needs a pending request that can be cancelled, and is a feature of its own.
- *Making the selects unavailable while the TV is off*: the point of storing the lists is that they can be seen and used then.

### 7. Entities follow the lists
The select platform adds entities for the lists known at setup and, through a coordinator listener, for lists that appear later (first contact with the TV, a new tuner). When a list is gone, its entity becomes unavailable and is available again if the list comes back. The entity is not deleted: the user can do so in Home Assistant after a restart, and an incomplete answer from the TV must not destroy an entity used on dashboards.

### 8. Stored with Home Assistant's storage helper
Favourites and full lists (view, name, channels) go into one storage file per config entry, loaded before the first poll and written only when the lists differ from the stored ones. Removing the entry removes the file.

Rejected:
- *The integration's image cache*: the user can clear it or turn it off, it expires unused entries, and Home Assistant leaves `.cache` out of backups. Everything there can be fetched again at any time; the lists only while the TV answers.
- *The config entry's data*: about 600 channels are too much for it, and each change would run the entry's update listener.

AV inputs are not stored: the TV hands out placeholder names after a boot, and their handling stays as it is.

### 9. Reading again at switch-on
The first answered poll reads all lists as today, so the stored ones are replaced as soon as possible. After that, each change from off to on starts one background task that waits 60 s, then reads the channel lists (not the AV inputs). The wait keeps clear of the boot phase, in which this TV is slow and gives AV inputs placeholder names. The task ends without effect if the TV is off again by then; a second one is not started while one runs. It is cancelled when the entry unloads.

Today the "was on" flag only resets when the TV answers in standby. It is also reset when the TV counts as off because it stopped answering, so a TV coming back from deep sleep or a power cut is recognised as switched on.

Rejected:
- *Reading in the poll*: blocks state updates for 10 to 16 s at each switch-on.
- *Reading at fixed intervals*: constant traffic for something that changes a few times a year.

### 10. Only complete reads replace the lists
The list request tells "failed" from "empty". A read counts as complete when no request failed and no list came back empty that the TV's overview gives channels for. An overview that names no TV channel list at all counts as failed. A complete read replaces and stores the lists. An incomplete one changes nothing if lists are known; if none are, what was read is used as today, but not stored.

Replacing the lists happens in one step, so a running media browser request or poll never sees half of them.

### 11. Picture through the media player's image proxy
`entity_picture` is the address the media browser uses for the channel's logo tile (image proxy of the Loewe media player). It works behind a reverse proxy, uses the image cache, and the transparent 2:3 tile keeps wide logos whole in a round or square picture. Without a logo, or with the media player entity disabled, there is no picture and the select's icon is shown.

Rejected: *the logo's public address* — every browser would fetch it online, past the image cache.

## Risks / Trade-offs

- [The TV may assign new view IDs after a channel scan] → new entities would appear and the old ones become unavailable, breaking cards. Manual check with a scan; if it happens, the README says so and the user points the card to the new entity.
- [519 options in one drop-down are hard to use] → disabled by default; README says so. A card with a search field is a possible later change.
- [Large `options` attribute] → about 10 kB for 519 channels; Home Assistant does not record a select's options and sends attributes to the browser only when they change.
- [Stored lists are out of date after a change made while Home Assistant was off] → replaced at the first answered poll; until then switching to a removed channel fails with an error.
- [The extra read delays other requests to the TV] → once per switch-on, in pages as today; a manual check compares zapping during that time.

## Migration Plan

No data migration. After the update the favourites selects appear with the first poll the TV answers, and the lists are stored then. Rollback: the previous release ignores the storage file; the select entities remain as unavailable and can be deleted.
