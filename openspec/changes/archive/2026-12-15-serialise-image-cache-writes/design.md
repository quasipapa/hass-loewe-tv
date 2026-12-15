# Design

## Context

`DiskCache` (`cache.py`) keeps the index of one cache folder in memory and writes it to `index.json` after every addition. Writes run in Home Assistant's executor, so several run at once when requests come in together: `_async_browse_recordings` gathers the lookups of all recordings, and the browser requests logo tiles in parallel. `_write_file` uses `<name>.tmp` for every write of a file, then `os.replace`. `async_flush` clears `_dirty` before it writes.

The existing `_lock` covers loading and clearing. `_async_ensure_loaded` calls `async_flush` while it holds that lock, and `asyncio.Lock` is not reentrant.

There can be more than one `DiskCache` for a folder: one per configured TV, and the options flow creates one to clear the cache of an entry that is not loaded.

## Goals / Non-Goals

**Goals:**
- No write to the cache can make another one fail, and no failed write reaches a caller.
- The index on disk is always one complete version.

**Non-Goals:**
- Merging the indexes of several `DiskCache` objects for one folder.
- Delaying or batching index writes by time.

## Decisions

### A second lock for writes

A new `_write_lock` covers everything that changes the folder: storing a picture together with its index entry, writing the index, and clearing. `async_flush` checks `_dirty` again once it holds the lock, so when many additions wait, the first write stores all of them and the others have nothing left to do.

`_lock` is always taken before `_write_lock`, never the other way round, so the two cannot deadlock.

Alternatives considered:

- *Use the existing `_lock` in `async_flush`.* `_async_ensure_loaded` would wait for itself when it removed unused entries. Rejected.
- *Write the index after a delay (`homeassistant.helpers.storage.Store`).* It stores in `.storage`, which is part of backups, while this cache is kept out of them on purpose; a delay of our own would add a timer to cancel at shutdown for little gain, as waiting writes are already combined. Rejected.

### Each write has its own temporary file

`_write_file` writes to `<name>.<random>.tmp` in the same folder, then `os.replace`. The lock belongs to one `DiskCache`; two TVs share the folder without sharing the lock, and a cancelled request releases the lock while its executor job still runs. If writing fails, the temporary file is removed.

Alternative considered: *`tempfile.NamedTemporaryFile`, as the issue suggests.* It creates files readable by their owner only, so the permissions of cached files would change. A random name with `open(…, "xb")` keeps them. Rejected.

### `OSError` ends in the cache

One method runs the write in the executor, catches `OSError`, logs it and returns whether it succeeded. If the picture could not be written, `async_put` adds no index entry, because the entry would name a file that is not there. If the index could not be written, or the write was cancelled, `_dirty` is set again.

The warning appears once and later failures are logged at debug level until a write succeeds: a full disk would otherwise log one warning per picture of a list.

Alternative considered: *catch the error in the callers.* There are five calls in two modules, and a new one could forget it. Rejected.

## Risks / Trade-offs

- [Picture writes in one folder now run one after the other] → They are small local files; the time goes into fetching them, which still runs in parallel.
- [Home Assistant is killed during a write and leaves a temporary file] → Before, the next write reused the name; now the file stays until the user deletes that part of the cache. It is rare and at most one picture in size.
- [With two TVs, one index overwrites the other] → As before; the missing entries are fetched again.

## Migration Plan

None. File names and index format are unchanged, so an existing cache is used, also after a rollback.
