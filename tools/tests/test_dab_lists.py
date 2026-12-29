"""The hand-written lists of DAB services: every line readable, one programme per service id and source."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # as test_stationdb.py: the modules are loaded once for all tests
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "importers")]
import dab_lists  # noqa: E402


class Lists(unittest.TestCase):
    def test_lines(self):
        services, ensembles = dab_lists.rows()
        for cc, lines in services.items():
            names = {}
            for src, conf, sid, eids, name, label, lang, short in lines:
                self.assertIn(src, dab_lists.SOURCES)
                self.assertIn(conf, ("1", "2", "3"))
                self.assertLessEqual(len(label), 16, label)
                self.assertLessEqual(len(short), 8, short)
                self.assertEqual(names.setdefault(sid, name), name, (cc, sid))
        for cc, rows in ensembles.items():
            self.assertEqual(len({r["eid"] for r in rows}), len(rows), cc)


if __name__ == "__main__":
    unittest.main()
