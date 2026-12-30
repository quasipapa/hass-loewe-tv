# Tasks

Each task: failing test first, then the code, then `python -m pytest -q` green. Tests are offline. New files start with the copyright and SPDX lines; `tests/test_remote_card.py` has the docstring "Verifies openspec/specs/remote-control-card.". `__init__.py` gets its "Modified in 2026 by quasipapa …" line extended.

## 1. Browser tests and delivery

- [x] 1.1 Add `home-assistant-frontend` (the version Home Assistant's `frontend` manifest asks for) and `playwright` to `requirements_test.txt`, exclude the former in `.github/dependabot.yml`, and add a test that compares the pinned version with the manifest and names the right one. Verify in a fresh virtual environment that the existing tests pass.
- [x] 1.2 Add `card.py` and a card that shows only its title, call it from `async_setup`, and set `dependencies` in `manifest.json` and 2024.7.0 in `hacs.json` (design decision 1). Verify with tests that the file is served, that its address contains the version and changes with the content, and that two TVs register it once; run hassfest in CI.
- [x] 1.3 Add the fixture in `tests/browser.py` (design decision 9). Verify with a test that a dashboard shows the card, that a request to another address is blocked, and that a failing test leaves a screenshot.
- [x] 1.4 Install Chromium in the `pytest` job, cache it, and upload `test-results/` on failure. Add `test-results/` to `.gitignore`, and the command that installs Chromium to the test instructions in `AGENTS.md`. Verify that the job is green on the branch and note its duration before and after.

## 2. Keys and layout

- [x] 2.1 Find the entities of the configured TV, and show the notes for a missing or wrong entity (design decision 3). Verify with tests for renamed entities, two TVs, and "TV removed".
- [x] 2.2 Add d-pad, navigation, colour, digit, extras and playback keys, sent on release (design decisions 6 and 7). Verify with tests for "Keys reach the TV", with touch for "Scrolling across the card", and that every key name exists in the integration.
- [x] 2.3 Hold volume and cursor keys (design decision 7). Verify with tests for "Volume and cursor keys can be held", for each reason that ends a hold, and that the `click` after a hold sends nothing.
- [x] 2.4 Choose and order elements, the three layouts, and the popups (design decision 5). Verify with tests for "Elements can be chosen and ordered", "The layout follows the width of the card", "The card fits on a phone" at 340, 360, 390 and 599 px, and "Popups on narrow cards only".

## 3. State and controls

- [x] 3.1 Show the state of the TV and activate only what works (design decision 8). Verify with tests for "The card shows the state of the TV", "Only working controls are active" and "Power follows the state", using `fake_tv` and `clock`.
- [x] 3.2 Add the channel drop-down with logo. Verify with tests for "Channel and logo", "The channel list can be chosen", "Channel chosen in standby" and "Channel not switched".
- [x] 3.3 Add volume level, slider, mute, volume keys and the TV/amplifier switch (design decision 6). Verify with tests for "Volume" and "Switch between TV and amplifier", and that a hold is followed by one update of the level.
- [x] 3.4 Add programme, inputs and the behaviour during recordings. Verify with tests for "Programme" (including "Markup in a title"), "The inputs can be chosen" and "Playback keys".
- [x] 3.5 Verify "Failures are shown" and "Usable with a screen reader and in every theme" with tests in light and dark mode; fix what they find.

## 4. Card picker, form and documentation

- [x] 4.1 Add the entry for the card picker with preview, the default configuration, the form with English labels, and the size for sections dashboards (design decisions 4 and 5). Verify with a test that goes through picker and form as in "Adding the card", removes an element, saves, and finds the change in the stored dashboard.
- [x] 4.2 README: replace "Dashboard example" with the card (adding it, options with a YAML example, the states, holding keys, reloading the page after the first installation, inputs whose name changes); add the card to "What this project adds" and "Features"; `end` "(one step back)" and the alias text in "Key names"; the minimum Home Assistant version. Add a screenshot of the card with invented programme data. Verify that the YAML example is used by a test, that all links in the README work, and that the screenshot shows no details of a home.

## 5. Checks

- [x] 5.1 Run `python -m pytest -q` three times in a row (a browser test that fails now and then is fixed, not repeated) and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict`; all pass.
- [x] 5.2 Put the manual checks on a real Loewe TV into the pull request, for the maintainer to carry out before the change is archived, and adjust the constants of design decision 7 if needed:
  - Companion app: the card appears after the installation; after a change of the file and a restart, the app shows the new card. Does the app have to be restarted?
  - On a phone: all keys can be reached and hit without scrolling; the reaction time does not disturb.
  - Hold volume up/down (TV speakers and amplifier) and the cursor in the channel list: even movement, stop within about half a second. Lock the phone while holding: the movement stops.
  - Switch on from standby and from deep standby; the texts change as described.
  - Switch between TV and amplifier; the slider or the volume keys appear as described.
  - Play, pause and stop a recording; the playback keys move up and back.
  - Tablet or notebook: two and three columns, light and dark theme.

## Workflow follow-up

- Archive the change in the same pull request as the implementation, after the manual checks.
- Close issue #36 through the pull request ("Closes #36") and mention in #32 how a card is delivered and tested.
- Release notes: the new card, and the minimum Home Assistant version 2024.7.0.
