# Proposal

## Why

Opening **Recordings** in the media browser, and sometimes a channel list with its logos, fails now and then with "Unknown error" (issue #4 of this fork). The browser asks for many pictures at once; their writes to the image cache run in parallel and share one temporary file, so one write takes the file away from another, and the resulting `FileNotFoundError` fails the whole request. The same race can leave a damaged cache index, which the next start throws away together with everything the cache knew.

## What Changes

- Pictures, title lookups and logos stored at the same time no longer disturb each other: each one is in the cache afterwards, and the index on disk is always complete.
- A cache write that fails (for example because the disk is full or the folder is not writable) no longer fails the request: the media browser and the media player's picture show the picture that was fetched. The log has one warning, not one per picture, and the index is written again with the next write.

Out of scope:

- Cache location, contents, retention times and the options menu stay as they are.
- Sharing one index between several configured TVs. Each keeps its own index in memory and the last one to write wins, as before; a lost entry is fetched again. Their writes no longer fail each other.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities
- `image-cache`: two new requirements, for pictures stored at the same time and for a cache write that fails.

## Impact

- Code: `custom_components/loewe/cache.py` only. Its callers (`artwork.py`, `logos.py`, `coordinator.py`) are unchanged.
- The files in `/config/.cache/loewe` keep their names and format; an existing cache is used as it is.
- No new dependencies and no change to options or entities.
