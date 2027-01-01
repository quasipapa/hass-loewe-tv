# Loewe TV (Home Assistant Integration)

[![GitHub Release](https://img.shields.io/github/v/release/quasipapa/hass-loewe-tv?style=flat-square)](https://github.com/quasipapa/hass-loewe-tv/releases)
[![License](https://img.shields.io/github/license/quasipapa/hass-loewe-tv?style=flat-square)](LICENSE)
[![Marketplace Custom](https://img.shields.io/badge/Marketplace-Custom-blue.svg?style=flat-square)](#marketplace-recommended)
[![Maintainer](https://img.shields.io/badge/maintainer-quasipapa-blue.svg?style=flat-square)](https://github.com/quasipapa)
[![Last Commit](https://img.shields.io/github/last-commit/quasipapa/hass-loewe-tv/main?style=flat-square)](https://github.com/quasipapa/hass-loewe-tv/commits/main)
[![Tests](https://img.shields.io/github/actions/workflow/status/quasipapa/hass-loewe-tv/tests.yaml?branch=main&label=tests&style=flat-square)](https://github.com/quasipapa/hass-loewe-tv/actions/workflows/tests.yaml)

[![Open this integration on My Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=quasipapa&repository=hass-loewe-tv&category=integration)

Custom integration for **Loewe Bild / SL420-era TVs** using the Loewe Remote API (SOAP over HTTP).

> **Based on the original integration by Barry (gadgetbazza)**, [gadgetbazza/hass-loewetv-remoteapi](https://github.com/gadgetbazza/hass-loewetv-remoteapi). This is not an official Loewe product, and it is not affiliated with or endorsed by Loewe Technology GmbH.

## About this project

### Thanks to Barry
The integration is Barry's (gadgetbazza) work: the SOAP protocol, the pairing, the media player, the remote, the sensors, the guide and the recording timers all come from his project. Thank you, Barry, for working all of that out and for publishing it under an open licence. This project started as a fork of his and builds on it. You can [support Barry](#about-the-original-integration) with a coffee.

### What this project adds
- **Remote control card** for dashboards: comes with the integration, needs no other cards and no YAML (see [Remote control card](#remote-control-card)).
- **TVs with more than one channel list** (e.g. DVB-T and satellite): the current programme is shown for every list, and the media browser shows Favourites, All channels and the Guide per list.
- **Programme artwork without an account**: TVmaze, with TMDB optional.
- **Pictures in the media browser**: channel logos in the channel lists and favourites, programme pictures in the Guide, logos fitted to the browser's tiles.
- **Umlauts** in programme titles and channel names are matched (e.g. "Ungelöst" ↔ "ungeloest").
- **Image cache**: channel logos and programme pictures are kept on disk and fetched online only when missing; the options menu can clear them or turn the cache off.
- **Volume through an external amplifier** (HDMI ARC/CEC): volume up/down and mute reach the amplifier through the TV, and the volume slider through the amplifier's own media player.
- **Choosing the sound output**: a select entity switches the TV's sound between its own speakers and the amplifier, which stays on (see [Choosing the sound output](#choosing-the-sound-output)).
- **Switching on over WLAN**: Wake-on-LAN reaches a TV on WLAN too, and the power-on key waits until the TV answers (see [Switching on from standby](#switching-on-from-standby)).
- **Status of the TV**: a sensor tells standby, starting and unreachable apart, and a key that does not reach the TV is reported as an error (see [Status of the TV](#status-of-the-tv) and [When a key does not arrive](#when-a-key-does-not-arrive)).
- **Paused live TV stays live TV**: channel and programme stay visible while live TV is paused or watched with a delay, with the delay and the position (see [Paused live TV](#paused-live-tv)).
- **Drop-down lists of channels** for dashboards: one select entity per favourites list and per full channel list, filled also while the TV is off (see [Choosing channels from a list](#choosing-channels-from-a-list)).
- **Finding the TV on the network**: Home Assistant discovers the TV by DHCP and follows its new IP address; it can also be added by host name (see [Finding the TV on the network](#finding-the-tv-on-the-network)).

### How the additions were made
The additions to Barry's integration were written with the help of [Claude Code](https://claude.com/claude-code), Anthropic's AI coding assistant, and reviewed and tested on a real Loewe TV.

### Licence
Like the original, this project is licensed under the [Apache License 2.0](LICENSE). Files from the original that were changed here say so at the top; files added here carry their own copyright line. External sources the integration uses are credited in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### Development
How this project is developed (specs with [OpenSpec](https://github.com/Fission-AI/OpenSpec), tests, pull requests, releases): [AGENTS.md](AGENTS.md). Security issues: [SECURITY.md](SECURITY.md).

---

## Features

### Dashboard card
- **Loewe TV remote**: the TV's remote control as a card, with channels, volume, programme, all keys and inputs (see [Remote control card](#remote-control-card))

### Media Player
- Power on/off (Wake-on-LAN + RC key; see [Switching on from standby](#switching-on-from-standby))
- Volume control (fine step, absolute volume, mute toggle), on the TV or on an external amplifier (see [External amplifier](#external-amplifier))
- `sound_output` attribute: the HDMI-CEC amplifier the TV plays through (e.g. `AVR-X4000`), or `tv` for its own speakers; absent while the TV is off
- Source selection (HDMI, AV, tuner etc)
- Now playing: channel name, programme title, duration/progress and next programme (from the TV's EPG)
- Programme artwork from [TVmaze](https://www.tvmaze.com/), and optionally [TMDB](https://www.themoviedb.org/) (see [Programme artwork](#programme-artwork))
- State is `playing` while tuned to a TV channel or playing a recording, `paused` while the TV reports that live TV or a recording is paused, whoever paused it, `on` for other inputs and `off` in standby
- **Pausing live TV** (timeshift): channel, programme and picture stay, also while you watch on with a delay. See [Paused live TV](#paused-live-tv)
- **Playing a recording:** play, pause, stop, and fast-forward / rewind (HA's next / previous track; a press jumps by two minutes at first, further after several presses). Source `Recording`, content type `episode`. A recording started from HA's media browser also shows its title, channel and artwork. Length and position are shown if it was never played before: with others, the TV goes on where they were stopped or begins again, and doesn't say which. One started on the TV itself shows as "Recording", because the TV doesn't say which recording is playing. If the TV is still making the recording, the title and channel come from its timer, and there is no position. Stop ends the recording and opens the TV's main menu over the input it was last on, as the remote's stop key does; the media player then reports that input
- Media browser with **Favourites**, **All channels** and **Inputs**, with channel logos; select a channel to switch to it. A TV with several tuners (e.g. DVB-T and satellite) gets one folder per channel list
- **Recordings** in the media browser: the DR+ recorder's recordings (title, channel, date, length, thumbnail); select one to play it on the TV. Thumbnails are the [programme artwork](#programme-artwork) from TMDB when set up and matched; otherwise the TV's own thumbnail, a frame from the start that the TV only makes once the recording has been played
- **Guide** in the media browser, with channel logos and programme artwork: about a week of programmes per channel from the TV's own guide, with **Record** (and **Watch** for what's on now) on each programme (see [Programme guide](#programme-guide))

#### Paused live TV
When you pause live TV, the TV records it and plays from its recorder from then on (timeshift). You can pause with the [card](#remote-control-card), with `remote.send_command` and the key `pause`, or with the TV's own remote. Until the TV is back on live TV, the media player

- keeps the channel, the source `TV` and the content type `channel`
- is `paused` or `playing`, about 5 seconds after a key from Home Assistant at the latest, and offers play, pause, stop, fast-forward and rewind. Stop returns to live TV
- shows the programme that belongs to the picture: the title changes when the delayed picture reaches the next programme, not when that starts on air
- has the attribute `timeshift: true` (`false` on live TV; absent for inputs and recordings), for example for automations
- has the attribute `timeshift_delay`: how many minutes the picture is behind live TV

The TV reports neither the delay nor the position, so the integration works them out from the pauses and from the jumps with fast-forward and rewind, as measured on a Loewe Connect 32. They are an estimate: a pause with the TV's own remote is noticed up to 10 seconds late, and a jump with it not at all. During a pause, fast-forward and rewind start slow motion, which counts as paused. The delay is **not known** after winding (fast-forward or rewind held), and if Home Assistant was started while live TV was paused. Then there is no `timeshift_delay` and no position, and the programme stays as it is until the TV is back on live TV.

If live TV is paused when Home Assistant starts, the channel is not known either; the media player shows "TV".

While the TV is making a recording, live TV that you pause and play on with the TV's own remote within 10 seconds can show as that recording until the TV is back on live TV: the TV reports the same for both.

### Remote
- Exposes a full `remote` entity
- Supports RC key injection (numeric codes or symbolic names)
- On/off follows the TV; `remote.turn_on` / `turn_off` wake the TV and put it into standby
- `num_repeats`, `delay_secs` and `hold_secs` are supported (see [Holding a key](#holding-a-key))

#### Switching off
After `turn_off` (remote or media player) or the key `power_off`, all entities show the TV as off as soon as it has accepted the key: no channel, no programme. After the key `power`, which toggles, or the TV's own remote, it can take up to about 45 seconds, because a TV that stops answering might only have lost its network connection for a moment. In the first minute after switching the TV on from Home Assistant, it can take up to about a minute, because the TV might still be starting.

#### Key names

Key names for `remote.send_command` (case-insensitive), or any numeric l2700 key code:

| Group | Keys |
|---|---|
| Power | `power` (toggle), `power_on`, `power_off` |
| Navigation | `up`, `down`, `left`, `right`, `ok`, `menu`, `back`, `end` (one step back), `media` (home), `info` |
| Volume / channels | `vol_up`, `vol_down`, `mute`, `prog_up`, `prog_down`, `0`–`9` |
| Colour keys | `red`, `green`, `yellow`, `blue` |
| TV features | `epg`, `epg_star`, `ttx`, `recordings` (DR+ archive), `timer`, `tv_mode`, `radio_mode`, `radio`, `pip`, `pip_hash`, `pic`, `sound`, `aspect` |
| Inputs | `hdmi1`–`hdmi4`, `av1`–`av3`, `avs`, `vga`, `comp`, `video`, `spdif_in` |
| Recorder / player | `play`, `pause`, `stop`, `rewind` (`rew`), `fast_forward` (`ff`), `record` (`rec`). Sent in the TV's separate `l2700-hdr` key alphabet. They also work on live TV, where pause and play start the TV's timeshift (see [Paused live TV](#paused-live-tv)); the media player itself offers transport controls only for recordings and during timeshift |

While the TV plays through an amplifier over HDMI (ARC/CEC), the TV passes `vol_up`, `vol_down` and `mute` on to it (see [External amplifier](#external-amplifier)).

Aliases: `volume_up`/`volume_down`, `channel_up`/`channel_down`, `guide` (epg), `select`/`enter` (ok), `home` (media), `exit` (end, one step back), `text`/`teletext` (ttx), `on_off` (power), `dr_archive` (recordings).

```yaml
action: remote.send_command
target:
  entity_id: remote.lounge_tv
data:
  command: [channel_up, info]
```

#### Holding a key
With `hold_secs` greater than 0, `remote.send_command` holds the key down, so that the volume or the cursor keeps moving:

```yaml
action: remote.send_command
target:
  entity_id: remote.lounge_tv
data:
  command: vol_down
  hold_secs: 1
```

- **Steps:** the TV gets the key press plus five `repeat` events per second of `hold_secs` (at least one). On the cursor and volume keys the press and each `repeat` are one step, so `hold_secs: 1` moves six steps. Try a short hold first, above all with `vol_up`. An amplifier's display may show fewer steps.
- **Limit:** a key is held for 10 seconds at most. A longer `hold_secs` is shortened, with a warning in the log.
- **Several presses:** with `num_repeats` or several keys, every press is held; `delay_secs` is the pause between two presses.
- **Other keys:** every key can be held; what it does then is up to the TV.

Tested on a Loewe Connect 32; other models may react differently.

#### When a key does not arrive
If the TV does not accept a key, the action fails with an error that names the key. This applies to `remote.send_command`, the [buttons](#buttons), `loewe.channel_up` / `loewe.channel_down`, and volume up/down and mute on the media player while an amplifier plays the sound. Switching the TV off (`media_player.turn_off`, `remote.turn_off`) never fails, so a script that switches everything off does not stop at a TV that is off already.

- `remote.send_command` with several keys stops at the first one that the TV did not accept.
- No error means that the TV accepted the key, not that the key had an effect: the TV does not say so.
- If the TV does not answer at all, it can take up to about 8 seconds until the error appears.
- The key `power_on` does not wake a TV that does not answer. Use `remote.turn_on` or `media_player.turn_on`, which wake it first (see [Switching on from standby](#switching-on-from-standby)).

A script stops at the error. To let it go on, add `continue_on_error`:

```yaml
action: remote.send_command
target:
  entity_id: remote.lounge_tv
data:
  command: info
continue_on_error: true
```

Or send keys only while the TV can take them, with a condition on the [Status](#status-of-the-tv) sensor:

```yaml
condition: state
entity_id: sensor.lounge_tv_status
state: ["on", "standby"]
```

The condition prevents most errors, but not all. The error itself does not change the sensor, which follows the polls (about every 10 seconds) and switching on and off from Home Assistant. When a key fails, the sensor can show:

| Status | Why the key failed |
|---|---|
| `unreachable` | The usual case: the TV is in deep standby, or has no power or network |
| `starting` | The TV is waking up and does not take keys yet |
| `start_failed` | The TV has not answered since it was last switched on from Home Assistant |
| `standby` | The TV has just stopped answering; the sensor changes to `unreachable` with the next poll |
| `on` | The connection has just been lost. The TV is shown as on for up to about 45 seconds, because it might only be a short network drop, or somewhat longer while it starts up |

### Buttons
- Optional button entities (disabled by default) for:
  - Volume Up / Down, Mute (passed on to an amplifier over HDMI-CEC, see [External amplifier](#external-amplifier)), Channel Up / Down
  - Menu, Back, Info, Home, arrow keys, OK
  - Red / Green / Yellow / Blue keys

### Channel lists (select)
- One select entity per channel list of the TV: **Favourites …** for each favourites list, **All channels …** for each full list (disabled by default). Choosing a channel switches the TV to it, also from standby; the select shows the channel being watched (see [Choosing channels from a list](#choosing-channels-from-a-list))

### Sound output (select)
- For a TV with an amplifier over HDMI (ARC/CEC): shows whether the sound plays on the TV speakers or on the amplifier, and switches between them (see [Choosing the sound output](#choosing-the-sound-output))

### Sensors
- **Status**: whether the TV is on, in standby, starting, or cannot be reached (see [Status of the TV](#status-of-the-tv))
- **Current Service**: the channel name, or the input name (e.g. HDMI 1)
- **Current Programme**: the programme on the current channel ([while live TV is paused](#paused-live-tv), the one on the screen), with start/end times, description and next programme as attributes
- **Scheduled Recordings**: the number of recording timers on the TV's DR+ recorder; the `recordings` attribute lists each one (title, channel, start, end, `repeat` (`weekdays`, `daily`, `weekly` or `series`), whether it is recording now or in conflict, and `series_episode` for the episode timers a series recording creates), and `recording_now` is true while one is recording. Read about once a minute while the TV answers, when the TV is switched off, and straight after `loewe.record`. While the TV does not answer, timers whose end has passed are left out; a repeating one is back as soon as the TV reports it again

### Binary sensors
- **Recording**: on while the TV's DR+ recorder is recording, with the recording's `title` and `channel` as attributes. It follows a recording started or stopped on the TV within about a minute, also in standby. A TV that is recording keeps answering, so this goes off when the TV has not answered for 45 seconds. A TV that loses its network during a recording looks the same: an automation that cuts the TV's power after a recording should wait until this has been off for some minutes

### Services
- `loewe.refresh_sources`: re-read the AV inputs and channel lists from the TV right away (e.g. after a channel scan or renaming an input). Without it, the channel lists are read again at startup and about a minute after each time the TV is switched on, and the inputs at startup. Home Assistant keeps the channel lists, so they are also there after a restart while the TV is off.
- `loewe.channel_up` / `loewe.channel_down`: step through the TV's channels.
- `loewe.record`: programme a recording on the TV's DR+ recorder (see [Recording](#recording)).
- `loewe.get_guide`: return a channel's programmes from the TV's guide (see [Programme guide](#programme-guide)).

### Switching channels from automations
`media_player.play_media` accepts a channel name, a favourites number or a channel locator:

```yaml
action: media_player.play_media
target:
  entity_id: media_player.lounge_tv
data:
  media_content_type: channel
  media_content_id: "BBC TWO"   # or "2" for favourite number 2
```

### Choosing channels from a list
Each channel list of the TV is a select entity, so a drop-down list of channels can go on any
dashboard card. A TV with a satellite and a DVB-T tuner gets, for example:

| Entity | Channels |
|---|---|
| `select.lounge_tv_favourites_satellite` | the favourites list "Satellite" |
| `select.lounge_tv_favourites_dvb_t` | the favourites list "DVB-T" |
| `select.lounge_tv_all_channels_satellite` | every satellite channel (disabled by default) |
| `select.lounge_tv_all_channels_dvb_t` | every DVB-T channel (disabled by default) |

The last part is the list's name on your TV; the TV's device page under *Settings → Devices &
services → Loewe TV* shows your entities.

**A tile** with the drop-down list and the logo of the channel being watched:

```yaml
type: tile
entity: select.lounge_tv_favourites_satellite
name: Satellite
show_entity_picture: true
features:
  - type: select-options
```

**Several lists on one card:**

```yaml
type: entities
title: Channels
entities:
  - entity: select.lounge_tv_favourites_satellite
    name: Satellite
  - entity: select.lounge_tv_favourites_dvb_t
    name: DVB-T
```

**A fixed channel**, as a button:

```yaml
type: button
name: BBC TWO
icon: mdi:television-play
tap_action:
  action: perform-action
  perform_action: select.select_option
  target:
    entity_id: select.lounge_tv_favourites_satellite
  data:
    option: "2. BBC TWO"
```

The option is the text in the list, with the channel's number, and changes when you renumber your
favourites. For automations, `media_player.play_media` with the channel name is the safer choice (see
[Switching channels from automations](#switching-channels-from-automations)); use the select when the
same channel is in several lists and it matters which one the TV uses.

- **Full lists** can hold hundreds of channels, which makes a long drop-down list. To use one, open it
  on the device page (under the disabled entities) and enable it in its settings. On a TV without
  favourites they are enabled from the start.
- **Unknown** as the state means that the TV is not showing a channel of this list: it is on another
  list's channel, on an input, playing a recording, or off (how soon it shows that the TV is off:
  see [Switching off](#switching-off)).
- **In standby** the TV switches on with the channel you choose; it takes a moment until the select
  shows it. If the TV does not answer at all (in deep standby or off at the mains), Home Assistant
  shows an error: switch the TV on first (see [Switching on from standby](#switching-on-from-standby)).
- **Unavailable** means that the TV no longer has this list.

### Recording
On TVs with a DR+ recorder (a built-in or USB disk), `loewe.record` programmes a recording timer:

```yaml
# The programme after this one on the channel the TV is showing
action: loewe.record
target:
  entity_id: media_player.lounge_tv
data:
  programme: next          # or "current": from now until the programme ends
```

```yaml
# A channel at a set time, every weekday
action: loewe.record
target:
  entity_id: media_player.lounge_tv
data:
  channel: "BBC TWO"       # name, favourite number or locator
  start: "2026-10-19 18:30"
  duration: "00:30:00"     # or end: "2026-10-19 19:00"
  repeat: weekdays         # or daily; leave out for a one-off
```

- `programme` (current/next) uses the channel the TV is showing, or the `channel` given, and
  the programmes on air now, also while live TV is paused. For
  anything later, pick it in the media browser's [Guide](#programme-guide), or give a start time.
- The TV titles these timers "Recording"; the integration shows the programme's title from the
  guide instead, and the finished recording gets the programme's title on the TV.
- Repeats: the TV's API only offers **weekdays** (Mon-Fri) and **daily**. Weekly and series
  recordings can only be set up on the TV itself.
- Timers can't be changed or cancelled through the API: do that in the TV's timer list.
- The TV accepting a timer doesn't guarantee it will record (a clash with another timer can need
  sorting out on the TV). The **Scheduled Recordings** sensor shows what the TV actually has.
- A "Record next" button for a dashboard:

```yaml
type: button
name: Record next
icon: mdi:record-rec
tap_action:
  action: perform-action
  perform_action: loewe.record
  target:
    entity_id: media_player.lounge_tv
  data:
    programme: next
```

### Programme guide
The media browser's **Guide** folder lists your favourite channels (all channels if you have no
favourites). Open a channel, then a day, to see its programmes. Open a programme for its description
and **Record** (plus **Watch** while it is on). Recording from the guide sends a confirmation to the phone of the person who asked (the companion-app phone their person entity tracks; nothing is sent otherwise). Programmes already set to record are marked ● (the media panel keeps pages it has shown, so go up a level or reload to see a new ●). The
guide is the TV's own, read from it on demand (cached for 10 minutes), so it covers what the TV's
guide covers, usually about a week.

`loewe.get_guide` returns the same data for automations or custom cards:

```yaml
action: loewe.get_guide
target:
  entity_id: media_player.lounge_tv
data:
  channel: "BBC TWO"   # default: the channel the TV is showing
  hours: 24            # how far ahead
response_variable: guide
```

`guide.programmes` is a list of `title`, `description`, `start` and `end` (local ISO times).

### Diagnostics
- Device info (Chassis, SW version, MACs)
- Config + options redacted where needed

---

## Installation

Needs Home Assistant 2024.7 or newer.

### Marketplace (recommended)
For Home Assistant 2026.11 or newer, where the built-in [Marketplace](https://www.home-assistant.io/integrations/marketplace/) replaces HACS.

1. Press the button and confirm adding the custom repository:

   [![Open this integration on My Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=quasipapa&repository=hass-loewe-tv&category=integration)

   Or by hand: open **Settings → Marketplace**, select **Add from link**, enter `https://github.com/quasipapa/hass-loewe-tv` under **GitHub link**, select **Add** and open the repository from the list.

   The Marketplace asks you to connect a GitHub account if you haven't yet; it needs one for custom repositories.
2. Switch the TV on (not in standby): the set-up needs it.
3. Select **Install**, and **Install** again in the dialog.
4. The set-up opens by itself, usually without a restart: enter the IP address or host name of your TV and press **Submit** (see [Configuration](#configuration)). If you closed it, add the integration via **Settings → Devices & services → Add integration → Loewe TV**.

Updates appear under **Settings → Updates** and need a restart of Home Assistant.

**Already installed through HACS?** Home Assistant moves it to the Marketplace by itself when it is updated to 2026.11 or newer; your TV stays set up.

**Already using the original integration?** Both install the same `loewe` integration, so only one of them can be installed. The Marketplace uninstalls an integration only together with its set-up: on the original's page, open the three dots menu, select **Uninstall** and then **Delete and uninstall**, which also deletes the TV's device and entities. Restart Home Assistant, then install this integration and set the TV up again.

### HACS (Home Assistant before 2026.11)
1. Open **HACS → Integrations → Custom Repositories**.
2. Add:  
   ```
   https://github.com/quasipapa/hass-loewe-tv
   ```
   with type **Integration**.
3. Go back to **HACS → Integration**, search for **Loewe TV**, click the three dots and choose download.

   Already using the original integration? Remove it in HACS first (your Loewe TV set-up in Home Assistant is kept), then add this repository and download it. Both install the same `loewe` integration, so only one of them can be in HACS.
4. Restart Home Assistant.
5. Home Assistant usually finds the TV by itself: it then appears under **Settings → Devices & Services → Discovered**; press **Add**, switch the TV on and press **Submit** (see [Finding the TV on the network](#finding-the-tv-on-the-network)). Otherwise add the integration via **Settings → Devices & Services → Add Integration → Loewe TV**.
6. If you added it by hand: enter the IP address or host name of your TV and press **Submit**.  (The TV must be switched on, not in standby, during this step; see [Configuration](#configuration).)

### Manual Installation
1. Copy `custom_components/loewe` into your Home Assistant `config/custom_components/` folder.
2. Restart Home Assistant.
3. Add the integration via **Settings → Devices & Services → Add Integration → Loewe TV**.
4. Enter the IP address or host name of your TV and press **Submit**.  (The TV must be switched on, not in standby, during this step; see [Configuration](#configuration).)

---

## Configuration
- Fully UI-based (config flow): enter the IP address or the host name of your TV.
- A host name is the one your router shows for the TV, followed by `.local`, e.g. `Loewe-Connect-32.local`: the TV answers to that name on the local network itself (mDNS), so this works with any router. It is kept as you enter it and looked up on every connection, so the TV stays reachable when the router gives it a new IP address. The short name without `.local` works only if your router's DNS knows it.
- Performs `RequestAccess` handshake on first setup.
- Resource path defaults to `/loewe_tablet_0001`.
- The TV must be switched on while you add the integration. In standby it does not answer, and the integration reaches it only by its IP address or host name: it pairs with the TV and reads the TV's MAC addresses (LAN and WLAN), which it needs to switch the TV on later by Wake-on-LAN.

### Finding the TV on the network
Home Assistant recognises the TV when it asks the router for its IP address (DHCP) with a host name starting with `Loewe`, e.g. `Loewe-Connect-32`.

- A TV that is not set up yet appears under **Settings → Devices & Services → Discovered**, also while it is in standby. Pairing needs it switched on: if it does not answer, the dialog says so and you can try again after switching it on.
- When the router gives a set-up TV a new IP address, the integration takes it over by itself and reconnects; entries with the default title `Loewe TV (<address>)` get the new address in the title too. A host name you entered yourself is never replaced.
- The TV is recognised by its MAC addresses (LAN and WLAN), which the TV's device page lists; once set up, it is also followed under another host name.

Discovery does not work when Home Assistant cannot see the DHCP requests of your network (e.g. a Docker container without host networking), when the TV has a fixed IP address, or when its host name in the router no longer starts with `Loewe` before the first setup. Then add the TV by hand with its IP address or host name.

### Switching on from standby
To be switched on from Home Assistant, the TV has to keep its network interfaces on in standby. Enable this on the TV under **Multimedia/Netzwerk → Netzwerkeinstellungen → TV einschalten über LAN** (switch TV on via LAN) → **ein** (on). Without it, the TV cannot be switched on from Home Assistant.

`media_player.turn_on` and `remote.turn_on` then send a Wake-on-LAN packet to each of the TV's network interfaces (LAN and WLAN) and the power-on key as soon as the TV answers. Over WLAN the TV takes up to about a minute to answer; the media player stays `off` until the TV is on. If the TV has not answered after 90 seconds, no key is sent, the log has a warning and the **Status** sensor shows `start_failed`.

Updating from 1.6.2 or earlier: the integration knows only the TV's LAN address until the TV has been on once with the new version. Switch the TV on once with its remote control; from then on it can also be switched on over WLAN.

### Status of the TV
The media player is `off` whether the TV is in standby, starting, or cannot be reached. The sensor **Status** (e.g. `sensor.lounge_tv_status`) tells them apart:

| State | Shown as | Meaning |
|---|---|---|
| `on` | On | The media player is not `off` |
| `standby` | Standby | The TV is off and answers |
| `starting` | Starting | Home Assistant is switching the TV on. Over WLAN this can take more than a minute |
| `start_failed` | Start failed | The TV has not answered within 90 seconds. The state stays until the TV answers or is switched on or off from Home Assistant |
| `unreachable` | Unreachable | The TV does not answer: it is in deep standby, or has no power or network. Home Assistant cannot tell these apart |

`unreachable` is normal while the TV is off: a Loewe Connect 32 stops answering 10 to 20 seconds after it was switched off. It can answer again for a while later, so the sensor may change between `standby` and `unreachable`. In both states the TV can be switched on.

For example, to be told when the TV did not start:

```yaml
alias: TV did not start
triggers:
  - trigger: state
    entity_id: sensor.lounge_tv_status
    to: start_failed
actions:
  - action: notify.notify
    data:
      message: The TV did not answer when it was switched on.
```

### Programme artwork
The TV's guide has programme titles but no pictures, so the integration looks each programme title up and shows its artwork on the media player:

- **[TVmaze](https://www.tvmaze.com/)**, always on and with no account needed: TV series.
- **[The Movie Database (TMDB)](https://www.themoviedb.org/)**, with a free API key: films too. When a key is set, TMDB is asked first and TVmaze after it.

To add TMDB:

1. Create an account at [themoviedb.org](https://www.themoviedb.org/), then go to **Settings → API** and request a developer key.
2. Copy the **API Key** (not the longer API Read Access Token).
3. In Home Assistant go to **Settings → Devices & services → Loewe TV → Configure → Settings** and paste it in. Clear the field to use TVmaze only.

Only exact title matches are used, so films, dramas and well-known series get artwork, while news, sport and local programmes usually show none. Episodes listed as "Series - Episode" are looked up by the series title when the whole title has no match. The key is stored in Home Assistant's config entry and is redacted from diagnostics.


### Image cache
Channel logos and programme pictures are kept in Home Assistant's cache folder, `/config/.cache/loewe` (not part of backups), so each is fetched only once and comes from disk after a restart:

- **Logos**: the tv-logos folder listings (read again after 30 days, for new logos), the logos and the logos fitted to the media browser's tiles.
- **Programme pictures**: which picture a title has and the picture itself. A title with no picture anywhere is looked up again after 7 days.
- Anything not used for 90 days is deleted at the next start.

**Settings → Devices & services → Loewe TV → Configure** opens a menu:

- **Settings**: the TMDB API key, **Turn the image cache off** to fetch logos and pictures online every time (the files already there are kept for when it is turned on again), and the **Amplifier media player** (see [External amplifier](#external-amplifier)).
- **Delete channel logos** / **Delete programme pictures**: empty that part of the cache; it is filled again as logos and pictures are next shown.

### External amplifier
When the TV plays its sound through an amplifier or soundbar over HDMI (ARC/CEC), the TV passes its volume and mute keys on to the amplifier, but it can't set the amplifier's volume to a given level: that only changes a value inside the TV.

The integration reads at every poll whether the TV plays through its own speakers or through an amplifier (the media player's `sound_output` attribute). While it plays through the amplifier:

- Volume up/down and mute on the Loewe media player are sent as the TV's keys, which reach the amplifier. The mute state shown is the one the TV reports. It follows the amplifier, which an amplifier's own integration may not do: the Denon AVR-X4000, for one, ignores mute over the network while it plays TV sound over HDMI.
- The volume slider needs the amplifier's own media player in Home Assistant:
  1. Add the amplifier with its own integration (e.g. Denon AVR), so it has a media player.
  2. Go to **Settings → Devices & services → Loewe TV → Configure → Settings** and pick it as **Amplifier media player**.

  The slider then sets the amplifier's volume, and the Loewe media player shows the amplifier's volume level.
- Without an amplifier media player chosen, or while it is unavailable or off, there is no slider; volume up/down and mute still work, and the volume level shown is the one the TV reports. The TV updates it when its keys are used, not when the amplifier's volume is changed some other way.
- The Volume Up / Down and Mute buttons and `remote.send_command` send the TV keys, which reach the amplifier too.

With the TV's own speakers, volume works on the TV as before.

#### Choosing the sound output
Once the TV lists an amplifier, it gets the select entity **Sound output** (e.g. `select.lounge_tv_sound_output`). Choosing an option moves the sound there; the amplifier stays on. The options are the same values as in the `sound_output` attribute:

| Option | Shown as | Sound plays on |
|---|---|---|
| `tv` | TV speakers | the TV's own speakers |
| the amplifier's name, e.g. `AVR-X4000` | the same name | the amplifier |

An output chosen in the TV's own menu shows with the next poll.

- **Unavailable** means that there is nothing to choose: the TV is off, or it lists no amplifier. Home Assistant skips an action on an unavailable entity without an error, so an automation can only switch the sound while the TV is on.
- **An amplifier in standby** can be chosen too, but it may not switch on the first time, although the TV and the select already show it as the output. Choose the TV speakers and then the amplifier again; in the test with a Denon AVR-X4000 it switched on the second time.
- **An error** means that the TV did not switch. Loewe does not document this setting, so the integration reads it back after each change. It is tested on a Loewe Connect 32; other models or software versions may reject it, and the sound then stays where it was.

For example, to play the sound on the TV speakers in the evening:

```yaml
alias: TV speakers in the evening
triggers:
  - trigger: time
    at: "22:00:00"
conditions:
  - condition: state
    entity_id: remote.lounge_tv
    state: "on"
actions:
  - action: select.select_option
    target:
      entity_id: select.lounge_tv_sound_output
    data:
      option: tv
```

---

## Remote control card

The card **Loewe TV remote** comes with the integration and works as the TV's remote control on a phone, tablet or notebook.

| Phone | Tablet or notebook |
|---|---|
| <img src="images/remote-control-card-phone.png" alt="The card on a phone: one column with the channel drop-down, volume, the paused programme with its progress bar, and all keys" width="300"> | <img src="images/remote-control-card-wide.png" alt="The card on a wide screen: three columns, with inputs, digits and extras visible" width="560"> |

### Adding the card
1. Open a dashboard and select **Edit dashboard**, then **Add card**.
2. Search for `Loewe` under **By card** and choose **Loewe TV remote**.
3. The TV is already selected. Select **Save**.

Right after the integration was installed for the first time, reload the page in the browser or close and open the app: a page that was already open does not know the card yet.

### What it shows
- **Power**, the channel's logo and a **drop-down list of channels**
- **Volume**: a slider, or volume keys while an amplifier without its own media player plays the sound (see [External amplifier](#external-amplifier)); mute; and, if the TV lists an amplifier, a switch between the TV speakers and the amplifier
- **Programme**: title, progress bar and description. On a phone the description is shortened; press it to read all of it
- The **progress bar** shows how far the programme or recording on the screen has got. While live TV is paused or watched with a delay, a fainter part shows how far live TV has got. There is no bar if the position is not known, for example after winding with fast-forward held (see [Paused live TV](#paused-live-tv)). You cannot move to another position with it, because the TV has no working command for that
- A **note** while live TV or a recording is paused, or live TV is watched with a delay, such as "Paused · 12 min behind live"
- **D-pad** with volume keys on the left and channel keys on the right; **back** (one step back), **menu**, **home**, **info** and **EPG**; the **colour keys**
- **Playback keys**, for recordings and live TV. While a recording plays, they move up to the programme. While live TV is paused or watched with a delay, the stop key is called **Back to live**
- **Inputs**, **digits** and **extras** (teletext, recordings, timer, record, picture, sound, aspect, PiP, TV, radio). On a phone each opens in a popup

The card arranges itself by its own width: one column below 600 pixels, two from 600 and three from 900.

**Holding a key:** hold a volume or cursor key to keep the volume or the cursor moving, for 10 seconds at most. After you let go, the TV can still move up to three steps.

### Options
All options are in the card's form. In YAML:

```yaml
type: custom:loewe-remote-card
entity: media_player.lounge_tv
channels: select.lounge_tv_favourites_satellite
inputs:
  - TV
  - Apple TV
elements:
  - power
  - volume
  - programme
  - dpad
  - navigation
  - inputs
```

| Option | Meaning | If empty |
|---|---|---|
| `entity` | The TV's media player; the only required option | |
| `channels` | The [channel list](#choosing-channels-from-a-list) in the drop-down | The favourites list with the channel you are watching; on an input or while the TV is off, the list used last. A TV without favourites: the same with its full lists |
| `inputs` | The inputs to offer, in this order | All inputs |
| `elements` | What the card shows, in this order: `power`, `volume`, `programme`, `dpad`, `navigation`, `colours`, `playback`, `inputs`, `digits`, `extras` | Everything |

- With two or three columns, every element has a fixed column, and your order applies within it.
- An input is stored by the name the TV shows. The TV can rename an HDMI input after the device plugged into it; the input is then missing from the card until you choose it again.

### While the TV is not on
| The card shows | What can be used |
|---|---|
| TV is off | Power, and the channel drop-down: choosing a channel switches the TV on with it |
| TV is starting … | Power, to switch it off again |
| TV did not answer | Power, to try again |
| TV cannot be reached | Power (see [Switching on from standby](#switching-on-from-standby)) |

The card takes this from the [Status](#status-of-the-tv) sensor. If you have disabled the sensor, the card shows "TV is off" in all these cases.

---

## Logging (optional)

Enable debug logs for troubleshooting:

```yaml
logger:
  default: info
  logs:
    custom_components.loewe: debug
```

MAC addresses (the TV's and Home Assistant's) and the pairing identifiers `ClientId` and `fcid` appear masked in the log, e.g. `***ee:ff`, so a debug log can be attached to an issue. The TV's IP address does appear; remove it by hand if you prefer.

---

## Notes
- The TV may need to `RequestAccess` again after certain power cycles, the integration automatically retries this in the background.  
- Programme information comes from the TV's own EPG. Right after a channel change the TV can take a moment to provide it: changes made from Home Assistant show the programme within a couple of seconds, changes made with the TV's remote on the next poll (up to 10 seconds).
- Channel logos come from the [tv-logo/tv-logos](https://github.com/tv-logo/tv-logos) collection (the folder of the country set in Home Assistant, then its international one), matched by channel name: the TVs tested report logo URLs but do not serve them. Regional variants (e.g. "MDR Sachsen") show the main channel's logo; channels the collection lacks show none.
- Attribution and terms of TVmaze, TMDB and tv-logos: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## Support
- Problems with this integration: please report them in [this project's issues](https://github.com/quasipapa/hass-loewe-tv/issues).
- Problems that also occur with the original integration: please report them to [gadgetbazza/hass-loewetv-remoteapi](https://github.com/gadgetbazza/hass-loewetv-remoteapi/issues).
- Contributions welcome!

---

## About the original integration
The original integration is by Barry (gadgetbazza). In his words:

> This is my first HA integration. I’ve worked in software for 30+ years but I’m new to Python and Home Assistant’s integration framework.  
Special thanks to packet traces, trial & error, and ChatGPT for getting this into shape.  

Cheers,  
Barry  

If the integration is useful to you, support Barry:

<a href="https://www.buymeacoffee.com/gadgetbazza" target="_blank">
  <img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" style="height: 60px !important;width: 217px !important;">
</a>
