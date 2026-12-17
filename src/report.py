"""Run the heating-degree-day query and write output/monthly_hdd.csv.

This is what the warehouse is for: one number per city per month that an energy analyst would
recognise, computed from the modelled table rather than from the raw JSON.

Run: python src/report.py
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

DB = Path("output/weather.db")
SQL = Path("sql/monthly_heating_degree_days.sql")
OUT = Path("output/monthly_hdd.csv")


def main() -> None:
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(SQL.read_text(), con)
    con.close()
    OUT.parent.mkdir(exist_ok=True)
    df.to_csv(OUT, index=False)

    pivot = df.pivot(index="month", columns="city_key", values="hdd")
    yearly = df.groupby("city_key")["hdd"].sum().sort_values(ascending=False)
    print("Heating degree days per year (base 15 C):")
    print(yearly.round(0).to_string())
    print()
    print("Coldest and warmest month by HDD:")
    print(pivot.sum(axis=1).sort_values(ascending=False).head(3).round(0).to_string())
    print()
    print(f"wrote {OUT} ({len(df)} rows)")
    print(df.head(6).to_string(index=False))


if __name__ == "__main__":
    main()
