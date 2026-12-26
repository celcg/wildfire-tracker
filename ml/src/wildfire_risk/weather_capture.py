"""Store a local, timestamped sample of weather availability before issuance."""

from argparse import ArgumentParser
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode
from zoneinfo import ZoneInfo


LOCAL = ZoneInfo("Europe/Madrid")
STATIONS = (10045, 10124)
PILOT_PARAMETERS = {
    "temperature_max": "TA_MAX_1.5m",
    "relative_humidity_mean": "HR_AVG_1.5m",
    "precipitation": "PP_SUM_1.5m",
    "wind_gust": "VV_RACHA_10m",
}
QUALITY = {0: "provisional", 1: "valid_original", 5: "valid_interpolated"}
OBSERVATIONS_URL = (
    "https://servizos.meteogalicia.gal/mgrss/observacion/"
    "ultimosHorariosEstacions.action?idEst=10045,10124&numHoras=48"
)
STATION_CATALOG_URL = "https://servizos.meteogalicia.gal/mgrss/observacion/listaEstacionsMeteo.action"
NETWORK_OBSERVATIONS_URL = (
    "https://servizos.meteogalicia.gal/mgrss/observacion/ultimosHorariosEstacions.action?"
    + urlencode({"numHoras": 30, "idParam": ",".join(PILOT_PARAMETERS.values())})
)
MODEL_METADATA_URL = "https://api.open-meteo.com/data/ecmwf_ifs/static/meta.json"


def issuance_utc(day: date) -> datetime:
    return datetime.combine(day, time.min, LOCAL).astimezone(timezone.utc)


def summarize_observations(payload: dict, *, target_day: date,
                           acquired_at: datetime, station_ids=STATIONS) -> dict:
    if acquired_at.utcoffset() is None:
        raise ValueError("Acquisition time must include timezone")
    start = issuance_utc(target_day - timedelta(days=1))
    end = issuance_utc(target_day)
    expected = int((end - start).total_seconds() // 3600)
    stations = {}
    for station in payload["listHorarios"]:
        hours = set()
        coverage = {code: {} for code in PILOT_PARAMETERS.values()}
        for row in station["listaInstantes"]:
            # MeteoGalicia declares instanteLecturaUTC as UTC without an offset.
            stamp = datetime.fromisoformat(row["instanteLecturaUTC"])
            stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp
            if start <= stamp < end and stamp <= acquired_at:
                hours.add(stamp)
                for measure in row.get("listaMedidas", []):
                    code = measure.get("codigoParametro")
                    if code not in coverage:
                        continue
                    value = measure.get("valor")
                    quality = "unusable"
                    if type(value) in (int, float) and isfinite(value):
                        quality = QUALITY.get(measure.get("lnCodigoValidacion"), "unusable")
                    previous = coverage[code].setdefault(stamp, (quality, value))
                    if previous != (quality, value):
                        coverage[code][stamp] = ("unusable", None)
        stations[str(station["idEstacion"])] = {
            "reading_timestamps": len(hours),
            "last_reading_utc": max(hours).isoformat() if hours else None,
            "parameter_hours": {
                name: {
                    status: sum(quality == status for quality, _ in coverage[code].values())
                    for status in (*QUALITY.values(), "unusable")
                } | {"missing": expected - len(coverage[code])}
                for name, code in PILOT_PARAMETERS.items()
            },
        }
    return {
        "expected_yesterday_hours": expected,
        "captured_by_cutoff": acquired_at <= end,
        "returned_station_count": len(stations),
        "stations": (stations if station_ids is None else
                     {str(station): stations.get(str(station)) for station in station_ids}),
    }


def _fetch_json(url: str, path: Path, *, max_bytes=2_000_000) -> tuple[dict, datetime, dict]:
    with urlopen(url, timeout=20) as response:
        raw = response.read(max_bytes + 1)
        acquired = datetime.now(timezone.utc)
        server_date = response.headers.get("Date")
    if len(raw) > max_bytes:
        raise ValueError("Weather sample exceeds size limit")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")
    path.write_bytes(raw)
    return payload, acquired, {
        "url": url, "file": path.name, "acquired_at_utc": acquired.isoformat(),
        "server_date": server_date, "sha256": sha256(raw).hexdigest(),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("target_day", type=date.fromisoformat)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--all-stations", action="store_true",
                        help="Archive the current network, four pilot variables and station catalogue")
    args = parser.parse_args()
    issued_at = issuance_utc(args.target_day)
    candidate_run = datetime.combine(
        args.target_day - timedelta(days=1), time(12), timezone.utc
    )
    capture_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = args.directory / args.target_day.isoformat() / capture_id
    directory.mkdir(parents=True)
    manifest = {"target_day": args.target_day.isoformat(),
                "issued_at_utc": issued_at.isoformat(),
                "station_scope": "all_in_service" if args.all_stations else "two_station_pilot",
                "sources": {}}
    sources = manifest["sources"]
    failed = False
    urls = [("observations", NETWORK_OBSERVATIONS_URL if args.all_stations else OBSERVATIONS_URL),
            ("forecast-metadata", MODEL_METADATA_URL)]
    if args.all_stations:
        urls.append(("station-catalog", STATION_CATALOG_URL))
    for name, url in urls:
        try:
            payload, acquired, details = _fetch_json(url, directory / f"{name}.json",
                                                     max_bytes=20_000_000 if args.all_stations else 2_000_000)
            sources[name] = details
            if name == "observations":
                details["summary"] = summarize_observations(
                    payload, target_day=args.target_day, acquired_at=acquired,
                    station_ids=None if args.all_stations else STATIONS,
                )
            elif name == "forecast-metadata":
                available = datetime.fromtimestamp(
                    payload["last_run_availability_time"], timezone.utc
                )
                reference = datetime.fromtimestamp(
                    payload["last_run_initialisation_time"], timezone.utc
                )
                details.update(
                    reference_time_utc=reference.isoformat(),
                    provider_available_at_utc=available.isoformat(),
                    is_candidate_run=reference == candidate_run,
                    available_with_margin_by_cutoff=(
                        reference == candidate_run
                        and reference <= available
                        and available + timedelta(minutes=10) <= issued_at
                    ),
                )
        except (OSError, ValueError, KeyError, TypeError) as error:
            sources.setdefault(name, {"url": url})["error"] = str(error)
            failed = True
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(directory / "manifest.json")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
