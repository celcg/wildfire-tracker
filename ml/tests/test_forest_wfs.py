from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from shapely.geometry import box, mapping

from wildfire_risk.forest_wfs import fetch_cell


class ForestWFSTest(unittest.TestCase):
    def test_reads_all_pages_and_rejects_repeated_ids(self):
        area = box(-8.6, 42.8, -8.5, 42.9)
        cell = SimpleNamespace(h3_cell="a", clipped_geometry=area)
        repeat = False

        def fake_page(url, _cache):
            page = int(parse_qs(urlparse(url).query)["startIndex"][0])
            index = 0 if repeat else page
            return {"numberMatched": 2, "features": [
                {"geometry": mapping(area), "properties": {
                    "objectid": index, "descr_clamfe": "Arbolado",
                }}
            ]}, str(index)

        with patch("wildfire_risk.forest_wfs.PAGE_SIZE", 1), patch(
            "wildfire_risk.forest_wfs.fetch_page", side_effect=fake_page
        ):
            result, pages, total = fetch_cell(cell, Path("."))
            self.assertEqual(len(pages), 2)
            self.assertEqual(total, 2)
            self.assertAlmostEqual(result["woodland_fraction"], 1.0)
            repeat = True
            with self.assertRaisesRegex(ValueError, "repeated"):
                fetch_cell(cell, Path("."))
