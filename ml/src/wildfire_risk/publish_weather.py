"""Generate and validate one Galicia weather-only artifact, then publish it once."""
from datetime import datetime, timedelta
from pathlib import Path
from subprocess import run
from sys import executable
from tempfile import TemporaryDirectory

from google.api_core.exceptions import PreconditionFailed

from config import MAP_SNAPSHOT_BUCKET, MAP_SNAPSHOT_DIR
from published_map import get_map_store
from .boundary_source import load_boundary_source, validate_boundary_file
from .h3_grid import build_h3_grid, load_geojson_boundary
from .release_check import load_object, validate_preview
from .weather_capture import LOCAL


def scheduled_day(now):
    today = now.astimezone(LOCAL).date()
    return today + timedelta(days=int(now.astimezone(LOCAL).hour >= 19))


def main():
    if not MAP_SNAPSHOT_BUCKET:
        raise SystemExit("Set the private snapshot bucket before publishing")
    day = scheduled_day(datetime.now(LOCAL))
    store = get_map_store(MAP_SNAPSHOT_DIR, MAP_SNAPSHOT_BUCKET, writer=True)
    try:
        store.read_galicia_weather(day)
    except FileNotFoundError:
        pass
    else:
        print(f"Galicia weather already published for {day}", flush=True)
        return
    resources = Path(__file__).resolve().parents[2] / "galicia-resources"
    boundary = resources / "ES11-region-01m-4326-2024.geojson"
    validate_boundary_file(boundary, load_boundary_source(resources / "sources.toml"))
    grid = build_h3_grid(load_geojson_boundary(boundary), resolution=5)
    with TemporaryDirectory() as output:
        run([executable, "-m", "wildfire_risk.prospective_demo", str(boundary),
             str(Path(output) / "unused-model"), output, "--day", str(day), "--weather-only"],
            check=True, timeout=100)
        artifact = Path(output) / f"{day}.geojson"
        document, _ = load_object(artifact)
        count = validate_preview(document, day, {cell.h3_cell: cell.clipped_geometry for cell in grid})
        try:
            store.publish_galicia_weather(day, artifact.read_bytes())
        except PreconditionFailed:
            print(f"Another execution already published Galicia weather for {day}", flush=True)
        else:
            print(f"Published Galicia weather for {day} ({count} cells)", flush=True)


if __name__ == "__main__":
    main()
