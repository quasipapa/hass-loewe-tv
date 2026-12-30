# Proposal

## Why

A remote control on a dashboard needs three third-party cards today and a long YAML block with the entity name in three places (README, "Dashboard example"). The exploration in #31 found no technical obstacle to a card that comes with the integration, and its three prerequisites are released in 1.9.0: holding a key (#34), switching the sound output (#33), and telling starting and unreachable apart (#35).

## What Changes

- **New dashboard card "Loewe TV remote"** (`custom:loewe-remote-card`), delivered with the integration. It appears in the dashboard's card picker without a manually added resource; selecting the TV is enough.
- **Elements**, in their default order: power with channel logo and channel drop-down; volume, mute and TV/amplifier switch; programme; d-pad with volume and channel keys; back, menu, home, info, EPG; colour keys; playback keys; inputs; digits; extras.
- **Configuration in Home Assistant's form editor**: the TV, the channel list for the drop-down, the inputs to offer, and which elements are shown in which order.
- **Layout by the width of the card**: one column on a phone, with inputs, digits and extras in popups; two or three columns on wider cards, with everything visible.
- **TV not on**: standby, starting, a failed start and unreachable look different, and only what works in that state can be pressed.
- **Held keys**: volume and cursor keys keep moving while they are held and stop when they are released.
- **BREAKING** Minimum Home Assistant version 2024.7.0 instead of 2024.6.0 (`hacs.json`), and the integration now needs Home Assistant's `http` and `frontend` integrations, which every installation with a user interface has.
- **Browser tests in CI**: the card is tested in a real browser against a real Home Assistant with its frontend, and the simulated TV of the existing tests.
- **README**: the example with three third-party cards is replaced by this card, and the key table says that `end` goes one step back instead of "exit".

Out of scope:

- Sound modes of the amplifier and keyboard shortcuts on a notebook ("Later" in #36).
- The programme guide card (#32).
- Programme artwork on the card. The README example it replaces shows it as the background; #36 does not list it.
- Translations: the card's own texts are English, like the rest of the integration.
- Colours, sizes, own keys or own columns as options. The card follows the Home Assistant theme.

## Capabilities

### New Capabilities
- `remote-control-card`: a dashboard card that comes with the integration and works as the TV's remote control: how it is delivered and configured, what it shows in each state of the TV, and what its controls do.

### Modified Capabilities

(none; the card uses the entities and actions specified in `remote-keys`, `tv-status`, `sound-output`, `channel-selects` and `volume-control` as they are)

## Impact

- Code: a new JavaScript file and a small Python module that serves and registers it, called from `async_setup` in `__init__.py`; `manifest.json` (`dependencies`); `hacs.json`.
- Tests: `requirements_test.txt` gets `home-assistant-frontend` (needed by every test that sets the integration up, because of the new dependency) and `playwright`. The `pytest` job in CI installs Chromium. Nobody installing the integration needs either.
- TV traffic: the same requests as from the entities today. While a key is held, one request after the other; after a volume key, one additional poll at most every 10 seconds.
- Home Assistant: no new entities, options or actions. The browser loads one more file on every dashboard.
- Existing dashboards, including the README's old example, keep working.
