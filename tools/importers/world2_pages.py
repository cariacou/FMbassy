"""National and larger stations from their own pages: world2_pages.txt names the page and what it says; every frequency is looked up again
in the page's text, and what is not there is reported and left out.

Format, one station a paragraph:   cc | name | language | page's address [| genre]
                                   Place 99.4; Place 94.2; AM Place 567        (a place may be missing: "102.7")"""
import collections
import functools
import os
import re
import urllib.parse

import lxml.html

from world2_build import page
from world2_terms import ok
from world2_lib import freqs, norm, web, wiki  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))


@functools.lru_cache(None)
def entries():
    out = collections.defaultdict(list)
    for part in re.split(r"\n\s*\n", open(os.path.join(HERE, "world2_pages.txt"), encoding="utf-8").read()):
        lines = [x for x in part.strip().split("\n") if x and not x.startswith("#")]
        if len(lines) < 2:
            continue
        head = [x.strip() for x in lines[0].split("|")] + [""]
        out[head[0]].append((head[1], head[2], head[3], head[4], " ".join(lines[1:])))
    return out


@functools.lru_cache(8)
def _text(url):
    data = web(url)
    if not data:
        return ""
    t = lxml.html.fromstring(data.decode("utf-8", "replace"))
    for x in t.xpath("//script|//style"):
        x.drop_tree()
    return re.sub(r"\s+", " ", " ".join(t.itertext()))


def said(text, khz, band):
    if band == "am":
        return bool(re.search(r"(?<!\d)" + str(khz)[:-3] + r"[ .,]?" + str(khz)[-3:] + r"(?!\d)", text))
    whole, part = khz // 1000, str(khz % 1000).zfill(3).rstrip("0")
    tail = r"(?:[.,]0+)?(?!\d|[.,]\d)" if not part else "[.,]" + part + r"0*(?!\d)"
    return bool(re.search(r"(?<![\d.,])" + str(whole) + r"\s?" + tail, text))


def own(b):
    """Adds the file's stations of the Build's country; conf 3: the broadcaster says so itself."""
    n = 0
    for name, lang, url, genre, plan in entries()[b.cc]:
        if not ok(url):
            print("  terms not read or against reuse:", b.cc, name, url)
            continue
        text = _text(url)
        host = urllib.parse.urlsplit(url).netloc.replace("www.", "")
        src = f"{b.cc}-" + re.sub(r"[^a-z0-9]+", "-", host.lower()).strip("-")
        if plan.strip() == "TABLE":
            plan = "; ".join(f"{t} {k / 1000:g}" for t, k in table(b.cc, url))
        for item in filter(str.strip, plan.split(";")):
            m = re.match(r"\s*(AM )?\s*(.*?)\s*([\d.]+)\s*$", item)
            if not m:
                print("  not read:", b.cc, name, item)
                continue
            band = "am" if m.group(1) else "fm"
            khz = int(float(m.group(3)) * (1 if band == "am" else 1000) + .5)
            if not said(text, khz, band) and not said(web(url).decode("utf-8", "replace"), khz, band):      # some pages build themselves from data
                print("  not on the page:", b.cc, name, item.strip(), url)
                continue
            place, region = m.group(2), ""
            if place.startswith("@"):                       # "@Manabi": a province, not the town of that name
                place, region = "", next((c for c, n in b.regions.items() if norm(n) == norm(place[1:])), "")
                if not region:
                    print("  no such province:", b.cc, m.group(2))
            if b.add(src, 3, name, band, khz, place=place, region=region, genre=genre, lang=lang, website="https://" + host if name else ""):
                n += 1
                b.national = b.national or genre == "news"
        if text:
            page(src, f"{host}: the station's own page with its frequencies", name, url, kind="broadcaster")
    return n


FM = re.compile(r"(?<![\d.,])(8[7-9]|9\d|10[0-7])(?:[.,](\d{1,2}))?(?!\d|[.,]\d|\s*%)\s*(FM|MHz|МГц|mhz|fm)?")
GAP = r"[\s\-–—:|,(•.·/]*(?:FM|fm|г\.|Fm)?[\s\-–—:|,(•.·/]*"


SIDE = {"relax-fm.ru": "before", "radiocultural.org": "before"}               # looked at by hand: the town stands before or after its figure


def table(cc, url):
    """[(town, kHz)] of a page that pairs towns with frequencies ("Minsk 102.5 FM, Brest 101.2 FM" or "102.5 Minsk ..."); [] when the page
    is not plainly such a list: the towns must stand directly beside the figures, on one side, for most of them."""
    from world2_lib import town
    text = re.sub(r"\s*\((?!\s*(?:FM|fm))[^()\d]{3,60}\)", "", _text(url))             # "Abakan (Republic of Khakassia) - 92.0"
    ms = [m for m in FM.finditer(text) if m.group(2) or m.group(3)]

    def beside(chunk, end):
        chunk = re.sub("^" + GAP if not end else GAP + "$", "", chunk)
        ws = chunk.split()
        for n in (3, 2, 1):
            part = " ".join(ws[-n:] if end else ws[:n]).strip(" .,;:()|-–—")
            if len(ws) >= n and len(part) > 2 and part[0].isupper() and not re.search(r"\d", part):
                t = town(cc, part)
                if t:
                    return t[0]
        return None

    def run(before):
        out, last = [], 0
        for i, m in enumerate(ms):
            chunk = text[max(last, m.start() - 45):m.start()] if before else text[m.end():min(m.end() + 45, ms[i + 1].start() if i + 1 < len(ms) else len(text))]
            if re.match(r"[^\w]*(?:FM|МГц)?[^\w]*(запуск|coming soon|pr[óo]ximamente|bient[ôo]t|скоро)", text[m.end():m.end() + 45], re.I):
                last = m.end()
                continue
            out.append((beside(chunk, before), int(round(float(m.group(1) + "." + (m.group(2) or "0")) * 1000)), i))
            last = m.end()
        return [x for x in out if x[0]]
    a, b = run(True), run(False)
    if not a and not b:
        return []
    # "102.5 Minsk 101.2 Brest" reads both ways; the first pair of the list tells which one is meant
    pairs = a if len(a) > len(b) or len(a) == len(b) and a[0][2] <= b[0][2] else b
    if len(a) == len(b) and a[0][2] != b[0][2] or abs(len(a) - len(b)) == 1 and a and b:
        pairs = a if min(x[2] for x in a) <= min(x[2] for x in b) else b
    left = sum(bool(re.search(r"[-–—:]\s*$", text[:m.start()][-4:])) for m in ms)          # a dash or colon joins the pair and settles the side
    if left * 2 > len(ms):
        pairs = a
    elif min(len(a), len(b)) * 1.25 > max(len(a), len(b)):              # both readings fit: the two ends of the longest run must agree
        starts = [0] + [i for i in range(1, len(ms)) if ms[i].start() - ms[i - 1].end() > 60] + [len(ms)]
        lo, hi = max(zip(starts, starts[1:]), key=lambda x: x[1] - x[0])
        first, last = lo in {x[2] for x in a}, hi - 1 in {x[2] for x in b}       # a town before the first figure, one after the last
        side = SIDE.get(re.sub(r"^www\.", "", urllib.parse.urlsplit(url).netloc)) or ("before" if first and not last else "after" if last and not first else "")
        if not side:
            return []
        pairs = a if side == "before" else b
    seen = list(dict.fromkeys((t, k) for t, k, _ in pairs))
    towns = {t for t, _ in seen}
    return seen if len(towns) >= 2 and len(seen) <= 1.3 * len(towns) and all(k % 50 == 0 for _, k in seen) else []


def tables(b):
    """The stations of Radio-Browser whose own page lists its towns and frequencies (found by a crawl, cache deep/<cc>.json: up to three
    inner pages per station whose link speaks of frequencies)."""
    import json
    from world2_build import tidy
    from world2_lib import CACHE
    path = os.path.join(CACHE, "deep", b.cc + ".json")
    if not os.path.exists(path):
        return
    for host, x in json.load(open(path, encoding="utf-8")).items():
        url, rows = max(((u, table(b.cc, u)) for u, _ in x["pages"]), key=lambda z: len(z[1]))
        if not rows:
            said_ = [q for _, y in x["pages"] for q in y]
            one = {q[0] for q in said_}
            names = {re.sub(r"\W|\d", "", n.lower()) for n in x["names"]}
            if len(one) != 1 or len(x["names"]) > 2 or len(names) > 2 or re.search(SHARED, host) or one.pop() % 100:
                continue
            place = collections.Counter(q[1] for q in said_ if q[1]).most_common(1)
            first = re.sub(r"\W+", "", x["names"][0].lower())
            if len(said_) < 2 and not any(w in re.sub(r"\W+", " ", said_[0][2].lower()) for w in re.findall(r"[^\W\d]{4,}", x["names"][0].lower())):
                continue                                    # once on the page and not beside the station's name: too little
            rows = [(place[0][0] if place else "", said_[0][0])] if first else []
        name = NAMES.get(host) or tidy(re.sub(r"\s*(8[7-9]|9\d|10[0-7])[.,]\d+\s*(fm|mhz)?.*", "", x["names"][0], flags=re.I))
        if not rows or host in BY_PROVINCE or not ok(url):
            continue
        for place, khz in rows:
            t = b.add(b.cc + "-station-pages", 3, name or host, "fm", khz, place=place, website="https://" + host, key="host " + host)
            b.count["town lists of own pages"] += bool(t)


SHARED = r"radioking|sites\.google|wixsite|blogspot|wordpress\.com|weebly|facebook|caster|zeno|jimdo|godaddy|listen2my|radio\.co$|org\.uk$|radiohub"
BY_PROVINCE = {"canelaradio.com", "web.canelaradio.com", "web.radioarmonica.com", "radioarmonica.com"}      # figures per province: in world2_pages.txt
NAMES = {"relax-fm.ru": "Relax FM", "veseloeradio.ru": "Юмор FM", "radiord.ru": "Радио Родных Дорог", "xn--80agcbs0bbbkgnm4k.xn--p1ai": "Радио Гордость", "detifm.ru": "Детское радио", "tatarradio.ru": "Татар радиосы", "bfm.ru": "Business FM", "mirbelogorya.ru": "Мир Белогорья", "radiocon.ru": "Радио Континенталь", "radio53.ru": "Радио 53", "apexradio.ru": "Апекс-Радио", "pervoesetevoe.ru": "Первое сетевое", "xn--80aimaaaa1bbgs7aw.xn--p1ai": "Инфинити", "yfmghana.com": "YFM", "freshfmnigeria.com": "Fresh FM", "rumbavenezuela.fm": "Rumba", "99fm.co.mz": "99FM", "comunionfm.web.ve": "Comunión FM", "radiocultural.org": "Radio Cultural TGN", "fabulosaestereo.com": "Fabulosa Estéreo", "okey963fm.com": "Okey FM", "pitazoinicial.com": "Radio Antena Uno", "lazona.com.pe": "La Zona", "dfm.ru": "DFM", "moda.com.pe": "Radio Moda", "felicidad.com.pe": "Radio Felicidad", "studio92.com": "Studio 92", "capital921.com": "92.1 Capital FM", "humorfm.by": "Юмор FM", "radiovitebsk.by": "Радио Витебск", "loveradio.kz": "Love Radio", "zhanafm.kz": "Жаңа FM", "ns.kz": "NS Radio", "zhuldyzfm.kz": "Жұлдыз FM", "alfaradio.by": "Альфа Радио"}
