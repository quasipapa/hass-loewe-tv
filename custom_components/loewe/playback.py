# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Which moment is on the screen while the TV plays from its DR+ recorder.

The TV reports no position. It is worked out from when playback began, was paused
and was played on; all times are Unix times.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

# Recorder keys that begin timeshift on live TV, and those that make the position unknown
START_KEYS = frozenset({"pause", "play"})
WIND_KEYS = frozenset({"rewind", "fast_forward"})


@dataclass
class PictureClock:
    """The moment on the screen: a time of broadcast for timeshift, seconds from the
    beginning for a recording; None once it is not known any more.

    `moment` was on the screen at the time `at`. Since then the picture has stood still
    if `paused`, else it has run on.
    """

    at: float
    moment: float | None
    paused: bool = False
    # Last play or pause key from Home Assistant that the TV has not confirmed yet
    key_at: float | None = None

    def moment_at(self, now: float) -> float | None:
        if self.moment is None or self.paused:
            return self.moment
        return self.moment + now - self.at

    def delay(self, now: float) -> float | None:
        """How far a time of broadcast is behind live TV, in seconds."""
        if self.moment is None:
            return None
        # While playing it is constant, so that it does not waver between two minutes
        return max(0.0, (now if self.paused else self.at) - self.moment)

    def set_paused(self, paused: bool, at: float) -> None:
        """Paused or played on at the time `at`; not later than the last change, it corrects that one."""
        if paused == self.paused:
            return
        if at > self.at:
            self.moment, self.at = self.moment_at(at), at
        self.paused = paused

    def lose(self) -> None:
        self.moment = None

    def follow_keys(self, keys: Iterable[tuple[float, str]]) -> None:
        """Keys that the TV has accepted, as (time, name), in order. Its pause key toggles."""
        for at, key in keys:
            if key in WIND_KEYS:
                self.lose()
            elif key in START_KEYS:
                self.set_paused(key == "pause" and not self.paused, at)
                self.key_at = at

    def follow_tv(self, paused: bool, read_at: float, settled_at: float) -> None:
        """The TV said at `read_at` whether it is paused.

        A change is dated to the key that made it, else to this reading. Of a key sent after
        `settled_at` the TV may not have known yet, so the next reading can still correct it.
        """
        key_at = self.key_at
        if paused != self.paused:
            self.set_paused(paused, read_at if key_at is None else key_at)
            if key_at is not None and key_at > settled_at:
                return
        self.key_at = None
