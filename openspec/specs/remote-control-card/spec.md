# remote-control-card Specification

## Purpose

Use a phone, tablet or notebook as the TV's remote control from a Home Assistant dashboard, with a card that comes with the integration and needs no other cards and no YAML.

## Requirements

### Requirement: The card comes with the integration
Once a Loewe TV is set up, Home Assistant's card picker SHALL offer the card "Loewe TV remote", with a preview, without a manually added dashboard resource and without another card being installed.

#### Scenario: Adding the card
- **WHEN** the user opens the card picker on a dashboard, searches for "Loewe" and selects "Loewe TV remote"
- **THEN** the card's form opens with the Loewe TV already selected, and the preview shows the remote control

#### Scenario: Several TVs
- **WHEN** two Loewe TVs are set up and the card is configured for the second one
- **THEN** every control of the card acts on the second TV only

### Requirement: An update reaches the browser
After an update of the integration and a restart of Home Assistant, a browser that had loaded the previous card SHALL run the new card the next time the page is loaded, without the user clearing a cache.

#### Scenario: Card changed by an update
- **WHEN** the card's file differs from the one before the restart
- **THEN** Home Assistant's pages load it from a different address, which contains the integration's version

#### Scenario: Companion app after an update (manual)
- **WHEN** the integration is updated, Home Assistant is restarted, and the dashboard is opened in the companion app
- **THEN** the app shows the new card, and the pull request records whether the app had to be restarted

### Requirement: The TV is the only required setting
The card SHALL be configured in Home Assistant's form editor. The TV SHALL be the only required setting; the form SHALL offer only Loewe TVs. Without a TV, or with an entity that does not exist or is not a Loewe TV, the card SHALL show a note saying so instead of controls.

#### Scenario: Only the TV selected
- **WHEN** the configuration contains nothing but the TV
- **THEN** the card shows all elements in their default order, all inputs of the TV, and a favourites list in the channel drop-down

#### Scenario: TV removed
- **WHEN** the configured entity no longer exists
- **THEN** the card shows a note that names the entity, and the rest of the dashboard works

### Requirement: The channel list can be chosen
The form SHALL let the user choose which of the TV's channel selects fills the drop-down. Without a choice, the card SHALL use the favourites list that holds the channel being watched. While no favourites list holds it (another channel, an input, or the TV is off), the card SHALL keep the list it used last in this browser, or else use the first one. A TV without favourites SHALL get its full lists in the same way.

#### Scenario: Another list chosen
- **WHEN** the select of the DVB-T favourites is configured
- **THEN** the drop-down holds exactly the options of that select, in the same order

#### Scenario: Two tuners and no choice
- **WHEN** the TV has favourites for DVB-T and for satellite, no list is configured, and a channel of the satellite favourites is watched
- **THEN** the drop-down holds the satellite favourites and shows the channel, with its logo

#### Scenario: Switched off after satellite
- **WHEN** no list is configured, a channel of the satellite favourites was watched, the TV is in standby and the page is loaded again
- **THEN** the drop-down still holds the satellite favourites

### Requirement: The inputs can be chosen
The form SHALL let the user choose which inputs the card offers, and in which order. Without a choice, the card SHALL offer every source of the media player. A chosen input that the TV does not list SHALL NOT be shown.

#### Scenario: Two inputs chosen
- **WHEN** the TV lists "TV", "HDMI 1" and "HDMI 2", and "HDMI 2" and "TV" are configured
- **THEN** the card offers "HDMI 2" and "TV", in this order

### Requirement: Elements can be chosen and ordered
The form SHALL let the user choose which elements the card shows, and in which order. The elements are power and channel, volume, programme, d-pad, navigation keys, colour keys, playback keys, inputs, digits and extras; this is also the default order. An empty choice SHALL show all elements.

#### Scenario: Elements removed and reordered
- **WHEN** the elements d-pad, power and channel, volume are configured in this order
- **THEN** a one-column card shows exactly these three, from top to bottom in this order

#### Scenario: Unknown element
- **WHEN** the YAML names an element that the card does not have
- **THEN** Home Assistant shows its error card with a message that names the element

### Requirement: The layout follows the width of the card
The card SHALL arrange itself by its own width, not by the width of the screen: one column below 600 px, two columns from 600 px, three from 900 px. Each element SHALL have a fixed column for each layout, and the user's order SHALL apply within a column.

#### Scenario: Wide card
- **WHEN** the card is 1000 px wide
- **THEN** it shows three columns, with power, volume, programme and playback keys in the first, d-pad, navigation and colour keys in the second, and inputs, digits and extras in the third

#### Scenario: Card becomes wider
- **WHEN** the card is shown at 390 px and the tablet is turned so that it is 700 px wide
- **THEN** it changes to two columns without being reloaded

#### Scenario: Narrow card on a wide screen
- **WHEN** the card is 400 px wide on a 1600 px wide screen
- **THEN** it shows one column

### Requirement: The card fits on a phone
With all elements in one column, the card SHALL be at most 640 px high at widths from 340 to 599 px, and nothing SHALL be cut off or need sideways scrolling, whatever the length of the programme title and description.

#### Scenario: Phone in portrait
- **WHEN** the card with all elements is shown 360 px wide, with a long title and description
- **THEN** it is at most 640 px high and no control reaches beyond the card's edge

#### Scenario: Used with one hand (manual)
- **WHEN** the card is used on a phone in portrait format with a real TV
- **THEN** all keys can be reached and hit without scrolling

### Requirement: Popups on narrow cards only
In one column, inputs, digits and extras SHALL each be a button that opens a popup; in two and three columns they SHALL be visible at once. The popups for inputs and extras SHALL close after a choice. The popup for digits SHALL stay open until it is closed, so that several digits can be entered.

#### Scenario: Channel number on a phone
- **WHEN** the user opens the digits on a narrow card and presses 1 and 2
- **THEN** the TV receives the keys 1 and 2, and the popup is still open

#### Scenario: Input on a phone
- **WHEN** the user opens the inputs on a narrow card and chooses "HDMI 1"
- **THEN** the TV switches to HDMI 1 and the popup closes

### Requirement: Keys reach the TV
Pressing a key on the card SHALL send the corresponding key of the TV's remote control once, when it is released. The back key SHALL send `end`. A key SHALL NOT be sent when the touch turns into scrolling the page.

#### Scenario: Navigation keys
- **WHEN** the user presses back, menu, home, info and EPG
- **THEN** the TV receives the keys `end`, `menu`, `media`, `info` and `epg`, once each and in this order

#### Scenario: Scrolling across the card
- **WHEN** a finger touches the d-pad and scrolls the page
- **THEN** the TV receives no key

#### Scenario: Reaction time (manual)
- **WHEN** a key is pressed on a phone at home
- **THEN** a real TV reacts without a delay that disturbs, and the pull request records the impression

### Requirement: Volume and cursor keys can be held
While volume up, volume down or a cursor key is held for longer than a short press, the TV SHALL go on receiving it as a held key until it is released. No further request SHALL be sent after the release, when the app goes into the background, when a request fails, or after 10 seconds.

#### Scenario: Volume held
- **WHEN** volume up is held for two seconds and released
- **THEN** the TV receives several held `vol_up` keys one after the other, never two at the same time, and none is sent after the release

#### Scenario: TV stops answering
- **WHEN** the TV does not accept a key while cursor down is held
- **THEN** no further key is sent although the finger is still down

#### Scenario: Other keys held
- **WHEN** the user holds menu for two seconds and releases it
- **THEN** the TV receives `menu` once

#### Scenario: Holding on a real TV (manual)
- **WHEN** volume and cursor keys are held on a phone, with the TV's speakers and with an amplifier
- **THEN** the TV moves on evenly and stops within about half a second of the release

### Requirement: The card shows the state of the TV
The card SHALL show whether the TV is in standby, is starting, did not start, or cannot be reached, each with its own text, as the Status sensor reports it. While the TV is on, it SHALL show the programme instead.

#### Scenario: Starting
- **WHEN** the TV cannot be reached and is switched on from the card
- **THEN** the card shows that the TV is starting until the TV is on

#### Scenario: Did not start
- **WHEN** the TV has not answered 90 seconds after it was switched on
- **THEN** the card shows that the TV did not answer, and power can be pressed again

#### Scenario: Status sensor disabled
- **WHEN** the user has disabled the Status sensor and the TV is off
- **THEN** the card shows the TV as off, with the same controls as in standby

### Requirement: Only working controls are active
Power SHALL be active whenever the TV's media player is available. While the TV is in standby, the channel drop-down SHALL be active too. All other controls SHALL be greyed out and inactive while the TV is off, starting or cannot be reached, and popups SHALL be closed.

#### Scenario: Standby
- **WHEN** the TV is in standby
- **THEN** power and the channel drop-down can be used, and every other control is inactive

#### Scenario: Channel chosen in standby
- **WHEN** the TV is in standby and a channel is chosen in the drop-down
- **THEN** the TV switches on with this channel, and the card shows that it is starting

#### Scenario: Unreachable
- **WHEN** the TV cannot be reached
- **THEN** only power can be used

### Requirement: Power follows the state
Power SHALL switch the TV on while it is in standby, did not start or cannot be reached, and off while it is on or starting. It SHALL look different while the TV is on.

#### Scenario: Switching on
- **WHEN** the TV cannot be reached and power is pressed
- **THEN** Home Assistant wakes the TV as with `media_player.turn_on`

#### Scenario: Switching off
- **WHEN** the TV is on and power is pressed
- **THEN** the TV goes into standby

### Requirement: Channel and logo
The drop-down SHALL show the channel being watched, also when it was changed elsewhere, and choosing a channel SHALL switch the TV to it. The channel's logo SHALL be shown next to it if there is one. If the TV shows something that is not in the list, no channel SHALL be shown as selected.

#### Scenario: Channel changed with the TV's remote
- **WHEN** the channel is changed on the TV to another channel of the list
- **THEN** the drop-down and the logo show the new channel once Home Assistant knows it

#### Scenario: On an input
- **WHEN** the TV shows HDMI 1
- **THEN** no channel is selected in the drop-down, and choosing one switches to it

### Requirement: Volume
The volume element SHALL show the volume level and whether the sound is muted, and SHALL have a mute key. It SHALL have a slider where the media player can set the volume to a level; otherwise it SHALL have volume keys instead. The level SHALL be brought up to date after volume keys were used on the card.

#### Scenario: TV speakers
- **WHEN** the sound plays on the TV speakers and the slider is moved to 30 %
- **THEN** the TV's volume is set to 30 % once, when the slider is released

#### Scenario: Amplifier without its own media player
- **WHEN** the sound plays through an amplifier and no amplifier media player is set up
- **THEN** there are volume keys instead of the slider, and they reach the TV as `vol_up` and `vol_down`

### Requirement: Switch between TV and amplifier
While the TV offers a choice of sound outputs, the volume element SHALL have a switch that shows which one plays the sound and changes it. Without a choice there SHALL be no switch.

#### Scenario: To the TV speakers
- **WHEN** the sound plays through the amplifier "AVR-X4000" and "TV" is pressed on the switch
- **THEN** the TV's sound output is switched to its own speakers, and the switch shows "TV"

#### Scenario: No amplifier
- **WHEN** the TV is on and lists no amplifier
- **THEN** the card has no switch

### Requirement: Programme
On a TV channel the card SHALL show the title and the description of the current programme, during a recording its title, and on an input the input's name. On a one-column card the description SHALL be shortened to fit; pressing it SHALL show the whole text. Texts from the TV SHALL be shown as plain text.

#### Scenario: TV channel
- **WHEN** the TV shows "Tagesschau" with a description
- **THEN** the card shows the title and the description

#### Scenario: Long description on a phone
- **WHEN** the description is longer than the space for it and is pressed
- **THEN** the whole description is shown in a popup

#### Scenario: Markup in a title
- **WHEN** the TV reports the title `<img src=x onerror=alert(1)>`
- **THEN** the card shows exactly these characters, and nothing is loaded or run

### Requirement: Playback keys
The playback keys rewind, play, pause, stop and fast forward SHALL work for recordings and for live TV. While a recording plays, they SHALL stand directly below the programme, if both are shown. During timeshift they SHALL stay in their place.

#### Scenario: Recording starts
- **WHEN** a recording starts to play while the card is open in one column
- **THEN** the playback keys move from their place to directly below the programme, and back when it ends

#### Scenario: Pausing a recording
- **WHEN** pause is pressed while a recording plays
- **THEN** the recording pauses on the TV and the media player shows `paused`

#### Scenario: Pausing live TV
- **WHEN** pause is pressed on a TV channel
- **THEN** the TV receives the recorder key `pause`, and no key on the card moves

### Requirement: Failures are shown
When Home Assistant reports that a key, a channel, an input or a sound output did not reach the TV, the user SHALL see Home Assistant's error message, and the card SHALL go on showing the actual state.

#### Scenario: Key not accepted
- **WHEN** the TV is shown as on but does not accept `menu`
- **THEN** Home Assistant's error message, which names the key, appears on the dashboard

#### Scenario: Channel not switched
- **WHEN** a channel is chosen and the TV does not switch
- **THEN** the error message appears and the drop-down shows the previous channel again

### Requirement: Usable with a screen reader and in every theme
Every control SHALL have a name for screen readers and SHALL work with the keyboard. The card SHALL take its colours from the Home Assistant theme, in light and dark mode; only the four colour keys SHALL have fixed colours.

#### Scenario: Named controls
- **WHEN** the card with all elements is shown
- **THEN** every button, slider and drop-down has an accessible name, and no two buttons outside popups share one, except the volume and channel keys that appear twice

#### Scenario: Dark mode
- **WHEN** Home Assistant is switched to dark mode
- **THEN** the card's background and text take the colours of the dark theme

### Requirement: Progress bar
The programme element SHALL show how far the programme or recording on the screen has got, in the same progress bar for live TV, timeshift and recordings. During timeshift the bar SHALL also show how far live TV has got. If the media player reports no position, there SHALL be no bar. The bar SHALL only show, not control.

#### Scenario: Live TV
- **WHEN** a programme of 60 minutes started 15 minutes ago
- **THEN** a quarter of the bar is filled, and it goes on filling without a change of the media player's state

#### Scenario: Timeshift
- **WHEN** a programme of 60 minutes is paused after 15 minutes, and 15 minutes have passed since
- **THEN** a quarter of the bar is filled, and a second part in another shade reaches to half of it

#### Scenario: The programme is over on live TV
- **WHEN** live TV has reached the next programme and the delayed picture has not
- **THEN** the part for live TV reaches to the end of the bar

#### Scenario: Recording
- **WHEN** a recording of 90 minutes, started from Home Assistant, is paused after 45 minutes
- **THEN** half of the bar is filled and it stands still

#### Scenario: Jump
- **WHEN** fast forward is pressed while live TV is watched with a delay
- **THEN** the bar stays and moves on with the picture

#### Scenario: Position not known
- **WHEN** fast forward was held during timeshift
- **THEN** there is no bar, and title and note are still shown

### Requirement: Paused and time-shifted are shown
The programme element SHALL show the note "Paused" while live TV or a recording is paused, and "Time-shifted" while live TV is watched with a delay. A known delay of at least one minute SHALL follow it, as in "Paused · 12 min behind live". On live TV and for a recording that plays there SHALL be no note.

#### Scenario: Live TV paused
- **WHEN** "Festkonzert" on "ZDF HD" has been paused for 12 minutes
- **THEN** the card shows title and channel as before, and the note "Paused · 12 min behind live"

#### Scenario: Played on
- **WHEN** play is pressed after the pause
- **THEN** the note changes to "Time-shifted · 12 min behind live"

#### Scenario: Delay not known
- **WHEN** fast forward was held during timeshift
- **THEN** the note is "Time-shifted" without a delay

#### Scenario: Back on live TV
- **WHEN** the TV is on live TV again
- **THEN** there is no note

#### Scenario: Nothing moves
- **WHEN** live TV is paused and played on, on a card with one column
- **THEN** no key changes its place when note and bar change

### Requirement: The stop key says what it does
During timeshift the stop key SHALL be named "Back to live", in its tooltip and for screen readers; otherwise "Stop". It SHALL send the same key in both cases.

#### Scenario: Back to live
- **WHEN** live TV is paused and "Back to live" is pressed
- **THEN** the TV receives the recorder key `stop`, and the key is named "Stop" again once the TV is on live TV

### Requirement: The state follows playback keys quickly
After a playback key was used on the card, the card SHALL have the state of the TV read again, instead of waiting for the next poll.

#### Scenario: Pause pressed on live TV
- **WHEN** pause is pressed on a TV channel and nothing else is pressed
- **THEN** the TV's state is read again about a second later, and the note "Paused" appears as soon as the TV reports the pause, within about 5 seconds
