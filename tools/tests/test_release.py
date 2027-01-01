"""The version rule and the files of a release."""
import contextlib
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
import unittest.mock
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # before the import, as in test_stationdb.py: both run in one process
sys.path.insert(0, os.path.dirname(HERE))
import build  # noqa: E402
import release  # noqa: E402
import release_notes  # noqa: E402
import stationdb as db  # noqa: E402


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

    def test_only_from_the_public_tree(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "logos"))
            self.assertFalse(db.private(root))
            with open(os.path.join(root, "logos", "held.csv"), "w"):
                pass
            self.assertTrue(db.private(root))
            con = sqlite3.connect(os.path.join(d, "fmbassy-world-nologo.sqlite"))
            con.execute("CREATE TABLE logo(hash TEXT)")
            own = sorted(p["hash"] for p in build.logos("all").values())
            con.executemany("INSERT INTO logo VALUES(?)", [(h,) for h in own])
            con.commit()
            self.assertEqual((bool(own), release.strangers(d)), (True, set()))
            con.execute("INSERT INTO logo VALUES('0123456789abcdef')")
            con.commit()
            con.close()
            self.assertEqual(release.strangers(d), {"0123456789abcdef"})
            with unittest.mock.patch.object(sys, "argv", ["release.py", d, "--first"]):
                with self.assertRaisesRegex(SystemExit, "not in this tree"):
                    release.main()
                with unittest.mock.patch.object(db, "private", lambda: True), self.assertRaisesRegex(SystemExit, "not for the public"):
                    release.main()

    def test_notes(self):
        with tempfile.TemporaryDirectory() as d:
            build.build(d, "2026.12.10", "2026-12-28")
            with unittest.mock.patch.object(sys, "argv", ["release.py", d, "--first"]), contextlib.redirect_stdout(io.StringIO()):
                release.main()
            text = release_notes.notes(d, "2026.12.9", "- More stations\n")
            self.assertEqual(re.findall(r"^## (.*)", text, re.M), ["Download", "What is new", "All files", "Good to know"])
            self.assertTrue(text.startswith("## Download\n**[fmbassy-world.sqlite](https://github.com/cariacou/FMbassy/releases/latest/download/fmbassy-world.sqlite)**"))
            table = re.findall(r"\[([\w.-]+)\]\((https://[^\s)]+/releases/download/v2026\.12\.10/[\w.-]+)\)", text)
            self.assertEqual(sorted(n for n, _ in table), sorted(n for n in os.listdir(d) if n != "ATTRIBUTION-open.txt"))
            self.assertTrue(all(u.endswith("/" + n) for n, u in table))
            self.assertEqual([n for n, _ in table][:2], ["fmbassy-world.sqlite", "fmbassy-open.sqlite"])
            self.assertNotRegex(text, "\u2014|index.json.sig|packs?\\b|\\]\\((?!https://)|\\d [KM]B")
            self.assertEqual(re.findall(r"^## (.*)", release_notes.notes(d), re.M), ["Download", "All files", "Good to know"])
            labels = dict(release_notes.labels("2026.12.10", os.listdir(d)))
            self.assertEqual(set(labels), set(os.listdir(d)))
            self.assertTrue(all(label.startswith(name + " (") for name, label in labels.items()), "the label stands in place of the name")
            self.assertIn("START HERE", labels["fmbassy-world.sqlite"])
            self.assertIn("/fmbassy-world.sqlite#fmbassy-world.sqlite (START HERE", release_notes.draft(d, "2026.12.10"))
            with self.assertRaisesRegex(SystemExit, "no label"):
                release_notes.labels("2026.12.10", ["new.bin"])

    def test_the_same_terms_everywhere(self):
        words = release_notes.WORLD_USE.rstrip(".").lower()
        for name in ("README.md", "docs/CONTRACT.md", "docs/UPDATES.md", "licences/LICENSE-DATA.md"):
            with open(os.path.join(db.REPO, *name.split("/")), encoding="utf-8") as f:
                self.assertIn(words, f.read().lower(), name)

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
