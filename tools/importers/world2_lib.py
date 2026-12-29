"""Shared by the importers of the countries added on 2026-12-28 (world2_*.py): pages fetched once into the cache, HTML tables and lists,
towns and regions, a second source, writing a country. Downloads lie outside the repository, in ../fmbassy-cache/world2."""
import collections
import functools
import gzip
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apac_common  # noqa: E402
from apac_common import Country, coord, db, distance_km, norm, source  # noqa: E402,F401

BASE = os.path.join(os.path.dirname(db.ROOT), "fmbassy-cache")
CACHE = os.path.join(BASE, "world2")
AGENT = "FMbassy/0.1"
SEEN = "2026-12-28"
RB_FILE = os.path.join(BASE, "core", "rb", "radiobrowser_stations_20261227_212851.json.gz")
BARRED = re.compile(r"fmlist|fmscan", re.I)          # a page that cites them is not used


def wiki(lang, title, fetch=True, again=True):
    """The article as HTML, "" when there is none. One request in 5 seconds over all the hosts together, /wiki/ addresses only."""
    f = os.path.join(CACHE, "wp", re.sub(r"[^\w-]+", "_", f"{lang}_{title}") + ".html")
    if os.path.exists(f):
        with open(f, encoding="utf-8") as h:
            return h.read()
    if not fetch:
        return ""
    clock = os.path.join(CACHE, "wp", "last")
    wait = 5.0 - (time.time() - os.path.getmtime(clock)) if os.path.exists(clock) else 0
    time.sleep(max(0, min(wait, 5.0)))
    url = f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"), safe="_(),:'!-./")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=40) as r:
            text = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 429 and again:                 # "slower": a minute's rest, one more try, then the run ends
            time.sleep(max(60, int(e.headers.get("Retry-After") or 0)))
            return wiki(lang, title, fetch, False)
        if e.code != 404:
            raise SystemExit(f"{url}: {e.code} {e.headers.get('Retry-After')}")      # a refusal ends the run
        text = ""
    except OSError:                                # cut off: once more after a rest
        if not again:
            raise
        time.sleep(60)
        return wiki(lang, title, fetch, False)
    finally:
        with open(clock, "w") as h:
            h.write("")
    with open(f, "w", encoding="utf-8", newline="") as h:
        h.write(text)
    return text


def web_file(url):
    return os.path.join(CACHE, "web", hashlib.md5(url.encode()).hexdigest())


def web(url, limit=30_000_000, timeout=40):
    """A page or file of any other site, robots.txt respected (tools/logos/net.py): bytes, b"" when refused; the answer is kept in log.txt."""
    f = web_file(url)
    if os.path.exists(f):
        with open(f, "rb") as h:
            return h.read()
    import polite
    why = polite.why_not(url)
    if why:                                              # not kept: the host may open again
        with open(os.path.join(CACHE, "log.txt"), "a", encoding="utf-8") as h:
            h.write(f"-1\t0\t{why}\t{url}\t\n")
        return b""
    sys.path.insert(0, os.path.join(db.ROOT, "tools", "logos"))
    import net
    a = net.get(url, limit=limit, timeout=timeout)
    with open(os.path.join(CACHE, "log.txt"), "a", encoding="utf-8") as h:
        h.write(f"{a.status}\t{len(a.data)}\t{a.why}\t{url}\t{os.path.basename(f)}\n")
    data = a.data if a.status == 200 else b""
    if a.status:
        with open(f, "wb") as h:
            h.write(data)
    return data


def text(node):
    """Text of an lxml node without notes, scripts and hidden sort keys."""
    out = []

    def walk(n):
        if not isinstance(n.tag, str) or n.tag in ("style", "script") or n.tag == "sup" and "reference" in (n.get("class") or "") \
                or "display:none" in (n.get("style") or "").replace(" ", "") or "mw-editsection" in (n.get("class") or ""):
            return
        if n.tag == "br":
            out.append("\n")
        out.append(n.text or "")
        for c in n:
            walk(c)
            out.append(c.tail or "")
    walk(node)
    t = unicodedata.normalize("NFC", "".join(out)).replace(" ", " ").replace("​", "").replace("‎", "").replace("‏", "")
    return re.sub(r" *\n\s*", "\n", re.sub(r"[ \t]+", " ", t)).strip()


def _body(page):
    import lxml.html
    doc = lxml.html.fromstring(page)
    found = doc.xpath('//div[contains(@class,"mw-parser-output")]')
    return max(found, key=lambda n: len(n)) if found else doc


def blocks(page):
    """-> [(heading path, "table", rows of cell texts) or (heading path, "list", [line])] in the page's order."""
    if not page:
        return []
    out, heads = [], {}
    for n in _body(page).iter("h2", "h3", "h4", "h5", "table", "ul", "ol", "p", "dl"):
        if n.tag[0] == "h":
            k = int(n.tag[1])
            heads = {a: b for a, b in heads.items() if a < k}
            heads[k] = text(n)
            continue
        inside = [a for a in n.iterancestors() if a.tag in ("table", "ul", "ol") and (n.tag != "table" or a.tag == "table" and "wikitable" in (a.get("class") or ""))]
        if inside:
            continue
        path = " / ".join(heads[k] for k in sorted(heads))
        if n.tag == "table":
            out.append((path, "table", _grid(n)))
        elif n.tag == "p":
            out.append((path, "p", [text(n)]))
        else:
            out.append((path, "list", [text(li) for li in n.iter("li", "dd")]))
    return out


def _grid(table):
    rows, spans = [], {}
    for tr in table.iter("tr"):
        if next((a for a in tr.iterancestors("table")), None) is not table:
            continue
        row, i = [], 0
        cells = [c for c in tr if c.tag in ("td", "th")]
        while cells or i in spans:
            if i in spans:
                left, t = spans[i]
                row.append(t)
                if left > 1:
                    spans[i] = (left - 1, t)
                else:
                    del spans[i]
                i += 1
                continue
            c = cells.pop(0)
            t = text(c)
            rs, cs = (int(re.match(r"\d+", c.get(k) or "1").group() if re.match(r"\d+", c.get(k) or "1") else 1) for k in ("rowspan", "colspan"))
            for _ in range(min(cs, 40)):
                row.append(t)
                if rs > 1:
                    spans[i] = (rs - 1, t)
                i += 1
        if row:
            rows.append(row)
    return rows


# ---- frequencies ----

def freqs(t, band=None):
    """[(band, kHz)] written in the text; a bare number is read by its size, or as [band]."""
    out = []
    t = re.sub(r"\b(8[7-9]|9\d|10[0-8]),(\d{3})(?=\s*MHz)", r"\1.\2", t, flags=re.I)     # "104,100 MHz": the comma is a decimal one
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"(\d)[,·](\d)", r"\1.\2", t)
    for m in re.finditer(r"(?<![\d./])(\d{2,4}(?:\.\d{1,3})?)(?![\d/]|\.\d)", t):
        v = float(m.group(1))
        if 87.5 <= v <= 108 and band != "am":
            out.append(("fm", round(v * 1000)))
        elif 526 <= v <= 1710 and "." not in m.group(1) and band != "fm":
            out.append(("am", int(v)))
    return list(dict.fromkeys(out))


# ---- towns and regions ----

@functools.lru_cache(None)
def towns(cc):
    """GeoNames places of 5000 people and more, the largest first: [(name, other names, lat, lon, population)]"""
    out = []
    with open(os.path.join(BASE, "apac", "geo", "cities5000.txt"), encoding="utf-8") as f:
        for line in f:
            c = line.rstrip("\n").split("\t")
            if c[8] == cc.upper():
                out.append((c[1], c[3].split(","), float(c[4]), float(c[5]), int(c[14] or 0)))
    return sorted(out, key=lambda t: -t[4])


@functools.lru_cache(None)
def _town_index(cc):
    out = {}
    for t in towns(cc):                       # its own name before anybody's other name, the larger town first
        out.setdefault(norm(t[0]), t)
    for t in towns(cc):
        for n in t[1]:
            if len(norm(n)) > 2:
                out.setdefault(norm(n), t)
    return out


def town(cc, name, near=None):
    """(name, lat, lon, ISO region) of a town; [near]: an ISO region it must lie in."""
    n = norm(re.sub(r"\s*[(\[].*", "", name))
    if not n:
        return None
    if near:
        for t in towns(cc):
            if n == norm(t[0]) or n in {norm(x) for x in t[1]}:
                r = region_at(cc, t[2], t[3])
                if r == near:
                    return t[0], t[2], t[3], r
        return None
    t = _town_index(cc).get(n)
    return (t[0], t[2], t[3], region_at(cc, t[2], t[3])) if t else None


@functools.lru_cache(None)
def region_at(cc, lat, lon):
    import areas
    try:
        return areas.locate(cc.upper(), lat, lon, 60) if areas._of(cc.upper()) else ""
    except ValueError:
        return ""


@functools.lru_cache(None)
def district(cc, name):
    """GeoNames admin1 code of a second-level area ("Kaski" -> "4"), "" when unknown or not unique."""
    n, found = norm(re.sub(r"(?i)\b(district|upazila|department|commune|regency)\b", "", name)), set()
    with open(os.path.join(BASE, "apac", "geo", "admin2.txt"), encoding="utf-8") as f:
        for line in f:
            if line.startswith(cc.upper() + "."):
                c = line.split("	")
                if n and n in (norm(c[1]), norm(c[2])):
                    found.add(c[0].split(".")[1])
    return found.pop() if len(found) == 1 else ""


@functools.lru_cache(None)
def towns_of(cc, admin1):
    with open(os.path.join(BASE, "apac", "geo", "cities5000.txt"), encoding="utf-8") as f:
        rows = [line.split("	") for line in f]
    return [(float(c[4]), float(c[5])) for c in rows if c[8] == cc.upper() and c[10] == admin1]


def write_regions(cc):
    """regions.csv from Natural Earth's shapes (tools/importers/areas.py): names, borders, and anchor points, towns first."""
    import areas
    rows = areas.regions(cc.upper())
    by = collections.defaultdict(list)
    for t in towns(cc):
        by[region_at(cc, t[2], t[3])].append(t)
    for r in rows:
        name = r["name"]
        if name and not all(ord(c) < 0x250 for c in name if c.isalpha()):
            r["name_latin"] = ""
        pick = []
        for t in by.get(r["code"], [])[:400]:
            if len(pick) < 8 and all(distance_km(t[2], t[3], a, b) > 25 for a, b in pick):
                pick.append((t[2], t[3]))
        if pick:
            r["anchors"] = " ".join(f"{a:.2f},{b:.2f}" for a, b in pick)
    db.write(cc, "regions", rows)
    return {r["code"] for r in rows}


# ---- second source ----

GENERIC = set("fm am radio the station live online hd stereo music network radyo rádio la el de of and emisora estacion stacja "
              "радио фм радыё радіо радиосы radiosi radiosy radiosu radyosu რადიო ռադիո रेडियो রেডিও راديو إذاعة dai đai đài "
              "du des les los las en et una un voix voz voice comunitaria community communautaire rurale emisoras".split())


PLACES = set()                # the towns of the country in work: "Apna Lahore" and "Mera Lahore" share only the town


def words(n):
    n = "".join(c for c in unicodedata.normalize("NFKD", n) if not unicodedata.combining(c)).lower()
    n = re.sub(r"\d{2,4}[.,]\d+", " ", n)                 # "Vision 1 FM" is not "Sompa 101.1FM"
    return {w for w in re.findall(r"[^\W\d_]{2,}|\d+", n) if w not in GENERIC and w not in PLACES and not re.fullmatch(r"\d{2,4}", w)}


@functools.lru_cache(1)
def rb_all():
    with gzip.open(RB_FILE) as f:
        out = collections.defaultdict(list)
        for r in json.load(f):
            out[(r["iso_3166_1"] or "").lower()].append({"name": r["name"].strip(), "home": (r["url_homepage"] or "").strip(), "region": r["iso_3166_2"] or "",
                                                         "lang": r["iso_639"] or "", "lat": r["geo_lat"], "lon": r["geo_long"], "id": r["stationuuid"]})
        return out


def similar(a, b):
    """Do two names speak of one station? Half of the shorter one's own words; a name without any must be written alike."""
    x, y = words(a), words(b)
    if x and y:
        return len(x & y) * 2 >= max(1, min(len(x), len(y))) and (len(x & y) >= 1)
    na, nb = (re.sub(r"\d+|fm|am|radio", "", norm(n)) for n in (a, b))
    return bool(na) and na == nb


def second_source(cc):
    """f(name, khz) -> True when Radio-Browser, whose names are written by its own visitors, has the name with this frequency."""
    known = collections.defaultdict(list)
    for r in rb_all()[cc]:
        for _, khz in freqs(r["name"]):
            known[khz].append(r["name"])
    return lambda name, khz: any(similar(name, k) for k in known.get(khz, ()))
