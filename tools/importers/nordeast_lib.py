"""Shared by the importers of Northern, Eastern and South-Eastern Europe. The collecting and writing is euwest_lib's Build; here:
this region's country codes, names in Greek and Cyrillic as keys, town coordinates (GeoNames, CC BY 4.0), RadioDNS answers."""
import html
import io
import math
import os
import re
import sys
import unicodedata
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import euwest_lib  # noqa: E402
from euwest_lib import db, si, source, SI_TERMS  # noqa: E402,F401

CACHE = os.environ.get("FMBASSY_CACHE", os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "north-east"))
euwest_lib.ECC.update(no="E2", se="E3", dk="E1", **{"is": "E2"}, ee="E4", lv="E3", lt="E2", sk="E2", hu="E0", ro="E1", bg="E1", gr="E1", cy="E1",
                      mt="E0", hr="E3", si="E4", ba="E4", rs="E2", me="E3", mk="E3", al="E0", md="E4", ua="E4", tr="E3")


def cached(*path):
    return os.path.join(CACHE, *path)


def day(*path):
    """The day a cached file was fetched."""
    return euwest_lib.cached_date(cached(*path))


def norm(text):
    """Letters and digits of any script, no accents, lower case."""
    t = unicodedata.normalize("NFKD", text or "").casefold()
    return "".join(c for c in t if c.isalnum())


class Build(euwest_lib.Build):
    register_sites = False  # True: the addresses are the regulator's own, kept as they are.

    def station(self, name, src, conf, seen, **kw):
        if not kw.get("key"):
            kw["key"] = norm(name)
        return super().station(name, src, conf, seen, **kw)

    def write(self, country, forget=False):
        """Keeps an address only when it answers and its page names the station (or its owner): addresses in the importers are where to look, not facts."""
        from concurrent.futures import ThreadPoolExecutor

        from nordeast_pages import plain
        with_site = [s for s in self.st.values() if s.get("website") and not self.register_sites]

        def named(s):
            page = norm(plain(s["website"]))
            words = [norm(w) for n in (s["name"], s.get("name_latin", ""), s.get("owner", "")) for w in re.split(r"[^\w]+", n)]
            return (len(norm(s["name"])) > 4 and norm(s["name"]) in page) or any(w in page for w in words if len(w) > 2 and w not in ("radio", "radyo", "radijas", "радио", "радіо"))

        with ThreadPoolExecutor(12) as pool:
            for s, ok in zip(with_site, pool.map(named, with_site)):
                if not ok:
                    print("  address dropped:", s["name"], s.pop("website"))
        super().write(country, forget)


_places = {}


def town(cc, name, region=""):
    """-> dict(site_kind, lat, lon) of the largest town of that name, {} when there is none. [region]: a GeoNames admin1 code."""
    if cc not in _places:
        by = _places[cc] = {}
        path = cached("geo", cc.upper() + ".zip")
        with zipfile.ZipFile(path) as z, io.TextIOWrapper(z.open(cc.upper() + ".txt"), encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if c[6] != "P":
                    continue
                for rank, names in ((0, [c[1], c[2]]), (1, c[3].split(","))):
                    for n in names:
                        if n:
                            by.setdefault(norm(n), []).append((rank, -int(c[14] or 0), c[4], c[5], c[10]))
        for v in by.values():
            v.sort()
    found = [p for p in _places[cc].get(norm(name), []) if not region or p[4] == region]
    if not found:
        return {}
    return {"site_kind": "town", "lat": f"{float(found[0][2]):.2f}", "lon": f"{float(found[0][3]):.2f}"}


_features = {}
_counties = {}


def _load(cc):
    if cc not in _features:
        by, adm = _features.setdefault(cc, {}), _counties.setdefault(cc, {})
        with zipfile.ZipFile(cached("geo", cc.upper() + ".zip")) as z, io.TextIOWrapper(z.open(cc.upper() + ".txt"), encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                names = {norm(n) for n in [c[1], c[2], *c[3].split(",")] if n}
                if c[7] == "ADM1":
                    for n in names:
                        adm.setdefault(n, c[10])
                if c[6] in "PT":
                    for n in names:
                        by.setdefault(n, []).append((c[6] != "P", -int(c[14] or 0), float(c[4]), float(c[5]), c[10]))
        for v in by.values():
            v.sort()
    return _features[cc], _counties[cc]


def county(cc, name):
    """The GeoNames code of the first level division of that name, "" when there is none."""
    return _load(cc)[1].get(norm(name), "")


def near(cc, name, lat, lon, km=70):
    """-> dict(site_kind, lat, lon) of the town or mountain [name] within [km] of a place, {} when there is none. A mountain transmitter
    is named after its mountain, and such names repeat in a country."""
    best = None
    for f in _load(cc)[0].get(norm(name), []):
        d = 111.2 * (((f[2] - lat) ** 2 + ((f[3] - lon) * math.cos(math.radians(lat))) ** 2) ** 0.5)
        if d <= km and (best is None or d < best[0]):
            best = (d, f)
    return {"site_kind": "town", "lat": f"{best[1][2]:.2f}", "lon": f"{best[1][3]:.2f}"} if best else {}


# Official romanisations: Bulgaria 2009, Ukraine 2010, North Macedonia (passport); Serbian Latin.
_LATIN = {
    "bg": dict(zip("абвгдежзийклмнопрстуфхцчшщъьюя", "a b v g d e zh z i y k l m n o p r s t u f h ts ch sh sht a y yu ya".split())),
    "uk": dict(zip("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'’", "a b v h g d e ie zh z y i i i k l m n o p r s t u f kh ts ch sh shch".split() + ["", "iu", "ia", "", ""])),
    "ru": dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", "a b v g d e yo zh z i y k l m n o p r s t u f kh ts ch sh shch".split() + ["", "y", "", "e", "yu", "ya"])),
    "sr": dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш", "a b v g d đ e ž z i j k l lj m n nj o p r s t ć u f h c č dž š".split())),
    "mk": dict(zip("абвгдѓежзѕијклљмнњопрстќуфхцчџш", "a b v g d gj e zh z dz i j k l lj m n nj o p r s t kj u f h c ch dj sh".split())),
}


def latin(text, lang):
    """[text] in Latin letters, "" when it has no Cyrillic letter."""
    if not re.search("[\u0400-\u04ff]", text):
        return ""
    if lang == "bg":  # The law's exceptions.
        text = re.sub(r"ия\b", "ia", text.replace("България", "Bulgaria"))
    table, out = _LATIN[lang], []
    for i, c in enumerate(text):
        low = c.lower()
        t = table.get(low, low)
        if lang == "uk" and low in "єїйюя" and (i == 0 or not (text[i - 1].isalpha() or text[i - 1] in "'’")):
            t = {"є": "ye", "ї": "yi", "й": "y", "ю": "yu", "я": "ya"}[low]
        out.append((t.upper() if len(t) == 1 or text.isupper() else t[:1].upper() + t[1:]) if c != low else t)
    return "".join(out)


def title(text, keep=()):
    """Capitals of a register to normal writing; words in [keep], FM and words with small letters stay."""
    words = re.split(r"([\s\-/\"«»„”]+)", re.sub(r"\s+", " ", text).strip())
    return "".join(w if not w.isupper() or w in keep or w in ("FM", "ФМ") else w[:1] + w[1:].lower() for w in words)


def dns_hits():
    """name without .radiodns.org -> the host it points to, for every name that exists (tools/importers/nordeast_radiodns.py)."""
    out = {}
    with open(cached("probe.tsv"), encoding="utf-8") as f:
        for line in f:
            name, _, target = line.rstrip("\n").partition("\t")
            if target and not target.startswith("ERR"):
                out[name] = target.rstrip(".")
    return out


def khz(mhz):
    return round(float(str(mhz).replace(",", ".")) * 20) * 50


def rows(path):
    """The tables of a saved page, as lists of cleaned cell texts."""
    from lxml import html
    d = html.fromstring(open(path, encoding="utf-8").read())
    return [[re.sub(r"\s+", " ", c.text_content().replace("\xa0", " ")).strip() for c in r.xpath("./td|./th")] for r in d.xpath("//tr")]


def webs():
    """Addresses that answered and whose page names the station (tools/importers/nordeast_web.py): {(cc, station): url}."""
    out = {}
    path = cached("webs.tsv")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            cc, name, url, ok = line.rstrip("\n").split("\t")
            if ok == "1":
                out[(cc, name)] = url
    return out


def plain_wiki(text):
    """Wikitext of a cell as plain text."""
    text = re.sub(r"(?s)<ref[^>/]*/>|<ref.*?</ref>|<!--.*?-->", "", text)
    text = re.sub(r"(?i)<br ?/?>", "; ", text)
    text = re.sub(r"\{\{(?:lang|langx?)\|[^|}]*\|([^|}]*)[^}]*\}\}", r"\1", text)
    text = re.sub(r"\{\{ill\|(?:[^{}]*\|lt=([^|{}]*)[^{}]*|([^|{}]*)[^{}]*)\}\}", lambda m: m[1] or m[2], text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+ ?([^\]]*)\]", r"\1", text)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text)).replace("'''", "").replace("''", "")).strip(" ;\"“”")


def wiki_tables(path):
    """Tables of a page saved as wikitext: [(headings above it, [rows of (plain text, raw text)])], cells of a rowspan repeated.
    A page that cites FMLIST or FMSCAN is refused: their data may not come in, by no way round."""
    text = open(path, encoding="utf-8").read()
    if re.search(r"fmlist|fmscan", text, re.I):
        raise SystemExit(f"{path} cites FMLIST or FMSCAN: not to be used")
    out, heads, table = [], [], None
    for block in re.split(r"(?m)^(?=={2,5}[^=]|\{\||\|\})", text):
        m = re.match(r"(={2,5})\s*(.*?)\s*=+\s*$", block.split("\n")[0])
        if m:
            heads = heads[: len(m[1]) - 2] + [plain_wiki(m[2])]
        if not block.startswith("{|"):
            continue
        table, spans = [], {}
        for part in re.split(r"(?m)^\|-.*$", block.split("\n", 1)[-1]):
            cells, raw = [], [c for c in re.split(r"(?m)^[|!](?![}+-])|\|\||!!", re.sub(r"(?m)^\|\+.*$", "", part))[1:]]
            row, i = [], 0
            while raw or i in spans:
                if i in spans:
                    left, cell = spans[i]
                    row.append(cell)
                    spans[i] = (left - 1, cell)
                    if left <= 1:
                        del spans[i]
                else:
                    c = raw.pop(0)
                    head = re.match(r"^([^|\[{<]*)\|(?!\|)", c)
                    if head:
                        c = c[head.end():]
                        n = re.search(r"rowspan ?= ?\"?(\d+)", head[1])
                        if n and int(n[1]) > 1:
                            spans[i] = (int(n[1]) - 1, (plain_wiki(c), c))
                    row.append((plain_wiki(c), c))
                i += 1
            if row:
                table.append(row)
        out.append((list(heads), table))
    return out


def wiki_source(sid, title_, lang, page, seen):
    source(sid, title_, "Wikipedia contributors", f"https://{lang}.wikipedia.org/wiki/{page.replace(" ", "_")}", "contribution", seen, licence="CC-BY-SA-4.0",
           terms="CC BY-SA 4.0. Names, places and frequencies read from the tables of the article")
    return sid
