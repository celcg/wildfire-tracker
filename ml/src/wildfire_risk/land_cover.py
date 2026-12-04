"""Measure woodland and shrub cover in the mapped part of Galicia H3 cells."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
from shapely import make_valid, transform, union_all
from shapely.geometry import box, shape
from shapely.strtree import STRtree

from .h3_grid import WGS84_TO_UTM29, build_h3_grid, load_geojson_boundary


SOURCE = "MITECO Mapa Forestal de España, Foto Fija 2021"


def cover_class(properties):
    description = (properties.get("descr_clamfe") or "").casefold()
    if description.startswith("arbolado"):
        return "woodland"
    if description == "desarbolado" and any(
        (properties.get(column) or 0) > 0 for column in ("id_format", "id_format2")
    ):
        return "shrubland"
    if description == "agua":
        return "water"
    return "other" if description else "unknown"


def measure_cover(cells, collection, sample_area):
    """Keep unknown area explicit. Fractions use the entire clipped cell."""
    project = lambda geometry: transform(geometry, WGS84_TO_UTM29.transform,
                                         interleaved=False)
    sample = project(sample_area)
    features = []
    classes = []
    for feature in collection["features"]:
        if not feature.get("geometry"):
            continue
        group = cover_class(feature["properties"])
        if group == "unknown":
            continue
        geometry = project(shape(feature["geometry"]))
        if not geometry.is_valid:
            geometry = make_valid(geometry)
        geometry = geometry.intersection(sample)
        if geometry.area > 0:
            features.append(geometry)
            classes.append(group)
    tree = STRtree(features)
    results = []
    for cell in cells:
        geometry = project(cell.clipped_geometry)
        area = geometry.area
        if area <= 0:
            continue
        groups = {name: [] for name in ("woodland", "shrubland", "water", "other")}
        for i in tree.query(geometry, predicate="intersects"):
            groups[classes[i]].append(geometry.intersection(features[i]))
        merged = {name: union_all(polygons) for name, polygons in groups.items()}
        mapped = union_all(list(merged.values()))
        vegetation = union_all([merged["woodland"], merged["shrubland"]])
        covered = min(1.0, mapped.area / area)
        results.append({
            "h3_cell": cell.h3_cell, "source": SOURCE, "mapped_fraction": covered,
            "unknown_fraction": 1.0 - covered,
            "woodland_fraction": merged["woodland"].area / area if covered else None,
            "shrubland_fraction": merged["shrubland"].area / area if covered else None,
            "woodland_or_shrub_fraction": vegetation.area / area if covered else None,
            "class_overlap_fraction": max(0.0, sum(g.area for g in merged.values()) - mapped.area) / area,
        })
    return pd.DataFrame(results)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("forest", type=Path, help="Complete WFS result within the given bounds")
    parser.add_argument("output", type=Path)
    parser.add_argument("--bounds", type=float, nargs=4, required=True,
                        metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    args = parser.parse_args()
    raw = args.forest.read_bytes()
    data = json.loads(raw)
    if data.get("numberMatched") != len(data["features"]):
        parser.error("Pass a WFS result with a verified complete feature count")
    cells = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
    result = measure_cover(cells, data, box(*args.bounds))
    result["source_sha256"] = sha256(raw).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_parquet(args.output, index=False)
    print(f"{len(result)} cells, {int(result.mapped_fraction.gt(0).sum())} with mapped area")


if __name__ == "__main__":
    main()
