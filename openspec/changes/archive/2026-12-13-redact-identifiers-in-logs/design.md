# Design

## Context

Identifiers reach the log in three forms (see proposal.md - Why):

- single values in format strings: `tv_mac` (`config_flow.py` twice, `__init__.py` "Stored TV MAC" and the unique ID update, `coordinator.py` Wake-on-LAN), `client_mac` (`config_flow.py` twice, `__init__.py` "Home Assistant's MAC changed", `coordinator.py` at every poll), `client_id` and `fcid` (`coordinator.py` at every poll, before every request and "Session established"; `config_flow.py` "Pairing success"), and the `ValueError` text in `network.send_wol`, which repeats the MAC;
- the parsed `RequestAccess` answer as a dict (`soap.py`, `coordinator.py` twice, `config_flow.py`);
- raw SOAP XML: `build_body`, the envelope and the response in `LoeweSoapClient.request`, the `RequestAccess` envelope and response, and the error bodies of both.

The diagnostics download already redacts the same keys with Home Assistant's `async_redact_data` and `const.TO_REDACT`. Home Assistant's `homeassistant.helpers.redact.partial_redact(value, unmasked_prefix, unmasked_suffix)` keeps a prefix and a suffix and returns `**REDACTED**` for values too short to mask; it exists in the minimum Home Assistant version (2024.6.0).

## Goals / Non-Goals

**Goals:**
- One small module owns how an identifier is masked, so every log call masks the same way and tests check one place.
- The keys that count as identifiers are listed once, shared by diagnostics and logs.

**Non-Goals:**
- Masking values outside the integration's own log calls (Home Assistant, aiohttp).
- Changing log levels or removing log lines.

## Decisions

### Mask at the log call, with helpers in a new module `redact.py`

`custom_components/loewe/redact.py` provides:

- `mac(value)`: `partial_redact(value, 0, 5)`, e.g. `aa:bb:cc:dd:ee:ff` → `***ee:ff` (the last two bytes in the TV's usual notation);
- `ident(value)`: `partial_redact(value, 0, 4)` for ClientId and fcid; values shorter than eight characters become `**REDACTED**`;
- `result(data)`: a copy of a parsed answer with every key in `TO_REDACT` masked: MAC keys with `mac`, ClientId and fcid with `ident`, and the remaining keys (`Location`, the TMDB key) replaced whole by `**REDACTED**`, as they are neither needed to tell values apart nor safe to show in part;
- `soap(xml)`: the XML text with the text of each element named in `TO_REDACT` (any namespace prefix) masked, by one regular expression over the logged string.

Log calls pass the masked value: `_LOGGER.debug("Captured TV MAC during config flow: %s", redact.mac(tv_mac))`. The logging module formats arguments only when the record is emitted; the masking call itself runs on every call. The cost is negligible next to the SOAP request it logs, and the large XML bodies are logged at debug level only; the module checks `_LOGGER.isEnabledFor(logging.DEBUG)` before masking a body, so a normal installation does no extra work.

Alternatives considered:

- *A `logging.Filter` on the integration's logger that rewrites every message.* It would catch future log lines too, but it is invisible at the call site, has to recognise identifiers by pattern in arbitrary text (ClientId and fcid have no fixed format), and filters on a logger do not apply to records of its child loggers, so it would have to be attached to each module's logger. Rejected as hidden and fragile.
- *Replace each value with `**REDACTED**`, as diagnostics does.* Safe, but while debugging pairing it is useful to see whether the ClientId changed after a session repair, or which MAC the integration found. Keeping a short ending keeps that, while the masked value is useless outside the user's own network. Rejected.
- *Remove the SOAP body logs.* They are the main tool for understanding a reverse-engineered API on a TV model nobody has tested yet. Rejected.
- *Mask by parsing the XML.* Logged bodies can be truncated or malformed (that is often why they are logged); a regular expression over element text works on any string. Rejected.

### `TO_REDACT` is the single list of identifier keys

`DeviceUUID` (the Home Assistant host's MAC in the `RequestAccess` request) joins `TO_REDACT`. Diagnostics are unaffected, as no diagnostics field has that key. `TO_REDACT` also holds `unique_id` and the TMDB key; masking them in SOAP XML is harmless because the TV never sends such elements.

### `OwnVolumeId` is masked like a session identifier

The check on a real Loewe Connect 32 showed the TV's WLAN MAC address in full in the debug log, inside `OwnVolumeId` of the `GetDeviceData` answer (`DCY0://<version 1 UUID>`, whose node field is the MAC). It joins `TO_REDACT` and is masked with `ident`, keeping its last four characters like the other identifiers. No other value in the log of that check carried a version 1 UUID.

Alternatives considered:

- *Detect MAC addresses anywhere in logged text by pattern.* A MAC without separators is twelve hex digits, which also occur in channel locators and other UUIDs of the TV; masking all of them would hide what debugging needs. Rejected.
- *Mask only the last block of the UUID.* Keeps the rest of the ID readable, but nothing in the integration uses it; one more rule for no benefit. Rejected.

Diagnostics redact `OwnVolumeId` too, as they redact every key in `TO_REDACT`.

### CodeQL

The alert `py/clear-text-logging-sensitive-data` tracks the value from a source named like a MAC address to the log call. With the value passed through `partial_redact`, a library function CodeQL does not model as passing taint, the path ends. If the alert stays open after the merge, it is dismissed in GitHub as a false positive with a link to this change.

## Risks / Trade-offs

- [A new log line names an identifier without masking] → The spec names the rule, tests cover the existing log lines through captured log output, and CodeQL keeps checking new code.
- [The visible ending is still part of the address] → The last two bytes are device-specific but, without the manufacturer prefix and the middle byte, do not identify a device; the last four characters of a ClientId or fcid are not enough to use a session, which works only on the user's own network anyway.
- [The regular expression masks an element that was not meant] → It matches only the element names in `TO_REDACT`; tests use responses in the structure a Loewe TV sends (namespace prefixes included), with made-up values so no real identifier enters the repository.

## Migration Plan

None: log output only. A rollback restores clear-text logs.
