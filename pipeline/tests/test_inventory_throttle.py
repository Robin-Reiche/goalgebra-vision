import pytest

from squadvector_pipeline.inventory.throttle import BudgetExceeded, BudgetGuard, Throttle


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_throttle_enforces_min_interval():
    clock = FakeClock()
    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock.t += seconds

    throttle = Throttle(1.0, clock=clock, sleep=fake_sleep)
    throttle.wait()
    clock.t += 0.2
    throttle.wait()
    clock.t += 2.5
    throttle.wait()

    assert sleeps == pytest.approx([0.8])
    assert all(interval >= 1.0 for interval in throttle.intervals)
    assert throttle.request_count == 3


def test_throttle_fbref_floor_of_seven_seconds():
    clock = FakeClock()
    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock.t += seconds

    throttle = Throttle(7.0, clock=clock, sleep=fake_sleep)
    throttle.wait()
    clock.t += 3.0
    throttle.wait()
    assert sleeps == pytest.approx([4.0])
    assert throttle.intervals[0] >= 7.0


def test_budget_guard_stops_with_german_message():
    guard = BudgetGuard("sofascore", 2)
    guard.spend()
    guard.spend()
    with pytest.raises(BudgetExceeded) as excinfo:
        guard.spend()
    message = str(excinfo.value)
    assert "Request-Budget erreicht" in message
    assert "sofascore" in message
    assert "2 von 2" in message
    assert guard.spent == 2


def test_budget_guard_unlimited_when_no_limit():
    guard = BudgetGuard("clubelo", None)
    for _ in range(100):
        guard.spend()
    assert guard.spent == 100
