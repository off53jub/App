from datetime import datetime, timedelta, timezone

from ticket_watcher.config import MIN_CHECK_INTERVAL_SEC, Target
from ticket_watcher.scheduler import compute_interval_sec


def make_target(**overrides) -> Target:
    defaults = dict(
        id="t1",
        name="test",
        url="https://example.com",
        check_interval_sec=300,
        burst_window_sec=300,
        burst_interval_sec=5,
        sale_start_at=None,
    )
    defaults.update(overrides)
    return Target(**defaults)


def test_no_sale_start_uses_normal_interval():
    t = make_target()
    now = datetime.now(timezone.utc)
    assert compute_interval_sec(t, now) == 300


def test_far_from_sale_start_uses_normal_interval():
    sale_start = datetime(2026, 8, 1, 10, 0, 0, tzinfo=timezone.utc)
    t = make_target(sale_start_at=sale_start.isoformat())
    now = sale_start - timedelta(hours=1)
    assert compute_interval_sec(t, now) == 300


def test_within_burst_window_before_sale_start_uses_burst_interval():
    sale_start = datetime(2026, 8, 1, 10, 0, 0, tzinfo=timezone.utc)
    t = make_target(sale_start_at=sale_start.isoformat())
    now = sale_start - timedelta(seconds=60)
    assert compute_interval_sec(t, now) == 5


def test_within_burst_window_after_sale_start_uses_burst_interval():
    sale_start = datetime(2026, 8, 1, 10, 0, 0, tzinfo=timezone.utc)
    t = make_target(sale_start_at=sale_start.isoformat())
    now = sale_start + timedelta(seconds=120)
    assert compute_interval_sec(t, now) == 5


def test_interval_never_below_minimum():
    t = make_target(check_interval_sec=1, burst_interval_sec=1)
    now = datetime.now(timezone.utc)
    assert compute_interval_sec(t, now) == MIN_CHECK_INTERVAL_SEC


def test_invalid_sale_start_falls_back_to_normal_interval():
    t = make_target(sale_start_at="not-a-date")
    now = datetime.now(timezone.utc)
    assert compute_interval_sec(t, now) == 300
