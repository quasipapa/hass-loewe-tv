# Tasks

## 1. Thumbnail addresses

- [x] 1.1 Give recording thumbnails the ID `recording/<key>` and map it back to the locator in `async_get_browse_image` (`media_player.py`). Failing tests first, in `tests/test_browse_images.py`: requested through Home Assistant's image proxy with merged slashes, a recording with programme artwork and one with only the TV's thumbnail return their picture, and the paths contain no `//` (spec "Recordings behind a reverse proxy that merges slashes"); the recording's media content ID is still its locator; a key that is not in the list returns no picture.

## 2. Documentation and checks

- [x] 2.1 Check the README's description of Recordings against the change; edit it only if a statement is no longer true. Verified: the description of Recordings is unaffected, no edit needed.
- [x] 2.2 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.3.0 validate --all --strict`; both pass.

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- Close issue #16 of this fork through the pull request.
- Manual check with a real TV: open Recordings through the external address, behind the reverse proxy, and through the local address; both show the thumbnails, and selecting a recording still plays it.
