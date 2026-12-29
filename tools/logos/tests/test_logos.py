"""python -I -m unittest cannot see this folder: run  python -I tools/logos/tests/test_logos.py"""
import base64
import io
import os
import sys
import tempfile
import unittest
import unittest.mock

os.environ["FMBASSY_LOGO_CACHE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin  # noqa: E402

import collect  # noqa: E402
import net  # noqa: E402
import pictures  # noqa: E402
import public  # noqa: E402
import publish  # noqa: E402
import refresh  # noqa: E402
import sharper  # noqa: E402
import text  # noqa: E402
import websites  # noqa: E402
import wikimedia  # noqa: E402


def logo(colour=(200, 0, 0, 255), shape="disc", size=300, margin=30, ground=(0, 0, 0, 0)):
    im = Image.new("RGBA", (size, size), ground)
    d = ImageDraw.Draw(im)
    box = (margin, margin, size - margin, size - margin)
    if shape == "disc":
        d.ellipse(box, fill=colour)
        d.rectangle((size * .4, size * .3, size * .6, size * .55), fill=(255, 255, 255, 255))
    else:
        for i in range(4):
            d.rectangle((margin, margin + i * size // 5, size - margin - i * 40, margin + i * size // 5 + size // 9), fill=colour)
    return im


def png(im, **kw):
    b = io.BytesIO()
    im.save(b, "PNG", **kw)
    return b.getvalue()


class Names(unittest.TestCase):
    def test_agree(self):
        for a, b in (("Radio 2", "BBC Radio 2"), ("ANTENNE BAYERN", "Antenne Bayern - Live"), ("Ö3", "Hitradio Ö3"), ("Cadena SER", "SER"), ("NRJ", "nrj")):
            self.assertTrue(text.agree(a, b), (a, b))
        for a, b in (("Radio 2", "Radio 3"), ("BBC Radio 1", "BBC Radio 1Xtra Radio 2"), ("Radio Nova", "Radio Nostalgie"), ("Radio", "Radio Uno"), ("NDR 1", "NDR 2"),
                     ("hr1", "hr3"), ("Radio 1", "Radio 10")):
            self.assertFalse(text.agree(a, b), (a, b))

    def test_pi(self):
        self.assertEqual("1000", text.pi_of_call("KAAA"))
        self.assertEqual("54A8", text.pi_of_call("WAAA"))
        self.assertIsNone(text.pi_of_call("KOA"))

    def test_old_files(self):
        for f in ("KABC old logo.png", "Radio X logo 1998-2004.svg", "Former WXYZ logo.png", "BBC Radio 5 Live logo 1994.gif", "BBC 6 Music launch logo.svg"):
            self.assertTrue(wikimedia.OLD.search(f), f)
        self.assertFalse(wikimedia.OLD.search("BBC Radio 2 2022.svg"))

    def test_dump(self):
        dump = (b"INSERT INTO `page_props` VALUES (12,'page_image','KQED_logo.svg',NULL),(12,'wikibase_item','Q1',NULL),(13,'page_image_free',"
                b"'It\\'s_x.png',NULL),(13,'wikibase_item','Q2',NULL),(14,'wikibase_item','Q3',NULL),(15,'page_image','A.png',NULL);")
        self.assertEqual({"Q1": ["KQED logo.svg", ""], "Q2": ["", "It's x.png"]}, wikimedia.props(io.BytesIO(dump), {"Q1", "Q2", "Q3"}))

    def test_wikimedia_address(self):
        self.assertEqual("https://upload.wikimedia.org/wikipedia/commons/thumb/a/a9/Example.jpg/500px-Example.jpg", wikimedia.address("Example.jpg", "commons", 500))
        self.assertTrue(wikimedia.is_logo("KQED radio.svg"))
        self.assertFalse(wikimedia.is_logo("KQED studio.png") or wikimedia.is_logo("DSC 001.jpg"))


class Pages(unittest.TestCase):
    def test_icons(self):
        f = websites.facts('<title>Power 106 - Home</title><link rel="apple-touch-icon" sizes="180x180" href="/i.png"><link rel=icon href="a.svg">'
                           '<link rel="icon" sizes="32x32" href="f.png"><p>KPWR 105.9 FM</p>', "https://e.com/x/")
        self.assertEqual({"https://e.com/i.png", "https://e.com/x/a.svg"}, {u for u, _ in f["icons"]})
        self.assertEqual((["KPWR"], ["105.9"]), (f["calls"], f["mhz"]))

    def test_directories(self):
        for h in ("facebook.com", "kfi.iheart.com", "tunein.com", "my.site123.me"):
            self.assertTrue(websites.shared(h), h)
        for h in ("bayern1.de", "radiox.com", "npr.org"):
            self.assertFalse(websites.shared(h), h)


class Network(unittest.TestCase):
    def test_no_private_address(self):
        for u in ("http://127.0.0.1/a.png", "http://192.168.1.1/", "http://localhost/x", "file:///x", "http://example.org:22/"):
            self.assertEqual(-1, net.get(u).status, u)


class Pictures(unittest.TestCase):
    def test_svg_is_cleaned(self):
        s = pictures.clean_svg(b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="9" height="9" onload="x()">'
                               b'<script>alert(1)</script><image xlink:href="https://e.com/a.png"/><rect width="9" height="9" onclick="x()" '
                               b'fill="url(http://e.com/#a)"/><g style="fill:red"><path d="M0 0h9"/></g></svg>').decode()
        for bad in ("script", "alert", "onload", "onclick", "http://e.com", "https://e.com"):
            self.assertNotIn(bad, s)
        self.assertIn('viewBox="0 0 9 9"', s)
        for bad in (b'<svg xmlns="http://www.w3.org/2000/svg"><text>KPBS</text></svg>',
                    b'<svg xmlns="http://www.w3.org/2000/svg"><style>@import "http://e.com/a.css";</style><path d="M0 0"/></svg>',
                    b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg"><g/></svg>',
                    b'<!DOCTYPE s [<!ENTITY a "aa"><!ENTITY b "&a;&a;">]><svg xmlns="http://www.w3.org/2000/svg"><g/></svg>'):
            with self.assertRaises(pictures.Refused, msg=bad):
                pictures.clean_svg(bad)

    def test_not_pictures(self):
        for bad in (b"<html>no</html>", b"", b"\x89PNG\r\n\x1a\n" + b"0" * 50, b"%!PS-Adobe"):
            with self.assertRaises(pictures.Refused):
                pictures.decode(bad)
        with self.assertRaises(pictures.Refused):
            pictures.decode(png(Image.new("1", (9000, 10))))

    def test_square(self):
        wide = Image.new("RGBA", (100, 40), (9, 9, 9, 255))
        out = pictures.square(wide)
        self.assertEqual((100, 100), out.size)  # never enlarged
        self.assertEqual((0, 30, 100, 70), out.getbbox())  # whole
        self.assertEqual((0, 0, pictures.PACK, pictures.PACK), pictures.square(Image.new("RGBA", (900, 900), (9, 9, 9, 255))).getbbox())

    def test_background(self):
        self.assertEqual(("light", "#FFFFFF"), pictures.background(logo((0, 0, 0, 255)))[:2])
        self.assertEqual("dark", pictures.background(logo((255, 255, 255, 255), "bars"))[0])
        self.assertEqual("any", pictures.background(logo((220, 30, 30, 255)))[0])
        self.assertEqual(("any", "#0A141E", True), pictures.background(logo(ground=(10, 20, 30, 255))))

    def test_faults(self):
        self.assertEqual("empty", pictures.faults(Image.new("RGBA", (200, 200))))
        self.assertEqual("one colour", pictures.faults(Image.new("RGBA", (200, 200), (5, 5, 5, 255))))
        self.assertEqual("", pictures.faults(logo()))
        self.assertEqual("photo", pictures.faults(Image.effect_noise((200, 200), 90).convert("RGBA")))

    def test_hash(self):
        a, margins, small, other = logo(), logo(size=400, margin=80), logo(size=130, margin=13), logo(shape="bars")
        self.assertLessEqual(pictures.distance(pictures.phash(a), pictures.phash(small)), 6)
        self.assertGreater(pictures.distance(pictures.phash(a), pictures.phash(other)), 14)
        self.assertLessEqual(pictures.distance(pictures.phash(a), pictures.phash(margins)), 10)

    def test_same_master(self):
        a = pictures.master(png(logo()))
        b = pictures.master(png(logo(), optimize=True))
        self.assertEqual(pictures.name_of(a[0]), pictures.name_of(b[0]))


class Refresh(unittest.TestCase):
    def row(self, im, **kw):
        raw = pictures.master(png(im))[0]
        return dict(dict(hash=pictures.name_of(raw), station="gb-00000", etag="x", fetched="2026-11-01", checked="2026-11-01", note="", pin=""), **kw)

    def go(self, old, new, **kw):
        r = self.row(old, **kw)
        return r, refresh.take(r, png(new), "2026-12-28", "y", lambda h: pictures.square(old), kw.get("blocked", set()))

    def test_answers(self):
        r = self.row(logo())
        self.assertEqual("same", refresh.answer(r, net.Answer(304), False, "2026-12-28")[0])
        self.assertEqual("2026-12-28", r["checked"])
        self.assertEqual("gone", refresh.answer(r, net.Answer(404), False, "2026-12-29")[0])
        self.assertEqual("origin gone since 2026-12-29", r["note"])
        refresh.answer(r, net.Answer(404), True, "2027-01-29")
        self.assertEqual("origin gone since 2026-12-29", r["note"])  # the first date stays, once
        self.assertEqual("same", refresh.answer(r, net.Answer(304), True, "2027-02-01")[0])
        self.assertEqual("", r["note"])
        for a in (net.Answer(500), net.Answer(0, why="Timeout"), net.Answer(-1, why="robots.txt")):
            self.assertEqual("unsure", refresh.answer(r, a, False, "2027-03-01")[0])
        self.assertEqual("2027-02-01", r["checked"])

    def test_same_bytes(self):
        r, (what, _, _) = self.go(logo(), logo())
        self.assertEqual(("same", "y", "2026-11-01"), (what, r["etag"], r["fetched"]))

    def test_near_is_taken(self):
        r, (what, h, _) = self.go(logo(), logo(size=500, margin=50))
        self.assertEqual(("taken", h, "2026-12-28"), (what, r["hash"], r["fetched"]))

    def test_different_is_asked(self):
        for other in (logo(shape="bars"), logo((0, 40, 220, 255), ground=(250, 220, 0, 255))):
            old = self.row(logo())["hash"]
            r, (what, h, _) = self.go(logo(), other)
            self.assertEqual("ask", what)
            self.assertEqual(old, r["hash"])

    def test_pin_and_block_hold(self):
        r, (what, h, _) = self.go(logo(), logo(size=500, margin=50), pin="1")
        self.assertEqual("pinned", what)
        r = self.row(logo())
        self.assertEqual("refused: blocked", refresh.take(r, png(logo(size=500, margin=50)), "2026-12-28", "", lambda x: None, {h})[0])

    def test_broken_new_picture(self):
        r = self.row(logo())
        self.assertTrue(refresh.take(r, b"<html>", "2026-12-28", "", None, set())[0].startswith("refused"))
        self.assertTrue(refresh.take(r, png(Image.new("RGBA", (300, 300), (1, 1, 1, 255))), "2026-12-28", "", None, set())[0].startswith("refused"))

    def test_decisions(self):
        import store
        rows = [dict(station="gb-00000", hash="a", rank="1", pin="", bg="", plate=""), dict(station="gb-11111", hash="b", rank="1", pin="", bg="", plate="")]
        p = [dict(station=s, old_hash=o, new_hash=n, origin_url="https://e.com", basis="identification", licence="", etag="") for s, o, n in
             (("gb-00000", "a", "c"), ("gb-11111", "b", "d"))]
        store.db()
        out, rest, refused = refresh.decide(rows, p, ["gb-00000"], True, "2026-12-28")
        self.assertEqual(["c", "b"], [r["hash"] for r in out])
        self.assertEqual(1, len(rest))
        out, rest, refused = refresh.decide(rows, rest, ["gb-11111"], False, "2026-12-28")
        self.assertEqual(("b", "d", "gb-11111"), (out[1]["hash"], refused[0]["hash"], refused[0]["station"]))


class Whose(unittest.TestCase):
    """Whose logo the name of a page's picture says it is."""

    def test_names(self):
        def ask(name, file, host, calls=(), khz=0, named=False):
            s = dict(name=name, names=[], calls=list(calls), fm=[("", "", khz)] if khz else [])
            return collect.about(s, "https://x.example/" + file, dict(final="https://%s/" % host), (), named)
        self.assertEqual("ours", ask("Radio 102", "logo_R102_web.png", "radio102.example"))
        self.assertEqual("ours", ask("KXYZ", "1015-header.png", "a.example", ["KXYZ"], 101500))
        self.assertEqual("nobody", ask("Power FM", "logo15.png", "powerfm.example"))
        self.assertEqual("other", ask("Central FM", "_next/image?url=%2Flogo_felipe.png&w=256", "centralfm.example"))
        self.assertEqual("other", ask("The Voice", "rayo-logo-white.svg", "rayo.example"))
        self.assertEqual("other", ask("KSHA", "Text-and-Win.png", "ksha.example", ["KSHA"], named=True))
        self.assertEqual("other", ask("Sola", "nmhh_logo.jpg", "solaradio.example"))

    def test_another_call_sign(self):
        s = dict(calls=["KMMS"], fm=[("", "", 95100)], am=[])
        known = {"KMMS", "WRUL", "WIND"}
        for file, other in (("kmmsam-logo.png", True), ("kmms-logo.png", False), ("WRUL-192.png", True), ("wind-logo.png", False), ("wabc.png", False)):
            self.assertEqual(other, collect.of_another(s, "https://x.example/" + file, known), file)
        self.assertTrue(collect.of_another(s, "https://www.wrul.example/", known))


class Publish(unittest.TestCase):
    def test_a_networks_picture_lies_once(self):
        import publish
        known = {"xx-n": None, "xx-a": "xx-n", "xx-b": "xx-n", "xx-c": "xx-n", "xx-d": None}

        def shown(*rows):
            return [(r["station"], r["hash"]) for r in publish.once([{"station": s, "hash": h} for s, h in rows], known, known)]
        self.assertEqual([("xx-n", "1")], shown(("xx-n", "1"), ("xx-a", "1"), ("xx-b", "1")))
        self.assertEqual([("xx-b", "2"), ("xx-n", "1")], shown(("xx-n", "1"), ("xx-a", "1"), ("xx-b", "2")))
        self.assertEqual([("xx-n", "1")], shown(("xx-a", "1"), ("xx-b", "1")))   # all members agree: it is the network's
        self.assertEqual([("xx-a", "1"), ("xx-b", "2")], shown(("xx-a", "1"), ("xx-b", "2")))
        self.assertEqual([("xx-a", "1")], shown(("xx-a", "1")))                    # one member says nothing about the others
        self.assertEqual([("xx-d", "1")], shown(("xx-d", "1")))


class Larger(unittest.TestCase):
    def test_addresses(self):
        import larger
        self.assertEqual(["https://a.example/wp-content/uploads/2020/cropped-x.png"], larger.addresses("https://a.example/wp-content/uploads/2020/cropped-x-192x192.png"))
        self.assertEqual(["https://static.wixstatic.com/media/a_b~mv2.png"], larger.addresses("https://static.wixstatic.com/media/a_b~mv2.png/v1/fill/w_192,h_192,lg_1/x.png"))
        self.assertEqual(["https://i0.wp.com/a.example/x.png?ssl=1"], larger.addresses("https://i0.wp.com/a.example/x.png?fit=192%2C192&ssl=1"))
        self.assertEqual(["https://a.example/android-chrome-512x512.png"], larger.addresses("https://a.example/android-chrome-192x192.png"))
        self.assertEqual([], larger.addresses("https://a.example/x.png?w=205&s=3b8d"))   # signed
        self.assertEqual([], larger.addresses("https://a.example/apple-touch-icon.png"))


class Alike(unittest.TestCase):
    def draw(self, line, size, ground, ink, pad):
        im = Image.new("RGBA", (size + 2 * pad, size // 2 + 2 * pad), ground)
        d = ImageDraw.Draw(im)
        d.text((pad, pad), "Tidemark", fill=ink, font=ImageFont.load_default(size // 5))
        d.ellipse((pad + size * .7, pad, pad + size * .95, pad + size * .25), outline=ink, width=size // 40)
        d.text((pad, pad + size // 4), line, fill=ink, font=ImageFont.load_default(size // 7))
        return im

    def test_the_same_logo_and_a_sister(self):
        import tempfile
        import alike
        import store
        pics = dict(aa=self.draw("Coast 98.5", 400, (255, 255, 255, 255), (10, 30, 90, 255), 20), bb=self.draw("Coast 98.5", 260, (0, 0, 0, 0), (250, 250, 250, 255), 90),
                    cc=self.draw("Hills 102.7", 400, (255, 255, 255, 255), (10, 30, 90, 255), 20), dd=logo())
        with tempfile.TemporaryDirectory() as d:
            for k, im in pics.items():
                im.save(os.path.join(d, k + ".webp"), lossless=True)
            old, store.path = store.path, lambda *p: os.path.join(d, p[-1])
            try:
                self.assertTrue(alike.same("aa", "bb", False), alike.one(("aa", "bb")))
                self.assertFalse(alike.same("aa", "cc", True), alike.one(("aa", "cc")))
                self.assertFalse(alike.same("aa", "dd", False))
            finally:
                store.path = old


class Terms(unittest.TestCase):
    def test_what_forbids_and_what_does_not(self):
        import webfind
        for t in ("You may not use our logo or any trademark without our written permission.",
                  "The Site and its contents, including text, graphics and logos, are protected. You agree that you will not reproduce, download or display any Property without permission."):
            self.assertTrue(webfind.refusal(t), t)
        for t in ("Logos appearing on this Site that are not owned by Sample Media may not be used without express permission.",
                  "You may not post, distribute, or reproduce in any way any copyrighted material, trademarks or logos without consent of the owner."):
            self.assertEqual("", webfind.refusal(t))


class Robots(unittest.TestCase):
    def ask(self, status, text=b""):
        old, net._once = net._once, lambda url, *a: net.Answer(status, text, url=url)
        site = net.Site()
        try:
            return net._refusal(site, "radio.example", "https://radio.example/logo.png")
        finally:
            net._once = old

    def test_the_rules_for_our_name_and_for_all(self):
        self.assertEqual(self.ask(200, b"User-agent: FMbassy\nDisallow: /\n"), "robots.txt")
        self.assertEqual(self.ask(200, b"User-agent: *\nDisallow: /\n"), "robots.txt")
        self.assertEqual(self.ask(200, b"User-agent: Otherbot\nDisallow: /\n"), "")
        self.assertEqual(self.ask(200, b"User-agent: *\nDisallow: /admin\n"), "")

    def test_a_robots_txt_that_cannot_be_had(self):
        self.assertEqual(self.ask(404), "")
        self.assertEqual(self.ask(403), "")  # storage says so for every file it lacks
        self.assertTrue(self.ask(503))


class Public(unittest.TestCase):
    def test_what_may_be_public(self):
        def ask(basis, origin="https://radio.example/a.png", page="", **k):
            return public.why_not(dict(hash="h", station="s", basis=basis, origin_url=origin, page_url=page), **k)
        self.assertEqual("", ask("identification", "https://i.postimg.cc/a.png"))  # the station's own page shows it
        self.assertEqual("", ask("radio-browser"))
        self.assertEqual("", ask("free", "https://upload.wikimedia.org/a.png"))
        self.assertEqual("", ask("radio-browser", "https://i.postimg.cc/a.png"))
        self.assertTrue(public.remark(dict(basis="radio-browser", origin_url="https://i.postimg.cc/a.png")))
        for no in (ask("pack"), ask("radiodns"), ask("commons"), ask("radio-browser", "https://is1-ssl.mzstatic.com/a.png"), ask("web", page="https://www.radio.net/s/x"),
                   ask("identification", held={("h", "s")}), ask("free", refused={("h", "s")})):
            self.assertTrue(no)

    def test_an_address_loses_its_signature(self):
        self.assertEqual("https://a.example/b.png", publish.address("https://a.example/b.png?Expires=1&Signature=x"))
        self.assertEqual("https://a.example/b.png?v=2", publish.address("https://a.example/b.png?v=2"))

    def test_clean_takes_the_notes_and_leaves_the_picture(self):
        im = Image.new("RGB", (40, 20), "red")
        e = Image.Exif()
        e[0x013B], e[0x0112] = "A Person", 6
        for kind in ("JPEG", "PNG", "WEBP"):
            b = io.BytesIO()
            im.save(b, kind, exif=e.tobytes())
            now = public.clean(b.getvalue())
            self.assertIn(b"A Person", b.getvalue())
            self.assertNotIn(b"A Person", now)
            with Image.open(io.BytesIO(now)) as x, Image.open(b) as y:
                self.assertEqual(y.tobytes(), x.tobytes())
                self.assertEqual(6 if kind == "JPEG" else None, x.getexif().get(0x0112))
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" sodipodi:docname="logo.svg"><!-- A Person --><metadata><a>A Person</a></metadata><path d="M0 0"/></svg>'
        self.assertEqual(b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>', public.clean(svg))

    def test_clean_reaches_gif_photoshop_and_what_is_inside_an_svg(self):
        b = io.BytesIO()
        frames = [Image.new("RGB", (8, 8), c) for c in ("red", "blue")]  # equal frames would become one
        frames[0].save(b, "GIF", save_all=True, append_images=frames[1:], loop=0, comment=b"A Person")
        at = b.getvalue().index(b"!\xff\x0bNETSCAPE")
        gif = b.getvalue()[:at] + b"!\xff\x0bXMP DataXMP\x08A Person\0" + b.getvalue()[at:] + b"A Person"
        now = public.clean(gif)
        self.assertNotIn(b"A Person", now)
        self.assertIn(b"NETSCAPE2.0", now)
        with Image.open(io.BytesIO(now)) as x, Image.open(b) as y:
            self.assertEqual(2, x.n_frames)
            for n in range(2):
                x.seek(n), y.seek(n)
                self.assertEqual(y.convert("RGBA").tobytes(), x.convert("RGBA").tobytes())
        self.assertEqual(now, public.clean(now))
        b = io.BytesIO()
        frames[0].convert("RGB").save(b, "WEBP", lossless=True)
        self.assertEqual(b.getvalue(), public.clean(b.getvalue() + b"PSAI\x08\0\0\0A Person"))
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "A Person")
        b = io.BytesIO()
        frames[0].save(b, "PNG", pnginfo=info)
        svg = b'<svg><title>A Person</title><image href="data:image/png;base64,' + base64.b64encode(b.getvalue()) + b'"/></svg>'
        now = public.clean(svg)
        self.assertNotIn(b"title", now)
        self.assertNotIn(b"A Person", base64.b64decode(now.split(b"base64,")[1].split(b'"')[0]))


class Refusing(unittest.TestCase):
    def test_a_host_of_the_four_lists_is_never_public(self):
        import public
        row = dict(hash="0" * 16, station="xx-1", basis="free", page_url="")
        for u in ("https://assets.planetradio.co.uk/a.png", "https://www.rfm.pt/logo.png", "https://sub.static.rfi.fr/x.svg", "https://www.iheartcountry.co.nz/i.png"):
            self.assertTrue(public.why_not(dict(row, origin_url=u)), u)
        self.assertEqual("", public.why_not(dict(row, origin_url="https://upload.wikimedia.org/wikipedia/commons/a/ab/X.svg")))

    def test_a_directory_is_not_the_station_whatever_the_basis(self):
        import public
        for basis in ("identification", "web", "radio-browser"):
            row = dict(hash="0" * 16, station="xx-1", basis=basis, page_url="https://www.example.org/")
            for u in ("https://cdn.radoxo.com/a.webp", "https://static.mytuner.mobi/a.jpg"):
                self.assertTrue(public.why_not(dict(row, origin_url=u)), (basis, u))
            self.assertEqual("", public.why_not(dict(row, origin_url="https://www.example.org/logo.png")))

    def test_a_portal_is_not_the_station_s_own_site(self):
        import public
        row = dict(hash="0" * 16, station="xx-1", basis="identification", origin_url="https://assets.example.net/a.webp")
        for u in ("https://www.audacy.com/krld", "https://wild949.iheart.com/"):
            self.assertTrue(public.why_not(dict(row, page_url=u)), u)
        self.assertEqual("", public.why_not(dict(row, page_url="https://notaudacy.com/")))


class Doubt(unittest.TestCase):
    """Parts of a page that are no logo."""

    def picture(self, size, draw, ground=(0, 0, 0, 0)):
        im = Image.new("RGBA", size, ground)
        draw(ImageDraw.Draw(im))
        return im

    def ring(self, c):
        def draw(d):
            d.ellipse((10, 10, 290, 290), outline=c, width=20)
            d.line((60, 60, 240, 240), fill=c, width=16)
            d.line((60, 240, 240, 60), fill=c, width=16)
            for x in range(70, 230, 30):
                d.rectangle((x, 130, x + 12, 170), fill=c)
        return self.picture((300, 300), draw)

    def test_buttons_by_name(self):
        import doubt
        for n in ("Listen Live Button 2023.png", "Radio-PS-logo-lytt-til-oss.png", "app-store-badge.svg", "google_play.png", "ecouter-en-direct.png", "play-button.png", "btn_play.png"):
            self.assertTrue(doubt.button("https://x.org/a/" + n), n)
        for n in ("logo.png", "playfm-logo.png", "display.png", "listening-post.png", "power-player.png", "play-fm.png"):
            self.assertFalse(doubt.button("https://x.org/a/" + n), n)
        self.assertFalse(doubt.button("https://x.org/play-live-logo.png", ["Play Live FM"]) or doubt.button("https://x.org/listenlive.png", ["ListenLive"]))

    def test_strip_of_logos(self):
        import doubt
        three = self.picture((600, 100), lambda d: [d.ellipse((x, 5, x + 90, 95), fill=c) for x, c in ((0, "red"), (250, "blue"), (500, "green"))])
        word = self.picture((600, 100), lambda d: [d.rectangle((x, 10, x + 60, 90), fill="navy") for x in range(0, 600, 75)])
        self.assertTrue(doubt.strip(three))
        self.assertFalse(doubt.strip(word))

    def test_white_shape_small(self):
        import doubt
        self.assertTrue(doubt.white(self.ring("white")))
        self.assertFalse(doubt.white(self.ring("red")))
        self.assertTrue(doubt.shape(self.picture((300, 300), lambda d: d.ellipse((10, 10, 290, 290), fill="red"))))
        self.assertFalse(doubt.shape(self.ring("red")))
        self.assertTrue(doubt.small(self.picture((183, 48), lambda d: d.rectangle((0, 0, 182, 47), fill="red"))))
        self.assertFalse(doubt.small(self.picture((300, 80), lambda d: d.rectangle((0, 0, 299, 79), fill="red"))))

    def test_cut_out_of_a_wider_logo(self):
        import doubt
        letters = lambda first, last: self.picture((200, 200), lambda d: [d.rectangle((x, y, x + 40, y + 12), fill="black") for x in range(first, last, 50) for y in range(50, 150, 30)], "white")
        self.assertTrue(doubt.cut(letters(-20, 200)))
        self.assertFalse(doubt.cut(letters(20, 150)))


class Rebuild(unittest.TestCase):
    def test_only_what_is_seen_counts(self):
        import rebuild

        def data(ground, dot):
            im = Image.new("RGBA", (64, 64), ground)
            ImageDraw.Draw(im).ellipse((8, 8, 50, 50), fill=dot)
            b = io.BytesIO()
            im.save(b, "PNG")
            return b.getvalue()
        a = data((255, 255, 255, 0), (200, 0, 0, 255))
        self.assertEqual(0, rebuild.seen(a, data((0, 0, 0, 0), (200, 0, 0, 255))))
        self.assertGreater(rebuild.seen(a, data((255, 255, 255, 0), (0, 0, 200, 255))), rebuild.SAME)


class Smaller(unittest.TestCase):
    def test_a_png_becomes_webp_only_with_every_pixel_the_same(self):
        im = Image.new("RGBA", (64, 64), (200, 30, 40, 0))  # invisible, but it has a colour
        ImageDraw.Draw(im).ellipse((8, 8, 50, 50), fill=(0, 90, 200, 120))
        b = io.BytesIO()
        im.save(b, "PNG", compress_level=0)
        data, end = public.smaller(b.getvalue(), "png")
        self.assertEqual("webp", end)
        self.assertLess(len(data), len(b.getvalue()))
        with Image.open(io.BytesIO(data)) as now:
            self.assertEqual(im.tobytes(), now.convert("RGBA").tobytes())

    def test_what_webp_cannot_hold_stays(self):
        b = io.BytesIO()
        Image.new("I;16", (32, 32), 40000).save(b, "PNG")
        self.assertEqual((b.getvalue(), "png"), public.smaller(b.getvalue(), "png"))
        self.assertEqual((b"x", "jpg"), public.smaller(b"x", "jpg"))


class Sharper(unittest.TestCase):
    def test_an_enlarged_picture_has_no_more_detail(self):
        im = Image.new("RGBA", (512, 256), "white")
        ImageDraw.Draw(im).text((10, 40), "KISS 98.5", "black", font=ImageFont.load_default(100))
        small = im.resize((128, 64), Image.LANCZOS)
        self.assertLessEqual(sharper.detail(small.resize((512, 256), Image.BICUBIC)), 128)
        self.assertGreaterEqual(sharper.detail(im), 384)


once = net._once


class TurnedAway(unittest.TestCase):
    def setUp(self):
        self.asked, self.say, d = [], 403, tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        new = dict(_once=self.once, public=lambda h: True, REFUSED=os.path.join(d.name, "r.csv"), CACHE=d.name, _no={}, _no_read=0.0, GAP=0, answers=lambda h: 0)
        for k, v in new.items():
            p = unittest.mock.patch.object(net, k, v)
            p.start()
            self.addCleanup(p.stop)

    def once(self, url, *a):
        self.asked.append(url)
        return net.Answer(404 if url.endswith("robots.txt") else self.say, url=url)

    def test_a_refusal_closes_the_site_at_the_first_answer(self):
        self.say = 429
        self.assertEqual(429, net.get("https://refusing.example/a.png").status)
        self.assertEqual("refused before", net.get("https://www.refusing.example/b.png").why)
        self.assertEqual(2, len(self.asked))  # robots.txt and one picture
        net._no, net._no_read = {}, 0.0  # another run reads the list
        self.assertEqual("refused before", net.get("https://refusing.example/a.png").why)

    def test_a_shared_picture_server_closes_one_address(self):
        a = "https://static.wixstatic.com/media/a,b.png"
        with unittest.mock.patch.object(net, "answers", lambda h: 400):
            self.assertEqual(403, net.get(a).status)
            net._no, net._no_read = {}, 0.0
            self.assertEqual("refused before", net.get(a).why)
            self.assertEqual(403, net.get(a + "2").status)
            self.say = 429
            self.assertEqual(429, net.get(a + "3").status)
            self.assertEqual("refused before", net.get(a + "4").why)

    def test_a_shared_picture_server_that_refuses_often_is_closed(self):
        with unittest.mock.patch.object(net, "answers", lambda h: 19):
            net.get("https://i.imgur.com/1.png")  # 1 of 20
            self.assertEqual(403, net.get("https://i.imgur.com/2.png").status)  # 2 of 21
            self.assertEqual("refused before", net.get("https://i.imgur.com/3.png").why)

    def test_wikimedia_only_with_a_contact(self):
        for h in ("commons", "upload", "dumps"):
            self.assertEqual("needs a contact", net.get("https://%s.wikimedia.org/x" % h).why)

    def test_wikimedia_the_second_429_is_the_end(self):
        self.say, slept = 429, []
        with unittest.mock.patch.object(net, "CONTACT", "a@b.example"), unittest.mock.patch.object(net.time, "sleep", slept.append):
            self.assertEqual(429, net.get("https://commons.wikimedia.org/wiki/File:A.png").status)
            self.assertIn(601, slept)
            self.assertEqual(3, len(self.asked))  # robots.txt, the page, once more
            self.assertEqual("refused before", net.get("https://upload.wikimedia.org/a.png").why)

    def test_only_wikimedia_is_told_the_contact(self):
        class Session:
            headers, cookies, sent = {}, unittest.mock.Mock(), []

            def get(self, url, headers=None, **k):
                self.sent.append((headers or {}).get("User-Agent"))
                raise OSError
        s = Session()
        with unittest.mock.patch.object(net, "CONTACT", "a@b.example"), unittest.mock.patch.object(net, "_session", lambda: s):
            for h in ("commons.wikimedia.org", "wikimedia.org.example", "radio.example"):
                self.assertRaises(OSError, once, "https://%s/" % h, 1, 1, None)
        self.assertEqual(["FMbassy/0.1 (a@b.example)", None, None], s.sent)


if __name__ == "__main__":
    unittest.main()
