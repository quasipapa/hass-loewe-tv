# Design

## Context

See proposal.md for the motivation and #31 for the exploration (layout tried on a phone, delivery tried on an empty Home Assistant 2026.12.3). What shapes the approach:

- **All data is there already.** The media player, the remote, the Status sensor, the channel selects and the sound output select belong to one device. The frontend knows each entity's device, platform and translation key, so the card finds the others from the media player alone.
- **`remote.send_command` cannot be cancelled.** A hold is one request with a number of `repeat` events (`remote-keys` spec). The archived design of `hold-remote-key` describes how a card holds a key of unknown length: short holds, one after the other.
- **The TV gets one request at a time**, with a 0.1 s pause after each; a key waits for a running poll.
- **CI has no TV, but a simulated one** (`tests/fake_tv.py`), with which the tests set the integration up as Home Assistant does.

Tried for this design on 2026-12-30 with a throwaway copy of the repository, a minimal card, Home Assistant 2026.12.3, `home-assistant-frontend` 20261125.7, Playwright 1.66.1 and headless Chromium:

| Question | Result |
| --- | --- |
| Can a browser use the Home Assistant instance of a pytest test, with `FakeTV` behind it? | Yes. A click on the card arrived in `fake_tv.accepted_keys`. |
| Card picker and form editor? | Both can be operated; the picker lists the card under "Community cards" on the tab "By card". |
| Duration | Card visible 0.8 s after the start of the test; 4 s for card, key press and dashboard editor, including 2.5 s of fixed waiting. |
| Existing tests with `http` and `frontend` as dependencies | All 450 pass with `home-assistant-frontend` installed. Without it, 127 fail and 103 end in errors: `No module named 'hass_frontend'`. |
| Size of the download | Chromium headless shell and ffmpeg: 297 MB on disk, 17 s. |

## Goals / Non-Goals

**Goals:**
- One JavaScript file that can be read and changed without a build step.
- Every scenario of the spec that is not marked "(manual)" runs in CI in a real browser.
- No key keeps running after the finger has left it, whatever goes wrong.

**Non-Goals:**
- Working around limits of the entities. The card shows what they report.
- Supporting browsers older than those Home Assistant 2024.7 supports.

## Decisions

### 1. Delivery: static path plus `add_extra_js_url`, registered once in `async_setup`
A new module `card.py` serves `frontend/loewe-remote-card.js` with `async_register_static_paths` and registers it with `add_extra_js_url`. It is called from `async_setup`, which runs once however many TVs there are, so nothing is registered twice.

The address is `/loewe/loewe-remote-card.js?v=<version>-<hash>`: the version from the manifest and the first 8 characters of the file's SHA-256, read in the executor. The version alone would do for releases. The hash also covers a file copied to Home Assistant for a manual check without a new version, where the browser would otherwise go on using the old card. Because the address changes with the content, the file is served with long-lived cache headers.

`manifest.json` gets `http` and `frontend` as `dependencies`. `StaticPathConfig` needs Home Assistant 2024.7.0, so `hacs.json` is raised.

Rejected:
- *A dashboard resource* (`lovelace` resources): can only be written in storage mode and stays behind when the integration is removed.
- *A separate repository for the card*: a second installation and versions that can drift apart.
- *`after_dependencies`*: only orders the start; without the frontend, the registration would fail.

### 2. Plain JavaScript with the browser's own elements
One ES module, a custom element with a shadow root, no Lit and no build step (decided in #31). From the frontend it uses only `ha-card`, `ha-icon` and `hass`. Buttons, drop-down, slider and popups are `<button>`, `<select>`, `<input type="range">` and `<dialog>`: they bring keyboard control, screen reader support and, on phones, the system's own channel picker.

Frontend components such as `ha-control-slider` or `ha-dialog` are loaded on demand, are not a public interface and change between releases.

The card builds its elements once per layout and configuration, and afterwards only changes texts and attributes, and only when one of its entities has changed. Texts from the TV are set with `textContent`, never as HTML.

### 3. Finding the entities
From the configured media player the card takes the device ID, and from `hass.entities` the entities of the same device with the platform `loewe`:

| Entity | Recognised by |
| --- | --- |
| Remote | domain `remote` |
| Status | domain `sensor`, translation key `status` |
| Sound output | domain `select`, translation key `sound_output` |
| Channel lists | all other `select` entities of the device |

Without a configured channel list, the candidates are the lists whose name starts with "Favourites" (a fixed text of the integration), else all lists, sorted by name. The card takes the one that has a current option, which means that it holds the channel being watched; else the one it used last, kept in the browser's `localStorage` per TV; else the first. The first plan was always to take the first list. On the maintainer's TV, with DVB-T and satellite favourites, that left the drop-down without the current channel. Renamed entities are found all the same, because entity IDs are not used.

Without the Status sensor (disabled by the user), a TV that is `off` counts as in standby. If it does not answer, choosing a channel then shows the select's own error.

Rejected: *deriving entity IDs from the media player's* (breaks when one is renamed); *a WebSocket command that returns the entities* (more code for data that the frontend already has).

### 4. Configuration
| Key | Form field | Default |
| --- | --- | --- |
| `entity` | entity selector, media players of the integration `loewe` | first Loewe media player (`getStubConfig`) |
| `channels` | entity selector, selects of `loewe` | see decision 3 |
| `inputs` | select, `multiple`, `reorder`, `custom_value` | all sources |
| `elements` | select, `multiple`, `reorder` | all, in the default order; `getStubConfig` lists them |

The names of the elements in YAML are `power`, `volume`, `programme`, `dpad`, `navigation`, `colours`, `playback`, `inputs`, `digits`, `extras`.

The card picker writes all elements into the configuration, because the form shows only what is in it: with an empty field, removing one element would mean adding the nine others.

`getConfigForm` is not given `hass`, but the input names and the selects to leave out (sound output) depend on it. The card reads it from the page's `<home-assistant>` element. If that ever fails, the input names can be typed (`custom_value`) and the channel field offers all selects of the integration; the card then ignores a select that is not a channel list. Inputs are stored by the name the TV shows. A name that follows a device plugged into HDMI can change; the input then disappears from the card until it is chosen again, which the README says.

Rejected: *an own editor element*: more code, and dragging would have to be built.

### 5. Layout by `ResizeObserver`, not container queries
In one column the user's order applies to all elements together; in several columns each element belongs to a column. That needs a different nesting in the DOM, not only different styles: in one CSS grid, rows of different columns would have to share their heights. A `ResizeObserver` on the card picks the layout and moves the element nodes.

| Width | Columns |
| --- | --- |
| below 600 px | all elements, inputs/digits/extras as buttons; neighbouring ones share a row |
| 600–899 px | power, volume, programme, playback, inputs / d-pad, navigation, colours, digits, extras |
| from 900 px | power, volume, programme, playback / d-pad, navigation, colours / inputs, digits, extras |

A column without elements is left out. While a recording plays (media player content type `episode`), playback is moved directly below programme. Both are in the same column in every layout.

For sections dashboards the card reports `getGridOptions` (12 columns, at least 6, automatic height) and `getLayoutOptions` for Home Assistant 2024.7 to 2024.10.

### 6. Which action a control calls
| Control | Action |
| --- | --- |
| All keys, volume keys included | `remote.send_command` |
| Power | `media_player.turn_on` / `turn_off` |
| Channel | `select.select_option` on the channel list |
| Slider, mute | `media_player.volume_set`, `volume_mute` |
| TV/amplifier | `select.select_option` on the sound output |
| Input | `media_player.play_media` with the input's name; for "TV" `media_player.select_source` |
| Play, pause, stop, rewind, fast forward | during a recording the media player's actions, else `remote.send_command` |

- *Volume keys not through `media_player.volume_up`*: on the TV's speakers it counts up from the last level that was polled, so a press right after a hold would jump back. After the last volume key the card calls `homeassistant.update_entity` once, after a pause of 1 s, so that the level follows; Home Assistant limits this to one poll per 10 s.
- *Inputs through `play_media`*: it fails with an error when the TV does not switch, whereas `select_source` only writes to the log. "TV" is not an input of the TV but the integration's own entry, which only `select_source` knows.
- *Recordings through the media player*: the TV does not report a pause; the media player knows about it only if the pause went through it.

Errors need no code of their own: `hass.callService` shows Home Assistant's message and rejects. The card then sets drop-down, slider and switch back to the reported state.

Extras are the keys Teletext, Recordings, Timer, Record, Picture, Sound, Aspect, PiP, TV and Radio (`ttx`, `recordings`, `timer`, `record`, `pic`, `sound`, `aspect`, `pip`, `tv_mode`, `radio_mode`). #36 leaves the selection open. Record is here and not with the playback keys, so that it is not hit by accident.

### 7. Pressing and holding
A key is sent on `click`, so on release. That works for touch, mouse, keyboard and screen readers alike, and a touch that turns into scrolling never sends a key. Sending on touch would react about 0.1 s sooner, but press keys while scrolling past the card.

Volume and cursor keys also react to being held: after 400 ms the card sends `remote.send_command` with `hold_secs: 0.4` (a press and two `repeat` events, so three steps), waits for the answer, waits until 0.5 s have passed since the previous one started, and repeats. The `click` that follows a hold is ignored. The loop ends on:

- `pointerup`, `pointerleave`, `pointercancel`, `lostpointercapture`
- `contextmenu`, except for a touch: Android reports every long touch as one while the finger is still down, so there it is only suppressed
- the page being hidden, the window losing focus, the card being removed or becoming inactive
- a failed action
- 10 seconds, as for `hold_secs`

A key that Enter holds down on a keyboard is sent once; the clicks that the browser goes on producing are ignored.

The key therefore overshoots by three steps at most. The three numbers are constants at the top of the file; the manual checks on a real TV confirmed them (2026-12-30).

Rejected: *one `hold_secs: 10` at the start*: cannot be stopped. *Single presses in a loop*: one step per request, too slow (#34). *Holding for channel up/down and all other keys*: a held toggle key could switch several times.

### 8. State of the TV
| Status sensor | Text | Active |
| --- | --- | --- |
| `on` | programme | everything |
| `standby` | "TV is off" | power (on), channel |
| `starting` | "TV is starting …" | power (off) |
| `start_failed` | "TV did not answer" | power (on) |
| `unreachable` | "TV cannot be reached" | power (on) |
| (media player unavailable) | "TV is not available in Home Assistant" | nothing |

The text takes the place of the programme. If the element programme is not shown, it stands below the power element, or at the top of the card, so that it is never missing. Inactive controls are `disabled` and greyed out; an open popup is closed. Each state also has its own icon.

The TV/amplifier switch is shown while its select is available, which is only while the TV is on.

### 9. Tests: one layer, a real browser against a real Home Assistant
`tests/test_remote_card.py` starts Home Assistant's own web server for the test's `hass` instance and opens a dashboard with Playwright's async interface in the same event loop. The dashboard comes from `hass_storage`, the TV from `fake_tv`, time from `clock`. A test acts in the browser and checks the browser and `fake_tv`, for example that `accepted_keys` holds the code of `end`.

A fixture in `tests/browser.py` holds what the prototype needed:

- the `onboarding` storage marked as done, and an access token in the browser's `localStorage`
- the integration `brands`, and a stand-in for the WebSocket command `recorder/info`; without them the frontend stays on its loading page
- `_base_components` of Home Assistant's service helper limited to the media player and remote modules, because others need packages the tests do not install
- every request to another address than the test's own is blocked, so the tests stay offline
- a screenshot in `test-results/` when a test fails; CI uploads it

Playwright waits for conditions itself, so tests contain no fixed pauses, except where a scenario is about time (holding).

The tests are part of `python -m pytest -q` and of the CI job `pytest`. This way they are a required check without changing the branch protection, the release workflow runs them too, and they cannot be skipped unnoticed: without Chromium they fail with Playwright's message on how to install it.

`home-assistant-frontend` is pinned in `requirements_test.txt` to the version that the tested Home Assistant asks for. A test compares the two and names the right version when they differ, and Dependabot is told to leave the package alone, because its newest version is usually not the one that fits.

Rejected:
- *The card on an empty page with an invented `hass` object*: faster by less than a second per test, but it only checks what we believe about Home Assistant, not that the picker, the form and the actions work.
- *jsdom with Node's test runner*: no layout, so none of the width, height and touch scenarios; and a second test toolchain.
- *A CI job of its own*: feedback in parallel, but a new required check that the maintainer has to add to the branch protection. Can be split off later if the job becomes slow.
- *WebKit and Firefox as well*: doubles the time for a card that uses only standard elements. The companion app on iOS (WebKit) is a manual check where an iPhone is at hand.
- *Comparing screenshots*: breaks with every Home Assistant release. Sizes and positions are measured instead.

## Risks / Trade-offs

- [The private function `_base_components` or the start-up requests of the frontend change with a Home Assistant release] → only the monthly Dependabot pull request fails, not users' installations; everything concerned is in one fixture.
- [The labels in the card picker and form change] → only one test operates them; all others configure the card through the dashboard's storage.
- [CI takes longer] → one test after the other, the job took 6:26 minutes instead of about 1:30, so CI runs the tests on all cores (`-n auto`). Chromium is downloaded in a few seconds.
- [`<home-assistant>` as source of `hass` in the form is a convention, not an interface] → falls back to typing the input names (decision 4).
- [First installation without a restart: a page that is already open does not know the card] → the README says to reload the page.
- [The TV works through held keys more slowly than the card sends them, and moves on after the release] → the pause between two holds is a constant, checked on a real TV before archiving (2026-12-30: unchanged).
- [Home Assistant 2024.7 is not tested; the card runs in CI on the current version only] → the functions used were checked in the source for #31; the README names the version.

## Migration Plan

Update and restart, as for every release. Dashboards with the README's old example keep working; the release notes mention the new card and the minimum Home Assistant version. Going back to the previous version leaves a card on the dashboard that Home Assistant shows as "Custom element doesn't exist".
