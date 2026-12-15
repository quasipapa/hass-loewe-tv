# Tasks

Tests go into `tests/test_cache.py`, offline. To make the race reliable, tests slow `os.replace` down, so that parallel writes overlap. Each task: failing test first, then the code in `cache.py`, then `python -m pytest -q` green.

## 1. Writes at the same time

- [x] 1.1 Add `_write_lock` and use it in `async_put`, `async_flush` and `async_clear`; `async_flush` checks `_dirty` again under the lock. Verify with tests: many entries, with and without a picture, stored at once raise nothing and a new `DiskCache` finds all of them (spec "Recordings opened for the first time"); clearing while pictures are stored raises nothing and logs no warning (spec "Cache deleted while pictures are stored"); removing unused entries at the first use still ends (no deadlock).
- [x] 1.2 Give each write its own temporary file and remove it when writing fails. Verify with a test: two `DiskCache` objects for one folder storing the same keys at once log no failed write, the index is readable and no `.tmp` file is left (spec "Two TVs").

## 2. Failed writes

- [x] 2.1 Catch `OSError` in one place, add no entry for a picture that could not be written, and keep `_dirty` set when the index was not written. Verify with tests: with a full disk, programme pictures and logos are still returned and the log has one warning (spec "Disk full"); once the disk is writable, the next addition writes the earlier entry too (spec "Disk writable again"); a cancelled index write is made up for by the next flush.

## 3. Documentation and checks

- [x] 3.1 Check the README's image cache section against the change; edit it only if a statement is no longer true. Verified: lines 17 and 247–257 still hold, no edit needed.
- [x] 3.2 Run `python -m pytest -q` and `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.3.0 validate --all --strict`; both pass.

## Workflow follow-up

- Archive the change in the same pull request as the implementation.
- Close issue #4 of this fork through the pull request ("Fixes #4"). Issue #4 of the original integration is a different, closed issue.
- Manual check in Home Assistant with the TV on: delete the programme pictures and the channel logos in the options, open Recordings and a channel list several times; no "Unknown error", and no `FileNotFoundError` or cache warning in the log.
