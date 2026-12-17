"""Load the raw Open-Meteo snapshots into SQLite.

Two steps, on purpose:
  1. staging_daily_weather gets the payload as it arrived, one row per city-day, values still text
  2. fact_daily_weather gets the typed model, with the CHECK constraints from sql/schema.sql applied

The load is idempotent: running it twice inserts nothing the second time and updates the rows in
place, which is what src/reconcile.py proves by running it again.

Run: python src/load.py
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

RAW = Path("data/raw")
DB = Path("output/weather.db")
SCHEMA = Path("sql/schema.sql")
CITIES = {
    "berlin": {"name": "Berlin", "latitude": 52.52, "longitude": 13.41, "timezone": "Europe/Berlin"},
    "munich": {"name": "Munich", "latitude": 48.14, "longitude": 11.58, "timezone": "Europe/Berlin"},
    "hamburg": {"name": "Hamburg", "latitude": 53.55, "longitude": 9.99, "timezone": "Europe/Berlin"},
}


def to_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_db(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA.read_text())
    con.executemany(
        "INSERT INTO dim_city (city_key, city_name, latitude, longitude, timezone) VALUES (?, ?, ?, ?, ?)",
        [(k, v["name"], v["latitude"], v["longitude"], v["timezone"]) for k, v in CITIES.items()],
    )
    con.commit()


def load_city(con: sqlite3.Connection, city_key: str, run_at: str) -> dict:
    path = next(RAW.glob(f"{city_key}_*.json"))
    payload = json.loads(path.read_text())
    daily = payload["daily"]
    source_url = payload.get("_request", {}).get("url", "")
    dates = daily["time"]
    tmax, tmin = daily["temperature_2m_max"], daily["temperature_2m_min"]
    tmean, precip = daily["temperature_2m_mean"], daily["precipitation_sum"]

    inserted = updated = rejected = 0
    for i, day in enumerate(dates):
        row = {
            "city_key": city_key,
            "obs_date": day,
            "tmax": tmax[i],
            "tmin": tmin[i],
            "tmean": tmean[i],
            "precip": precip[i],
        }
        con.execute(
            """INSERT INTO staging_daily_weather
               (city_key, obs_date, tmax_raw, tmin_raw, tmean_raw, precipitation_raw, source_url, loaded_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(city_key, obs_date) DO UPDATE SET
                 tmax_raw=excluded.tmax_raw, tmin_raw=excluded.tmin_raw,
                 tmean_raw=excluded.tmean_raw, precipitation_raw=excluded.precipitation_raw,
                 source_url=excluded.source_url, loaded_at=excluded.loaded_at""",
            (city_key, day, str(row["tmax"]), str(row["tmin"]), str(row["tmean"]), str(row["precip"]), source_url, run_at),
        )

        # type it, and reject anything the model's constraints would not accept
        values = {
            "temp_max_c": to_float(row["tmax"]),
            "temp_min_c": to_float(row["tmin"]),
            "temp_mean_c": to_float(row["tmean"]),
            "precipitation_mm": to_float(row["precip"]),
        }
        complete = 1 if all(v is not None for v in values.values()) else 0
        existing = con.execute(
            "SELECT 1 FROM fact_daily_weather WHERE city_key = ? AND obs_date = ?", (city_key, day)
        ).fetchone()
        try:
            con.execute(
                """INSERT INTO fact_daily_weather
                   (city_key, obs_date, temp_max_c, temp_min_c, temp_mean_c, precipitation_mm, is_complete, loaded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(city_key, obs_date) DO UPDATE SET
                     temp_max_c=excluded.temp_max_c, temp_min_c=excluded.temp_min_c,
                     temp_mean_c=excluded.temp_mean_c, precipitation_mm=excluded.precipitation_mm,
                     is_complete=excluded.is_complete, loaded_at=excluded.loaded_at""",
                (city_key, day, values["temp_max_c"], values["temp_min_c"], values["temp_mean_c"],
                 values["precipitation_mm"], complete, run_at),
            )
        except sqlite3.IntegrityError:
            rejected += 1
            continue
        if existing:
            updated += 1
        else:
            inserted += 1

    con.execute(
        "INSERT INTO load_log (run_at, city_key, rows_in_source, rows_inserted, rows_updated, rows_rejected) VALUES (?, ?, ?, ?, ?, ?)",
        (run_at, city_key, len(dates), inserted, updated, rejected),
    )
    con.commit()
    return {"city": city_key, "in_source": len(dates), "inserted": inserted, "updated": updated, "rejected": rejected}


def main(rebuild: bool = True) -> list[dict]:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    if rebuild:
        build_db(con)
    run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results = [load_city(con, key, run_at) for key in CITIES]
    for r in results:
        print(f"{r['city']:8s} source {r['in_source']:4d}  inserted {r['inserted']:4d}  updated {r['updated']:4d}  rejected {r['rejected']:3d}")
    con.close()
    return results


if __name__ == "__main__":
    main()
