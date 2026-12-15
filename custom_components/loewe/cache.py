# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Image cache on disk, in Home Assistant's cache folder (/config/.cache/loewe/<folder>).

HA keeps .cache out of backups: everything here can be fetched again. Each
folder holds an index (index.json: key -> entry) and the files the entries
name. An entry records when it was written ("checked") and last used ("used");
entries unused for UNUSED_SECONDS are dropped, with their files, when the
index is next read (at the first use after a start).

The index is written straight away when an entry is added; "used" times only
change in memory and are written with the next addition or by async_flush
(at shutdown), as they only steer the clean-up.

Requests store pictures at the same time: the writes of one cache wait for
each other. A write that fails is logged and never reaches the caller.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import shutil
import time
import uuid
from typing import Any, Optional

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

INDEX_FILE = "index.json"
UNUSED_SECONDS = 90 * 86400
FETCH_TIMEOUT = aiohttp.ClientTimeout(total=15)
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}


class DiskCache:
    """Entries (small dicts) and their files in one cache folder; does nothing while disabled."""

    def __init__(self, hass: HomeAssistant, folder: str) -> None:
        self._hass = hass
        self._folder = folder
        self.enabled = True
        self._index: dict[str, dict[str, Any]] = {}
        self._loaded = False
        self._dirty = False
        self._write_failed = False  # warned already; cleared by the next successful write
        self._lock = asyncio.Lock()  # loading and clearing
        # Every change to the folder; taken after _lock if both are needed, never before it
        self._write_lock = asyncio.Lock()

    @property
    def path(self) -> str:
        config = self._hass.config
        if hasattr(config, "cache_path"):
            return config.cache_path(DOMAIN, self._folder)
        return config.path(".cache", DOMAIN, self._folder)  # HA before cache_path

    # ---------- reading ----------

    async def async_get(self, key: str) -> Optional[dict[str, Any]]:
        """The entry for a key (and mark it used), or None."""
        if not self.enabled:
            return None
        await self._async_ensure_loaded()
        entry = self._index.get(key)
        if entry is not None:
            entry["used"] = time.time()
            self._dirty = True
        return entry

    async def async_read(self, entry: dict[str, Any]) -> Optional[bytes]:
        """The content of an entry's file, or None if it has none or it is gone."""
        if not self.enabled or not entry.get("file"):
            return None
        return await self._hass.async_add_executor_job(self._read_file, entry["file"])

    # ---------- writing ----------

    async def async_put(
        self, key: str, value: dict[str, Any], content: Optional[bytes] = None, ext: str = ""
    ) -> None:
        """Store an entry, with a file holding content if given (no entry if that can't be written)."""
        if not self.enabled:
            return
        await self._async_ensure_loaded()
        now = time.time()
        entry: dict[str, Any] = {**value, "checked": now, "used": now}
        async with self._write_lock:
            if content is not None:
                entry["file"] = hashlib.sha1(key.encode()).hexdigest() + ext
                if not await self._async_write(entry["file"], content):
                    return
            self._index[key] = entry
            self._dirty = True
        await self.async_flush()

    async def async_flush(self) -> None:
        """Write the index if it changed; after a failure it counts as changed still."""
        async with self._write_lock:
            # The write this one waited for may have included its changes
            if not self._dirty or not self.enabled:
                return
            self._dirty = False
            written = False
            try:
                written = await self._async_write(INDEX_FILE, json.dumps(self._index).encode())
            finally:  # also when cancelled
                if not written:
                    self._dirty = True

    async def async_clear(self) -> None:
        """Remove every entry and file (also while disabled)."""
        async with self._lock, self._write_lock:
            self._index = {}
            self._loaded = True
            self._dirty = False
            await self._hass.async_add_executor_job(shutil.rmtree, self.path, True)

    # ---------- index ----------

    async def _async_ensure_loaded(self) -> None:
        if self._loaded:
            return
        async with self._lock:
            if self._loaded:
                return
            self._index, removed = await self._hass.async_add_executor_job(
                self._load_index, time.time() - UNUSED_SECONDS
            )
            self._loaded = True
            if removed:
                _LOGGER.debug("Removed %d %s cache entries unused for 90 days", removed, self._folder)
                self._dirty = True
                await self.async_flush()

    def _load_index(self, cutoff: float) -> tuple[dict[str, dict[str, Any]], int]:
        """Read the index, dropping (with their files) entries last used before cutoff."""
        try:
            with open(os.path.join(self.path, INDEX_FILE), encoding="utf-8") as file:
                index = json.load(file)
        except FileNotFoundError:
            return {}, 0
        except (OSError, ValueError) as err:
            _LOGGER.warning("Ignoring the unreadable %s image cache index: %s", self._folder, err)
            return {}, 0
        if not isinstance(index, dict):
            return {}, 0
        kept: dict[str, dict[str, Any]] = {}
        removed = 0
        for key, entry in index.items():
            if isinstance(entry, dict) and entry.get("used", 0) >= cutoff:
                kept[key] = entry
                continue
            removed += 1
            if isinstance(entry, dict) and entry.get("file"):
                # Another entry may share the file (same image): only delete it if none does
                if not any(e.get("file") == entry["file"] for e in index.values()
                           if isinstance(e, dict) and e is not entry and e.get("used", 0) >= cutoff):
                    self._remove_file(entry["file"])
        return kept, removed

    # ---------- files ----------

    async def _async_write(self, name: str, content: bytes) -> bool:
        """Write a file; False (and one warning until a write succeeds) if that fails."""
        try:
            await self._hass.async_add_executor_job(self._write_file, name, content)
        except OSError as err:
            _LOGGER.log(
                logging.DEBUG if self._write_failed else logging.WARNING,
                "Could not write to the %s image cache: %s", self._folder, err,
            )
            self._write_failed = True
            return False
        self._write_failed = False
        return True

    # ---------- files (executor) ----------

    def _read_file(self, name: str) -> Optional[bytes]:
        try:
            with open(os.path.join(self.path, name), "rb") as file:
                return file.read()
        except OSError:
            return None

    def _write_file(self, name: str, content: bytes) -> None:
        os.makedirs(self.path, exist_ok=True)
        target = os.path.join(self.path, name)
        # A name of its own: another TV's cache may write the same file right now
        temp = f"{target}.{uuid.uuid4().hex}.tmp"
        try:
            with open(temp, "xb") as file:
                file.write(content)
            os.replace(temp, target)
        except OSError:
            self._remove_file(os.path.basename(temp))
            raise

    def _remove_file(self, name: str) -> None:
        try:
            os.remove(os.path.join(self.path, name))
        except OSError:
            pass


async def async_fetch_image(hass: HomeAssistant, url: str) -> tuple[Optional[bytes], Optional[str]]:
    """Download a picture: (content, content type), or (None, None)."""
    try:
        async with async_get_clientsession(hass).get(url, timeout=FETCH_TIMEOUT) as resp:
            content_type = (resp.headers.get("Content-Type") or "").split(";")[0].strip()
            if resp.status != 200 or not content_type.startswith("image/"):
                _LOGGER.debug("No picture at %s (%s, %s)", url, resp.status, content_type)
                return None, None
            return await resp.read(), content_type
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        _LOGGER.debug("Could not fetch %s: %s", url, err)
        return None, None


def extension(content_type: Optional[str]) -> str:
    """File extension for a picture's content type."""
    return EXTENSIONS.get(content_type or "", ".img")
