"""The hand-written list of frequencies on the stations' own pages: every line readable, none twice."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # as test_stationdb.py: the modules are loaded once for all tests
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "importers")]
import own_frequencies  # noqa: E402


class Own(unittest.TestCase):
    def test_lines(self):
        for cc, rows in own_frequencies.rows().items():
            seen = set()
            for r in rows:
                self.assertRegex(r["station"], f"^{cc}-[0-9a-z]{{5}}$")
                self.assertTrue(87500 <= int(r["freq_khz"]) <= 108000, r)
                self.assertRegex(r["origin"]["freq_khz"][0][3], "^https?://")
                key = r["station"], r["freq_khz"], r["site"]
                self.assertNotIn(key, seen)
                seen.add(key)


if __name__ == "__main__":
    unittest.main()
