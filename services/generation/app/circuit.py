"""Per-provider circuit breaker.

States: closed (calls flow), open (calls are skipped), half_open (one probe call
is allowed). The breaker opens after a configured number of consecutive
failures and cools down for a configured number of seconds before allowing a
single probe. Time is injected so tests do not sleep.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


@dataclass
class CircuitBreaker:
    name: str
    failure_threshold: int = 3
    cooldown_s: float = 30.0
    clock: Callable[[], float] = time.monotonic

    _failures: int = field(default=0, init=False)
    _opened_at: float | None = field(default=None, init=False)
    _state: str = field(default=CLOSED, init=False)
    _probe_in_flight: bool = field(default=False, init=False)
    _rejections: int = field(default=0, init=False)

    def _refresh(self) -> None:
        if self._state == OPEN and self._opened_at is not None:
            if self.clock() - self._opened_at >= self.cooldown_s:
                self._state = HALF_OPEN
                self._probe_in_flight = False

    @property
    def state(self) -> str:
        self._refresh()
        return self._state

    @property
    def failures(self) -> int:
        return self._failures

    def can_attempt(self) -> bool:
        self._refresh()
        if self._state == CLOSED:
            return True
        if self._state == HALF_OPEN and not self._probe_in_flight:
            self._probe_in_flight = True
            return True
        self._rejections += 1
        return False

    def record_success(self) -> None:
        self._failures = 0
        self._state = CLOSED
        self._opened_at = None
        self._probe_in_flight = False

    def record_failure(self) -> None:
        self._failures += 1
        if self._state == HALF_OPEN:
            self._open()
            return
        if self._failures >= self.failure_threshold:
            self._open()

    def _open(self) -> None:
        self._state = OPEN
        self._opened_at = self.clock()
        self._probe_in_flight = False
