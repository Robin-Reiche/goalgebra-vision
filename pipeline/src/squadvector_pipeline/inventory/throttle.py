"""Rate limiting and request budgets for inventory runs.

Rate limits are binding lower bounds (NFR-2): FBref 7s, everything else at
least 1 request per second, strictly sequential. Budgets guard ToS grey-area
sources (NFR-7): reaching the budget stops only that source run.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

log = logging.getLogger("squadvector.inventory")


class BudgetExceeded(Exception):
    """Raised when a source run would exceed its configured request budget."""

    def __init__(self, source: str, limit: int, spent: int, requested: int) -> None:
        self.source = source
        self.limit = limit
        self.spent = spent
        self.requested = requested
        super().__init__(
            f"Request-Budget erreicht: Quelle '{source}' hat {spent} von {limit} "
            f"Requests verbraucht, {requested} weitere(r) wuerde(n) das Budget "
            "ueberschreiten. Der Quell-Lauf stoppt, andere Quellen sind nicht betroffen."
        )


class Throttle:
    """Enforces a minimum interval between consecutive requests.

    soccerdata readers throttle themselves per HTTP request (we additionally
    raise their ``rate_limit`` attribute); this class spaces our own direct
    requests and reader-method invocations. Double throttling is allowed,
    undercutting never is.
    """

    def __init__(
        self,
        min_interval: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None
        self.request_count = 0
        self.intervals: list[float] = []

    def wait(self) -> None:
        """Blocks until at least ``min_interval`` has passed since the last call."""
        now = self._clock()
        if self._last is not None:
            elapsed = now - self._last
            if elapsed < self.min_interval:
                pause = self.min_interval - elapsed
                log.info("Drossel: %.2fs Pause (Mindestabstand %.1fs)", pause, self.min_interval)
                self._sleep(pause)
                now = self._clock()
            self.intervals.append(now - self._last)
        self._last = now
        self.request_count += 1


class BudgetGuard:
    """Counts requests against a per-run budget; ``limit=None`` means unlimited.

    ``spend`` books a conservative estimate BEFORE a call and raises when the
    estimate would exceed the budget (the source run stops before the call
    starts). ``book_file_based`` books the real consumption measured via the
    cache-file delta AFTER a call: it never blocks (the requests already
    happened) but tops up ``spent`` so the next estimate check triggers.
    ``estimated`` and ``file_based`` are reported separately in the runs log.
    """

    def __init__(self, source: str, limit: int | None) -> None:
        self.source = source
        self.limit = limit
        self.spent = 0
        self.estimated = 0
        self.file_based = 0

    def spend(self, n: int = 1) -> None:
        if self.limit is not None and self.spent + n > self.limit:
            raise BudgetExceeded(self.source, self.limit, self.spent, n)
        self.spent += n
        self.estimated += n
        if self.limit is not None:
            log.info(
                "Budget %s: %d von %d Requests verbraucht",
                self.source,
                self.spent,
                self.limit,
            )

    def book_file_based(self, estimate: int, actual: int) -> None:
        """Books the measured consumption (cache-file delta) after a call."""
        self.file_based += actual
        if actual > estimate:
            extra = actual - estimate
            self.spent += extra
            log.info(
                "Budget %s: Nachbuchung %d Request(s) (datei-basiert %d, geschaetzt %d)",
                self.source,
                extra,
                actual,
                estimate,
            )
            if self.limit is not None and self.spent > self.limit:
                log.warning(
                    "Budget %s: real %d von %d Requests verbraucht, die Schaetzung war "
                    "zu niedrig. Der naechste Reader-Aufruf stoppt den Quell-Lauf.",
                    self.source,
                    self.spent,
                    self.limit,
                )
