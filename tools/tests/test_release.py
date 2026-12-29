"""The version rule and the files of a release."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # before the import, as in test_stationdb.py: both run in one process
sys.path.insert(0, os.path.dirname(HERE))
import build  # noqa: E402
import release  # noqa: E402


class ReleaseTest(unittest.TestCase):
    def test_archives_and_checksums(self):
        sums = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(os.path.join(d, "json"))
                for name, text in (("json/GB.json", "{}"), ("a.sqlite", "x"), ("index.json", json.dumps(
                        {"version": "2026.12.1", "files": [{"name": "a.sqlite", "kind": "world"}]}))):
                    with open(os.path.join(d, *name.split("/")), "w", encoding="utf-8") as f:
                        f.write(text)
                old, sys.argv = sys.argv, ["release.py", d, "--first"]
                try:
                    release.main()
                finally:
                    sys.argv = old
                self.assertFalse(os.path.exists(os.path.join(d, "json")))
                with zipfile.ZipFile(os.path.join(d, "fmbassy-json-2026.12.1.zip")) as z:
                    self.assertEqual(z.namelist(), ["json/GB.json"])
                with open(os.path.join(d, "index.json"), encoding="utf-8") as f:
                    self.assertEqual([x["kind"] for x in json.load(f)["files"]], ["world", "json-archive"])
                with open(os.path.join(d, "SHA256SUMS"), encoding="utf-8") as f:
                    lines = dict(reversed(x.split("  ")) for x in f.read().splitlines())
                self.assertEqual(sorted(lines), ["a.sqlite", "fmbassy-json-2026.12.1.zip", "index.json"])
                with open(os.path.join(d, "index.json"), "rb") as f:
                    self.assertEqual(lines["index.json"], hashlib.sha256(f.read()).hexdigest())
                sums.append(lines)
        self.assertEqual(*sums)

    def test_versions(self):
        self.assertEqual([build.next_version("2027-01-05"), build.next_version("2027-01-05", "2026.12.4"), build.next_version("2026-12-30", "2026.12.9")], ["2027.1.1", "2027.1.1", "2026.12.10"])
        self.assertEqual([release.higher("2026.12.10", "2026.12.9"), release.higher("2026.12.9", "2026.12.9"), release.higher("2027.1.1", "2026.12.10")], [True, False, True])
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "index.json"), "w") as f:
                json.dump({"version": "2026.12.1", "files": []}, f)
            old, sys.argv = sys.argv, ["release.py", d, "--previous", os.path.join(d, "index.json")]
            try:
                with self.assertRaises(SystemExit) as no:
                    release.main()
            finally:
                sys.argv = old
            self.assertIn("not higher", str(no.exception))


if __name__ == "__main__":
    unittest.main()
