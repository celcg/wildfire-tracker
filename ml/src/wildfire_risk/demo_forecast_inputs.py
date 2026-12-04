"""Cache historical IFS values for the local exploratory Galicia demo."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
from threading import Event, Lock
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd

from .h3_grid import WGS84_TO_UTM29, build_h3_grid, load_geojson_boundary
from .weather_capture import issuance_utc
from .weather_forecasts import VARIABLES, validate_ifs_points


def pilot_points(cells, count=12):
    projected = [
        WGS84_TO_UTM29.transform(cell.weather_longitude, cell.weather_latitude)
        for cell in cells
    ]

    def distance(i, j):
        x, y = projected[i]
        a, b = projected[j]
        return (x - a) ** 2 + (y - b) ** 2

    sample = [0]
    while len(sample) < min(count, len(cells)):
        sample.append(max(range(len(cells)), key=lambda i: min(distance(i, j) for j in sample)))
    nearest = [min(range(len(sample)), key=lambda j: distance(i, sample[j]))
               for i in range(len(cells))]
    return [cells[i] for i in sample], nearest


def summarize_point(point, day):
    start = issuance_utc(day)
    end = issuance_utc(day + timedelta(days=1))
    stamps = point["hourly"]["time"]
    start_text, end_text = start.strftime("%Y-%m-%dT%H:%M"), end.strftime("%Y-%m-%dT%H:%M")
    slots = [i for i, t in enumerate(stamps) if start_text <= t < end_text]
    rain_slots = [i for i, t in enumerate(stamps) if start_text < t <= end_text]
    return {
        "temperature_max": max(point["hourly"]["temperature_2m"][i] for i in slots),
        "humidity_min": min(point["hourly"]["relative_humidity_2m"][i] for i in slots),
        "wind_max": max(point["hourly"]["wind_speed_10m"][i] for i in slots),
        "rain_sum": sum(point["hourly"]["precipitation"][i] for i in rain_slots),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("start must be on or before end")
    cells = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
    points, nearest = pilot_points(cells)
    args.output.mkdir(parents=True, exist_ok=True)
    rate_limited = Event()
    request_lock = Lock()
    next_request = 0.0

    def fetch(day):
        nonlocal next_request
        run = (day - timedelta(days=1)).isoformat() + "T12:00"
        params = dict(latitude=",".join(f"{p.weather_latitude:.6f}" for p in points),
                      longitude=",".join(f"{p.weather_longitude:.6f}" for p in points),
                      models="ecmwf_ifs", run=run, timezone="GMT", wind_speed_unit="ms",
                      hourly=",".join(VARIABLES), forecast_hours=48)
        url = "https://single-runs-api.open-meteo.com/v1/forecast?" + urlencode(params)
        key = sha256(url.encode()).hexdigest()[:12]
        raw_path = args.output / f"{day}-{key}.json"
        record = {"target_date": day.isoformat(), "run_utc": run, "url": url}
        try:
            if raw_path.exists():
                raw = raw_path.read_bytes()
            else:
                # Each batched request includes twelve locations.
                with request_lock:
                    now = monotonic()
                    slot = max(now, next_request)
                    next_request = slot + 1.4
                sleep(slot - now)
                if rate_limited.is_set():
                    return {**record, "error": "Deferred after provider quota limit"}, []
                with urlopen(url, timeout=20) as response:
                    raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("Forecast response exceeds size limit")
            data = validate_ifs_points(json.loads(raw), day, len(points))
            if not raw_path.exists():
                raw_path.write_bytes(raw)
            record.update(file=raw_path.name, sha256=sha256(raw).hexdigest())
            aggregates = [summarize_point(p, day) for p in data]
            return record, [
                {"target_date": day, "h3_cell": cell.h3_cell, **aggregates[index]}
                for cell, index in zip(cells, nearest, strict=True)
            ]
        except HTTPError as error:
            if error.code == 429:
                rate_limited.set()
            record["error"] = str(error)
            return record, []
        except (OSError, ValueError, TypeError) as error:
            record["error"] = str(error)
            return record, []

    days = pd.date_range(args.start, args.end, freq="D").date
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = []
        for number, result in enumerate(pool.map(fetch, days), 1):
            results.append(result)
            if number % 30 == 0:
                print(f"{number}/{len(days)} forecast dates processed", flush=True)
    manifest = [item[0] for item in results]
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rows = [row for _, batch in results for row in batch]
    if not rows:
        raise SystemExit("No forecasts downloaded. See manifest.json")
    pd.DataFrame(rows).to_parquet(args.output / "forecasts.parquet", index=False)
    print(f"{sum('error' not in row for row in manifest)}/{len(days)} dates; "
          f"{len(cells)} cells mapped to {len(points)} sampled points")


if __name__ == "__main__":
    main()
