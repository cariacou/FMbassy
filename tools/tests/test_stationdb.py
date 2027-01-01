"""python -m unittest discover tools/tests"""
import base64
import contextlib
import datetime
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
FIXTURE = os.path.join(HERE, "fixture")
os.environ["FMBASSY_ROOT"] = FIXTURE
sys.path[:0] = [os.path.join(REPO, "tools"), os.path.join(REPO, "tools", "importers")]

import blocked  # noqa: E402
import contract  # noqa: E402
import build  # noqa: E402
import check  # noqa: E402
import check_links  # noqa: E402
import common  # noqa: E402
import europe  # noqa: E402
import lookup  # noqa: E402
import polite  # noqa: E402
import readme  # noqa: E402
import refresh  # noqa: E402
import sign  # noqa: E402
import stationdb as db  # noqa: E402


def run_check(root):
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "check.py")], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "FMBASSY_ROOT": root, "PYTHONIOENCODING": "utf-8"})
    return r.returncode, r.stdout + r.stderr


class PackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.files = build.build(cls.dir, "2026.12.1", "2026-12-28", per_country=True)
        cls.pack = lookup.Pack(os.path.join(cls.dir, "fmbassy-open.sqlite"))
        with open(os.path.join(HERE, "vectors.json"), encoding="utf-8") as f:
            cls.vectors = json.load(f)

    @classmethod
    def tearDownClass(cls):
        cls.pack.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_vectors(self):
        for v in self.vectors["lookups"]:
            with self.subTest(v["why"]):
                found = getattr(self.pack, v["call"])(**v["args"])
                self.assertEqual(found and [found["id"], found["certainty"]], v["expect"])
                self.assertEqual(bool(found and found.get("text_mismatch")), v.get("text_mismatch", False))
                self.assertEqual(found and found.get("logo_from"), v.get("logo_from"))

    def test_ensembles(self):
        for v in self.vectors["ensembles"]:
            with self.subTest(v["why"]):
                found = self.pack.ensemble(**v["args"])
                self.assertEqual(found and found["label"], v["expect"])
        sites = self.pack.con.execute("SELECT eid, mux, site FROM ensemble_site ORDER BY site").fetchall()
        self.assertEqual([tuple(r) for r in sites], [("CE16", None, "B Hill"), (None, "L-77", "C Hill")])

    def test_without_a_licence(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            with open(os.path.join(root, "data", "_sources", "x-test.yaml"), encoding="utf-8") as f:
                text = f.read()
            with open(os.path.join(root, "data", "_sources", "x-share.yaml"), "w", encoding="utf-8", newline="\n") as f:
                f.write(re.sub(r"licence: .*", "licence: CC-BY-SA-4.0", text).replace("id: x-test", "id: x-share"))
            path = os.path.join(root, "data", "gb", "dab.csv")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("".join(l.replace("x-test", "x-share") if l.startswith("gb-00001") else l for l in text.splitlines(True)))
            path = os.path.join(root, "data", "gb", "country.yaml")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("dab_level: national", "dab_level: complete"))
            path = os.path.join(root, "data", "us", "names.csv")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("station,kind,lang,name,until,conf,src,src2,seen\nus-00001,brand,en,Test 95.5,,2,x-test,x-share,2026-12-01\n"
                        "us-00002,brand,en,KFI AM 640,,3,x-test,x-share,2026-12-01\nus-00003,brand,en,Shared 95,,3,x-share,,2026-12-01\n")
            self.assertEqual(run_check(root)[0], 0)
            names, dab, levels = [], [], []
            for more in ([], ["--without-licence", "cc-by-sa,none-stated,non-commercial,terms-forbid"]):
                done = subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "build.py"), "--out", os.path.join(root, "b"), "--date", "2026-12-28",
                                       "--no-json"] + more, env={**os.environ, "FMBASSY_ROOT": root}, capture_output=True, text=True, check=True)
                full = os.path.join(root, "b", "fmbassy-world.sqlite")
                self.assertEqual(os.path.exists(full), not more)
                plain = os.path.join(root, "b", "fmbassy-open.sqlite")
                self.assertEqual(check.check_pack(plain), [])
                if not more:
                    self.assertEqual(check.check_pack(full), [])
                    with open(os.path.join(root, "b", "index.json"), encoding="utf-8") as f:
                        index = json.load(f)
                        listed, countries = {f["name"]: f for f in index["files"]}, index["countries"]
                    self.assertEqual({listed[n]["kind"] for n in listed}, {"world", "world-128px", "world-nologo", "world-data", "open", "open-128px", "open-nologo", "open-data", "pictures"})
                    self.assertEqual([listed[os.path.basename(p)]["licence"] for p in (full, plain)], ["mixed", "CC-BY-4.0"])
                    for p in (full, plain):
                        con = sqlite3.connect(p)
                        self.assertEqual({c: x["stations"]["open" if p == plain else "world"] for c, x in countries.items()}, dict(con.execute(
                            "SELECT c.code, COUNT(s.id) FROM country c LEFT JOIN station s ON s.country=c.code AND s.status='active' GROUP BY 1")))
                        con.close()
                    # A CC BY-SA pack passed off as the other one.
                    wrong = os.path.join(root, "wrong-open.sqlite")
                    shutil.copy(full, wrong)
                    con = sqlite3.connect(wrong)
                    con.execute("UPDATE meta SET value='CC-BY-4.0' WHERE key='licence'")
                    con.commit()
                    con.close()
                    self.assertEqual(check.main(["--pack", wrong]), 1)
                    self.assertEqual(check.check_pack(wrong), ["source x-share is CC-BY-SA-4.0, the pack says CC BY"])
                    os.remove(full)
                con = sqlite3.connect(plain if more else wrong)
                levels.append(con.execute("SELECT dab_level FROM country WHERE code='GB'").fetchone()[0])
                names.append([r[0] for r in con.execute("SELECT name FROM station WHERE country='US' ORDER BY id")])
                dab.append(con.execute("SELECT COUNT(*) FROM bearer WHERE system='dab'").fetchone()[0])
                con.close()
            # Not cleared at all: in no pack, whatever the licence says.
            path = os.path.join(root, "data", "_sources", "x-share.yaml")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("redistribute: yes", "redistribute: no"))
            self.assertEqual(run_check(root)[0], 0)
            subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "build.py"), "--out", os.path.join(root, "c"), "--date", "2026-12-28",
                            "--no-json"], env={**os.environ, "FMBASSY_ROOT": root}, capture_output=True, check=True)
            con = sqlite3.connect(os.path.join(root, "c", "fmbassy-world.sqlite"))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bearer WHERE system='dab'").fetchone()[0], 1)
            con.close()
        self.assertEqual(names, [["Test 95.5", "KFI AM 640", "Shared 95", "KBYU", "WMIA"], ["KABC", "KFI AM 640", "KABD", "KBYU", "WMIA"]])
        self.assertEqual(dab, [3, 1])
        self.assertEqual(levels, ["complete", "major"])
        self.assertIn("GB: 2 of 8 transmitters", done.stdout)
        self.assertIn("US: 2 of 3 names, 2 of 3 brands", done.stdout)

    def test_what_a_licence_says_is_no_name(self):
        """It is in `callsign` too, which the contract calls nameless; a brand takes its place."""
        row = dict.fromkeys("website wikidata genre languages owner".split(), "")
        s = {i: dict(row, id=i, name=n, lang="es", conf="3") for i, n in (("a", "Emisora municipal de Antas"), ("b", "Emissora municipal d'Artà"), ("c", "Radio Municipal de Torrent"))}
        build.add_facts(s, [], [dict(station="b", kind="brand", name="Artà Ràdio", lang="ca", conf="3", src="x", src2="", until="")], "ES")
        self.assertEqual([(x["name"], x.get("callsign", "")) for x in s.values()],
                         [("Emisora municipal de Antas",) * 2, ("Artà Ràdio", "Emissora municipal d'Artà"), ("Radio Municipal de Torrent", "")])

    def test_a_brand_in_place_of_the_licence_holder(self):
        import build
        def name(conf):
            s = {"id": "in-00001", "name": "Some College", "owner": "Some College", "website": "", "wikidata": "", "genre": "", "languages": ""}
            build.add_facts({"in-00001": s}, [], [dict(station="in-00001", kind="brand", name="Radio Campus", lang="en", conf=conf, src="x-test", src2="")], "IN")
            return s["name"], s["owner"]
        self.assertEqual(name("3"), ("Radio Campus", "Some College"))
        self.assertEqual(name("2"), ("Some College", "Some College"))

    def test_hd_radio_subchannels(self):
        sys.path.insert(0, os.path.join(db.REPO, "tools", "importers"))
        from na_hd import services
        self.assertEqual({n: v[:2] for n, v in services('HD2: Classic country | HD3: Air1 (Christian) | HD4: WSKP simulcast').items()},
                         {"2": ("", ""), "3": ("Air1", ""), "4": ("", "WSKP")})
        self.assertEqual(services('HD2: Country "Kix 99.3"')["2"][0], "Kix 99.3")

    def test_callsigns(self):
        for pi, call in self.vectors["callsigns"]:
            self.assertEqual(lookup.pi_to_callsign(pi, self.pack.special), call)
            self.assertEqual(lookup.callsign_to_pi(call, self.pack.special), pi)
        for pi, call in self.vectors["canadian"]:
            self.assertEqual(lookup.pi_to_canadian(pi), call)
            self.assertEqual(lookup.canadian_to_pi(call + "-FM"), pi)
        both = [n for n in range(1, 65536) if lookup.pi_to_canadian(f"{n:04X}") and lookup.pi_to_callsign(f"{n:04X}", self.pack.special)]
        self.assertEqual(both, [])

    def test_callsigns_round_trip(self):
        for n in range(0, 2 * 17576, 7):
            call = "KW"[n // 17576] + "".join(chr(65 + n % 17576 // d % 26) for d in (676, 26, 1))
            self.assertEqual(lookup.pi_to_callsign(lookup.callsign_to_pi(call, self.pack.special), self.pack.special), call)

    def test_names(self):
        for v in self.vectors["names"]:
            draws = (lambda text: True) if v["draws_japanese"] else (lambda text: text.isascii())
            self.assertEqual(lookup.name_for(self.pack, v["station"], v["languages"], draws), v["expect"])

    def test_reproducible(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(build.build(other, "2026.12.1", "2026-12-28", per_country=True), self.files)

    def test_index_matches_the_files(self):
        with open(os.path.join(self.dir, "index.json"), encoding="utf-8") as f:
            index = json.load(f)
        self.assertEqual(index["schema"], 1)
        for f in index["files"]:
            with open(os.path.join(self.dir, f["name"]), "rb") as g:
                data = g.read()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (f["bytes"], f["sha256"]))
        self.assertEqual(index["countries"]["DE"]["fm"]["level"], "major")

    def test_what_the_app_relies_on(self):
        c = self.pack.con
        self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM bearer WHERE rowid<>id").fetchone()[0], 0)
        self.assertEqual({r[0] for r in c.execute("SELECT DISTINCT system FROM bearer")}, {"fm", "am", "dab", "hd"})
        self.assertEqual({r[0] for r in c.execute("SELECT DISTINCT typeof(freq_khz) FROM bearer WHERE freq_khz IS NOT NULL")}, {"integer"})
        self.assertEqual({r[0] for r in c.execute("SELECT scope FROM bearer WHERE system='dab'")}, {None, "CE15", "CE16"})
        self.assertEqual(c.execute("SELECT substr(webp,9,4) FROM logo l JOIN station s ON s.logo=l.hash WHERE s.id='gb-00001'").fetchone()[0], b"WEBP")

    def test_views(self):
        self.assertEqual(tuple(self.pack.con.execute("SELECT name, pi, ecc, ps, licence, use FROM fm WHERE pi='C201'").fetchone()), ("Radio One", "C201", "E1", "R ONE", "CC0-1.0", "open"))
        self.assertEqual(tuple(self.pack.con.execute("SELECT name, eid, label FROM dab WHERE eid='CE15'").fetchone()), ("Radio Two", "CE15", "Radio Two"))
        self.assertEqual(self.pack.con.execute("SELECT count(*) FROM am").fetchone()[0], 1)

    def test_nologo_and_dead_links(self):
        con = sqlite3.connect(os.path.join(self.dir, "fmbassy-open-nologo.sqlite"))
        # The hashes are there, the pictures are not: they come from logos-<version>.sqlite.
        self.assertEqual(con.execute("SELECT COUNT(*), COUNT(webp) FROM logo").fetchone(), (1, 0))
        pictures = sqlite3.connect(os.path.join(self.dir, "logos-2026.12.1.sqlite"))
        self.assertEqual(con.execute("SELECT DISTINCT logo FROM station WHERE logo IS NOT NULL").fetchall(), pictures.execute("SELECT hash FROM picture").fetchall())
        pictures.close()
        self.assertEqual([r[0] for r in con.execute("SELECT url FROM link")], ["https://example.org/one"])
        con.close()

    def test_the_small_pack_has_the_same_logos_under_the_same_names(self):
        def logos(name):
            con = sqlite3.connect(os.path.join(self.dir, name))
            try:
                return {h: (w, t, im) for h, w, t, im in con.execute("SELECT hash, width, height, webp FROM logo")}
            finally:
                con.close()
        for pack in ("world", "open"):
            large, small = logos(f"fmbassy-{pack}.sqlite"), logos(f"fmbassy-{pack}-128px.sqlite")
            self.assertEqual(set(large), set(small))
            for h, (w, t, im) in small.items():
                self.assertEqual((w, t), build.webp_size(im))
                self.assertLessEqual(max(w, t), 128)

    def test_small_pictures(self):
        sys.path.insert(0, os.path.join(db.REPO, "tools", "logos"))
        import pictures
        from PIL import Image
        large = pictures.webp(Image.new("RGBA", (512, 512), (200, 30, 40, 255)))
        data, w, t = pictures.smaller(large, 128)
        self.assertEqual((w, t, build.webp_size(data)), (128, 128, (128, 128)))
        self.assertEqual(pictures.smaller(data, 128), (data, 128, 128))

    def test_gzip_and_kinds(self):
        with open(os.path.join(self.dir, "fmbassy-world-nologo.sqlite"), "rb") as f, gzip.open(os.path.join(self.dir, "fmbassy-world-nologo.sqlite.gz")) as g:
            self.assertEqual(f.read(), g.read())
        self.assertEqual({f["name"]: f["kind"] for f in self.files if f["kind"].endswith(("data", "pictures"))},
                         {"fmbassy-world-nologo.sqlite.gz": "world-data", "fmbassy-open-nologo.sqlite.gz": "open-data", "logos-2026.12.1.sqlite": "pictures"})
        logos = {f["name"]: f["logos"] for f in self.files}
        for pack in ("world", "open"):  # the same content, the same number
            self.assertEqual({logos[f"fmbassy-{pack}{end}"] for end in (".sqlite", "-128px.sqlite", "-nologo.sqlite", "-nologo.sqlite.gz")}, {1})

    def test_pictures_are_never_sent_twice(self):
        with tempfile.TemporaryDirectory() as out:
            files = build.build(out, "2027.1.1", "2026-12-28", ["gb"], with_json=False, earlier=self.dir)
            self.assertEqual([f["name"] for f in files if f["kind"] == "pictures"], ["logos-2026.12.1.sqlite"])
            self.assertEqual([f.get("url") for f in files if f["kind"] == "pictures"], [build.RELEASES + "/download/v2026.12.1/logos-2026.12.1.sqlite"])
            self.assertFalse(os.path.exists(os.path.join(out, "logos-2027.1.1.sqlite")))
            self.assertFalse(os.path.exists(os.path.join(out, "fmbassy-GB.sqlite")))  # only on request

    def test_a_picture_that_comes_back_is_sent_again(self):
        """A device deletes what the data no longer names, and never reads a pictures file twice."""
        files, named = {"2026.12.9": {"a", "b", "x"}, "2026.12.10": {"c"}}, {"2026.12.9": {"a", "b"}, "2026.12.10": {"a", "c"}}
        self.assertEqual(build.on_devices(files, named), {"a", "c"})                                             # b was dropped, x never named
        self.assertEqual(build.on_devices(files, named | {"2026.12.11": {"a", "b", "c"}}), {"a", "c"})            # b came back without its picture: still missing
        self.assertEqual(build.on_devices(files | {"2026.12.11": {"b"}}, named | {"2026.12.11": {"a", "b", "c"}}), {"a", "b", "c"})
        self.assertEqual(build.on_devices(files, {"2026.12.10": {"a", "c"}}), {"a", "c"})                          # the last pack alone is enough for a drop
        with tempfile.TemporaryDirectory() as folder:
            path, pictures = os.path.join(folder, "logos-2026.12.12.sqlite"), {(h, ""): {"hash": h, "webp": h.encode()} for h in "abcd"}
            self.assertEqual(build.write_pictures(path, pictures, {"b", "e"}), 1)
            self.assertEqual(build.picture_hashes(path), {"b"})

    def test_a_build_after_a_release_without_the_logo(self):
        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as earlier:
            first = os.path.join(earlier, "v2026.12.1")
            os.makedirs(first)
            shutil.copy(os.path.join(self.dir, "logos-2026.12.1.sqlite"), first)
            with self.assertRaisesRegex(SystemExit, "no nologo packs"):
                build.build(out, "2027.1.1", "2026-12-28", ["gb"], with_json=False, earlier=earlier)
            os.makedirs(os.path.join(earlier, "v2026.12.2"))
            for edition, sql in (("world", "SELECT 1"), ("open", "DELETE FROM logo")):  # gone from one of the two is enough: its devices have deleted it
                second = os.path.join(earlier, "v2026.12.2", f"fmbassy-{edition}-nologo.sqlite")
                shutil.copy(os.path.join(self.dir, f"fmbassy-{edition}-nologo.sqlite"), second)
                con = sqlite3.connect(second)
                con.execute("UPDATE meta SET value='2026.12.2' WHERE key='version'")
                con.execute(sql)
                con.commit()
                con.close()
            build.build(out, "2027.1.1", "2026-12-28", ["gb"], with_json=False, earlier=earlier)
            self.assertEqual(build.picture_hashes(os.path.join(out, "logos-2027.1.1.sqlite")), build.picture_hashes(os.path.join(first, "logos-2026.12.1.sqlite")))

    def test_the_example_in_the_contract(self):
        """The first Python block of docs/CONTRACT.md, run as it stands on the fixture's pack: never another answer than the full lookup's."""
        with open(contract.PATH, encoding="utf-8") as f:
            example = {"__name__": "example"}
            exec(re.search(r"```python\n(.*?)```", f.read(), re.S)[1], example)
        pack = os.path.join(self.dir, "fmbassy-open.sqlite")
        keys = self.pack.con.execute("SELECT DISTINCT country, COALESCE(freq_khz, 98500), code FROM bearer WHERE system='fm' AND code IS NOT NULL AND until IS NULL").fetchall()
        answers = [(example["station"](pack, *k), self.pack.fm(k[1], k[2], country=k[0])) for k in map(tuple, keys)]
        self.assertTrue(any(short for short, _ in answers))
        for short, full in answers:
            self.assertTrue(short is None or full and short[:2] == (full["id"], full["name"]), (short, full))
        self.assertTrue(any(short and short[2] for short, _ in answers), "a logo")

    def test_what_a_person_types(self):
        def asked(*args):
            out, err = io.StringIO(), io.StringIO()
            with unittest.mock.patch.object(sys, "argv", ["lookup.py", *args]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = lookup.main()
            return code, (out.getvalue() + err.getvalue()).strip()
        pack, question = os.path.join(self.dir, "fmbassy-open.sqlite"), ("fm", "--pi", "c201", "--khz", "98500", "--country")
        for country in ("GB", "gb", " Gb "):
            self.assertEqual(json.loads(asked(pack, *question, country)[1])["id"], "gb-00001")
        self.assertEqual(asked(pack, *question, "uk"), (2, "unknown country uk: did you mean GB?"))
        self.assertEqual(asked(pack, *question, "united kingdom"), (2, "unknown country united kingdom: did you mean GB?"))
        self.assertIn("none with that code", asked(pack, *question, "QQ")[1])
        code, text = asked(os.path.join(self.dir, "fmbassy-world-nologo.sqlite.gz"), *question, "GB")
        self.assertEqual((code, "unpack it first" in text), (2, True))
        self.assertIn("no SQLite file", asked(os.path.join(self.dir, "index.json"), *question, "GB")[1])
        self.assertIn("no such file", asked(os.path.join(self.dir, "nothing.sqlite"), *question, "GB")[1])

    def test_beside_a_station_only_a_weak_list_has(self):
        """No sure answer halfway to a transmitter that is not in the pack; one of the same station, or in the same town from a weaker list, changes nothing."""
        row = lambda station, lat, conf=2, **more: dict(station=station, system="fm", until=None, freq_khz=99400, lat=lat, lon=9.0, conf=conf, site_kind="town", reach_km=38, **more)
        kin = {"a": {"a"}, "b": {"b"}, "a2": {"a"}}.get

        def reach(other, conf=2):
            b = row("a", 45.0, conf)
            build.beside_unproven([b], [other], kin)
            return b["reach_km"]
        self.assertEqual([reach(row("b", 45.18, 1)), reach(row("a2", 45.18, 1)), reach(row("b", 45.0, 1)), reach(row("b", 45.0, 2)), reach(row("b", 48.0, 1))], [5, 38, 38, 1, 38])

    def test_every_program_is_in_the_list(self):
        with open(os.path.join(REPO, "tools", "README.md"), encoding="utf-8") as f:
            listed = set(re.findall(r"^\| `(\w+\.py)`", f.read(), re.M))
        there = {n for n in os.listdir(os.path.join(REPO, "tools")) if n.endswith(".py") and n not in ("export_public.py", "public_commit.py", "branding_check.py")}  # those stay private
        self.assertEqual(listed, there)

    def test_the_tables_in_the_contract(self):
        """python tools/contract.py was run after the last change of build.DDL."""
        with open(contract.PATH, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(contract.updated(text), text)
        self.assertIn("| `bearer` |", text)

    def test_signature(self):
        """With the known example key of RFC 6979, A.2.5: no key is made for a test, and nothing is signed with it."""
        if not shutil.which("openssl"):
            self.skipTest("no openssl")
        x = "C9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721"
        point = "0460FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB67903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299"
        curve = "06082A8648CE3D030107"

        def pem(kind, der):
            return f"-----BEGIN {kind}-----\n{base64.b64encode(bytes.fromhex(der)).decode()}\n-----END {kind}-----\n"
        with tempfile.TemporaryDirectory() as folder:
            index, key, public, other = (os.path.join(folder, n) for n in ("index.json", "key.pem", "public.pem", "other.pem"))
            shutil.copy(os.path.join(self.dir, "index.json"), index)
            for path, text in ((key, pem("EC PRIVATE KEY", "30770201010420" + x + "A00A" + curve + "A144034200" + point)),
                               (public, pem("PUBLIC KEY", "3059301306072A8648CE3D0201" + curve + "034200" + point)), (other, "no key")):
                with open(path, "w", encoding="ascii") as f:
                    f.write(text)
            self.assertEqual(sign.sign(index, key), "")
            with open(index + ".sig", "rb") as f:
                self.assertEqual(f.read(1), bytes([0x30]))  # DER
            self.assertEqual(sign.verify(index, public), "")
            self.assertIn("cannot read", sign.sign(index, other))
            with open(index, "ab") as f:
                f.write(b" ")
            self.assertIn("does not fit", sign.verify(index, public))

    def test_json_nests_transmitters(self):
        with open(os.path.join(self.dir, "json", "US-open.json"), encoding="utf-8") as f:
            kabc = next(s for s in json.load(f)["stations"] if s["id"] == "us-00001")
        self.assertEqual([(t["country"], t["region"], t["freq_khz"], t["lat"], t["lon"], t["kw"]) for t in kabc["transmitters"] if t["system"] != "hd"],
                         [("US", ["US-CA"], 95500, 34.1, -118.3, 50.0), ("US", ["US-CA"], 101500, 34.2, -119.2, 0.25)])

    def test_country_file_and_filters(self):
        con = sqlite3.connect(os.path.join(self.dir, "fmbassy-JP-open.sqlite"))
        self.assertEqual(con.execute("SELECT COUNT(*), COUNT(DISTINCT country) FROM station").fetchone(), (4, 1))
        con.close()
        self.assertEqual({b["system"] for b in build.load(["gb"], ["dab"], 1, "2026-12-28")["bearer"]}, {"dab"})
        # A row last seen more than three years ago loses a level.
        self.assertEqual(build.load(["gb"], ["dab"], 3, "2030-01-01")["bearer"], [])
        # Unless its source was read again since: `fetched` counts as well as `seen`.
        every = {i: dict(s, fetched="2029-06-01") for i, s in db.sources().items()}
        with unittest.mock.patch.object(db, "sources", lambda root=None: every):
            self.assertEqual(len(build.load(["gb"], ["dab"], 3, "2030-01-01")["bearer"]), len(build.load(["gb"], ["dab"], 3, "2026-12-28")["bearer"]))


class CheckTest(unittest.TestCase):
    def broken(self, name, change):
        """The output of the check on the fixture with one file changed; it must fail."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, *name.split("/"))
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            new = change(text)
            self.assertNotEqual(new, text)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
            code, out = run_check(root)
            self.assertEqual(code, 1, out)
            return out

    def test_fixture_is_clean(self):
        self.assertEqual(run_check(FIXTURE), (0, "8 countries, 0 errors, 0 warnings\n"))

    def test_errors(self):
        for name, change, said in (
                ("data/de/fm.csv", lambda t: re.sub(r"(?m)^(de-.*?,97000,.*),1,(,,3,x-test.*)$", r"\1,,\2", t), "PI D022 97000 is also"),
                ("data/de/fm.csv", lambda t: t.replace("90000", "90050"), "not on the band or raster"),
                ("data/de/fm.csv", lambda t: t.replace("D411", "D4G1"), "pi='D4G1'"),
                ("data/de/fm.csv", lambda t: t.replace("53.50", "53.501"), "lat='53.501'"),
                ("data/de/fm.csv", lambda t: t.replace("de-00002", "de-00099"), "not in stations.csv"),
                ("data/de/stations.csv", lambda t: t.replace("de-00003", "de-00002"), "id de-00002 twice"),
                ("data/de/stations.csv", lambda t: t.replace("id,kind", "kind,id"), "the columns must be all of these"),
                ("data/de/stations.csv", lambda t: "\n".join([t.split("\n")[0]] + sorted(t.split("\n")[1:-1], reverse=True)) + "\n", "not sorted"),
                ("data/de/stations.csv", lambda t: t.replace("Netz Eins,de,,,1", "Netz Eins,de,,de-00009,1"), "one level only"),
                ("data/gb/stations.csv", lambda t: t.replace("gb-00001,station", "gb-00001,relay"), "is a relay"),
                ("data/gb/stations.csv", lambda t: t.replace("gb-00001,,,", "gb-00004,,,"), "names itself"),
                ("data/jp/stations.csv", lambda t: t.replace("Nishi Radio", "西"), "name_latin is not Latin"),
                ("data/us/country.yaml", lambda t: t.replace("am_basis: made up\n", ""), "am_level=complete needs"),
                ("logos/logos.csv", lambda t: t.replace("gb-00001", "gb-00077"), "station gb-00077 does not exist"),
                ("data/gb/links.csv", lambda t: t.replace("schedule", "wikidata"), "does not fit")):
            with self.subTest(said):
                self.assertIn(said, self.broken(name, change))

    def test_all_that_is_wrong_in_a_row(self):
        out = self.broken("data/de/fm.csv", lambda t: t.replace("D411", "D4G1").replace("53.50", "53.501"))
        self.assertIn("pi='D4G1': PI as sent, 4 hex digits, upper case", out)
        self.assertIn("lat='53.501'", out)

    def test_an_unreadable_file_first(self):
        """No row of errors that only come from the first one."""
        for change in (lambda t: t.replace("id,kind", "nr,kind"), lambda t: "\ufeff" + t, lambda t: t.replace("de-00002,station", "de-00002,statoin")):
            out = self.broken("data/de/stations.csv", change)
            self.assertIn("fix this first: data/de/stations.csv", out)
            self.assertNotIn("not in stations.csv", out)

    def test_a_file_from_excel(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, "data", "de", "stations.csv")
            with open(path, "rb") as f:
                was = f.read()
            with open(path, "wb") as f:
                f.write(b"\xef\xbb\xbf" + was.replace(b"\n", b"\r\n"))
            self.assertEqual(run_check(root)[0], 1)
            subprocess.run([sys.executable, os.path.join(REPO, "tools", "check.py"), "--sort", "de"], env={**os.environ, "FMBASSY_ROOT": root}, capture_output=True, check=True)
            with open(path, "rb") as f:
                self.assertEqual(f.read(), was)

    def test_private_owners(self):
        for owner in ("John Q. Miller", "Maria da Silva", "Test Person, OBCI", "John and Mary Miller", "Edward & Paula Miller", "Rev. John Miller, Jr.", "Paul Miller, John Doe, and Mary Doe", "Miller Prosjekter Anne Miller"):
            self.assertTrue(db.is_person(owner), owner)
        for owner in ("", "Robert Miller Radio Ltd.", "St. Thomas Parish", "John Cree Nation", "BBC", "Prasar Bharati", "Maria Media", "Sony Music Paul", "Town of Mary"):
            self.assertFalse(db.is_person(owner), owner)
        # Written by anybody: only what says that it is a body.
        self.assertEqual([db.is_body(x) for x in ("Cogeco", "Xyzzy Miller", "Miller Broadcasting", "Calvary Chapel of Hope")], [True, False, True, True])

    def test_same_names_keep_their_ids(self):
        """Two stations of one name: the one in the same place keeps the id, whatever the order of the import."""
        import unittest.mock as mock
        old = {"stations": [dict(id="xx-1", name="FM 92.3", replaced_by=""), dict(id="xx-2", name="FM 92.3", replaced_by="")],
               "fm": [dict(station="xx-1", freq_khz="92300", region="XX-A", site="Alfa"), dict(station="xx-2", freq_khz="92300", region="XX-B", site="Beta")]}
        with mock.patch.object(db, "read", lambda cc, kind, root=None: old.get(kind, [])), mock.patch.object(db, "read_ids", lambda cc: ["xx-1", "xx-2"]):
            ids = db.find_ids("xx", {"a": dict(name="FM 92.3"), "b": dict(name="FM 92.3"), "c": dict(name="FM 92.3")},
                              {"fm": [dict(station="b", freq_khz="92300", region="XX-A", site="Alfa"), dict(station="c", freq_khz="92300", region="XX-B", site="Beta")]})
        self.assertEqual((ids["b"], ids["c"]), ("xx-1", "xx-2"))
        self.assertNotIn(ids["a"], ("xx-1", "xx-2"))

    def test_a_code_from_another_program_keeps_the_place_and_its_source(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            import unittest.mock as mock
            with mock.patch.object(db, "ROOT", root):
                rows = db.read("de", "fm")
                r = next(r for r in rows if r["freq_khz"] and r["pi"] and not r["facility"])
                i, r["pi"], r["ps"] = r["station"], "", ""
                r.update(lat="48.10", lon="2.10", site_kind="town", origin={"lat": [("x-place", "2", "2026-12-01", "")]})
                db.write("de", "fm", rows)
                rows, told = db.read("de", "fm"), db.told("de", "fm")
                r = next(r for r in rows if r["station"] == i and r["lat"] == "48.10")
                before = told(r)
                r["pi"] = "D123"
                r["origin"] = {**before, "pi": [("x-air", "2", "2026-12-02", "")]}
                db.write("de", "fm", rows)
                got = {(o["field"], o["src"]) for o in db.read("de", "origins") if o["station"] == i and o["key"].endswith("D123")}
        self.assertEqual(got, {("lat", "x-place"), ("pi", "x-air")})

    def test_a_translator_goes_its_own_way(self):
        """A station and its translator part: the station keeps the id, whatever their numbers. What a closed row says counts only where nobody has the transmitter now."""
        import unittest.mock as mock
        row = lambda station, facility, until="": dict(station=station, freq_khz="9" + facility, region="XX-A", site="", facility=facility, until=until)
        old = {"stations": [dict(id="xx-1", name="KAAA", replaced_by=""), dict(id="xx-2", name="K200AA", replaced_by="")],
               "fm": [row("xx-1", "0900"), row("xx-1", "0100"), row("xx-2", "0100", "2026-01-01")]}
        with mock.patch.object(db, "read", lambda cc, kind, root=None: old.get(kind, [])), mock.patch.object(db, "read_ids", lambda cc: ["xx-1", "xx-2"]):
            ids = db.find_ids("xx", {"0100": dict(name="K201BB"), "0900": dict(name="KAAA")}, {"fm": [row("0100", "0100"), row("0900", "0900")]})
        self.assertEqual(ids["0900"], "xx-1")
        self.assertNotIn(ids["0100"], ("xx-1", "xx-2"))

    def test_what_a_station_becomes(self):
        """All transmitters of a station are another's now: it is closed and names that one."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            import unittest.mock as mock
            with mock.patch.object(db, "ROOT", root):
                st = lambda i, name: dict(id=i, name=name, kind="station", lang="en", conf="3", src="x-test", seen="2026-01-01")
                tx = lambda i, n: dict(station=i, freq_khz="9" + n, facility=n, lat="50.00", lon="8.00", site_kind="tx", conf="3", src="x-test", seen="2026-01-01")
                db.save("fr", {"stations": [st("fr-k0001", "One"), st("fr-k0002", "One-FM1")], "fm": [tx("fr-k0001", "0100"), tx("fr-k0002", "0200")]}, {"x-test"}, "2026-01-01")
                db.save("fr", {"stations": [st("fr-k0001", "One")], "fm": [tx("fr-k0001", "0100"), tx("fr-k0001", "0200")]}, {"x-test"}, "2026-02-01")
                s = {s["id"]: s for s in db.read("fr", "stations")}
        self.assertEqual([(s[i]["until"], s[i]["replaced_by"]) for i in ("fr-k0001", "fr-k0002")], [("", ""), ("2026-02-01", "fr-k0001")])

    def test_a_frequency_given_to_somebody_else(self):
        """The same transmitter with another call sign and another name is a new station; with the same call sign it was renamed, with the same name it got a new licence."""
        import unittest.mock as mock
        old = {"stations": [dict(id=f"xx-{n}", name=name, replaced_by="") for n, name in ((1, "Alfa"), (2, "Beta"), (3, "Gamma"))],
               "fm": [dict(station=f"xx-{n}", freq_khz=f"9{n}000", region="XX-A", site="Town", lat="1.00", lon="2.00", callsign=f"ZP{n}") for n in (1, 2, 3)]}
        new = {"a": ("Other", "ZP7"), "b": ("Renamed", "ZP2"), "c": ("Gamma", "ZP9")}
        with mock.patch.object(db, "read", lambda cc, kind, root=None: old.get(kind, [])), mock.patch.object(db, "read_ids", lambda cc: ["xx-1", "xx-2", "xx-3"]):
            ids = db.find_ids("xx", {k: dict(name=v[0]) for k, v in new.items()},
                              {"fm": [dict(station=k, freq_khz=f"9{n}000", region="XX-A", site="Town", lat="1.00", lon="2.00", callsign=v[1]) for n, (k, v) in enumerate(new.items(), 1)]})
        self.assertNotEqual(ids["a"], "xx-1")
        self.assertEqual((ids["b"], ids["c"]), ("xx-2", "xx-3"))

    def test_a_vanished_id(self):
        """Against an earlier commit: an id has its station or is on the list of retired ones."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)

            def git(*args):
                subprocess.run(["git", "-C", root, "-c", "user.name=x", "-c", "user.email=x", "-c", "core.autocrlf=false", *args], check=True, capture_output=True)

            def lost():
                rep = check.Report()
                with unittest.mock.patch.object(db, "ROOT", root):
                    check.check_base(rep, "main")
                return rep.errors
            self.assertIn("nothing to compare with", lost()[0])
            git("init", "-b", "main")
            git("add", "data")
            git("commit", "-m", "first")
            self.assertEqual(lost(), [])
            path = os.path.join(root, "data", "gb", "stations.csv")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("".join(l for l in text.splitlines(True) if "gb-00002" not in l))
            self.assertEqual([e[:28] for e in lost()], ["data/gb: gb-00002 is gone: a"])
            with open(os.path.join(root, "data", "gb", "ids.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write("gb-00002 retired\n")
            self.assertEqual(lost(), [])

    def test_retired_ids(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, "data", "gb", "ids.txt")
            for text, said in (("gb-00001 retired\n", "gb-00001 is retired and has a station again"), ("gb-00009\n", "this file holds retired ids only")):
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                self.assertIn(said, run_check(root)[1])
            db.write_ids("gb", ["gb-00009"], ["gb-00008"], root)
            self.assertEqual(db.read_ids("gb", root), {"gb-00008": True})
            db.write_ids("gb", ["gb-00008"], (), root)
            self.assertFalse(os.path.exists(path))

    def test_replaced_by(self):
        """One step: no chain, and so no loop."""
        rep = check.Report()
        check.check_replaced(rep, {"a": ("1", "b"), "b": ("2", "c"), "d": ("3", "c"), "e": ("4", "f"), "f": ("5", "e")})
        self.assertEqual([e[0] for e in rep.errors], ["1", "4", "5"])

    def test_one_station_twice(self):
        row = dict(freq_khz="90000", region="XX-A", site="Alfa", lat="", lon="", pi="", callsign="", facility="", until="")
        a, b = dict(row, station="xx-1"), dict(row, station="xx-2")
        stations = {"xx-1": {"network": ""}, "xx-2": {"network": ""}}

        def found(*rows):
            return len(check.twins({"fm": rows, "am": []}, stations))
        self.assertEqual([found(a, b), found(a, dict(b, pi="1234")), found(a, dict(b, until="2026-01-01")), found(a, dict(b, site="Beta")), found(a, a)], [1, 0, 0, 0, 0])

    def test_sort(self):
        """A pull request may leave the order to us; a column that is missing, in the file or in some rows, gets empty cells."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, "data", "us", "stations.csv")
            columns, rows = db.read_csv(path)
            few = ["id", "kind", "name", "lang", "conf", "src", "seen"]
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join([",".join(few + ["website"])] + [",".join(rows[n][c] for c in few) + more for n, more in ((2, ""), (0, ",https://example.org/a"), (1, ""), (3, ""), (4, ""))]) + "\n")
            env = {**os.environ, "FMBASSY_ROOT": root}
            for more, code in ((["us"], 1), (["--sort", "us"], 0), (["us"], 0)):
                self.assertEqual(subprocess.run([sys.executable, os.path.join(REPO, "tools", "check.py"), *more], env=env, capture_output=True).returncode, code, more)
            self.assertEqual([(r["id"], r["website"]) for r in db.read("us", "stations", root)],
                             [("us-00001", "https://example.org/a"), ("us-00002", ""), ("us-00003", ""), ("us-00004", ""), ("us-00005", "")])
            self.assertEqual(columns, db.read_csv(path)[0])
            with open(path, encoding="utf-8") as f:
                head, *rows = f.read().splitlines()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join([head] + rows[::-1]) + "\n")
            done = subprocess.run([sys.executable, os.path.join(REPO, "tools", "check.py"), "--unsorted-ok", "us"], env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertIn("not sorted", done.stdout)

    def test_closed_hosts(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, "data", "_sources", "x-test.yaml")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("https://example.org/", "https://static.rozhlas.cz/x"))
            self.assertIn("static.rozhlas.cz is in data/_tables/closed_hosts.csv", run_check(root)[1])

    def test_lost_logos(self):
        """A logo from a domain that went to somebody else."""
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "logos"))
            with open(os.path.join(root, "logos", "logos.csv"), "w", encoding="utf-8") as f:
                f.write("station,origin_url,page_url\nxx-1,https://www.lost.example/a.png,\nxx-2,https://good.example/a.png,https://good.example/\n")
            rep = check.Report()
            with mock.patch.object(db, "ROOT", root), mock.patch.object(db, "table", lambda name: [{"host": "lost.example"}]):
                check.check_lost_logos(rep)
        self.assertEqual([e for e in rep.errors if "xx-1" in str(e)], rep.errors)
        self.assertEqual(len(rep.errors), 1)

    def test_a_closed_page_gives_no_name(self):
        """The terms of klove.com forbid copying: its page names no station, but the address another source gives for it stays."""
        import na_names
        self.assertTrue(db.closed("https://www.klove.com/music") and db.closed("http://b93.hellorayo.co.uk/") and not db.closed("https://notklove.com/"))
        row = dict(call="KLVR", khz={91900}, states={"US-CA"}, own={91900}, places=set())
        box = dict(branding="", website="https://www.klove.com/", owner="Educational Media Foundation")
        open_page, closed = (dict(asked=u, url=u, status=200, title="KLVR 91.9 K-LOVE", site_name="K-LOVE", og_title="", description="KLVR 91.9") for u in ("https://klvr.example/", "https://www.klove.com/"))
        found = na_names.facts_of("us-00001", row, box, [], closed, set(), set())
        self.assertNotIn("3", found)
        self.assertEqual(found["1"]["website"], "https://www.klove.com/")
        self.assertIn("3", na_names.facts_of("us-00001", row, box, [], open_page, set(), set()))

    def test_lost_hosts(self):
        """A domain that went to somebody else is no station's website, with or without www."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            cc = next(c for c in db.countries(root) if db.files(c, "stations", root))
            rows = db.read(cc, "stations", root)
            rows[0]["website"] = "https://www.kwsb.org/live"
            db.write(cc, "stations", rows, root=root)
            self.assertIn("website kwsb.org is not the station's any more", run_check(root)[1])

    def test_country_codes(self):
        """First digit and ECC name one country: E1 on a German code, a British id with another country's digit."""
        self.assertIn("D012 with ECC E1 is LY's, not GB's", self.broken("data/gb/dab.csv", lambda t: t.replace("C221,E1", "D012,E1")))
        self.assertIn("ensemble with ECC E0: not the country's", self.broken("data/gb/ensembles.csv", lambda t: t.replace("E1,CE16", "E0,CE16")))

    def test_no_pack_from_data_with_errors(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, "data", "gb", "dab.csv")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("C221,E1", "D012,E1"))
            for more, code in (([], 1), (["--force"], 0)):
                done = subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "build.py"), "--out", os.path.join(root, "b"), "--no-json"] + more,
                                      env={**os.environ, "FMBASSY_ROOT": root}, capture_output=True, text=True)
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertEqual(os.path.exists(os.path.join(root, "b")), not code)

    def test_blocked_logo(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            with open(os.path.join(root, "logos", "blocked.csv"), "w", encoding="utf-8", newline="\n") as f:
                f.write("hash,station,date\n0123456789abcdef,gb-00001,2026-12-01\n")
            self.assertIn("blocked", run_check(root)[1])
            self.assertEqual(build.logos("all", os.path.join(root, "logos")), {})

    def test_a_file_in_a_folder_that_moved(self):
        rep = check.Report()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "sources"))
            check.check_layout(rep, root)
            self.assertEqual([], rep.errors)
            open(os.path.join(root, "sources", "fr-x.yaml"), "w").close()
            check.check_layout(rep, root)
        self.assertEqual(["sources: this folder is now data/_sources/"], rep.errors)

    def test_numbers_of_the_readme(self):
        """README.md quotes docs/numbers.json: python tools/readme.py writes both."""
        n = {"stations": 1234, "version": "1", "open": {"fm": 5}}
        self.assertEqual("<!--n:stations-->1,234<!--/n--> <!--n:open.fm-->5<!--/n-->", readme.filled("<!--n:stations-->?<!--/n--> <!--n:open.fm--><!--/n-->", n))
        with open(os.path.join(REPO, "docs", "numbers.json"), encoding="utf-8") as f:
            n = json.load(f)
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(readme.filled(text, n), text)
        with open(os.path.join(REPO, "docs", "UPDATES.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(readme.marked(text, n), text)

    def test_whose_logo_and_its_credit(self):
        row = {"basis": "free", "licence": "CC BY-SA 4.0", "holder": "Radio A", "author": "Somebody", "page_url": "https://commons.wikimedia.org/wiki/File:A.svg"}
        with self.assertRaises(SystemExit):
            build.rights(dict(row, author=""))
        self.assertEqual(build.rights(row), {"holder": "Radio A", "licence": "CC BY-SA 4.0", "credit": "Somebody, CC BY-SA 4.0, https://commons.wikimedia.org/wiki/File:A.svg, scaled"})
        self.assertEqual(build.rights({"basis": "web", "holder": "Jane Doe"}), {"holder": None, "licence": None, "credit": None})
        station = {"id": "xx-1", "country": "XX", "network": "", "owner": ""}
        pictures = {("xx-1", ""): {"hash": "h", "basis": "web", "holder": "From Wikipedia Inc."}}
        self.assertEqual(build.logos_of({"licence": build.OPEN, "station": [station]}, pictures)["h"]["holder"], None)
        self.assertEqual(build.logos_of({"licence": build.OPEN, "station": [dict(station, owner="Open Inc.")]}, pictures)["h"]["holder"], "Open Inc.")
        self.assertEqual(build.logos_of({"licence": build.FULL, "station": [station]}, pictures)["h"]["holder"], "From Wikipedia Inc.")

    def test_canadian_relays(self):
        import ca_ised
        self.assertEqual([ca_ised.parent(c, {"CBU", "CHIN", "CKSB"}) for c in ("CBU", "CBU-2-FM", "CBU-FM", "CBU-FM-1", "CFGP-1-FM", "CBF-FM", "CBF-FM-16", "CHIN-1-FM", "CKSB-2", "CKSB-10-FM", "CKSB-FM-1")],
                         ["CBU", "CBU", "CBU-FM", "CBU-FM", "CFGP-FM", "CBF-FM", "CBF-FM", "CHIN", "CKSB", "CKSB", "CKSB-FM"])
        # In the data: Radio One and Première on their AM stations' relays, CBC Music and ICI Musique on the others.
        name = {r["id"]: r["name"] for r in db.read("ca", "stations", REPO)}
        of = {r["callsign"]: name[r["station"]] for r in db.read("ca", "fm", REPO) if not r["until"]}
        self.assertEqual([of[c] for c in ("CBU-2-FM", "CBU-FM", "CBR-1-FM", "CBR-FM", "CBX-2-FM", "CBX-FM", "CKSB-10-FM", "CKSB-FM")],
                         ["CBU", "CBU-FM", "CBR", "CBR-FM", "CBX", "CBX-FM", "CKSB", "CKSB-FM"])

    def test_untracked(self):
        for url, plain in (("https://a.example/?utm_source=x&utm_medium=y", "https://a.example/"), ("https://a.example/p?id=3&fbclid=abc#top", "https://a.example/p?id=3#top"),
                           ("https://a.example/p?id=3", "https://a.example/p?id=3"), ("", "")):
            self.assertEqual(db.untracked(url), plain)

    def test_a_person_beside_a_company(self):
        for owner, company in (("Jane Doe", ""), ("JOHN S. DOE / South Radio Inc.", "South Radio Inc."), ("Mary Doe dba Doe Broadcasting", "Doe Broadcasting"), ("Doe Media/John Doe", "Doe Media"),
                               ("John Doe, President - Doe Broadcasting Co.", "Doe Broadcasting Co."), ("Doe Radio, Inc. John Doe, President", "Doe Radio, Inc."), ("Tom S. Doe, Inc.", "Tom S. Doe, Inc."),
                               ("Clinton/Sampson Radio, Inc.", "Clinton/Sampson Radio, Inc."), ("Hoosier AM/FM LLC", "Hoosier AM/FM LLC"), ("Assoc. Jesus, Maria e Jose", "Assoc. Jesus, Maria e Jose")):
            self.assertEqual(db.without_person(owner), company)

    def test_split(self):
        """Only country.yaml says what lies in parts, and --sort follows it both ways."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path, env = os.path.join(root, "data", "us", "country.yaml"), {**os.environ, "FMBASSY_ROOT": root}
            with open(path, encoding="utf-8") as f:
                text = f.read()
            before = db.read("us", "fm", root)
            for split, parts in (("split: fm stations\n", True), ("", False)):
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text + split)
                self.assertEqual(run_check(root)[0], 1)
                subprocess.run([sys.executable, os.path.join(REPO, "tools", "check.py"), "--sort", "us"], env=env, capture_output=True, check=True)
                self.assertEqual([os.path.basename(p) == "fm.csv" for p in db.files("us", "fm", root)][0], not parts)
                self.assertEqual(sorted(map(str, before)), sorted(map(str, db.read("us", "fm", root))))

    def test_country_levels(self):
        """An importer that says `none` of a system with rows means `some`; keys it does not know stay."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            path = os.path.join(root, "data", "gb", "country.yaml")
            with open(path, "a", encoding="utf-8") as f:
                f.write("split: links\n")
            db.write_country("gb", dict(db.read_flat(path), fm_level="none", fm_as_of="", fm_basis="", split=""), root)
            now = db.read_flat(path)
            self.assertEqual((now["fm_level"], now.get("fm_basis"), now["split"]), ("some", None, "links"))

    def test_control_characters(self):
        rep = check.Report()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "tools", "importers"))
            with open(os.path.join(root, "tools", "importers", "a.py"), "wb") as f:
                f.write(b"import re" + bytes([13, 10, 9]) + b"x = 'FM" + bytes([8]) + b"'" + bytes([10]))
            check.check_control_characters(rep, root)
        self.assertEqual(["tools/importers/a.py:2: control character 0x08"], rep.errors)

    def test_private_strings(self):
        rep = check.Report()
        drive, home = "D" + ":/work/x", "/ho" + "me/somebody/x"
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, "docs"))
            with open(os.path.join(root, "docs", "a.md"), "w", encoding="utf-8", newline="\n") as f:
                f.write(f"see https://example.org/home/page and http://x.org\nin {drive}\nin {home}\nthe Zebra app, zebras are fine\nhttps://github.com/zebra/FMbassy/releases\nhttps://zebra.github.io/FMbassy/\nhttps://zebra.github.io/other\n")
            check.check_private(rep, root, ["zebra"])
        self.assertEqual(rep.errors, ["docs/a.md:2: a path of a computer", "docs/a.md:3: a path of a computer", "docs/a.md:4: a private word", "docs/a.md:7: a private word"])

    def test_labels(self):
        for a, b, same in (("LGR", "LondonGreekRadio", True), ("Naion 80s", "Nation 80s", True), ("Radio Pembs", "Radio Pembrokeshire", True), ("IW Radio", "Isle of Wight Ra", True),
                           ("BRMB", "Hope FM", False), ("Absolute Radio", "Radio X 90s", False), ("WCR FM", "Juice Radio", False)):
            with self.subTest(a):
                self.assertEqual(db.alike(a, b), same)
                self.assertEqual(db.alike(b, a), same)
        self.assertEqual(sorted(map(len, db.groups(["WCR", "Juice Radio", "WCR FM"]))), [1, 2])
        data = {"stations": [{"id": "gb-1", "name": "Hope FM", "name_latin": ""}], "names": [], "fm": [],
                "dab": [{"station": "gb-1", "sid": "C580", "label": x, "_at": x} for x in ("Hope FM", "BRMB")]}
        rep = check.Report()
        check.check_labels(data, rep)
        self.assertEqual([w.split(":")[0] for w in rep.warnings], ["BRMB"])

    def test_schemas_and_tables(self):
        for name in db.KINDS + ("logos",):
            s = db.schema(name)
            self.assertEqual(list(s["properties"]), s["x-columns"])
            self.assertLessEqual(set(s["required"]) | set(s["x-sort"]), set(s["x-columns"]))
        rep = check.Report()
        check.check_tables(rep)
        self.assertEqual(rep.errors, [])


class AbroadTest(unittest.TestCase):
    def test_foreign_stations_in_a_list(self):
        """Riau's list had what is heard from Singapore, Russia's a station of Edmonton."""
        def st(i, name):
            return dict(id=i, name=name, name_latin="", src="wp", _at=i)

        def fm(i, khz, src="wp", **more):
            return dict(station=i, freq_khz=khz, src=src, region="", lat="", lon="", callsign="", _at=i) | more
        here = {"stations": [st("id-1", "Gold 905"), st("id-2", "Radio Batam"), st("id-3", "Gold 905"), st("id-4", "Reg")], "am": [],
                "fm": [fm("id-1", "90500", region="ID-KR"), fm("id-2", "95000", region="ID-KR"), fm("id-3", "90500", lat="-7.25", lon="112.75"), fm("id-4", "91000", src="reg")]}
        there = {"stations": [st("sg-1", "GOLD 905"), st("sg-2", "Class 95"), st("sg-4", "Reg")], "am": [], "fm": [fm("sg-1", "90500", src="reg"), fm("sg-2", "95000", src="reg"), fm("sg-4", "91000", src="reg")]}
        far = {"stations": [st("ru-1", "CKER-FM"), st("ru-2", "WAVE")], "am": [], "fm": [fm("ru-1", "101700"), fm("ru-2", "101900", lat="10.00", lon="10.00")]}
        rep = check.Report()
        check.check_abroad(rep, {"id": here, "sg": there, "ru": far}, {"wp": {"url": "https://id.wikipedia.org/wiki/X"}, "reg": {"url": "https://reg.example/"}})
        self.assertEqual(sorted(w.split(":")[0] for w in rep.warnings), ["id-1", "ru-1", "ru-2"])


class ImporterTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        shutil.copytree(FIXTURE, self.root, dirs_exist_ok=True)
        self.was, db.ROOT = db.ROOT, self.root

    def tearDown(self):
        db.ROOT = self.was
        shutil.rmtree(self.root)

    def table(self, stations):
        t = common.Table("de", "x-test", "de")
        t.seen = "2027-01-01"
        for key, name, facility, khz in stations:
            t.station(key, name)
            t.bearer("fm", key, facility=facility, freq_khz=khz, lat="50.00", lon="8.00", site_kind="tx")
        t.save()
        return {s["name"]: s for s in db.read("de", "stations")}

    def test_ids_names_and_closures(self):
        first = self.table([("a", "Welle A", "F1", 90100), ("b", "Welle B", "F2", 90300)])
        self.assertEqual(first["Lokalfunk A"]["until"], "2027-01-01")  # no longer in its source
        again = self.table([("x", "Neue Welle", "F1", 90100), ("b", "Welle B", "F2", 90300)])
        self.assertEqual(again["Neue Welle"]["id"], first["Welle A"]["id"])  # renamed: same licence, same id
        self.assertEqual([(r["kind"], r["name"], r["until"]) for r in db.read("de", "names") if r["station"] == again["Neue Welle"]["id"]], [("former", "Welle A", "2027-01-01")])
        self.assertEqual(again["Welle B"]["id"], first["Welle B"]["id"])

    def test_a_corrected_row_is_left_alone(self):
        self.table([("a", "Welle A", "F1", 90100)])
        rows = db.read("de", "stations")
        for r in rows:
            if r["name"] == "Welle A":
                r.update(name="Welle Anders", src="person")
        db.write("de", "stations", rows)
        after = self.table([("a", "Welle A", "F1", 90100)])
        self.assertIn("Welle Anders", after)
        self.assertNotIn("Welle A", after)

    def test_the_regulators_number_goes_before_the_name(self):
        first = self.table([("a", "Welle A", "F1", 90100), ("b", "Welle B", "F2", 90300)])
        swapped = self.table([("a", "Welle B", "F1", 90100), ("b", "Welle A", "F2", 90300)])
        self.assertEqual([swapped["Welle B"]["id"], swapped["Welle A"]["id"]], [first["Welle A"]["id"], first["Welle B"]["id"]])

    def test_the_other_importers_save_the_same_way(self):
        """euwest_lib and apac_common: a rename keeps the id, a person's row stays, what is gone is closed, an unchanged row keeps its date."""
        import apac_common
        import euwest_lib

        def europe(stations):
            b = euwest_lib.Build("de", "de")
            for name, pi, khz in stations:
                b.fm(b.station(name, "x-test", 3, "2027-01-01"), pi, khz, "x-test", 3, "2027-01-01")
            b.write({"code": "DE"})

        def asia(stations):
            c = apac_common.Country("de", "x-test", "2027-01-01", "3")
            for name, pi, khz in stations:
                c.add("fm", c.station(name, name, "de", first=f"fm{khz}"), pi=pi, freq_khz=str(khz), ecc="E0")
            c.save()
        for build in (europe, asia):
            with self.subTest(build.__name__):
                build([("Radio Welle Nord", "D111", 90100), ("Radio Sund", "D112", 90300)])
                first = {s["name"]: s for s in db.read("de", "stations")}
                self.assertEqual(first["Lokalfunk A"]["until"], "2027-01-01")
                rows = db.read("de", "stations")
                for r in rows:
                    if r["name"] == "Radio Sund":
                        r.update(name="Radio Sund Mitte", src="person")
                db.write("de", "stations", rows)
                build([("Welle Nord", "D111", 90100), ("Radio Sund", "D112", 90300)])
                again = {s["id"]: s for s in db.read("de", "stations")}
                self.assertEqual([again[first[n]["id"]]["name"] for n in ("Radio Welle Nord", "Radio Sund")], ["Welle Nord", "Radio Sund Mitte"])
                self.assertIn("Radio Welle Nord", db.other_names("de")[first["Radio Welle Nord"]["id"]])
                # A place that another source told of the transmitter stays when the importer runs again, as one row.
                rows = db.read("de", "fm")
                for r in rows:
                    if r["pi"] == "D111":
                        r.update(lat="52.10", lon="9.20", site_kind="town", origin={"lat": [("x-place", "2", "2027-01-01", "")]})
                db.write("de", "fm", rows)
                build([("Welle Nord", "D111", 90100), ("Radio Sund", "D112", 90300)])
                self.assertEqual([(r["lat"], r["site_kind"], r["until"]) for r in db.read("de", "fm") if r["pi"] == "D111"], [("52.10", "town", "")])
                self.assertEqual([o["src"] for o in db.read("de", "origins") if o["field"] == "lat"], ["x-place"])
                build([("Welle Nord", "D111", 90100)])
                last = {s["id"]: s for s in db.read("de", "stations")}
                self.assertLessEqual(set(again), set(last))
                self.assertEqual([r["until"] for r in db.read("de", "fm") if r["pi"] == "D112"], ["2027-01-01"])
                shutil.rmtree(self.root)
                shutil.copytree(FIXTURE, self.root)

    def test_helpers(self):
        self.assertAlmostEqual(common.dms("012E50 25"), 12.8403, 4)
        self.assertAlmostEqual(common.dms("14W56'04\""), -14.9344, 4)
        self.assertIsNone(common.dms("x"))
        self.assertEqual([common.kw(v) for v in (50, 0.25, 0.00005, 8.697411, None)], ["50", "0.25", "0.00005", "8.697", ""])
        self.assertEqual(common.title("BRÜCK AN DER MUR"), "Brück An Der Mur")

    def test_names_of_the_tables(self):
        self.assertEqual(europe.at_pis("A4v3FF"), ["A3FF", "A4FF"])
        self.assertEqual(europe.at_pis("A203"), ["A203"])
        self.assertEqual(europe.pl_name("Radio FAMA 90,6 FM", "x"), ("Radio Fama", None))
        self.assertEqual(europe.pl_name("Radio 90 FM", "x"), ("Radio 90 FM", None))
        self.assertEqual(europe.pl_name("ESKA Łódź", "x"), ("ESKA Łódź", "Radio ESKA"))
        self.assertEqual(europe.cz_name("ČRo 5", "2608"), "Český rozhlas Plzeň")


class LostSiteTest(unittest.TestCase):
    def test_a_domain_that_changed_hands_is_nobodys_website(self):
        import na_names
        for title in ("RadioExample.com is for sale - Premium Domain | DomainMarket.com", "SLOT777: Situs Slot Gacor", "Account Suspended", "Coming Soon", "Index of /", "Best Sportsbooks Canada"):
            self.assertTrue(na_names.lost({"title": title}), title)
        for title in ("1230 The Gambler - Home for Sports Betting", "91.7 KXYZ - New website coming soon", "Example Radio | 98.7", "The Lottery Show 98.7"):
            self.assertFalse(na_names.lost({"title": title, "description": "Win casino tickets"}), title)
        row = dict(khz={101900}, own={101900}, call="WXYZ", places=set(), states={"US-FL"})
        site = {"title": "Vida 101.9 WXYZ is for sale | DomainMarket.com", "url": "https://vida1019.com/", "asked": "http://vida1019.com"}
        box = {"branding": "Vida 101.9 FM", "website": "http://www.vida1019.com/"}
        found = na_names.facts_of("us-00001", row, box, [], site, set(), set())
        self.assertEqual(set(found), {"1"})
        self.assertNotIn("website", found["1"])


class BlockedTest(unittest.TestCase):
    def test_table_and_page(self):
        rows = db.table("blocked")
        self.assertEqual(blocked.problems(rows), [])
        with open(blocked.PAGE, encoding="utf-8") as f:
            self.assertEqual(f.read(), blocked.page(rows), "run python tools/blocked.py")

    def test_an_importer_stops_with_the_reason(self):
        with self.assertRaisesRegex(SystemExit, "fmlist may not be used .*forbidden"):
            db.refuse_blocked(["x-test", "fmlist"])
        with self.assertRaisesRegex(SystemExit, "fmlist"):
            db.save("zz", {"stations": [{"id": "zz-00001", "name": "X", "src": "fmlist"}]}, {"fmlist"}, "2026-12-28")

    def test_origins(self):
        """A field with a source of its own: its line follows the row, goes with it or with the value, and a pack without that source leaves only the field empty."""
        def fm(**more):
            return {**dict(station="fr-00003", pi="F999", ecc="E1", freq_khz="98000", facility="77", conf="3", src="x-test", seen="2026-12-28"), **more}

        def keys(root):
            return [(o["key"], o["field"], o["src"]) for o in db.read("fr", "origins", root)]
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            with open(os.path.join(root, "data", "_sources", "x-test.yaml"), encoding="utf-8") as f:
                text = f.read()
            with open(os.path.join(root, "data", "_sources", "x-none.yaml"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("licence: CC0-1.0", "licence: none-stated").replace("id: x-test", "id: x-none"))
            rest = db.read("fr", "fm", root)
            told = {"pi": [("x-none", "2", "2026-12-28", "https://example.org/a")], "ecc": [("x-none", "2", "2026-12-28", "")]}
            db.write("fr", "fm", rest + [fm(origin=told)], root=root)
            self.assertEqual(keys(root), [("98000 77", "pi", "x-none")])
            self.assertEqual(run_check(root)[0], 0, run_check(root)[1])
            out = os.path.join(root, "b")
            subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "build.py"), "--out", out, "--date", "2026-12-28", "--no-json"],
                           env={**os.environ, "FMBASSY_ROOT": root}, capture_output=True, check=True)
            for name, pi in (("fmbassy-world.sqlite", "F999"), ("fmbassy-open.sqlite", None)):
                con = sqlite3.connect(os.path.join(out, name))
                self.assertEqual(con.execute("SELECT code, freq_khz FROM bearer WHERE facility='77'").fetchall(), [(pi, 98000)])
                self.assertEqual(con.execute("SELECT count(*) FROM origin").fetchone()[0], 1 if pi else 0)
                self.assertEqual(con.execute("SELECT count(*) FROM source WHERE id='x-none'").fetchone()[0], 1 if pi else 0)
                con.close()
            db.write("fr", "fm", rest + [fm(freq_khz="98100")], root=root)  # moved to another frequency
            self.assertEqual(keys(root), [("98100 77", "pi", "x-none")])
            path = os.path.join(root, "data", "fr", "fm.csv")
            with open(path, encoding="utf-8") as f:
                moved = f.read().replace(",98100,", ",98200,")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(moved)
            self.assertIn("its key changed", run_check(root)[1])  # by hand, past stationdb.write
            db.write("fr", "origins", [dict(o, key="98200 77") for o in db.read("fr", "origins", root)], root=root)
            db.write("fr", "fm", rest + [fm(freq_khz="98200", pi="F998")], root=root)  # another code: the line was about the old one
            self.assertEqual(keys(root), [])
            db.write("fr", "fm", rest + [fm(origin=told)], root=root)
            db.write("fr", "fm", rest, root=root)
            self.assertEqual(keys(root), [])

    def test_licence_groups_in_the_packs(self):
        """none-stated, non-commercial and terms-forbid: in the full pack with their words, not in the CC BY one, and each can be left out."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            with open(os.path.join(root, "data", "_sources", "x-test.yaml"), encoding="utf-8") as f:
                text = f.read()
            for i, licence in (("x-none", "none-stated"), ("x-nc", "non-commercial"), ("x-tf", "terms-forbid")):
                with open(os.path.join(root, "data", "_sources", i + ".yaml"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text.replace("licence: CC0-1.0", "licence: " + licence).replace("id: x-test", "id: " + i) + "terms: usage commercial exclu\n")
            path = os.path.join(root, "data", "fr", "fm.csv")
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines(True)
            lines = [l.replace("x-test", "x-none") if l.startswith("fr-00003") else l.replace("x-test", "x-nc") if l.startswith("fr-00004") else l.replace("x-test", "x-tf") if l.startswith("fr-00001") else l for l in lines]
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("".join(lines))

            def packs(*more):
                out = os.path.join(root, "b")
                shutil.rmtree(out, ignore_errors=True)
                subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "build.py"), "--out", out, "--date", "2026-12-28", "--no-json", *more],
                               env={**os.environ, "FMBASSY_ROOT": root}, capture_output=True, check=True)
                found = {}
                for name in sorted(os.listdir(out)):
                    if name.endswith(".sqlite") and name.startswith(("fmbassy-world", "fmbassy-open")) and "nologo" not in name and "128px" not in name:
                        con = sqlite3.connect(os.path.join(out, name))
                        credit = con.execute("SELECT value FROM meta WHERE key='attribution'").fetchone()[0]
                        found[name[8:-7]] = ({r[0] for r in con.execute("SELECT DISTINCT source FROM bearer")} & {"x-none", "x-nc", "x-tf"}, "usage commercial exclu" in credit)
                        con.close()
                return found
            self.assertEqual(packs(), {"world": ({"x-none", "x-nc", "x-tf"}, True), "open": (set(), False)})
            self.assertEqual(packs("--without-licence", "non-commercial"), {"world-without-non-commercial": ({"x-none", "x-tf"}, False)})
            self.assertEqual(packs("--without-licence", "non-commercial,terms-forbid"), {"world-without-non-commercial-terms-forbid": ({"x-none"}, False)})
            self.assertEqual([db.use_of({"licence": x}) for x in ("CC-BY-4.0", "terms-forbid")], ["open", "terms-forbid"])


class PoliteTest(unittest.TestCase):
    def test_only_rules_for_us_and_for_everybody_count(self):
        page = "https://example.org/a/b"
        for text, free in (("", True), ("User-agent: *\nDisallow:", True), ("User-agent: *\nDisallow: /a/", False), ("User-agent: OtherBot\nDisallow: /", True),
                           ("User-agent: FMbassy\nDisallow: /a", False), ("User-agent: AhrefsBot\nDisallow: /", True),
                           ("<html>User-agent: *\nDisallow: /</html>", True)):
            self.assertEqual(not polite.excluded(polite.rules(text), page), free, text)

    def test_a_closed_host_is_never_asked(self):
        def get(url):
            raise AssertionError("asked " + url)
        self.assertIn("no_program", polite.why_not("https://www.ofcom.org.uk/x", get))
        self.assertTrue(polite.closed("https://kbmr.iheart.com/"))  # its owner's terms: closed_hosts.csv counts too
        self.assertFalse(polite.closed("https://notofcom.org.uk/"))

    def test_no_robots_file(self):
        def get(url):
            raise urllib.error.HTTPError(url, 403 if "none" in url else 503, "", {}, None)
        self.assertEqual("", polite.why_not("https://none.example/", get, 0))  # RFC 9309: there is none
        self.assertIn("503", polite.why_not("https://broken.example/", get, 0))


class RefreshTest(unittest.TestCase):
    JOB = {"job": "xx", "countries": "xx", "sources": "xx-*", "run": "lt_rrt.py", "days": "90", "how": "program", "files": "https://example.org/a.csv w/a.csv", "note": ""}

    def test_the_table(self):
        self.assertEqual(refresh.problems(refresh.jobs(), db.sources(db.REPO)), [])

    def test_problems(self):
        said = " ".join(refresh.problems([dict(self.JOB, how="magic", run="nothing.py", files="")], {"yy-list": {}}))
        for word in ("magic", "no source xx-*", "nothing.py"):
            self.assertIn(word, said)
        self.assertEqual(refresh.without_job([self.JOB], {"yy-list": {}, "xx-list": {}}), ["yy-list"])

    def test_due(self):
        every = {"xx-a": {"fetched": "2026-10-01"}, "xx-b": {"fetched": "2026-12-01"}}
        self.assertEqual(refresh.due(self.JOB, every, datetime.date(2026, 12, 28)), ("2026-10-01", 2))
        self.assertEqual(refresh.due(self.JOB, every, datetime.date(2027, 1, 1))[1], -2)

    def test_fetch(self):
        with tempfile.TemporaryDirectory() as folder:
            def load(data, may=True):
                return refresh.fetch(self.JOB, lambda url: data, lambda url: "" if may else "no", folder)
            self.assertTrue(load(b"a,b" * 100))
            self.assertFalse(load(b"a,b" * 100))
            self.assertTrue(load(b"a,c" * 100))
            for data, may in ((b"<!DOCTYPE html><p>no", True), (b"a,b", True), (b"a,d" * 100, False)):
                with self.assertRaises(refresh.Refused):
                    load(data, may)
            with open(os.path.join(folder, "w", "a.csv"), "rb") as f:
                self.assertEqual(f.read(), b"a,c" * 100)


class LinkTest(unittest.TestCase):
    def test_marks_after_three_failures_and_clears(self):
        known = {"etag": "x"}
        dead = [check_links.judge(known, False, day) for day in ("2027-01-01", "2027-02-01", "2027-03-01")]
        self.assertEqual(dead, ["", "", "2027-03-01"])
        self.assertIsNone(check_links.judge(known, None, "2027-04-01"))  # not to be judged (robots.txt, 403): nothing changes
        self.assertEqual((known["fails"], known["checked"]), (3, "2027-03-01"))
        self.assertEqual(check_links.judge(known, True, "2027-05-01"), "")
        self.assertEqual(known, {"etag": "x", "fails": 0, "checked": "2027-05-01"})


class SeenTest(unittest.TestCase):
    def test_an_unchanged_row_keeps_its_date(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
            rows = [dict(r, seen="2027-05-01") for r in db.read("us", "fm", root)]
            rows[0]["site"] = "Elsewhere"
            db.write("us", "fm", rows, root=root)
            self.assertEqual(sorted((r["site"], r["seen"]) for r in db.read("us", "fm", root)),
                             [("Elsewhere", "2027-05-01"), ("Fresno", "2026-12-01"), ("Los Angeles", "2026-12-01"), ("Miami", "2026-12-01"), ("Naples", "2026-12-01"), ("Oxnard", "2026-12-01")])


class TurnedTest(unittest.TestCase):
    def test_an_id_given_to_another_station(self):
        before = {"a": ("Radio One", {1, 2}), "b": ("Radio Two", {3}), "c": ("Radio Three", {4})}
        after = {"a": ("Kiss", {5}), "b": ("Kiss", {3, 6}), "c": ("Radio Three", {7}), "d": ("New", {8})}
        self.assertEqual(refresh.turned(before, after), [("a", "Radio One", "Kiss")])


class FmTotalTest(unittest.TestCase):
    """The FM total of a country (country.yaml) and the percentage made of it."""

    ROWS = {"stations": [dict(id="xx-1", until=""), dict(id="xx-2", until=""), dict(id="xx-3", until="2026-01-01")],
            "fm": [dict(station="xx-1", freq_khz="90000", conf="3", until=""), dict(station="xx-1", freq_khz="91000", conf="2", until=""), dict(station="xx-1", freq_khz="", conf="3", until=""),
                   dict(station="xx-2", freq_khz="92000", conf="1", until=""), dict(station="xx-2", freq_khz="93000", conf="3", until="2026-01-01"), dict(station="xx-3", freq_khz="94000", conf="3", until="")]}

    def share(self, total, unit):
        lines = dict(fm_total=total, fm_total_unit=unit, fm_total_year="2026", fm_total_kind="official", fm_total_source="https://example.org/")
        with unittest.mock.patch.object(db, "total_of", lambda cc: lines if total else {}), unittest.mock.patch.object(db, "read", lambda cc, kind: self.ROWS[kind]):
            return db.fm_share("xx")

    def test_counted_in_the_unit_of_the_total(self):
        self.assertEqual((self.share("3", "transmitters")["have"], self.share("3", "transmitters")["percent"]), (2, 66.6))     # rounded down; closed rows and confidence 1 do not count
        self.assertEqual((self.share("1", "stations")["have"], self.share("1", "stations")["percent"]), (1, 100.0))
        self.assertIsNone(self.share("", "stations"))

    def test_the_word_follows_from_the_percentage(self):
        self.assertEqual([db.level_of(p, "most") for p in (100, 95, 94.9, 80, 79.9, 50, 49.9)], ["complete", "complete", "most", "most", "major", "major", "some"])
        self.assertEqual([db.level_of(100, "complete", u) for u in (True, False)], ["complete", "most"])  # relays may be missing
        self.assertEqual((db.level_of(10, "national"), db.level_of(60, "national")), ("national", "major"))

    def test_frequency_with_three_decimals(self):
        import world2_lib
        for text, want in (("104,100 MHz", [("fm", 104100)]), ("97,200MHZ", [("fm", 97200)]), ("98,2 MHz", [("fm", 98200)]), ("1,008 kHz", [("am", 1008)]), ("100,000 W", [])):
            self.assertEqual(world2_lib.freqs(text), want, text)


if __name__ == "__main__":
    unittest.main()
