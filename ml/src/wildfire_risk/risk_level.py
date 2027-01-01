"""Combine the FWI danger level with forest and shrub cover, by one step at most."""

from argparse import ArgumentParser
import json
from pathlib import Path

from .fire_weather import LEVELS, danger_level


LEVEL_NAMES = tuple(name for name, _ in LEVELS)
# Agreed on 2027-01-01, before any comparison with satellite detections.
# Below the first bound the level goes down; above the second it goes up.
LOWER_BELOW = 0.50
RAISE_ABOVE = 0.80


def _step(cover: float) -> int:
    return -1 if cover < LOWER_BELOW else 1 if cover > RAISE_ABOVE else 0


def vegetation_step(cover: float | None, unknown: float = 0.0) -> int | None:
    """Return -1, 0 or 1, or None when unmapped land could change the answer."""
    if cover is None:
        return None
    if not 0 <= cover <= 1.000001 or not 0 <= unknown <= 1:
        raise ValueError("Cover fractions must be between 0 and 1")
    step = _step(cover)
    return step if step == _step(min(cover + unknown, 1.0)) else None


def risk_level(fwi: float, step: int | None) -> str:
    """Apply the step inside the scale. Without vegetation data, keep the FWI level."""
    if step not in (-1, 0, 1, None):
        raise ValueError("Vegetation moves the level by one step at most")
    position = LEVEL_NAMES.index(danger_level(fwi)) + (step or 0)
    return LEVEL_NAMES[min(max(position, 0), len(LEVEL_NAMES) - 1)]


def load_vegetation(path: Path) -> dict[str, int | None]:
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    return {cell: vegetation_step(row["cover"], row["unknown"]) for cell, row in cells.items()}


def main() -> None:
    parser = ArgumentParser(description="Write the versioned vegetation file from MFE cell cover")
    parser.add_argument("cell_cover", type=Path, help="Parquet written by forest_wfs")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    import pandas as pd

    cover = pd.read_parquet(args.cell_cover).sort_values("h3_cell")
    sources = cover["source"].dropna().unique().tolist()
    document = {
        "source": sources,
        "attribution": "© Ministerio para la Transición Ecológica y el Reto Demográfico",
        "cells": {
            row.h3_cell: {
                "cover": None if pd.isna(row.woodland_or_shrub_fraction)
                else round(min(float(row.woodland_or_shrub_fraction), 1.0), 4),
                "unknown": 1.0 if pd.isna(row.unknown_fraction)
                else round(max(float(row.unknown_fraction), 0.0), 4),
            }
            for row in cover.itertuples()
        },
    }
    args.output.write_text(
        json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    steps = list(load_vegetation(args.output).values())
    print({str(step): steps.count(step) for step in (-1, 0, 1, None)})


if __name__ == "__main__":
    main()
