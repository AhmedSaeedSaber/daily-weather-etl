"""Reconcile the warehouse against the source files, and prove the load is idempotent.

Every check prints PASS or FAIL with the number behind it, and the script exits non-zero if any
check fails, so it can be wired into CI unchanged.

Run: python src/reconcile.py
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import load as load_module  # noqa: E402  (needs the path above)

RAW = Path("data/raw")
DB = Path("output/weather.db")


def expected_days() -> int:
    """Days between the first and last date in the source, inclusive."""
    path = next(RAW.glob("berlin_*.json"))
    days = json.loads(path.read_text())["daily"]["time"]
    first, last = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    return (last - first).days + 1


def main() -> int:
    con = sqlite3.connect(DB)
    cur = con.cursor()
    one = lambda sql, args=(): cur.execute(sql, args).fetchone()[0]

    cities = one("SELECT count(*) FROM dim_city")
    fact_rows = one("SELECT count(*) FROM fact_daily_weather")
    staging_rows = one("SELECT count(*) FROM staging_daily_weather")
    expected = expected_days() * cities
    checks: list[tuple[str, bool, str]] = []

    checks.append(("dim_city holds every city", cities == len(load_module.CITIES), f"{cities} cities"))
    checks.append(("fact holds one row per city per day", fact_rows == expected, f"{fact_rows:,} of {expected:,} expected rows"))
    checks.append(("staging holds the same number of rows as fact", staging_rows == fact_rows, f"{staging_rows:,} staging rows"))

    dupes = one("SELECT count(*) FROM (SELECT city_key, obs_date, count(*) c FROM fact_daily_weather GROUP BY 1,2 HAVING c > 1)")
    checks.append(("no duplicate city-day keys", dupes == 0, f"{dupes} duplicates"))

    orphans = one("SELECT count(*) FROM fact_daily_weather f LEFT JOIN dim_city c ON f.city_key = c.city_key WHERE c.city_key IS NULL")
    checks.append(("every fact row points at a city in dim_city", orphans == 0, f"{orphans} orphans"))

    per_city = cur.execute("SELECT city_key, count(*), min(obs_date), max(obs_date) FROM fact_daily_weather GROUP BY 1").fetchall()
    days_ok = all(count == expected_days() for _, count, _, _ in per_city)
    checks.append(("every city has the full date window", days_ok, "; ".join(f"{c}: {n:,}" for c, n, _, _ in per_city)))

    gaps = 0
    for city, count, first, last in per_city:
        first_d, last_d = date.fromisoformat(first), date.fromisoformat(last)
        span = (last_d - first_d).days + 1
        if span != count:
            gaps += span - count
    checks.append(("no missing days inside the window", gaps == 0, f"{gaps} missing days"))

    incomplete = one("SELECT count(*) FROM fact_daily_weather WHERE is_complete = 0")
    checks.append(("every row has all four measures", incomplete == 0, f"{incomplete} incomplete rows"))

    out_of_range = one("SELECT count(*) FROM fact_daily_weather WHERE temp_max_c NOT BETWEEN -45 AND 55 OR temp_min_c NOT BETWEEN -45 AND 55")
    checks.append(("temperatures inside the model's range", out_of_range == 0, f"{out_of_range} rows outside -45..55 C"))

    negative_precip = one("SELECT count(*) FROM fact_daily_weather WHERE precipitation_mm < 0")
    checks.append(("no negative precipitation", negative_precip == 0, f"{negative_precip} rows"))

    mismatched = one("""SELECT count(*) FROM (
        SELECT l.city_key, max(l.rows_in_source) AS in_source, count(DISTINCT f.obs_date) AS loaded
        FROM load_log l JOIN fact_daily_weather f ON f.city_key = l.city_key
        GROUP BY l.city_key HAVING in_source <> loaded)""")
    checks.append(("load_log agrees with the fact table", mismatched == 0, f"{mismatched} cities disagree"))

    # idempotency: load again, nothing new may appear
    before = fact_rows
    load_module.main(rebuild=False)
    con2 = sqlite3.connect(DB)
    after = con2.execute("SELECT count(*) FROM fact_daily_weather").fetchone()[0]
    second_inserted = con2.execute("SELECT sum(rows_inserted) FROM load_log WHERE run_at = (SELECT max(run_at) FROM load_log)").fetchone()[0]
    con2.close()
    checks.append(("a second load inserts nothing", after == before and (second_inserted or 0) == 0,
                   f"{before:,} rows before, {after:,} after, {second_inserted or 0} inserted on the second run"))

    width = max(len(name) for name, _, _ in checks)
    failed = 0
    for name, ok, detail in checks:
        failed += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {detail}")
    print()
    print(f"{len(checks) - failed} of {len(checks)} checks pass")
    con.close()
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
