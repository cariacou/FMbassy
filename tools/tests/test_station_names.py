"""data/_tables/name_decisions.csv and the program that lays it over the countries."""
import copy
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, "tools"), os.path.join(REPO, "tools", "importers")]

import europe  # noqa: E402
import na_names  # noqa: E402
import station_names  # noqa: E402
import stationdb as db  # noqa: E402

KINDS = ("stations", "names", "facts", "links", *station_names.KINDS)


def line(station, action, **more):
    return {**dict.fromkeys("code name old until src src2 note".split(), ""), "station": station, "action": action, "conf": "3", "url": "https://example.org/", "seen": "2026-12-29", **more}


def row(kind, /, **more):
    return {**dict.fromkeys(db.schema(kind)["x-columns"], ""), **more}


class StationNamesTest(unittest.TestCase):
    def setUp(self):
        self.data = {k: [] for k in KINDS}
        self.data["stations"] = [row("stations", id=i, kind="station", name=n, lang="en", conf="3", src="xx-list") for i, n in
                                 (("xx-00001", "One/Two"), ("xx-00002", "Two"), ("xx-00003", "ONE FM (licence)"))]
        self.data["stations"].append(row("stations", id="xx-00004", kind="station", name="Child", network="xx-00003"))
        self.data["fm"] = [row("fm", station="xx-00001", pi="C001", freq_khz="90000", site="A"), row("fm", station="xx-00001", pi="C002", freq_khz="91000", site="A"),
                           row("fm", station="xx-00003", pi="C001", freq_khz="90000", site="A", lat="50.00", lon="8.00", site_kind="town"), row("fm", station="xx-00003", pi="C001"), row("fm", station="xx-00003", pi="C001", freq_khz="92000", site="B")]
        self.data["names"] = [row("names", station="xx-00001", kind="brand", name="Your Best Music", src="own-websites", conf="3"),
                              row("names", station="xx-00003", kind="brand", name="First FM", src="own-websites", conf="3")]

    def lay(self, *lines):
        self.assertEqual(list(station_names.problems(lines)), [])
        station_names.lay(self.data, lines)
        again = copy.deepcopy(self.data)
        self.assertEqual(station_names.lay(again, lines), set(), "the second time changes something")
        return {s["id"]: s for s in self.data["stations"]}

    def test_name_split_and_merge(self):
        s = self.lay(line("xx-00001", "move", code="C002", name="xx-00002"), line("xx-00001", "name", name="One", old="false"), line("xx-00003", "merge", name="xx-00001"))
        self.assertEqual(sorted((b["station"], b["pi"], b["freq_khz"]) for b in self.data["fm"]),
                         [("xx-00001", "C001", "90000"), ("xx-00001", "C001", "92000"), ("xx-00002", "C002", "91000")])  # no double, and no code without its frequency
        self.assertEqual((s["xx-00003"]["until"], s["xx-00003"]["replaced_by"], s["xx-00004"]["network"]), ("2026-12-29", "xx-00001", "xx-00001"))
        self.assertEqual(s["xx-00001"]["name"], "One/Two")  # the regulator's row stays as it is
        self.assertEqual(sorted((n["station"], n["kind"], n["name"], n["src"]) for n in self.data["names"]),
                         [("xx-00001", "brand", "One", "station-names"), ("xx-00001", "other", "First FM", "own-websites"), ("xx-00001", "other", "ONE FM (licence)", "xx-list")])

    def test_network(self):
        s = self.lay(line("xx-00002", "network", name="xx-00001"))
        self.assertEqual(s["xx-00002"]["network"], "xx-00001")
        self.assertTrue(list(station_names.problems([line("xx-00002", "network")])))  # which one?

    def test_close(self):
        s = self.lay(line("xx-00003", "close", until="2026-09-01"))
        self.assertEqual({s["xx-00003"]["until"]} | {b["until"] for b in self.data["fm"] if b["station"] == "xx-00003"}, {"2026-09-01"})

    def test_place(self):
        """A town of the same name: another point, another region, a better name of the site, or no point at all."""
        self.data["fm"][0].update(lat="45.46", lon="9.19", site_kind="town", region="XX-MI")
        self.data["fm"][4].update(lat="45.46", lon="9.19", site_kind="tx", region="XX-MI")
        self.lay(line("xx-00001", "place", code="90000 A", name="45.49,12.11 XX-VE The hill of A"), line("xx-00003", "place", code="92000 B", name="none"))
        self.assertEqual([[self.data["fm"][n][k] for k in ("lat", "lon", "site_kind", "region", "site")] for n in (0, 4)], [["45.49", "12.11", "town", "XX-VE", "The hill of A"], ["", "", "", "", "B"]])
        self.assertTrue(list(station_names.problems([line("xx-00001", "place", name="45.49,12.11")])))  # which transmitter?

    def test_the_sources_go_along(self):
        """A transmitter that goes to another station keeps its lines of origins.csv."""
        import shutil
        import tempfile
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(os.path.join(REPO, "tools", "tests", "fixture"), root, dirs_exist_ok=True)
            with mock.patch.object(db, "ROOT", root):
                rows = db.read("de", "fm")
                r = next(r for r in rows if r["freq_khz"] and not r["until"])
                a, b = r["station"], next(s["id"] for s in db.read("de", "stations") if s["id"] != r["station"] and not s["until"])
                r.update(lat="50.10", lon="8.10", site_kind="town", site="Testdorf", origin={"lat": [("x-place", "2", "2026-12-01", "")]})
                db.write("de", "fm", rows)
                with mock.patch.object(station_names, "decisions", lambda: {"de": [line(a, "move", code=f"{r['freq_khz']} Testdorf", name=b)]}), mock.patch("builtins.print"):
                    station_names.main(["de"])
                self.assertEqual([(o["station"], o["field"], o["src"]) for o in db.read("de", "origins") if "Testdorf" in o["key"]], [(b, "lat", "x-place")])

    def test_after_an_import_that_knows_nothing(self):
        lines = [line("xx-00001", "move", code="C002", name="xx-00002")]
        self.lay(*lines)
        moved = next(b for b in self.data["fm"] if b["station"] == "xx-00002")
        self.data["fm"].append(dict(moved, station="xx-00001"))
        moved["until"] = "2027-01-01"
        self.lay(*lines)
        self.assertEqual([(b["station"], b["until"]) for b in self.data["fm"] if b["pi"] == "C002"], [("xx-00002", "")])

    def test_slogans_are_no_names(self):
        for said in ("Your Trusted Voice", "Your Only Alternative", "Your #1 Station", "Sydney's premier news and talk radio station", "Positive, Encouraging 100.3", "Today's Best Country",
                     "Where New Music Begins", "More Music, More You!", "Yakima's Rock Station", "America's Best Music", "24/7 FUN!"):
            self.assertTrue(db.slogan(said), said)
        for name in ("Your Classical MPR", "Your Country 99.1", "Your FM", "Our Island Radio", "Today's Country 104.9", "Today's Christian Country", "Ouro FM", "The Point", "Positive Life Radio",
                     "Good News Radio", "America Radio Miami 1260 AM", "The Rock Station Z93", "Chester's Dee Radio", "Cheshire's Silk Radio", "The Voice of the Valley", "More FM"):
            self.assertFalse(db.slogan(name), name)

    def test_labels_that_are_no_programme(self):
        for label in ("Information", "Ghost Service", "CamDAB Test", "TBA2", "Shropshire SSDAB", "Peak DAB Info"):
            self.assertTrue(europe.GB_NO_PROGRAMME.search(label), label)
        for label in ("60s", "Contest FM", "Magic Radio", "Information Radio"):
            self.assertFalse(europe.GB_NO_PROGRAMME.search(label), label)

    def test_the_page_confirms_a_brand(self):
        """The address or the text of the station's own page, not its title, and never another frequency's."""
        r = {"call": "WGER", "khz": {106300}, "places": {"saginaw"}}
        page = {"url": "https://www.1063thecore.com/", "title": "Web Player"}
        self.assertEqual(na_names.confirms("106.3 The Core", page, r), "address")
        self.assertEqual(na_names.confirms("106.3 The Core", {"url": "https://example.org/", "title": "The Core, 106.3 FM"}, r), "text")
        self.assertEqual(na_names.confirms("106.3 The Core", {"url": "https://1063thecore.com/", "title": "The Core 99.9 FM"}, r), "")
        self.assertEqual(na_names.confirms("WGER", {"url": "https://wger.com/", "title": ""}, r), "")

    def test_table(self):
        """Nothing is wrong with the table, and no import has undone a line of it."""
        every = station_names.decisions()
        self.assertEqual(list(station_names.problems([r for rows in every.values() for r in rows])), [])
        for cc, rows in every.items():
            data = {k: db.read(cc, k, REPO) for k in KINDS}
            self.assertEqual(station_names.lay(data, rows), set(), f"run tools/importers/station_names.py {cc}")
            there = {(r["station"], r["name"]) for r in rows if r["action"] == "name"}
            self.assertEqual([r["station"] for r in data["names"] if r["kind"] == "brand" and r["src"] == station_names.SRC and (r["station"], r["name"]) not in there], [], "a name whose line is gone")


if __name__ == "__main__":
    unittest.main()
