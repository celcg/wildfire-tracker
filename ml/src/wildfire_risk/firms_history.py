"""Build an auditable retrospective FIRMS history without conflating failed days and zeros."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re

import pandas as pd
from shapely import intersects_xy

from .firms_archive import normalize_firms_frame
from .firms_client import download_area_slice, map_key_from_environment, plan_area_slices
from .h3_grid import assign_h3_cells, build_h3_grid, load_geojson_boundary
from .industrial import industrial_detection_ids
from .labels import build_label_panel
from .thermal_sources import find_thermal_candidates, recurrence_exclusion_catalogue
from .weather_capture import issuance_utc


PRODUCT = "VIIRS_SNPP_SP"
NORMALIZED_SOURCE = "VIIRS_SNPP_375M_STANDARD"


def standard_missing_dates(response):
    """Read the Standard Data columns from NASA's public missing-days table."""
    if response.get("success") is not True:
        raise ValueError("NASA missing-days report did not succeed")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", response["html"], flags=re.S | re.I)
    if not rows or len(rows) != response.get("rowCount"):
        raise ValueError("NASA missing-days report row count does not match")
    missing = set()
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.S | re.I)
        if len(cells) != 4:
            raise ValueError("Unexpected NASA missing-days format")
        observed, sensor = [unescape(re.sub(r"<[^>]+>", "", cell)).strip() for cell in cells[:2]]
        if sensor == "Suomi NPP (VIIRS)":
            missing.add(date.fromisoformat(observed))
    return missing


def incomplete_local_days(start, end, downloaded_utc_dates):
    incomplete = set()
    for day in pd.date_range(start, end, freq="D").date:
        first = issuance_utc(day)
        last = issuance_utc(day + timedelta(days=1)) - timedelta(microseconds=1)
        needed = set(pd.date_range(first.date(), last.date(), freq="D").date)
        if not needed <= downloaded_utc_dates:
            incomplete.add(day)
    return incomplete


def count_months(labels):
    labelled = labels.loc[labels["label_detection"].notna()].copy()
    labelled["month"] = pd.to_datetime(labelled["target_date"]).dt.strftime("%Y-%m")
    result = {}
    for month, rows in labelled.groupby("month"):
        positives = rows.loc[rows.label_detection == 1]
        result[month] = {
            "dates_with_downloads": int(rows.target_date.nunique()),
            "positive_cell_days": len(positives),
            "positive_days": int(positives.target_date.nunique()),
        }
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exclude-utc-date", action="append", type=date.fromisoformat, default=[])
    parser.add_argument("--missing-days-report", type=Path, required=True, help="NASA's saved missing-days JSON")
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("Start must be on or before end")
    known_missing = set(args.exclude_utc_date)
    raw = args.missing_days_report.read_bytes()
    missing_days_hash = sha256(raw).hexdigest()
    known_missing |= standard_missing_dates(json.loads(raw))
    key = map_key_from_environment()
    boundary = load_geojson_boundary(args.boundary)
    cells = build_h3_grid(boundary, resolution=5)
    args.output.mkdir(parents=True, exist_ok=True)
    utc_start = issuance_utc(args.start).date()
    utc_end = (issuance_utc(args.end + timedelta(days=1)) - timedelta(microseconds=1)).date()
    slices = plan_area_slices(utc_start, utc_end)

    def download(part):
        record = {"utc_start": part.start_date.isoformat(), "utc_end": part.end_date.isoformat()}
        try:
            result = download_area_slice(
                map_key=key, api_source=PRODUCT, bounds=boundary.bounds, area_slice=part,
                output_directory=args.output / "firms", timeout_seconds=22,
            )
            frame = pd.read_csv(result.path)
            record.update(file=result.path.name, url=result.source_url,
                          sha256=sha256(result.path.read_bytes()).hexdigest())
            return record, frame
        except (RuntimeError, ValueError, OSError):
            # Do not log transport exceptions, which can include a credential-bearing URL.
            return {**record, "error": "download_or_validation_failed"}, None

    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for number, result in enumerate(pool.map(download, slices), 1):
            results.append(result)
            if number % 20 == 0:
                print(f"{number}/{len(slices)} FIRMS slices processed", flush=True)
    cutoff = datetime.now(timezone.utc)
    manifest = {"captured_at_utc": cutoff.isoformat(), "product": PRODUCT,
                "slices": [item[0] for item in results]}
    (args.output / "firms-manifest.json").write_text(json.dumps(manifest, indent=2))
    frames = [frame for _, frame in results if frame is not None]
    if not frames:
        raise SystemExit("No usable FIRMS slices")
    available = {
        day for (record, frame), part in zip(results, slices, strict=True)
        if frame is not None
        for day in pd.date_range(part.start_date, part.end_date, freq="D").date
    }
    available -= known_missing
    excluded = incomplete_local_days(args.start, args.end, available)
    detections, _ = normalize_firms_frame(
        pd.concat(frames, ignore_index=True), source_product=NORMALIZED_SOURCE,
    )
    detections = detections.loc[
        intersects_xy(boundary, detections.longitude, detections.latitude)
        & detections.confidence.isin({"nominal", "high"})
    ].copy()
    detections = assign_h3_cells(detections, resolution=5)
    detections["target_date"] = pd.to_datetime(
        detections["observed_at_utc"], utc=True,
    ).dt.tz_convert("Europe/Madrid").dt.date
    detections = detections.loc[
        detections["target_date"].between(args.start, args.end)
        & ~detections["target_date"].isin(excluded)
    ].copy()
    detections["available_at"] = cutoff
    candidates = find_thermal_candidates(detections, as_of=cutoff)
    review = recurrence_exclusion_catalogue(candidates)
    filtered_ids = industrial_detection_ids(review, as_of=cutoff)
    labels = build_label_panel(
        detections, h3_cells=[cell.h3_cell for cell in cells],
        start_date=args.start, end_date=args.end, excluded_dates=excluded,
        accepted_confidence=frozenset({"nominal", "high"}),
        industrial_review=review, policy_cutoff=cutoff,
    )
    labels.to_parquet(args.output / "labels.parquet", index=False)
    detections.to_parquet(args.output / "detections.parquet", index=False)
    review.to_parquet(args.output / "exclusions.parquet", index=False)
    candidates.to_parquet(args.output / "candidates.parquet", index=False)
    report = {
        "mode": "retrospective_exploratory",
        "period": [args.start.isoformat(), args.end.isoformat()],
        "excluded_local_dates": sorted(day.isoformat() for day in excluded),
        "official_missing_days_sha256": missing_days_hash,
        "known_missing_utc_dates": sorted(
            day.isoformat() for day in known_missing if utc_start <= day <= utc_end
        ),
        "coverage_definition": "validated FIRMS downloads intersecting each local day; not satellite-pass coverage",
        "nominal_high_detections": len(detections),
        "recurrence_exclusions": len(filtered_ids),
        "months": count_months(labels),
    }
    (args.output / "firms-report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
