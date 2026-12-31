"""Offline checks for the four Meizu SoftISP profiles (requires PyYAML)."""
import hashlib
import unittest
from pathlib import Path

import yaml

PACKAGE = Path(__file__).resolve().parents[2] / "packaging/packages/libcamera"
SENSORS = ("s5kgn5sp", "s5k3p9sx", "s5kgd2sp03", "s5k5e9yx04")


class CameraTuning(unittest.TestCase):
    def curve(self, values):
        self.assertGreaterEqual(len(values), 4)
        self.assertEqual(len(values) % 2, 0)
        self.assertTrue(all(a < b for a, b in zip(values[::2], values[2::2])))

    def bands(self, entries):
        end = 0
        for band in entries:
            self.assertLessEqual(end, band["start"])
            self.assertLess(band["start"], band["end"])
            end = band["end"]

    def test_profiles(self):
        for sensor in SENSORS:
            with self.subTest(sensor=sensor):
                data = yaml.safe_load((PACKAGE / (sensor + ".yaml")).read_text())
                alg = {k: v for item in data["algorithms"] for k, v in item.items()}
                agc = alg["Agc"]
                self.assertTrue(agc["exposureIndex"])
                upper = agc["AeConstraintMode"]["Normal"]["upper"]
                for values in (agc["relativeLuminanceTarget"], upper["yTarget"]):
                    self.curve(values)
                    self.assertTrue(all(0 < x <= 1 for x in values[1::2]))
                sets = alg["Lsc"]["sets"]
                self.assertEqual(len({row["ct"] for row in sets}), len(sets))
                for row in sets:
                    for channel in "rgb":
                        grid = row[channel]
                        self.assertEqual(len(grid), 17 * 17)
                        self.assertEqual(grid[144], 64)
                        self.assertTrue(0 < min(grid) <= max(grid) < 256)
                adjust = alg["Adjust"]
                for key in ("noiseSigma", "detailGain"):
                    self.curve(adjust[key])
                self.bands(adjust["exposureCurves"])
                for band in [adjust] + adjust["exposureCurves"]:
                    curve = band["toneCurve"]
                    self.curve(curve)
                    self.assertEqual(curve[:2] + curve[-2:], [0, 0, 1, 1])
                    self.assertEqual(sorted(curve[1::2]), curve[1::2])
                if sensor in SENSORS[:2]:
                    ccm = alg["Ccm"]
                    self.bands(ccm["exposureMatrices"])
                    for band in [ccm] + ccm["exposureMatrices"]:
                        for row in band["ccms"]:
                            self.assertEqual(len(row["ccm"]), 9)
                            for i in range(0, 9, 3):
                                self.assertAlmostEqual(sum(row["ccm"][i:i+3]), 1, delta=.05)

    def test_package(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        profiles = [PACKAGE / (name + ".yaml") for name in SENSORS]
        for path in profiles + [next(PACKAGE.glob("0089-*.patch"))]:
            self.assertIn("\t" + path.name + "\n", recipe)
            self.assertIn(hashlib.sha512(path.read_bytes()).hexdigest() + "  " + path.name, recipe)


if __name__ == "__main__":
    unittest.main()
