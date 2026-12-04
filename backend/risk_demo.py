"""Serve precomputed artifacts for the explicitly enabled local Galicia demo."""

from datetime import date
import json
from os import getenv
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse


Mode = Literal["retrospective_exploratory", "prospective_experimental"]
INDEX_NAMES = {
    "retrospective_exploratory": "historical-index.json",
    "prospective_experimental": "prospective-index.json",
}


def register_risk_demo(app: FastAPI) -> None:
    directory = getenv("WILDFIRE_LOCAL_RISK_DEMO_DIR")
    if not directory or getenv("K_SERVICE"):
        return
    root = Path(directory).resolve()

    def artifact(name: str, media_type: str):
        path = root / name
        if not path.is_file():
            raise HTTPException(404, "Demo artifact unavailable")
        return FileResponse(path, media_type=media_type)

    def index(mode: Mode | None):
        preferred = root / INDEX_NAMES[mode] if mode else root / "index.json"
        available = [preferred, root / "index.json"] if mode else [
            preferred, *(root / name for name in INDEX_NAMES.values()),
        ]
        path = next((candidate for candidate in available if candidate.is_file()), preferred)
        try:
            document = json.loads(path.read_bytes())
            dates = document["dates"]
            if not isinstance(dates, list):
                raise TypeError("Invalid dates")
        except FileNotFoundError:
            raise HTTPException(404, "Demo index unavailable") from None
        except (ValueError, KeyError, TypeError):
            raise HTTPException(503, "Demo index invalid") from None
        if mode and document.get("mode") != mode:
            raise HTTPException(404, "Demo mode unavailable")
        return document

    @app.get("/risk-demo/dates", include_in_schema=False)
    def risk_demo_dates(mode: Mode | None = None):
        return index(mode)

    @app.get("/risk-demo/activity", include_in_schema=False)
    def risk_demo_activity():
        return artifact("activity.json", "application/json")

    @app.get("/risk-demo", include_in_schema=False)
    def risk_demo(day: date, mode: Mode | None = None):
        day_text = day.isoformat()
        if day_text not in index(mode)["dates"]:
            raise HTTPException(404, "Demo date unavailable")
        return artifact(f"{day_text}.geojson", "application/geo+json")
