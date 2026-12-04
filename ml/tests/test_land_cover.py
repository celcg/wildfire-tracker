from types import SimpleNamespace
import unittest

from shapely.geometry import box, mapping

from wildfire_risk.land_cover import measure_cover


class LandCoverTest(unittest.TestCase):
    def test_partial_and_duplicate_polygons_do_not_inflate_coverage(self):
        area = box(-8.6, 42.8, -8.5, 42.9)
        outside = box(-8.4, 42.8, -8.3, 42.9)
        tile = box(-8.6, 42.8, -8.55, 42.9)
        arbolado = {"geometry": mapping(area), "properties": {"descr_clamfe": "Arbolado"}}
        result = measure_cover(
            [SimpleNamespace(h3_cell="a", clipped_geometry=area),
             SimpleNamespace(h3_cell="b", clipped_geometry=outside)],
            {"features": [arbolado, arbolado]}, tile,
        ).set_index("h3_cell")
        self.assertAlmostEqual(result.loc["a", "mapped_fraction"], 0.5, places=2)
        self.assertEqual(result.loc["a", "class_overlap_fraction"], 0)
        self.assertEqual(result.loc["b", "unknown_fraction"], 1)
