"""The hand-written list of DAB services car radios received: every line readable, and a confidence of 2 only with a second source."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # as test_stationdb.py: the modules are loaded once for all tests
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "importers")]
import heard_dab  # noqa: E402


class Heard(unittest.TestCase):
    def test_lines(self):
        for cc, lines in heard_dab.rows().items():
            self.assertIn(cc, heard_dab.ECC)
            names, keys = {s["name"] for s in lines["station"]}, set()
            self.assertEqual(len(names), len(lines["station"]), cc)
            for s in lines["station"]:
                self.assertEqual(s["conf"], "2" if s["page"] else "1", s)
                if s["parent"] and not re.fullmatch(cc + "-[0-9a-z]{5}", s["parent"]):
                    self.assertIn(s["parent"], names)
            for r in lines["service"]:
                self.assertRegex(r["sid"], "^[0-9A-F]{4}$")
                self.assertLessEqual(len(r["label"]), 16, r)
                self.assertEqual(r["conf"], "2" if r["src2"] else "1", r)
                for e in r["eids"].split() or [""]:
                    self.assertNotIn((r["sid"], e), keys)
                    keys.add((r["sid"], e))


if __name__ == "__main__":
    unittest.main()
