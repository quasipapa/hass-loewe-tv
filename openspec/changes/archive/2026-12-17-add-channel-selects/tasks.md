# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests are offline. Tests for the lists extend `tests/test_channel_lists.py` ("Verifies openspec/specs/channel-lists."); tests for the selects go in a new `tests/test_channel_selects.py` (docstring "Verifies openspec/specs/channel-selects."). New files start with the copyright and SPDX lines; every changed file gets its "Modified in 2026 by quasipapa …" line, or has it extended.

## 1. Complete reads

- [x] 1.1 Let the channel list request tell "failed" from "empty", keep each list's view ID in the loaded lists, and replace favourites and full lists in one step, only after a complete read (design decision 10). Verify with tests for the spec scenarios "TV stops answering during the read", "Incomplete first read" (the part on use) and "List emptied by the user", and that the existing channel list tests pass.

## 2. Stored lists

- [x] 2.1 Store the lists with Home Assistant's storage helper, one file per config entry, after a complete read and only when they changed (design decision 8). Verify with tests: the lists are stored after the first complete read, an unchanged read writes nothing, an incomplete read stores nothing.
- [x] 2.2 Load the stored lists during entry setup, before the first poll, including the channel index and logo listings; the first answered poll still reads the TV's lists. Verify with tests for "Restart while the TV is off", "First setup" and "Image cache turned off".
- [x] 2.3 Delete the stored lists when the entry is removed. Verify with a test for "TV removed".

## 3. Reading again at switch-on

- [x] 3.1 Reset the "was on" flag also when the TV counts as off because it does not answer. Verify with a test that a TV going from on to unreachable to on is recognised as switched on, and that a short dropout within the reconnect grace time is not.
- [x] 3.2 Start one background task per switch-on that waits 60 s and then reads the channel lists, without the AV inputs (design decision 9); cancel it on unload. Verify with tests for "Channel scan", "TV back from deep sleep" and "TV switched off again shortly after", that a poll finishes while the read is still waiting for the TV, and that no second task starts while one runs.
- [x] 3.3 README: change the description of `loewe.refresh_sources` (channel lists are read again at each switch-on, the action is for right away) and mention that the lists are kept across restarts. Verify that it matches the `channel-lists` spec.

## 4. Select entities

- [x] 4.1 Move the "<number>. <name>" text into a helper shared by the media browser and the selects, with the counter for repeated texts in the selects (design decision 3). Verify with tests for the four scenarios of "Options show number and name", and that the media browser tests pass unchanged.
- [x] 4.2 Add the `select` platform: one entity per list with unique ID from the view ID, name, options and icon, full lists disabled by default unless there are no favourites (design decisions 1, 2 and 4). Verify with tests for the scenarios of "One select entity per channel list" and "Full lists are disabled by default".
- [x] 4.3 Show the channel being watched as the state (design decision 5). Verify with tests for "Channel changed with the remote", "Channel in favourites and in the full list", "HDMI input", and for a recording and a TV that is off.
- [x] 4.4 Switch the TV on selection to the locator of the chosen list entry, update all listeners after success, and raise an error when the TV does not answer or does not accept it (design decision 6), with the error texts in `translations/en.json`. Verify with tests for "Channel in several lists", "TV cannot be reached" (no request sent) and "TV on but not answering".
- [x] 4.5 Add selects for lists that appear later and make the select of a missing list unavailable (design decision 7). Verify with tests for "Favourites edited on the TV", "Lists first known after setup", "List removed on the TV", "List renamed on the TV" and "Home Assistant restarted while the TV is off".
- [x] 4.6 Use the media player's proxied logo tile as entity picture (design decision 11). Verify with tests for "Channel with a logo" and "No channel", and that a disabled media player entity leaves the select without a picture and without an error.
- [x] 4.7 In standby, send the switch as well and follow the TV as after the power-on key (design decision 6); adapt the error text and the README section. Verify with tests for "TV in standby" (no power-on key), "TV off the network while it boots" and "Standby but not answering".

## 5. README: using the channel selects

- [x] 5.1 Add the selects to "What this fork changes" and to "Features" (one per list, options, current channel, full lists disabled by default). Verify that it matches the `channel-selects` spec.
- [x] 5.2 Add a section "Choosing channels from a list" with a short introduction and these examples, using `lounge_tv` entity names as the rest of the README does:
  - a tile card with the `select-options` feature and the channel logo (`show_entity_picture: true`),
  - an entities card with the favourites of two tuners,
  - an automation or button that calls `select.select_option`, with the note that option texts contain the channel number, and that `media_player.play_media` with the channel name survives renumbering.

  The section also says how to find the entity IDs, how to enable a full list, that a full list can hold hundreds of entries, what an unknown state means, and what happens when the TV is in standby or does not answer. Verify that each example is valid YAML and that its entity and action names exist in the integration.

## 6. Checks

- [x] 6.1 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.3.0 validate --all --strict`; both pass.
- [x] 6.2 Put the manual checks on a real Loewe TV into the pull request:
  - Choosing a channel in a favourites select and in a full-list select switches the TV; channel up and down then step through that list (spec "Switching from a dashboard").
  - Every README example, pasted into a dashboard with the real entity names, works as described; the tile shows the whole logo (spec "Picture on a tile card").
  - Home Assistant restarted with the TV off: selects and media browser show the channels.
  - Choosing a channel with the TV in standby switches it on with that channel (spec "Switched on with the chosen channel"); with the TV off at the mains it shows the error.
  - A favourite added on the TV appears after the next switch-on; switching channels and volume meanwhile is as quick as before (spec "Using the TV during the read").
  - After a channel scan, whether the selects keep their entity IDs (spec "Channel scan"); if not, the README says what to do.

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- A dashboard card with logos per channel and a search field is a separate idea, to be filed as an issue when the maintainer wants it.
