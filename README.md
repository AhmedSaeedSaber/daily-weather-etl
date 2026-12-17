# A weather pipeline that can answer for itself months later

Personal project on public data. No employer involved, no employer named.

The interesting question was never the weather. It was whether a small pipeline can be built so that in six months somebody can ask "is this table complete and right" and get an answer without reading my code. Daily weather for three German cities is the test case because the shape is boring and the gaps are easy to spot.

Source is the Open-Meteo historical archive, free and keyless (<https://open-meteo.com/>). Daily max, min and mean temperature plus precipitation for Berlin, Munich and Hamburg, 1 January 2024 to 31 December 2025. The response for each city is committed under `data/raw/` exactly as it arrived, so the load can be re-run offline and the source stays checkable.

## Four steps, each runnable alone

| step | file | what it does |
|---|---|---|
| extract | `src/extract.py` | calls the API once per city, saves the raw JSON untouched |
| load | `src/load.py` | stages the payload as text, then types it into `fact_daily_weather` with CHECK constraints, upserting on (city, date) |
| reconcile | `src/reconcile.py` | twelve checks against the source and the model, including running the load a second time to prove it is idempotent |
| report | `src/report.py` | monthly heating degree days per city, the first thing an energy analyst asks for |

`sql/schema.sql` keeps `staging_daily_weather` (what arrived, as text) apart from `fact_daily_weather` (typed, constrained), and writes a `load_log` row per city per run so a later reader can see when each row landed. Staging as text then typing it is more work than reading JSON straight into columns. I kept it because a bad value then fails loudly instead of arriving as a null nobody notices.

## What it produced

- 2,193 rows in the fact table: 3 cities by 731 days, no missing days, no incomplete rows.
- 12 of 12 checks pass: row count equals the expected days in the window, staging and fact agree row for row, no duplicate city-day keys, no orphans against `dim_city`, `load_log` agrees with the table.
- The idempotency check is a real second run inside `reconcile.py`, not an assertion. It inserts 0 rows and updates 2,193 in place.
- First real output, heating degree days at base 15 C over the two years: Munich 4,285, Berlin 3,890, Hamburg 3,772. Munich needs roughly 13% more heating energy than Hamburg for the same building, which is the kind of sentence this thing exists to support.

## What it cannot tell you

Heating degree days are a convention, not a measurement. 15 C is a common German base and a different base reorders the cities. Open-Meteo's archive is modelled reanalysis interpolated to a grid point near each city centre, not a reading from a station, so it is not the temperature on any particular street. Nothing here knows about buildings, insulation, gas or prices: a city with more heating degree days is not automatically burning more. Two years is a sample and says nothing about a normal decade.

If I did it again I would put the base temperature in a table rather than in a SQL literal, because the first thing anyone will ask for is 18 C instead of 15.

## Running it

```bash
pip install -r requirements.txt
python src/extract.py      # three API calls, writes data/raw/*.json, skips files it already has
python src/load.py         # builds output/weather.db from sql/schema.sql
python src/reconcile.py    # twelve checks, exit code 1 if any fails
python src/report.py       # writes output/monthly_hdd.csv
```

`output/weather.db` is gitignored. `output/monthly_hdd.csv` is committed so the numbers can be read without running anything.

`src/extract.py`, `src/load.py`, `src/reconcile.py`, `src/report.py`, `sql/schema.sql`, `sql/monthly_heating_degree_days.sql`, `data/raw/` the untouched responses, `output/monthly_hdd.csv`.
