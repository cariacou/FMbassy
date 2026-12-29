"""Rows of confidence 1 whose frequency the station's own website prints: they become 3.

    python tools/importers/own_pages.py fetch hr il gr tr        the front page and up to three pages about frequencies, one request at a time per host
    python tools/importers/own_pages.py read hr il gr tr [--dry]  from the cache; any number of times

The website is the one data/<cc> has for the station at confidence 2 or 3. A number counts only beside FM, MHz or a word for frequency: "98.4 FM", "FM 98,4", "98.4MHz"."""
import collections
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import polite  # noqa: E402
import stationdb as db  # noqa: E402

KEEP = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "own")
ABOUT = re.compile(r"(?i)frek|frequ|frec|freq|emitir|odašilj|gdje|slušaj|kontakt|contact|about|o-nama|o nama|תדר|אודות|קליטה|συχνότ|επικοινων|ακουστ|frekans|hakk|künye|iletisim|iletişim|coverage|reception|empfang|copertura")
FIRST = re.compile(r"(?i)frek|frequ|frec|freq|תדר|συχνότ|coverage|copertura|empfang")
SEEN = time.strftime("%Y-%m-%d")


def targets(cc):
    """station -> website, for the stations with a row of confidence 1."""
    want = {r["station"] for r in db.read(cc, "fm") if not r["until"] and r["conf"] == "1" and r["freq_khz"]}
    web = {r["id"]: r["website"] for r in db.read(cc, "stations") if r["website"] and not r["until"]}
    web.update({r["station"]: r["website"] for r in db.read(cc, "facts") if r["website"] and r["conf"] != "1"})
    return {i: web[i] for i in want if i in web and not re.search(r"facebook|instagram|wikipedia|youtube|tunein|twitter|//x\.com", web[i])}


def fetch(job):
    cc, station, url = job
    path = os.path.join(KEEP, cc, station + ".json")
    if os.path.exists(path):
        return "had"
    pages = {}

    def get(u):
        if u in pages or polite.why_not(u):
            return ""
        time.sleep(1.5)
        try:
            pages[u] = polite.read(u, limit=2_000_000, timeout=25).decode("utf-8", "replace")
        except Exception:  # a dead or refusing site: nothing is known, and it is not asked again
            return ""
        return pages[u]
    first = get(url)
    links = {}
    for u, x in re.findall(r'(?is)<a\b[^>]*?href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', first):
        x = re.sub(r"<[^>]+>", " ", x)
        full = urllib.parse.urljoin(url, html.unescape(u.strip()))
        if polite.host_of(full) == polite.host_of(url) and ABOUT.search(x + " " + urllib.parse.unquote(u)) and not re.search(r"(?i)\.(jpg|png|pdf|mp3|zip)$", full):
            links[full] = bool(FIRST.search(x + urllib.parse.unquote(u)))
    for u in sorted(links, key=lambda u: not links[u])[:3]:
        get(u)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pages, f, ensure_ascii=False)
    return "ok" if first else "no answer, or not for programs"


def text(page):
    page = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", page)
    attributes = " ".join(re.findall(r'(?:alt|title|content)=["\']([^"\']+)', page))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page) + " | " + attributes))


def frequencies(t):
    """kHz of every number that the text calls a frequency."""
    n, out = r"(?<![\d.,:])(8[789]|9\d|10[0-7])[.,](\d{1,2})(?![\d])(?![.,]\d)", set()
    for m in re.finditer(n, t):
        near = t[max(0, m.start() - 12):m.start()] + " # " + t[m.end():m.end() + 9]
        if re.search(r"(?i)\bfm\b|mhz|μηζ|мгц|frek|freq|frec|תדר|συχν|אף אם", near):
            out.add(int(m[1]) * 1000 + int(m[2].ljust(3, "0")))
    return out


def read(cc, dry):
    fm, stations, count = db.read(cc, "fm"), db.read(cc, "stations"), collections.Counter()
    by = {r["id"]: r for r in stations}
    folder, others = os.path.join(KEEP, cc), {}
    for name in sorted(os.listdir(folder)):
        i = name[:-5]
        pages = json.load(open(os.path.join(folder, name), encoding="utf-8"))
        said = {f: u for u, p in pages.items() for f in frequencies(text(p))}
        rows = [r for r in fm if r["station"] == i and not r["until"] and r["freq_khz"]]
        hit = 0
        for r in rows:
            u = said.get(int(r["freq_khz"]))
            if u and r["conf"] == "1":
                r["origin"] = {c: [(r["src"], "1", r["seen"], "")] for c in ("site", "lat", "pi") if r.get(c)}
                r.update(conf="3", src="own-websites", seen=SEEN)
                hit += 1
        count["rows confirmed"] += hit
        if hit and by[i]["conf"] == "1":
            by[i]["conf"] = "2"
        rest = sorted(set(said) - {int(r["freq_khz"]) for r in rows})
        if rest and len(rest) <= 12:
            others[by[i]["name"]] = rest
        count["stations with pages" if pages else "stations without"] += 1
    print(cc, dict(count), "| not ours:", json.dumps(others, ensure_ascii=False)[:1500])
    if not dry:
        db.write(cc, "stations", stations)
        db.write(cc, "fm", fm)


if __name__ == "__main__":
    what, countries = sys.argv[1], [a for a in sys.argv[2:] if not a.startswith("--")]
    if what == "read":
        for c in countries:
            read(c, "--dry" in sys.argv)
    else:
        jobs = []
        for c in countries:
            os.makedirs(os.path.join(KEEP, c), exist_ok=True)
            jobs += [(c, i, u) for i, u in sorted(targets(c).items())]
        hosts = collections.defaultdict(list)
        for j in jobs:
            hosts[polite.host_of(j[2])].append(j)
        with ThreadPoolExecutor(12) as pool:  # different hosts at the same time, each host one page after the other
            done = collections.Counter(x for part in pool.map(lambda js: [fetch(j) for j in js], hosts.values()) for x in part)
        print(dict(done))
