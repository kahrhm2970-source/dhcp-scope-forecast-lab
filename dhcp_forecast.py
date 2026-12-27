#!/usr/bin/env python3
"""Offline DHCP scope utilization forecaster.

Reads a CSV of periodic scope snapshots and estimates, per scope, the
current utilization, the average daily growth in leased addresses, and
how many days remain before warning (85%) and full (100%) thresholds.
No network access and no live DHCP server queries: input is a file the
operator exports or records manually.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime

WARN_PCT = 85.0


@dataclass
class ScopeReport:
    scope: str
    snapshots: int
    total_addresses: int
    latest_used: int
    utilization_pct: float
    growth_per_day: float
    days_to_warn: float | None
    days_to_full: float | None
    status: str  # ok | warning | critical | stable


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.strip())


def analyze(rows: list[dict]) -> list[ScopeReport]:
    grouped: dict[str, list[tuple[datetime, int, int]]] = defaultdict(list)
    for row in rows:
        ts = _parse_ts(row["timestamp"])
        total = int(row["total"])
        used = int(row["used"])
        if total <= 0:
            raise ValueError(f"total must be positive for scope {row['scope']}")
        if used < 0 or used > total:
            raise ValueError(f"used out of range for scope {row['scope']}: {used}/{total}")
        grouped[row["scope"].strip()].append((ts, total, used))

    reports: list[ScopeReport] = []
    for scope, points in sorted(grouped.items()):
        points.sort(key=lambda p: p[0])
        first_ts, _, first_used = points[0]
        last_ts, total, last_used = points[-1]
        days = (last_ts - first_ts).total_seconds() / 86400
        growth = (last_used - first_used) / days if days > 0 else 0.0
        util = round(last_used / total * 100, 2)
        warn_at = total * WARN_PCT / 100

        def days_until(target: float) -> float | None:
            if last_used >= target:
                return 0.0
            if growth <= 0:
                return None
            return round((target - last_used) / growth, 1)

        if util >= 100:
            status = "critical"
        elif util >= WARN_PCT:
            status = "warning"
        elif growth <= 0:
            status = "stable"
        else:
            status = "ok"

        reports.append(ScopeReport(
            scope=scope,
            snapshots=len(points),
            total_addresses=total,
            latest_used=last_used,
            utilization_pct=util,
            growth_per_day=round(growth, 3),
            days_to_warn=days_until(warn_at),
            days_to_full=days_until(float(total)),
            status=status,
        ))
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", help="CSV with columns: timestamp,scope,total,used")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)

    with open(args.csv_file, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("No rows in CSV.", file=sys.stderr)
        return 1

    reports = analyze(rows)
    if args.json:
        print(json.dumps([asdict(r) for r in reports], indent=2))
    else:
        for r in reports:
            print(
                f"{r.scope}: {r.latest_used}/{r.total_addresses} used "
                f"({r.utilization_pct}%), growth {r.growth_per_day}/day, "
                f"days to 85%: {r.days_to_warn}, days to full: {r.days_to_full}, "
                f"status: {r.status}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
