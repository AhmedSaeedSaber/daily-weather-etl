"""Extract daily weather for three German cities from the Open-Meteo archive API.

The raw JSON response for each city is written to data/raw/ exactly as the API returned it,
so the load step can be re-run offline and the source is auditable.

Source: Open-Meteo historical weather API (free, no key): https://open-meteo.com/
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

START = "2024-01-01"
END = "2025-12-31"
RAW = Path("data/raw")

CITIES = {
    "berlin": {"name": "Berlin", "latitude": 52.52, "longitude": 13.41, "timezone": "Europe/Berlin"},
    "munich": {"name": "Munich", "latitude": 48.14, "longitude": 11.58, "timezone": "Europe/Berlin"},
    "hamburg": {"name": "Hamburg", "latitude": 53.55, "longitude": 9.99, "timezone": "Europe/Berlin"},
}
DAILY = "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum"


def fetch(city_key: str, city: dict) -> Path:
    target = RAW / f"{city_key}_{START}_{END}.json"
    if target.exists() and target.stat().st_size > 0:
        print(f"already have {target} ({target.stat().st_size:,} bytes)")
        return target
    params = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "start_date": START,
        "end_date": END,
        "daily": DAILY,
        "timezone": city["timezone"],
    }
    url = "https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(params)
    print(f"fetching {city['name']}")
    with urllib.request.urlopen(url, timeout=60) as response:
        payload = json.loads(response.read().decode())
    payload["_request"] = {"city_key": city_key, "url": url}
    target.write_text(json.dumps(payload, indent=1))
    print(f"saved {target} ({target.stat().st_size:,} bytes, {len(payload['daily']['time'])} days)")
    return target


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for key, city in CITIES.items():
        fetch(key, city)


if __name__ == "__main__":
    main()
