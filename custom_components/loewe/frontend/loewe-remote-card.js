// Copyright 2026 quasipapa
// SPDX-License-Identifier: Apache-2.0
//
// Dashboard card "Loewe TV remote": the TV's remote control.
// Plain JavaScript without a build step; card.py serves this file and has the frontend load it.
// Of the frontend it uses only <ha-card>, <ha-icon> and the hass object.

const TYPE = "loewe-remote-card";
const PLATFORM = "loewe";

// Holding a key, in milliseconds unless noted. remote.send_command cannot be stopped, so a
// key of unknown length is a chain of short holds of HOLD_SECS seconds, one every HOLD_INTERVAL.
const HOLD_DELAY = 400; // a longer press is a hold
const HOLD_SECS = 0.4;
const HOLD_INTERVAL = 500;
const HOLD_LIMIT = 10000;
const HOLD_KEYS = new Set(["vol_up", "vol_down", "up", "down", "left", "right"]);

// After the last volume or playback key, the TV's state is read again
const STATE_DELAY = 1000;

// While something plays, the progress bar moves on this often
const PROGRESS_INTERVAL = 5000;

// From these widths of the card on, it has two and three columns
const TWO_COLUMNS = 600;
const THREE_COLUMNS = 900;

// The elements in their default order; `columns` is their place with two and with three columns
const ELEMENTS = {
  power: { label: "Power and channel", columns: [0, 0] },
  volume: { label: "Volume", columns: [0, 0] },
  programme: { label: "Programme", columns: [0, 0] },
  dpad: { label: "D-pad, volume and channel keys", columns: [1, 1] },
  navigation: { label: "Back, menu, home, info, EPG", columns: [1, 1] },
  colours: { label: "Colour keys", columns: [1, 1] },
  playback: { label: "Playback keys", columns: [0, 0] },
  inputs: { label: "Inputs", columns: [0, 2], popup: "mdi:video-input-hdmi" },
  digits: { label: "Digits", columns: [1, 2], popup: "mdi:dialpad" },
  extras: { label: "Extras", columns: [1, 2], popup: "mdi:dots-horizontal" },
};

// What the card says while the TV is not on: the Status sensor's values, and `unavailable`
const STATES = {
  standby: { text: "TV is off", icon: "mdi:power-standby" },
  starting: { text: "TV is starting …", icon: "mdi:timer-sand" },
  start_failed: { text: "TV did not answer", icon: "mdi:alert-circle-outline" },
  unreachable: { text: "TV cannot be reached", icon: "mdi:lan-disconnect" },
  unavailable: { text: "TV is not available in Home Assistant", icon: "mdi:help-circle-outline" },
};

// Keys as [key name for remote.send_command, name, icon]
const NAVIGATION = [
  ["end", "Back", "mdi:arrow-left"],
  ["menu", "Menu", "mdi:menu"],
  ["media", "Home", "mdi:home"],
  ["info", "Info", "mdi:information-outline"],
  ["epg", "EPG", "mdi:television-guide"],
];
const COLOURS = [
  ["red", "Red"],
  ["green", "Green"],
  ["yellow", "Yellow"],
  ["blue", "Blue"],
];
const EXTRAS = [
  ["ttx", "Teletext", "mdi:text-box-outline"],
  ["recordings", "Recordings", "mdi:filmstrip-box-multiple"],
  ["timer", "Timer", "mdi:timer-outline"],
  ["record", "Record", "mdi:record-rec"],
  ["pic", "Picture", "mdi:image-outline"],
  ["sound", "Sound", "mdi:music-note"],
  ["aspect", "Aspect", "mdi:aspect-ratio"],
  ["pip", "PiP", "mdi:picture-in-picture-bottom-right"],
  ["tv_mode", "TV", "mdi:television", "TV mode"],
  ["radio_mode", "Radio", "mdi:radio", "Radio mode"],
];
// Playback keys, each with the media player's action for a recording
const PLAYBACK = [
  ["rewind", "Rewind", "mdi:rewind", "media_previous_track"],
  ["play", "Play", "mdi:play", "media_play"],
  ["pause", "Pause", "mdi:pause", "media_pause"],
  ["stop", "Stop", "mdi:stop", "media_stop"],
  ["fast_forward", "Fast forward", "mdi:fast-forward", "media_next_track"],
];

const PLAYBACK_KEYS = new Set(PLAYBACK.map(([key]) => key));

const FEATURE_VOLUME_SET = 4; // MediaPlayerEntityFeature.VOLUME_SET

const STYLE = `
  :host { display: block; }
  .width { height: 0; }
  ha-card { padding: 12px; box-sizing: border-box; color: var(--primary-text-color); }
  [hidden] { display: none !important; }
  .columns { display: flex; gap: 24px; align-items: flex-start; }
  .column { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; gap: 8px; }
  .row { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 6px; }

  button, select {
    font: inherit; font-size: 14px; color: var(--primary-text-color);
    border: 0; border-radius: 12px; margin: 0; min-width: 0; height: 44px;
    background: var(--secondary-background-color);
    touch-action: manipulation; -webkit-tap-highlight-color: transparent;
  }
  button {
    display: flex; align-items: center; justify-content: center; gap: 6px; padding: 0 6px;
    cursor: pointer; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none;
  }
  button > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  button:active:enabled { background: var(--divider-color); }
  button:disabled, select:disabled, input:disabled { opacity: 0.4; cursor: default; }
  button[aria-pressed="true"], .power.on { background: var(--primary-color); color: var(--text-primary-color); }
  button:focus-visible, select:focus-visible, input:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px;
  }
  ha-icon { flex: none; pointer-events: none; --mdc-icon-size: 24px; }

  .top { display: flex; gap: 8px; align-items: center; }
  .power { flex: none; width: 52px; }
  .top img { flex: none; width: 52px; height: 44px; object-fit: contain; }
  .channel { flex: 1; min-width: 0; position: relative; }
  .channel select { width: 100%; padding: 0 8px; text-overflow: ellipsis; }
  .channel option { background: var(--card-background-color); color: var(--primary-text-color); }
  .channel span {
    position: absolute; inset: 0 32px 0 12px; line-height: 44px; font-size: 14px;
    color: var(--secondary-text-color); pointer-events: none;
  }

  .volume { display: flex; gap: 8px; align-items: center; }
  .volume > button { flex: none; width: 44px; }
  .volume input { flex: 1; min-width: 0; margin: 0; height: 44px; accent-color: var(--primary-color); touch-action: pan-y; }
  .level { flex: none; width: 4ch; text-align: right; font-size: 14px; }
  .volume > .grow { flex: 1; width: auto; }
  .switch { display: flex; flex: 0 1 auto; min-width: 0; max-width: 45%; border-radius: 12px; background: var(--secondary-background-color); }
  .switch button { flex: 0 1 auto; padding: 0 10px; }

  .programme { display: flex; flex-direction: column; justify-content: center; min-height: 58px; }
  .title { font-weight: 500; font-size: 15px; line-height: 20px; overflow-wrap: anywhere; }
  .text { font-size: 13px; line-height: 18px; color: var(--secondary-text-color); overflow-wrap: anywhere; white-space: pre-line; }
  .one .title { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
  .one .title.short { -webkit-line-clamp: 1; }
  /* Room for the title, the bar and two lines, so that no key moves when the note comes and goes */
  .one .programme { min-height: 68px; }
  .bar { flex: none; position: relative; height: 4px; margin: 3px 0; border-radius: 2px; overflow: hidden; background: var(--divider-color); }
  .bar.empty { visibility: hidden; }
  .bar div { position: absolute; inset: 0 auto 0 0; background: var(--primary-color); }
  .bar .live { opacity: 0.45; }
  .hint { display: flex; gap: 4px; align-items: center; min-height: 18px; font-size: 13px; line-height: 18px; }
  .hint ha-icon { --mdc-icon-size: 16px; }
  .hint span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  button.text { display: block; width: 100%; height: auto; padding: 0; background: none; border-radius: 4px; text-align: start; }
  button.text:active:enabled { background: none; }
  button.text > span { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; white-space: normal; }
  button.text.short > span { -webkit-line-clamp: 1; }
  .status { display: flex; gap: 8px; align-items: center; font-size: 15px; line-height: 20px; }

  .dpad {
    display: grid; gap: 6px; width: 100%; max-width: 420px; margin: 0 auto;
    grid-template: repeat(3, 48px) / minmax(0, 1fr) 6px repeat(3, minmax(0, 1.2fr)) 6px minmax(0, 1fr);
  }
  .dpad button { height: 48px; }
  .dpad > ha-icon { place-self: center; color: var(--secondary-text-color); }
  .colours button { height: 32px; }
  .red { background: #d32f2f; }
  .green { background: #388e3c; }
  .yellow { background: #fbc02d; }
  .blue { background: #1976d2; }
  .colours button:active:enabled { filter: brightness(0.8); }

  .panel { display: grid; gap: 6px; grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); }
  .panel.digits { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .panel.digits button { font-size: 18px; }
  .panel.digits button:last-child { grid-column: 2; }
  .popup { width: 100%; }

  dialog {
    padding: 0; border: 0; border-radius: 16px; width: min(400px, calc(100vw - 32px)); max-height: 80vh;
    background: var(--card-background-color); color: var(--primary-text-color);
  }
  dialog::backdrop { background: black; opacity: 0.4; }
  .content { padding: 16px; }
  .head { display: flex; gap: 8px; align-items: center; justify-content: space-between; margin-bottom: 12px; font-weight: 500; overflow-wrap: anywhere; }
  .head button { flex: none; width: 44px; }
  .note { padding: 8px 4px; overflow-wrap: anywhere; }
`;

/** Create an element with attributes and children; `true` sets an attribute without a value. */
function h(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) attr(node, name, value);
  node.append(...children);
  return node;
}

/** Set an attribute if it changes; false and undefined remove it. */
function attr(node, name, value) {
  if (value === undefined || value === false) node.removeAttribute(name);
  else if (node.getAttribute(name) !== String(value === true ? "" : value)) {
    node.setAttribute(name, value === true ? "" : value);
  }
}

/** Set a text if it changes. Never as HTML: titles and names come from broadcasters. */
function text(node, value) {
  if (node.textContent !== value) node.textContent = value;
}

const icon = (name) => h("ha-icon", { icon: name });
const label = (value) => {
  const node = h("span");
  node.textContent = value;
  return node;
};
const wait = (time) => new Promise((resolve) => setTimeout(resolve, Math.max(0, time)));
const sameList = (a, b) => a.length === b.length && a.every((item, index) => item === b[index]);
const domain = (entityId) => entityId.split(".")[0];

/** The entities of all Loewe TVs, as the frontend knows them from the entity registry. */
const loeweEntities = (hass) => Object.values(hass?.entities ?? {}).filter((entity) => entity.platform === PLATFORM);
const isSoundOutput = (entity) => domain(entity.entity_id) === "select" && entity.translation_key === "sound_output";
const isChannelList = (entity) => domain(entity.entity_id) === "select" && !isSoundOutput(entity);

class LoeweRemoteCard extends HTMLElement {
  constructor() {
    super();
    // The width is measured on a line of its own, whose size does not depend on what the card shows
    this._ruler = h("div", { class: "width" });
    this._card = h("ha-card");
    this._status = h("div", { class: "status", role: "status", hidden: true }, icon(""), label(""));
    this._resize = new ResizeObserver(([entry]) => {
      this._width = entry.contentRect.width;
      this._render();
    });
    this._endHold = this._endHold.bind(this);
    this._visibility = () => document.hidden && this._endHold();

    const style = h("style");
    style.textContent = STYLE;
    this.attachShadow({ mode: "open" }).append(style, this._ruler, this._card);
    // While Enter is held, browsers go on clicking; a key is pressed once
    this.shadowRoot.addEventListener("keydown", (event) => {
      if (event.repeat && event.key === "Enter" && event.target.closest("button")) event.preventDefault();
    });
  }

  // ---------- What Home Assistant calls ----------

  static getStubConfig(hass) {
    const tv = loeweEntities(hass).find((entity) => domain(entity.entity_id) === "media_player");
    // The elements are listed so that the form shows them, to be dragged and removed
    return { ...(tv && { entity: tv.entity_id }), elements: Object.keys(ELEMENTS) };
  }

  static getConfigForm() {
    // The form is not given hass. Without it, inputs can still be typed.
    const hass = document.querySelector("home-assistant")?.hass;
    const entities = loeweEntities(hass);
    const inputs = new Set(entities.flatMap(({ entity_id }) => hass.states[entity_id]?.attributes.source_list ?? []));
    const labels = { entity: "TV", channels: "Channel list", inputs: "Inputs", elements: "Elements" };
    const helpers = {
      channels: "The channels in the drop-down. Empty: the favourites with the channel being watched.",
      inputs: "The inputs to offer, in this order. Empty: all inputs.",
      elements: "What the card shows, in this order. Empty: everything.",
    };
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { filter: { integration: PLATFORM, domain: "media_player" } } },
        },
        {
          name: "channels",
          selector: {
            entity: {
              filter: { integration: PLATFORM, domain: "select" },
              exclude_entities: entities.filter(isSoundOutput).map((entity) => entity.entity_id),
            },
          },
        },
        {
          name: "inputs",
          selector: { select: { multiple: true, reorder: true, custom_value: true, options: [...inputs] } },
        },
        {
          name: "elements",
          selector: {
            select: {
              multiple: true,
              reorder: true,
              options: Object.entries(ELEMENTS).map(([value, element]) => ({ value, label: element.label })),
            },
          },
        },
      ],
      computeLabel: (field) => labels[field.name],
      computeHelper: (field) => helpers[field.name],
    };
  }

  setConfig(config) {
    for (const name of ["elements", "inputs"]) {
      if (config[name] != null && !Array.isArray(config[name])) throw new Error(`"${name}" must be a list`);
    }
    const unknown = (config.elements ?? []).find((element) => !Object.hasOwn(ELEMENTS, element));
    if (unknown !== undefined) {
      throw new Error(`Unknown element "${unknown}". Elements: ${Object.keys(ELEMENTS).join(", ")}`);
    }
    this._config = {
      entity: config.entity,
      channels: config.channels,
      inputs: (config.inputs ?? []).map(String),
      elements: config.elements?.length ? [...new Set(config.elements)] : Object.keys(ELEMENTS),
    };
    this._build();
    this._render();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    // Called for every change of any entity in Home Assistant
    if (
      !before ||
      before.entities !== hass.entities ||
      this._watched?.some((entityId) => before.states[entityId] !== hass.states[entityId])
    ) {
      this._render();
    }
  }

  getCardSize() {
    return 2 + (this._config?.elements.length ?? 0);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  // Sections dashboards of Home Assistant 2024.7 to 2024.10
  getLayoutOptions() {
    return { grid_columns: 4, grid_min_columns: 2 };
  }

  connectedCallback() {
    this._resize.observe(this._ruler);
    window.addEventListener("blur", this._endHold);
    document.addEventListener("visibilitychange", this._visibility);
  }

  disconnectedCallback() {
    this._resize.disconnect();
    window.removeEventListener("blur", this._endHold);
    document.removeEventListener("visibilitychange", this._visibility);
    clearTimeout(this._stateTimer);
    clearTimeout(this._progressTimer);
    this._endHold();
    this._closePopups();
  }

  // ---------- The TV and its entities ----------

  /** The TV's entities by what the card needs them for, or a note why there are none. */
  _find() {
    const { entity, channels } = this._config;
    const { states, entities } = this._hass;
    if (!entity) return { note: "Choose a Loewe TV in the settings of this card." };
    if (!states[entity]) return { note: `${entity} does not exist. Choose a Loewe TV in the settings of this card.` };
    const player = entities[entity];
    if (domain(entity) !== "media_player" || player?.platform !== PLATFORM) {
      return { note: `${entity} is not a Loewe TV. Choose one in the settings of this card.` };
    }
    const own = loeweEntities(this._hass).filter((other) => other.device_id === player.device_id);
    const id = (matches) => own.find(matches)?.entity_id;

    const lists = own.filter(isChannelList).sort((a, b) => (a.name ?? "").localeCompare(b.name ?? ""));
    return {
      player: entity,
      remote: id((other) => domain(other.entity_id) === "remote"),
      status: id((other) => domain(other.entity_id) === "sensor" && other.translation_key === "status"),
      sound: id(isSoundOutput),
      channels: lists.find((list) => list.entity_id === channels)?.entity_id ?? this._listInUse(lists),
      lists: lists.map((other) => other.entity_id),
    };
  }

  /** Without a configured list: the favourites with the channel being watched, else those used last. */
  _listInUse(lists) {
    const usable = lists.filter((list) => this._available(list.entity_id));
    const favourites = usable.filter((list) => list.name?.startsWith("Favourites"));
    const candidates = (favourites.length ? favourites : usable).map((list) => list.entity_id);
    const watched = candidates.filter((id) => this._hass.states[id].state !== "unknown");
    const key = `${TYPE}.${this._config.entity}`;
    const last = localStorage.getItem(key);
    if (!watched.length) return candidates.includes(last) ? last : (candidates[0] ?? lists[0]?.entity_id);
    const current = watched.includes(last) ? last : watched[0];
    if (current !== last) localStorage.setItem(key, current);
    return current;
  }

  _available(entityId) {
    const state = this._hass.states[entityId]?.state;
    return state !== undefined && state !== "unavailable";
  }

  /** "on", or a key of STATES. */
  _state() {
    const { player, status } = this._tv;
    if (!this._available(player)) return "unavailable";
    const reported = this._available(status) && this._hass.states[status].state;
    if (reported === "on" || Object.hasOwn(STATES, reported)) return reported;
    // Without the sensor, an off TV counts as in standby
    return this._hass.states[player].state === "off" ? "standby" : "on";
  }

  get _player() {
    return this._hass.states[this._tv.player];
  }

  /** Live TV is paused, or watched with a delay. */
  get _timeshift() {
    return this._player.attributes.timeshift === true;
  }

  get _recording() {
    return this._player.attributes.media_content_type === "episode";
  }

  // ---------- Actions ----------

  /** Whether the action succeeded; if not, Home Assistant has shown its error message. */
  async _call(action, entityId, data = {}, notify = true) {
    try {
      await this._hass.callService(...action.split("."), data, { entity_id: entityId }, notify);
      return true;
    } catch {
      return false;
    }
  }

  _sendKey(key, options = {}) {
    const changesState = key.startsWith("vol_") || PLAYBACK_KEYS.has(key);
    if (changesState) clearTimeout(this._stateTimer);
    this._sending = this._call("remote.send_command", this._tv.remote, { command: key, ...options }).then((sent) => {
      if (sent && changesState) this._readStateSoon();
      return sent;
    });
    return this._sending;
  }

  /** Several keys in a row lead to one update. */
  _readStateSoon() {
    clearTimeout(this._stateTimer);
    if (!this.isConnected) return;
    this._stateTimer = setTimeout(
      () => this._call("homeassistant.update_entity", this._tv.player, {}, false),
      STATE_DELAY,
    );
  }

  /** One of the media player's playback actions. */
  async _control(action) {
    clearTimeout(this._stateTimer);
    if (await this._call(`media_player.${action}`, this._tv.player)) this._readStateSoon();
  }

  /** Run an action for a control that shows its choice already; then show the actual state. */
  async _choose(control, ...call) {
    control.pending = (control.pending ?? 0) + 1;
    await this._call(...call);
    control.pending -= 1;
    this._render();
  }

  // ---------- Holding a key ----------

  _makeHoldable(button, key) {
    button.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || !event.isPrimary) return;
      this._endHold();
      this._heldButton = undefined;
      const hold = { touch: event.pointerType === "touch" };
      hold.timer = setTimeout(() => this._keepSending(key, button, hold), HOLD_DELAY);
      this._hold = hold;
    });
    for (const end of ["pointerup", "pointerleave", "pointercancel", "lostpointercapture"]) {
      button.addEventListener(end, this._endHold);
    }
    button.addEventListener("contextmenu", (event) => {
      // Android reports every long touch as a request for the context menu, while the finger is
      // still down. With a mouse the menu opens, and the release may never arrive.
      if (this._hold?.touch) event.preventDefault();
      else this._endHold();
    });
  }

  async _keepSending(key, button, hold) {
    this._heldButton = button;
    const start = performance.now();
    await this._sending; // a key still on its way, so that the TV never gets two at a time
    while (this._hold === hold && performance.now() - start < HOLD_LIMIT) {
      const sent = performance.now();
      if (!(await this._sendKey(key, { hold_secs: HOLD_SECS }))) break;
      await wait(sent + HOLD_INTERVAL - performance.now());
    }
  }

  _endHold() {
    clearTimeout(this._hold?.timer);
    this._hold = undefined;
  }

  // ---------- Building the elements ----------

  _button(name, onClick, ...children) {
    const button = h("button", { type: "button", "aria-label": name }, ...children);
    button.addEventListener("click", onClick);
    return button;
  }

  _iconButton(name, iconName, onClick) {
    const button = this._button(name, onClick, icon(iconName));
    button.title = name;
    return button;
  }

  /** A key of the remote control, active while the TV is on. */
  _key(key, name, ...children) {
    const button = this._button(name, (event) => {
      const held = this._heldButton === button && event.detail > 0; // detail 0: keyboard
      this._heldButton = undefined;
      if (held) return;
      this._sendKey(key);
      if (button.closest(".panel.extras")) this._closePopups();
    }, ...children);
    if (HOLD_KEYS.has(key)) this._makeHoldable(button, key);
    this._keys.push(button);
    return button;
  }

  _iconKey(key, name, iconName) {
    const button = this._key(key, name, icon(iconName));
    button.title = name;
    return button;
  }

  /** Build everything once per configuration; afterwards only texts and attributes change. */
  _build() {
    this._endHold();
    this._closePopups();
    this._keys = []; // buttons that need the TV on and its remote entity
    this._controls = []; // buttons that need the TV on
    this._popups = {};
    this._parts = {};
    this._layoutKey = undefined;
    this._elements = Object.fromEntries(
      this._config.elements.map((name) => {
        const element = ELEMENTS[name].popup ? this._buildPopup(name) : this[`_build_${name}`]();
        attr(element, "data-element", name);
        return [name, element];
      }),
    );
  }

  _build_power() {
    const power = this._iconButton("Turn TV on", "mdi:power", () => {
      const off = ["on", "starting"].includes(this._state());
      this._call(`media_player.${off ? "turn_off" : "turn_on"}`, this._tv.player);
    });
    power.className = "power";
    const logo = h("img", { alt: "", hidden: true });
    logo.addEventListener("error", () => attr(logo, "hidden", true));
    const select = h("select", { "aria-label": "Channel" });
    select.addEventListener("change", () =>
      this._choose(select, "select.select_option", this._tv.channels, { option: select.value }),
    );
    const placeholder = h("span", { "aria-hidden": "true" }, "Channel");
    Object.assign(this._parts, { power, logo, select, placeholder });
    return h("div", { class: "top" }, power, logo, h("div", { class: "channel" }, select, placeholder));
  }

  _build_volume() {
    const mute = this._iconButton("Mute", "mdi:volume-high", () =>
      this._call("media_player.volume_mute", this._tv.player, {
        is_volume_muted: !this._player.attributes.is_volume_muted,
      }),
    );
    const slider = h("input", { type: "range", min: 0, max: 100, step: 1, "aria-label": "Volume" });
    const level = h("span", { class: "level" });
    slider.addEventListener("input", () => {
      slider.dragged = true;
      this._showLevel(Number(slider.value));
    });
    slider.addEventListener("pointercancel", () => {
      slider.dragged = false;
      this._render();
    });
    slider.addEventListener("change", () => {
      slider.dragged = false;
      this._choose(slider, "media_player.volume_set", this._tv.player, { volume_level: slider.value / 100 });
    });
    const steps = [
      this._iconKey("vol_down", "Volume down", "mdi:volume-minus"),
      this._iconKey("vol_up", "Volume up", "mdi:volume-plus"),
    ];
    for (const step of steps) step.classList.add("grow");
    const outputs = h("div", { class: "switch", role: "group", "aria-label": "Sound output" });
    this._controls.push(mute, slider);
    Object.assign(this._parts, { mute, slider, level, steps, outputs });
    return h("div", { class: "volume" }, mute, slider, ...steps, level, outputs);
  }

  _build_programme() {
    const popup = this._popup("");
    const whole = h("div", { class: "text" });
    popup.content.append(whole);
    const live = h("div", { class: "live" });
    const played = h("div");
    const bar = h("div", { class: "bar", role: "progressbar", "aria-label": "Progress", "aria-valuemin": 0 }, live, played);
    const hint = h("div", { class: "hint" }, icon(""), label(""));
    Object.assign(this._parts, { title: h("div", { class: "title" }), bar, live, played, hint, popup, whole });
    this._popups.programme = popup;
    return h("div", { class: "programme" });
  }

  _build_dpad() {
    const at = (node, row, column) => {
      node.style.gridArea = `${row} / ${column}`;
      return node;
    };
    return h(
      "div",
      { class: "dpad" },
      at(this._iconKey("vol_up", "Volume up", "mdi:plus"), 1, 1),
      at(icon("mdi:volume-high"), 2, 1),
      at(this._iconKey("vol_down", "Volume down", "mdi:minus"), 3, 1),
      at(this._iconKey("up", "Up", "mdi:chevron-up"), 1, 4),
      at(this._iconKey("left", "Left", "mdi:chevron-left"), 2, 3),
      at(this._key("ok", "OK", label("OK")), 2, 4),
      at(this._iconKey("right", "Right", "mdi:chevron-right"), 2, 5),
      at(this._iconKey("down", "Down", "mdi:chevron-down"), 3, 4),
      at(this._iconKey("prog_up", "Channel up", "mdi:chevron-up"), 1, 7),
      at(icon("mdi:television"), 2, 7),
      at(this._iconKey("prog_down", "Channel down", "mdi:chevron-down"), 3, 7),
    );
  }

  _build_navigation() {
    return h("div", { class: "row" }, ...NAVIGATION.map((key) => this._iconKey(...key)));
  }

  _build_colours() {
    const keys = COLOURS.map(([key, name]) => {
      const button = this._key(key, name);
      button.classList.add(key);
      return button;
    });
    return h("div", { class: "row colours" }, ...keys);
  }

  _build_playback() {
    // For a recording, through the media player, which shows a pause at once
    this._parts.playback = PLAYBACK.map(([key, name, iconName, action]) =>
      this._iconButton(name, iconName, () =>
        this._recording ? this._control(action) : this._sendKey(key),
      ),
    );
    return h("div", { class: "row" }, ...this._parts.playback);
  }

  /** Inputs, digits and extras: a button with a popup in one column, else shown in the card. */
  _buildPopup(name) {
    const { label: title, popup: iconName } = ELEMENTS[name];
    const keys = {
      inputs: () => [],
      digits: () => [1, 2, 3, 4, 5, 6, 7, 8, 9, 0].map((digit) => this._key(`${digit}`, `${digit}`, `${digit}`)),
      extras: () => EXTRAS.map(([key, shown, icn, full]) => this._key(key, full ?? shown, icon(icn), label(shown))),
    }[name]();
    const panel = h("div", { class: `panel ${name}`, role: "group", "aria-label": title }, ...keys);
    const popup = this._popup(title);
    const opener = this._button(title, () => popup.showModal(), icon(iconName), label(title));
    opener.className = "popup";
    this._controls.push(opener);
    Object.assign(popup, { panel, opener });
    this._popups[name] = popup;
    return h("div");
  }

  _popup(title) {
    const head = label(title);
    const content = h("div", { class: "content" });
    const popup = h("dialog", { "aria-label": title }, content);
    content.append(h("div", { class: "head" }, head, this._iconButton("Close", "mdi:close", () => popup.close())));
    // Only the backdrop belongs to the dialog itself: the content fills all of it
    popup.addEventListener("click", (event) => event.target === popup && popup.close());
    return Object.assign(popup, { head, content });
  }

  _closePopups() {
    for (const popup of Object.values(this._popups ?? {})) if (popup.open) popup.close();
  }

  // ---------- Arranging them ----------

  /** The columns with the names of their elements, in the user's order. */
  _columns(count) {
    const names = [...this._config.elements];
    if (this._recording && names.includes("playback") && names.includes("programme")) {
      names.splice(names.indexOf("playback"), 1);
      names.splice(names.indexOf("programme") + 1, 0, "playback");
    }
    if (count === 1) return [names];
    const columns = Array.from({ length: count }, () => []);
    for (const name of names) columns[ELEMENTS[name].columns[count - 2]].push(name);
    return columns.filter((column) => column.length);
  }

  /** Move the elements to where they belong at this width. */
  _arrange() {
    const count = this._width >= THREE_COLUMNS ? 3 : this._width >= TWO_COLUMNS ? 2 : 1;
    const columns = this._columns(count);
    const layoutKey = `${count} ${columns.join(" / ")}`;
    if (layoutKey === this._layoutKey) return;
    this._layoutKey = layoutKey;
    this._endHold();
    this._closePopups();

    for (const [name, popup] of Object.entries(this._popups)) {
      if (!popup.panel) continue;
      if (count === 1) popup.content.append(popup.panel);
      this._elements[name].replaceChildren(count === 1 ? popup.opener : popup.panel);
    }
    if (this._elements.programme) {
      // The shortened description is a button that shows all of it
      const { title, bar, hint } = this._parts;
      const description = label("");
      this._parts.description = description;
      this._parts.text =
        count === 1 ? h("button", { type: "button", class: "text" }, description) : h("div", { class: "text" }, description);
      if (count === 1) this._parts.text.addEventListener("click", () => this._parts.popup.showModal());
      // The note takes a line of the shortened description. A whole one cannot give way: there
      // the note has a line of its own below it, and it and the bar keep their place while empty.
      const lines = count === 1 ? [hint, this._parts.text] : [this._parts.text, hint];
      this._parts.reserve = count > 1;
      this._elements.programme.replaceChildren(title, bar, ...lines, this._status);
    }

    const nodes = columns.map((names) => {
      const column = h("div", { class: "column" });
      let row;
      for (const name of names) {
        const element = this._elements[name];
        if (count === 1 && ELEMENTS[name].popup) {
          // Neighbouring popup buttons share a row
          if (!row) column.append((row = h("div", { class: "row" })));
          row.append(element);
        } else {
          row = undefined;
          column.append(element);
        }
      }
      return column;
    });
    // The TV's state is never missing: without the programme it is below power, or at the top
    if (!this._elements.programme) {
      if (this._elements.power) this._elements.power.after(this._status);
      else nodes[0].prepend(this._status);
    }
    this._card.replaceChildren(
      h("div", { class: count === 1 ? "columns one" : "columns" }, ...nodes),
      ...Object.values(this._popups),
    );
  }

  // ---------- Showing the state ----------

  _render() {
    clearTimeout(this._progressTimer);
    if (!this._config || !this._hass) return;
    this._tv = this._find();
    if (this._tv.note) {
      this._watched = [this._config.entity];
      this._layoutKey = undefined;
      this._endHold();
      this._closePopups();
      this._card.replaceChildren(h("div", { class: "note" }, this._tv.note));
      return;
    }
    const { player, remote, status, sound, lists } = this._tv;
    this._watched = [player, remote, status, sound, ...lists].filter(Boolean);

    this._arrange();
    const state = this._state();
    const on = state === "on";
    const keys = on && this._available(remote);
    if (!on) this._closePopups();
    if (!keys) this._endHold();
    for (const control of this._controls) control.disabled = !on;
    for (const key of this._keys) key.disabled = !keys;

    attr(this._status, "hidden", on);
    attr(this._status.firstChild, "icon", STATES[state]?.icon ?? "");
    text(this._status.lastChild, STATES[state]?.text ?? "");

    if (this._elements.power) this._renderPower(state);
    if (this._elements.volume) this._renderVolume(on);
    if (this._elements.programme) this._renderProgramme(on);
    if (this._elements.inputs) this._renderInputs(on);
    if (this._elements.playback) this._renderPlayback(on, keys);
  }

  _renderPower(state) {
    const { power, logo, select, placeholder } = this._parts;
    const name = ["on", "starting"].includes(state) ? "Turn TV off" : "Turn TV on";
    attr(power, "aria-label", name);
    attr(power, "title", name);
    power.classList.toggle("on", state === "on");
    power.disabled = state === "unavailable";

    const list = this._hass.states[this._tv.channels];
    const options = list?.attributes.options ?? [];
    if (!sameList(options, this._options ?? []) || select.length !== options.length) {
      this._options = options;
      select.replaceChildren(...options.map((option) => new Option(option, option)));
      select.selectedIndex = -1;
    }
    select.disabled = !["on", "standby"].includes(state) || !this._available(this._tv.channels);
    if (!select.pending) {
      const index = options.indexOf(list?.state);
      if (select.selectedIndex !== index) select.selectedIndex = index;
    }
    attr(placeholder, "hidden", select.selectedIndex >= 0);

    const picture = list?.attributes.entity_picture;
    if (picture !== this._picture || !logo.hasAttribute("src")) {
      this._picture = picture;
      attr(logo, "src", picture && this._hass.hassUrl(picture));
      attr(logo, "hidden", !picture);
    }
  }

  _showLevel(percent) {
    text(this._parts.level, percent === undefined ? "–" : `${percent}%`);
    attr(this._parts.slider, "aria-valuetext", percent === undefined ? "unknown" : `${percent}%`);
  }

  _renderVolume(on) {
    const { mute, slider, steps, outputs } = this._parts;
    const { volume_level: level, is_volume_muted: muted, supported_features: features } = this._player.attributes;
    attr(mute, "aria-pressed", String(on && !!muted));
    attr(mute.firstChild, "icon", muted ? "mdi:volume-off" : "mdi:volume-high");

    const settable = (features & FEATURE_VOLUME_SET) !== 0;
    attr(slider, "hidden", !settable);
    for (const step of steps) attr(step, "hidden", settable);
    if (!slider.dragged && !slider.pending) {
      const percent = level == null ? undefined : Math.round(level * 100);
      slider.value = percent ?? 0;
      this._showLevel(percent);
    }

    const output = this._hass.states[this._tv.sound];
    const options = on && this._available(this._tv.sound) ? (output.attributes.options ?? []) : [];
    attr(outputs, "hidden", !options.length);
    if (!sameList(options, [...outputs.children].map((button) => button.option))) {
      outputs.replaceChildren(
        ...options.map((option) => {
          const name = option === "tv" ? "TV" : option;
          const button = this._button(
            `Sound on ${name}`,
            () => this._choose(outputs, "select.select_option", this._tv.sound, { option }),
            label(name),
          );
          return Object.assign(button, { option, title: name });
        }),
      );
    }
    for (const button of outputs.children) attr(button, "aria-pressed", String(button.option === output.state));
  }

  _renderProgramme(on) {
    const { title, bar, hint, reserve, text: block, description, popup, whole } = this._parts;
    const { media_title: name, media_channel: channel, source, programme_description: about } = this._player.attributes;
    const shownTitle = on ? (name ?? channel ?? source ?? "") : "";
    const shownText = (on && about) || "";
    text(title, shownTitle);
    attr(title, "hidden", !on);
    title.classList.toggle("short", !!shownText);
    text(description, shownText);
    attr(block, "hidden", !shownText);

    const note = on ? this._note() : "";
    const room = reserve && on && (this._recording || this._player.attributes.timeshift !== undefined);
    attr(hint, "hidden", !note && !room);
    attr(hint.firstChild, "hidden", !note);
    attr(hint.firstChild, "icon", this._player.state === "paused" ? "mdi:pause" : "mdi:history");
    text(hint.lastChild, note);
    block.classList.toggle("short", !!note);
    attr(bar, "hidden", !this._renderProgress(on) && !room);

    text(popup.head, shownTitle);
    attr(popup, "aria-label", shownTitle);
    text(whole, shownText);
    if (popup.open && !shownText) popup.close();
  }

  /** Whether live TV or a recording is paused, or how far the picture is behind live TV. */
  _note() {
    const paused = this._player.state === "paused";
    if (!paused && !this._timeshift) return "";
    const delay = this._player.attributes.timeshift_delay;
    return (paused ? "Paused" : "Time-shifted") + (delay >= 1 ? ` · ${delay} min behind live` : "");
  }

  /**
   * Whether there is a position to show. The bar moves on by itself: the media player only
   * reports when playback starts and stops.
   */
  _renderProgress(on) {
    clearTimeout(this._progressTimer);
    const { bar, played, live } = this._parts;
    const { media_duration: duration, media_position: position, media_position_updated_at: since } = this._player.attributes;
    const known = on && duration > 0 && position != null;
    bar.classList.toggle("empty", !known);
    if (!known) return false;

    const paused = this._player.state === "paused";
    const now = Date.now() / 1000;
    const within = (seconds) => Math.min(Math.max(seconds, 0), duration);
    const at = within(paused ? position : position + now - Date.parse(since) / 1000);
    const behind = this._timeshift ? this._behind(paused, now) : 0;
    const percent = (seconds) => `${((100 * seconds) / duration).toFixed(2)}%`;
    played.style.width = percent(at);
    live.style.width = percent(within(at + behind));

    const minutes = (seconds) => Math.floor(seconds / 60);
    attr(bar, "aria-valuemax", minutes(duration));
    attr(bar, "aria-valuenow", minutes(at));
    const late = behind >= 60 ? `, ${minutes(behind)} minutes behind live` : "";
    attr(bar, "aria-valuetext", `${minutes(at)} of ${minutes(duration)} minutes${late}`);

    if (this.isConnected && (!paused || this._timeshift)) {
      this._progressTimer = setTimeout(() => this._renderProgress(on), PROGRESS_INTERVAL);
    }
    return true;
  }

  /** Seconds behind live TV: the media player's whole minutes, and what has passed of the next one. */
  _behind(paused, now) {
    const minutes = this._player.attributes.timeshift_delay ?? 0;
    if (this._delay?.minutes !== minutes) this._delay = { minutes, seconds: 0, at: now };
    if (paused) this._delay.seconds = Math.min(59, this._delay.seconds + now - this._delay.at);
    this._delay.at = now;
    return minutes * 60 + this._delay.seconds;
  }

  _renderPlayback(on, keys) {
    for (const [index, button] of this._parts.playback.entries()) {
      button.disabled = !(this._recording ? on : keys);
      if (PLAYBACK[index][0] !== "stop") continue;
      const name = on && this._timeshift ? "Back to live" : "Stop";
      attr(button, "aria-label", name);
      attr(button, "title", name);
    }
  }

  _renderInputs(on) {
    const { panel } = this._popups.inputs;
    const { source_list: sources = [], source } = this._player.attributes;
    const chosen = this._config.inputs;
    const inputs = chosen.length ? chosen.filter((input) => sources.includes(input)) : sources;
    if (!sameList(inputs, [...panel.children].map((button) => button.input))) {
      panel.replaceChildren(
        ...inputs.map((input) =>
          Object.assign(this._button(`Input ${input}`, () => this._switchTo(input), label(input)), {
            input,
            title: input,
          }),
        ),
      );
    }
    for (const button of panel.children) {
      button.disabled = !on;
      attr(button, "aria-pressed", String(on && button.input === source));
    }
  }

  _switchTo(input) {
    this._closePopups();
    // "TV" is the integration's own entry, which only select_source knows. For the others,
    // play_media reports an error when the TV does not switch; select_source does not.
    if (input === "TV") this._call("media_player.select_source", this._tv.player, { source: input });
    else {
      this._call("media_player.play_media", this._tv.player, { media_content_type: "channel", media_content_id: input });
    }
  }
}

if (!customElements.get(TYPE)) {
  customElements.define(TYPE, LoeweRemoteCard);
  (window.customCards ??= []).push({
    type: TYPE,
    name: "Loewe TV remote",
    description: "Remote control for a Loewe TV: channels, volume, programme and all keys.",
    preview: true,
    documentationURL: "https://github.com/quasipapa/hass-loewe-tv#remote-control-card",
  });
}
