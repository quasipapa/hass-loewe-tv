# Design

## Context

Home Assistant builds the address of a media browser picture from an ID the integration chooses (`get_browse_image_url`) and passes the ID from the requested path back to `async_get_browse_image`. It percent-encodes the ID but leaves slashes as they are. Logos (`logo/<channel key>`) and Guide programmes (`guide/…`) have IDs of their own; recordings use their locator, which the TV chooses and which starts with `drplus://`.

The titles and pictures of the recordings are kept in memory by locator, from the last time the folder was listed. Playing a recording uses the same tables.

## Goals / Non-Goals

**Goals:**
- The path of a recording's thumbnail survives a proxy that normalises paths, whatever the locator looks like.

**Non-Goals:**
- Changing the ID that plays a recording. It is sent over the WebSocket, not in a path.

## Decisions

### Thumbnails get the ID `recording/<key>`

The key is the first 16 hexadecimal digits of the SHA-256 of the locator. Listing the folder fills a table from key to locator, and `async_get_browse_image` looks the locator up there; the existing tables stay keyed by locator. The key depends on the locator only, so the address stays the same when the folder is listed again and the browser can reuse the picture.

Alternatives considered:

- *Leave out `drplus://` and use the rest of the locator.* The TV decides what the rest looks like; a double slash, `.` or `..` in it would bring the problem back. Rejected.
- *Use the position in the list.* It changes with every new recording, so a page that is still open, or the browser's cache, would show the picture of another recording. Rejected.
- *Repair the received ID (`drplus:/` to `drplus://`).* It treats one effect of one kind of proxy and leaves the fragile address. Rejected.
- *Encode the locator (base64url).* Needs no table, but the titles and pictures have to be looked up anyway, and the address gets longer. Rejected.

### The locator is no longer accepted as a picture ID

Addresses from before the update contain an access token that Home Assistant replaces when it restarts, and the update needs a restart. They could not load in any case, so there is no fallback.

## Risks / Trade-offs

- [Two locators with the same key] → With 64 bits and at most 1000 recordings this is practically impossible, and the effect would be one wrong thumbnail.

## Migration Plan

None. Nothing is stored; the IDs are made when the folder is listed.
