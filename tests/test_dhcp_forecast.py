import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dhcp_forecast import analyze


def row(ts, scope, total, used):
    return {"timestamp": ts, "scope": scope, "total": str(total), "used": str(used)}


def test_growing_scope_forecast():
    rows = [
        row("2026-12-01T08:00:00", "office", 200, 100),
        row("2026-12-11T08:00:00", "office", 200, 150),
    ]
    (r,) = analyze(rows)
    assert r.utilization_pct == 75.0
    assert r.growth_per_day == 5.0
    assert r.days_to_warn == 4.0   # 170 warn threshold, 20 left / 5 per day
    assert r.days_to_full == 10.0
    assert r.status == "ok"


def test_warning_and_stable_scopes():
    rows = [
        row("2026-12-01T08:00:00", "cctv", 100, 90),
        row("2026-12-05T08:00:00", "cctv", 100, 90),
        row("2026-12-01T08:00:00", "guest", 100, 40),
        row("2026-12-05T08:00:00", "guest", 100, 38),
    ]
    by_scope = {r.scope: r for r in analyze(rows)}
    assert by_scope["cctv"].status == "warning"
    assert by_scope["cctv"].days_to_full is None  # no growth
    assert by_scope["guest"].status == "stable"


def test_invalid_used_rejected():
    try:
        analyze([row("2026-12-01T08:00:00", "x", 10, 11)])
    except ValueError:
        return
    raise AssertionError("expected ValueError")
