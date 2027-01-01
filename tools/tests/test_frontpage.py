"""python -m unittest discover tools/tests"""
import hashlib
import json
import math
import os
import re
import struct
import sys
import unittest
import xml.dom.minidom

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # before the import, as in test_stationdb.py: both run in one process
sys.path.insert(0, os.path.join(REPO, "tools"))
import frontpage  # noqa: E402
import frontpage_world  # noqa: E402

IMAGES = os.path.join(REPO, "docs", "images")


def numbers():
    with open(os.path.join(REPO, "docs", "numbers.json"), encoding="utf-8") as f:
        return json.load(f)


class FrontPageTest(unittest.TestCase):
    def test_share_and_bar(self):
        """A share is never rounded to nothing or to all, and so is its bar."""
        self.assertEqual([None, 0, 1, 50, 99, 100], [frontpage.share(*x) for x in ((0, 0), (0, 9), (1, 1000), (1, 2), (999, 1000), (7, 7))])
        self.assertEqual([0, 5, 5, 10, 50, 95, 95, 100], [frontpage.step(p) for p in (0, 1, 4, 12, 50, 96, 99, 100)])
        self.assertEqual({f"bar-{p:03}.svg" for p in range(0, 101, 5)}, {f for f in os.listdir(IMAGES) if f.startswith("bar-")})
        self.assertNotIn("<rect", frontpage.bar_picture(0).split("/>", 1)[1])
        self.assertIn('width="60"', frontpage.bar_picture(100).split("/>", 1)[1])

    def test_coverage_rows(self):
        text = "| Country | Stations | FM | AM | DAB | HD Radio | Logo | Website | Known, not usable |\n|---|--:|---|---|---|--:|--:|--:|---|\n" \
               "| Ruritania | 12 | 10, major | 3, complete |  |  | 4 | 6 | [1 source](BLOCKED.md#by-country) |\n| Elbonia | 2 | 2, some |  |  | 1 |  |  |  |\n"
        self.assertEqual([{"name": "Ruritania", "stations": 12, "hd": 0, "logos": 4, "websites": 6, "fm": 10, "fm_level": "major", "am": 3, "am_level": "complete",
                           "dab": 0, "dab_level": ""},
                          {"name": "Elbonia", "stations": 2, "hd": 1, "logos": 0, "websites": 0, "fm": 2, "fm_level": "some", "am": 0, "am_level": "", "dab": 0, "dab_level": ""}],
                         frontpage.coverage(text))

    def test_table(self):
        """Ten columns, the bars before the counts. FM coverage is a percentage only against a total somebody published: official or an
        estimate, and a dash without a bar where there is none. Never a number of our own."""
        r = {"code": "GB", "folder": "gb", "name": "United Kingdom", "stations": 1094, "fm": 424, "am": 38, "dab": 848, "hd": 0, "logo_pct": 33, "website_pct": 48, "rds_pct": None,
             "level": "complete", "fm_pct": 97, "fm_kind": "official"}
        head, _, row = frontpage.table([r])
        self.assertEqual(12, head.count("|"))
        self.assertEqual(head.count("|"), row.count("|"))
        cells = [c.strip() for c in row.strip("|").split("|")]
        self.assertEqual(['<picture><img src="docs/images/flags/gb.png" width="20" height="15" alt=""></picture>', "[United&nbsp;Kingdom](data/gb)"], cells[:2],
                         "the flag has its own column, so no browser can put it on a line of its own; in a <picture> GitHub makes no link of it")
        self.assertEqual(["1,000", '97%<br><picture><img src="docs/images/bar-095.svg" width="30" height="5" alt=""></picture>', '33%<br><picture><img src="docs/images/bar-035.svg" width="30" height="5" alt=""></picture>',
                          '48%<br><picture><img src="docs/images/bar-050.svg" width="30" height="5" alt=""></picture>', "–", "420", "38", "840", ""], cells[2:])
        self.assertEqual('40%<br><picture><img src="docs/images/bar-040.svg" width="30" height="5" alt=""></picture>', frontpage.fm_coverage({"fm_pct": 40, "fm_kind": "estimate"}))
        self.assertEqual(["99%", "100%", "100%", "84%"], [frontpage.fm_coverage({"fm_pct": p, "fm_kind": k}).split("<")[0] for p, k in
                                                         ((99.9, "official"), (100.0, "official"), (104, "official"), (84.6, "estimate"))], "rounded down")
        self.assertIn("bar-095.svg", frontpage.fm_coverage({"fm_pct": 99.7, "fm_kind": "official"}), "the full bar is for 100 only")
        for none in ({}, {"fm_pct": None, "fm_kind": "official"}, {"fm_pct": 50, "fm_kind": None}, {"fm_pct": 50, "fm_kind": "guess"}):
            self.assertEqual("–", frontpage.fm_coverage(none))
        long = frontpage.table([r | {"name": "Saint Vincent and the Grenadines", "folder": "vc"}])[2]
        self.assertIn("[Saint Vincent and the Grenadines](data/vc)", long, "a long name may break, so that the table stays narrow")

    def test_counts_are_rounded_down_for_reading(self):
        self.assertEqual(["3", "85", "100", "420", "1,000", "9,900", "18,100"], [frontpage.rough(n) for n in (3, 85, 109, 424, 1094, 9999, 18196)])

    def test_rows_of_this_repository(self):
        rows = frontpage.rows()
        n = numbers()
        self.assertEqual((n["countries"], n["stations"], n["logos"], n["websites"]), (len(rows), *(sum(r[k] for r in rows) for k in ("stations", "logos", "websites"))))
        self.assertEqual(len(rows), len({r["code"] for r in rows}))
        for r in rows:
            self.assertIn(r["level"], [*frontpage.LEVELS, None], r["name"])
            self.assertIn(r["continent"], frontpage.CONTINENTS, r["name"])
            for k in ("logo_pct", "website_pct", "rds_pct"):
                self.assertTrue(r[k] is None or 0 <= r[k] <= 100, (r["name"], k))
        self.assertEqual(set(frontpage.LEVELS), set(frontpage.PLACE))
        with open(os.path.join(REPO, "docs", "CONTRACT.md"), encoding="utf-8") as f:
            contract = f.read()
        for word in frontpage.LEVELS:
            self.assertIn(f"| `{word}` |", contract, "the levels are those of docs/CONTRACT.md, Completeness")
        block = "\n".join(frontpage.block(n, rows))
        self.assertEqual(len(rows), len(re.findall(r"^\| <picture><img src=\"docs/images/flags/", block, re.M)), "every country once: the first ones, then the others by continent")
        for r in rows:
            self.assertTrue(os.path.isfile(os.path.join(IMAGES, "flags", r["folder"] + ".png")), r["name"])
            self.assertTrue(os.path.isdir(os.path.join(REPO, "data", r["folder"])))

    def test_pictures_are_the_ones_the_program_draws(self):
        """Nothing under docs/images/ is drawn by hand or left from older numbers: python tools/frontpage.py"""
        drawn = frontpage.pictures(numbers(), frontpage.rows())
        self.assertEqual(sorted([*drawn, "flags", "social.png"]), sorted(os.listdir(IMAGES)))
        self.assertIn("LICENSE", os.listdir(os.path.join(IMAGES, "flags")), "the flags are flag-icons' (MIT): its licence stays beside them")
        for name, text in drawn.items():
            with open(os.path.join(IMAGES, name), encoding="utf-8", newline="") as f:
                self.assertEqual(text, f.read(), name)
            xml.dom.minidom.parseString(text)
            self.assertNotRegex(text, r"https?://(?!www\.w3\.org/2000/svg)|<script|<image|@import|url\((?!#)", name)
        self.assertEqual(drawn, frontpage.pictures(numbers(), frontpage.rows()), "the same input, the same bytes")
        self.assertLess(sum(os.path.getsize(os.path.join(folder, f)) for folder, _, files in os.walk(IMAGES) for f in files), 1_000_000)

    def test_social_picture(self):
        """1280x640, and drawn from today's social.svg: python tools/frontpage.py --png"""
        with open(os.path.join(IMAGES, "social.png"), "rb") as f:
            png = f.read()
        with open(os.path.join(IMAGES, "social.svg"), encoding="utf-8", newline="") as f:
            source = f.read()
        self.assertEqual((1280, 640), struct.unpack(">II", png[16:24]))
        self.assertIn(b"tEXtSource\0" + hashlib.sha256(source.encode()).hexdigest().encode(), png)
        self.assertEqual(png, frontpage.stamp(png, source))

    def test_readme_pictures(self):
        """Every picture of README.md is a file of this repository and says what it shows; a decorative one stands beside its number or word."""
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text, frontpage.filled(text, numbers()))
        self.assertLess(text.index("<!-- /banner -->"), text.index("FMbassy is an open database"), "the banner, then what it is")
        self.assertLess(text.index("FMbassy is an open database"), text.index("button-release.svg"))
        self.assertIn('/releases/latest/download/fmbassy-world.sqlite"><img src="docs/images/button-release.svg"', text, "the button is the file itself")
        loose = re.sub(r"<picture>.*?</picture>|<a [^>]*>.*?</a>", "", text, flags=re.S)
        self.assertNotIn("<img", loose, "GitHub makes a link to the file of every picture that stands outside a <picture> or a link")
        for key, words in frontpage.CARDS:
            self.assertIn(f"{numbers()[key]:,} {words}", text, "all eight numbers are in the picture's alt text")
        tags = re.findall(r"<img [^>]*>", text)
        self.assertGreater(len(tags), 300)
        for tag in tags:
            src, alt = re.search(r'src="([^"]*)"', tag)[1], re.search(r'alt="([^"]*)"', tag)
            self.assertTrue(os.path.isfile(os.path.join(REPO, *src.split("/"))), src)
            self.assertIsNotNone(alt, tag)
            self.assertTrue(alt[1] or re.search(r"/bar-\d+\.svg$|/flags/[a-z]{2}\.png$", src), tag)
        for src in re.findall(r'srcset="([^"]*)"', text):
            self.assertTrue(os.path.isfile(os.path.join(REPO, *src.split("/"))), src)
        self.assertNotRegex(text, r"!\[|shields\.io|<img [^>]*src=\"https?:")

    def test_map(self):
        """Equal Earth: the equator is the widest line, the map keeps its proportions, and every outline is a closed ring in the world."""
        self.assertAlmostEqual(0, frontpage.project(0, 0)[1])
        self.assertAlmostEqual(2.7066, frontpage.project(180, 0)[0], 3)
        self.assertAlmostEqual(1.3173, frontpage.project(0, 90)[1], 3)
        self.assertEqual((480, 0), tuple(round(v) for v in frontpage.spot(0, frontpage.NORTH)))
        self.assertEqual(frontpage.MAP_H, round(frontpage.spot(0, frontpage.SOUTH)[1]))
        self.assertGreater(len(frontpage_world.WORLD), 170)
        for code, rings in frontpage_world.WORLD.items():
            for ring in rings.split(";"):
                pts = [tuple(int(v) for v in p.split(",")) for p in ring.split()]
                self.assertEqual(pts[0], pts[-1], code)
                self.assertTrue(all(-1800 <= x <= 1800 and -900 <= y <= 900 for x, y in pts), code)
        self.assertEqual("M480 94.4l7.1 0 -0.1 -9.2 -7 0z", frontpage.outline("0,400 30,400 30,430 0,430 0,400;0,0 0,0 1,0"))
        drawn = frontpage.world_map([{"code": "FR", "level": "most", "middle": None}, {"code": "MT", "level": "some", "middle": (14.4, 35.9)}])
        self.assertEqual(1, drawn.count("<circle"), "a country too small for an outline is a dot")
        self.assertIn(f'fill="{frontpage.shade(87)}"', drawn)
        self.assertIn(f'<circle cx="514.9" cy="107.3" r="3.4" fill="{frontpage.shade(8)}"/>', drawn)

    def test_colours_of_the_map(self):
        """One scale for the light and the dark page: every colour of it stands out from both grounds as an area, and along it the colours grow darker and
        bluer without a step back. A land without stations has no fill at all."""
        def contrast(a, b):
            x, y = sorted((0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05 for r, g, b in (
                [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))] for c in (a, b))), reverse=True)
            return x / y
        scale = [frontpage.shade(p) for p in range(101)]
        self.assertEqual((frontpage.RAMP[0], frontpage.RAMP[-1]), (scale[0], scale[-1]))
        for colour in scale:
            for ground in frontpage.GROUNDS:
                self.assertGreater(contrast(colour, ground), 1.3, (colour, ground))
        for ground in frontpage.GROUNDS:
            self.assertGreater(contrast(frontpage.EDGE, ground), 3, "the outline carries a land without stations, and the yellow end on white")
            self.assertGreater(contrast(frontpage.WORDS, ground), 3.5)
            self.assertGreater(contrast(frontpage.BOTH["fill"], ground), 3)
        labs = [frontpage.oklab(c) for c in scale]
        for a, b in zip(labs, labs[1:]):
            self.assertLess(b[0], a[0] + 1e-9, "darker")
            self.assertLess(b[2], a[2] + 1e-9, "bluer")
        self.assertEqual(frontpage.shade(0, ["#000000", "#ffffff"]), "#000000")
        self.assertEqual(sorted(frontpage.PLACE.values()), [frontpage.PLACE[w] for w in frontpage.LEVELS])
        self.assertEqual([None, 8, 98, 97, 40], [frontpage.place(r) for r in ({"level": None}, {"level": "some"}, {"level": "complete"},
                         {"level": "some", "fm_pct": 97.9, "fm_kind": "official"}, {"level": "complete", "fm_pct": 40.0, "fm_kind": "estimate"})],
                         "a percentage wins over the word")
        for picture in (frontpage.world_map([]), frontpage.legend(), frontpage.legend(True)):
            self.assertNotIn("pattern", picture)
            self.assertIn(f'stroke="{frontpage.EDGE}"', picture)
        self.assertIn('fill="none"', frontpage.world_map([]))


class WebMapTest(unittest.TestCase):
    def test_what_the_page_reads(self):
        """Places come sorted by x, as differences; every transmitter keeps its station, country and frequency; one that ended or has no place is out."""
        import sqlite3
        import webmap
        con = sqlite3.connect(":memory:")
        con.executescript("""CREATE TABLE station(id TEXT, name TEXT, name_latin TEXT, country TEXT, logo TEXT, website TEXT);
            CREATE TABLE bearer(station TEXT, freq_khz INT, lat REAL, lon REAL, site_kind TEXT, until TEXT);
            INSERT INTO station VALUES('a','Alpha',NULL,'FR','1f','https://a.example'),('b','Бета','Beta','RU',NULL,'https://b.example'),('c','Gone',NULL,'DE',NULL,NULL);
            INSERT INTO bearer VALUES('b',101000,55.7,37.6,'town',NULL),('a',88000,48.8,2.3,'tx',NULL),('b',90000,48.8,2.3,'tx',NULL),('c',99000,50,8,'tx','2020'),('a',91000,NULL,NULL,NULL,NULL);""")
        t, webs = webmap.transmitters(con)
        self.assertEqual([t["names"], t["cc"], t["has"], t["n"], t["town"], t["station"], t["khz"]], [["Alpha", "Beta"], "FRRU", "32", [2, 1], [1], [0, 1, 1], [88000, 90000, 101000]])
        self.assertEqual(["https://a.example", "https://b.example"], webs, "one for every station whose digit says it has a website, in the order of the names")
        self.assertEqual(len(webs), sum(int(d) & 2 > 0 for d in t["has"]))
        self.assertEqual((t["xy"][0], t["xy"][1]), webmap.at(2.3, 48.8))
        self.assertEqual((t["xy"][0] + t["xy"][2], t["xy"][1] + t["xy"][3]), webmap.at(37.6, 55.7))


if __name__ == "__main__":
    unittest.main()
