"""Read the dated, public weather view through the private snapshot store."""
from datetime import date, datetime, timedelta
from functools import lru_cache
import json
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Response

from config import MAP_SNAPSHOT_BUCKET, MAP_SNAPSHOT_DIR
from published_map import get_map_store

LOCAL = ZoneInfo("Europe/Madrid")
CACHE_SECONDS = 300
_read_lock = Lock()
_FAILED = object()


def _read_day(day: date) -> bytes | None:
    store = get_map_store(MAP_SNAPSHOT_DIR, MAP_SNAPSHOT_BUCKET)
    try:
        content = store.read_galicia_weather(day)
    except FileNotFoundError:
        return None
    document = json.loads(content)
    if document.get("type") != "FeatureCollection" or document.get("mode") != "prospective_experimental" or (
        document.get("target_date") != day.isoformat() or document.get("forecast_scope") != "weather_only"
    ) or not document.get("features") or any(
        "probability" in feature["properties"] for feature in document["features"]
    ):
        raise ValueError("Invalid weather-only forecast")
    return content


@lru_cache(maxsize=8)
def _load_day(day: date, cache_window: int) -> bytes | object | None:
    # lru_cache does not keep exceptions. Return a marker so that a failure cannot
    # spend the read budget shared with the map on every request.
    try:
        return _read_day(day)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return _FAILED


def galicia_weather(day: date) -> Response:
    today = datetime.now(LOCAL).date()
    if day not in (today, today + timedelta(days=1)):
        raise HTTPException(404, "Weather forecast date unavailable")
    with _read_lock:
        content = _load_day(day, int(monotonic() // CACHE_SECONDS))
    if content is _FAILED:
        raise HTTPException(503, "Weather forecast unavailable", headers={"Retry-After": "60"})
    if content is None:
        return Response(status_code=404, headers={"Cache-Control": "public, max-age=60, s-maxage=300"})
    return Response(content, media_type="application/geo+json",
                    headers={"Cache-Control": "public, max-age=300, s-maxage=900",
                             "X-Content-Type-Options": "nosniff"})
