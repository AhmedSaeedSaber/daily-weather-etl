-- Schema for the daily weather warehouse.
-- Loaded by src/load.py, checked by src/reconcile.py.

DROP TABLE IF EXISTS staging_daily_weather;
DROP TABLE IF EXISTS fact_daily_weather;
DROP TABLE IF EXISTS dim_city;
DROP TABLE IF EXISTS load_log;

CREATE TABLE dim_city (
    city_key   TEXT PRIMARY KEY,
    city_name  TEXT NOT NULL,
    latitude   REAL NOT NULL,
    longitude  REAL NOT NULL,
    timezone   TEXT NOT NULL
);

-- Staging keeps the payload as it arrived, one row per city-day, before any typing.
CREATE TABLE staging_daily_weather (
    city_key        TEXT NOT NULL,
    obs_date        TEXT NOT NULL,
    tmax_raw        TEXT,
    tmin_raw        TEXT,
    tmean_raw       TEXT,
    precipitation_raw TEXT,
    source_url      TEXT,
    loaded_at       TEXT NOT NULL,
    PRIMARY KEY (city_key, obs_date)
);

-- The modelled table: one row per city per calendar day, typed and constrained.
CREATE TABLE fact_daily_weather (
    city_key      TEXT NOT NULL REFERENCES dim_city(city_key),
    obs_date      TEXT NOT NULL,
    temp_max_c    REAL,
    temp_min_c    REAL,
    temp_mean_c   REAL,
    precipitation_mm REAL,
    is_complete   INTEGER NOT NULL DEFAULT 1,
    loaded_at     TEXT NOT NULL,
    PRIMARY KEY (city_key, obs_date),
    CHECK (temp_max_c IS NULL OR (temp_max_c BETWEEN -45 AND 55)),
    CHECK (temp_min_c IS NULL OR (temp_min_c BETWEEN -45 AND 55)),
    CHECK (precipitation_mm IS NULL OR precipitation_mm >= 0)
);

CREATE TABLE load_log (
    run_at        TEXT NOT NULL,
    city_key      TEXT NOT NULL,
    rows_in_source INTEGER NOT NULL,
    rows_inserted INTEGER NOT NULL,
    rows_updated  INTEGER NOT NULL,
    rows_rejected INTEGER NOT NULL
);

CREATE INDEX idx_fact_date ON fact_daily_weather(obs_date);
