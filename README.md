# Daily weather ETL: from an API to a warehouse that can prove itself

A personal project on public data. Nothing here comes from an employer, and no employer is named.

**The question.** Not "what was the weather". The question is whether a small pipeline can be built so that, months later, anyone can answer *is this table complete and correct* without re-reading the code. Daily weather for three German cities is the test case because the shape is familiar: one row per city per day, and every gap is obvious once you look.

**The data.** Open-Meteo historical weather API, free and keyless: <https://open-meteo.com/>. Daily maximum, minimum and mean temperature plus precipitation for Berlin, Munich and Hamburg, 1 January 2024 to 31 December 2025. The API's response for each city is committed under `data/raw/` exactly as it arrived, so the load can be re-run offline and the source stays auditable.

**The method.** Four small steps, each one runnable on its own:

| step | file | what it does |
|---|---|---|
| extract | `src/extract.py` | calls the API once per city, saves the raw JSON untouched |
| load | `src/load.py` | stages the payload as text, then types it into `fact_daily_weather` with CHECK constraints, upserting on (city, date) |
| reconcile | `src/reconcile.py` | twelve checks against the source and the model, including running the load a second time to prove it is idempotent |
| report | `src/report.py` | monthly heating degree days per city, the first thing an energy analyst would ask for |

The schema (`sql/schema.sql`) separates `staging_daily_weather` (what arrived, as text) from `fact_daily_weather` (typed, constrained) and keeps a `load_log` row per city per run, so a future reader can see when each row was written.

**The result, in numbers.**

- **2,193 rows** in the fact table: 3 cities x 731 days, with **no missing days** and no incomplete rows.
- **12 of 12 reconciliation checks pass**, including: fact row count equals the expected days in the window, staging and fact agree row for row, no duplicate city-day keys, no orphans against `dim_city`, and `load_log` agrees with the table.
- The idempotency check is a real run, not an assertion: the load is executed a second time inside `reconcile.py` and inserts **0** rows, updating 2,193 in place.
- The first real output: heating degree days (base 15 C) over the two years are **Munich 4,285**, **Berlin 3,890**, **Hamburg 3,772** - Munich needs about 13% more heating energy than Hamburg for the same building, which is the kind of sentence this warehouse exists to support.

**What the data does not prove.** Heating degree days are a convention, not a measurement: 15 C is a common German base temperature and a different base gives a different ranking. Open-Meteo's archive is modelled reanalysis interpolated to a grid point near the city centre, not a reading from a station, so it is not the temperature on any particular street. Nothing here knows anything about buildings, insulation, gas consumption or prices - a city with more heating degree days is not automatically using more energy. Two years is a sample: 2024 and 2025 say nothing about a normal decade, and the pipeline makes no claim to have measured a trend.

**How to run it.**

```bash
pip install -r requirements.txt
python src/extract.py      # three API calls, writes data/raw/*.json (skips files it already has)
python src/load.py         # builds output/weather.db from sql/schema.sql
python src/reconcile.py    # twelve checks, exit code 1 if any fails
python src/report.py       # writes output/monthly_hdd.csv
```

`output/weather.db` is ignored by git; `output/monthly_hdd.csv` is committed so the numbers can be read without running anything.

**Files.** `src/extract.py`, `src/load.py`, `src/reconcile.py`, `src/report.py`, `sql/schema.sql`, `sql/monthly_heating_degree_days.sql`, `data/raw/` the untouched API responses, `output/monthly_hdd.csv`, `EXPLAINER.ar.md` a short Arabic walkthrough for talking about this in an interview.

**Arabic walkthrough:** [`EXPLAINER.ar.md`](EXPLAINER.ar.md) - the same project explained in Arabic, with the three questions an interviewer asks (what was the question, what I did, what I would do differently) and my answers to each.
