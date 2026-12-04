"""Cache official MFE polygons by Galicia H3 cell and calculate area coverage."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd
from shapely.geometry import box
from shapely.errors import GEOSException

from .h3_grid import build_h3_grid, load_geojson_boundary
from .land_cover import measure_cover


SOURCE_URL = "https://iepnb.gob.es/geoserver/foto_fija_mfe/wfs"
PAGE_SIZE = 1000
MAX_PAGE_BYTES = 55_000_000


def fetch_page(url, cache):
    if cache.exists():
        with gzip.open(cache, "rb") as stream:
            raw = stream.read(MAX_PAGE_BYTES + 1)
    else:
        request = Request(url, headers={"Accept-Encoding": "gzip"})
        with urlopen(request, timeout=35) as response:
            data = response.read(MAX_PAGE_BYTES + 1)
            if response.headers.get("Content-Encoding") == "gzip":
                with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
                    raw = stream.read(MAX_PAGE_BYTES + 1)
            else:
                raw = data
    if len(raw) > MAX_PAGE_BYTES:
        raise ValueError("Forest page exceeds the byte limit")
    page = json.loads(raw)
    if page.get("type") != "FeatureCollection":
        raise ValueError("Expected forest FeatureCollection")
    if not cache.exists():
        temporary = cache.with_suffix(".tmp")
        with gzip.open(temporary, "wb", compresslevel=3) as stream:
            stream.write(raw)
        temporary.replace(cache)
    return page, sha256(raw).hexdigest()


def fetch_cell(cell, directory):
    bounds = cell.clipped_geometry.bounds
    seen = set()
    features = []
    expected = None
    pages = []
    for offset in range(0, 10000, PAGE_SIZE):
        parameters = dict(
            service="WFS", version="2.0.0", request="GetFeature",
            typeNames="foto_fija_mfe:ff_uso", srsName="EPSG:4326",
            bbox=",".join(map(str, bounds)) + ",CRS:84", count=PAGE_SIZE,
            startIndex=offset, sortBy="objectid", outputFormat="application/json",
            propertyName="geom,objectid,descr_clamfe,id_format,id_format2",
        )
        url = f"{SOURCE_URL}?{urlencode(parameters)}"
        cache = directory / f"{cell.h3_cell}-{offset}-{sha256(url.encode()).hexdigest()[:10]}.json.gz"
        data, digest = fetch_page(url, cache)
        total = data.get("numberMatched")
        if type(total) is not int or (expected is not None and total != expected):
            raise ValueError("Missing or unstable WFS feature count")
        expected = total
        pages.append({"url": url, "file": cache.name, "sha256": digest})
        batch = data["features"]
        for feature in batch:
            key = feature["properties"]["objectid"]
            if key is None or key in seen:
                raise ValueError("Missing or repeated WFS feature ID")
            seen.add(key)
            features.append(feature)
        if len(seen) >= expected or not batch:
            break
    if len(seen) != expected:
        raise ValueError("Forest pagination did not return every feature")
    frame = measure_cover([cell], {"features": features}, box(*bounds))
    return frame.to_dict("records")[0], pages, expected


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--reuse", type=Path, help="Previously measured cells from the same layer")
    args = parser.parse_args()
    boundary = load_geojson_boundary(args.boundary)
    cells = build_h3_grid(boundary, resolution=5)
    args.directory.mkdir(parents=True, exist_ok=True)
    reuse = {}
    if args.reuse:
        previous = pd.read_parquet(args.reuse)
        if "mapped_fraction" in previous:
            reuse = previous.dropna(subset=["mapped_fraction"]).set_index("h3_cell").to_dict("index")

    def process(cell):
        record = {"h3_cell": cell.h3_cell}
        if cell.h3_cell in reuse:
            record.update(reuse[cell.h3_cell])
            return record, {"h3_cell": cell.h3_cell, "reused": str(args.reuse)}
        try:
            row, pages, total = fetch_cell(cell, args.directory)
            return row, {"h3_cell": cell.h3_cell, "pages": pages, "features": total}
        except (HTTPError, URLError, OSError, ValueError, KeyError, GEOSException) as error:
            return record, {"h3_cell": cell.h3_cell, "error": str(error)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        records, manifest = [], []
        for number, (row, entry) in enumerate(pool.map(process, cells), 1):
            records.append(row)
            manifest.append(entry)
            if number % 20 == 0:
                print(f"{number}/{len(cells)} cells processed", flush=True)
    frame = pd.DataFrame(records)
    frame.to_parquet(args.directory / "cell-cover.parquet", index=False)
    (args.directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    failed = sum("error" in row for row in manifest)
    print(f"{len(cells) - failed}/{len(cells)} cells returned; {failed} unavailable")


if __name__ == "__main__":
    main()
