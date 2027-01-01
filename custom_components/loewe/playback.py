# Copyright 2026 quasipapa
# SPDX-License-Identifier: Apache-2.0
"""Which moment is on the screen while the TV plays from its DR+ recorder.

The TV reports no position. It is worked out from when playback began, was paused,
was played on and jumped; all times are Unix times.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

# Recorder keys that begin timeshift on live TV, and those that jump while the TV plays
START_KEYS = frozenset({"pause", "play"})
JUMP_KEYS = frozenset({"rewind", "fast_forward"})
# What a jump key is noted as if it was held: then it winds, at a speed that is not known
HELD = "held"

# Jumps as measured on a Loewe Connect 32. The first one is this many seconds; after every
# third in one direction they are twice as far, after a change of direction half as far.
JUMP = 120
JUMPS_OF_A_SIZE = 3
# After this many seconds without a jump key it begins again (6.5 s did not, 8.4 s did)
JUMPS_END = 7.5


@dataclass
class _Jumps:
    """How far the next jump goes, which depends on those before."""

    size: float = JUMP
    count: int = 0
    forward: bool = True
    at: float = float("-inf")

    def next(self, at: float, forward: bool) -> float:
        if at - self.at > JUMPS_END:
            self.size, self.count = JUMP, 0
        elif forward != self.forward:
            self.size, self.count = self.size / 2, 0
        elif self.count == JUMPS_OF_A_SIZE:
            self.size, self.count = self.size * 2, 0
        self.at, self.forward = at, forward
        self.count += 1
        return self.size if forward else -self.size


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
    # Length of a recording; None for timeshift, which ends at live TV
    length: float | None = None
    # Slow motion, which a jump key starts during a pause. It hardly moves the picture on,
    # so it counts as paused.
    slow: bool = False
    _jumps: _Jumps = field(default_factory=_Jumps)

    def __post_init__(self) -> None:
        self._first = self.moment  # nothing before it has been recorded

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

    def jump(self, at: float, forward: bool) -> None:
        if self.paused:
            self.slow = True
            return
        distance = self._jumps.next(at, forward)
        if self.moment is None:
            return
        last = at if self.length is None else self.length
        self.moment = max(self._first, min(self.moment_at(at) + distance, last))
        self.at = at

    def lose(self) -> None:
        self.moment = None

    def follow_keys(self, keys: Iterable[tuple[float, str]]) -> None:
        """Keys that the TV has accepted, as (time, name), in order. Its pause key toggles."""
        for at, key in keys:
            if key == HELD:
                self.lose()
            elif key in JUMP_KEYS:
                self.jump(at, key == "fast_forward")
            elif key in START_KEYS:
                self.set_paused(key == "pause" and (self.slow or not self.paused), at)
                self.slow = False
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
