# Proposal

## Why

When Home Assistant is opened through a reverse proxy that merges consecutive slashes in a path (nginx does by default), **Recordings** in the media browser shows no thumbnails (issue #16 of this fork). The address of a thumbnail contains the recording's locator, `drplus://…`; the integration receives `drplus:/…`, does not know that recording and returns no picture. Nothing is logged.

## What Changes

- The thumbnails in the media browser folder **Recordings** load through such a proxy as they do through the local address, both the programme artwork and the TV's own thumbnail.

Out of scope:

- The media content ID of a recording stays its locator, so automations and scripts that play a recording with `media_player.play_media` keep working.
- Channel logos and the pictures in the Guide: their addresses contain no double slash and already load.
- Which picture a recording shows, and the image cache.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities
- `programme-artwork`: "Where programme pictures appear" also covers Home Assistant opened through a reverse proxy that merges slashes.

## Impact

- Code: `custom_components/loewe/media_player.py` only.
- No new dependencies and no change to options, entities or services.
