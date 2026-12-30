#!/usr/bin/env python3
"""Finds the stations' own websites -> <cache>/websites/found-<cc>.json, which tools/import_websites.py writes into data/.

    python -I tools/find_websites.py fetch [1/2] cc ...   the home pages that open lists name for the country, one request each
    python -I tools/find_websites.py judge cc ...     which page is which station's
    python -I tools/find_websites.py guess cc ...     after judge: addresses made of the names still missing, for another fetch and judge

A list (Radio-Browser's daily file, Wikidata's official websites, <cache>/websites/leads-<cc>.txt written by a person: "address  where from") only says
which page to look at. The proof is on the page itself, read by our own name, robots.txt respected (tools/logos/net.py): the station's call sign
with its frequency; or its name, frequency and town; or its name, frequency and region or country when no other station can be meant, or with the town in the page's
title or address; or, for a station known only by its licence, a radio's page with frequency and town side by
side (levels 4, 3, 2). Level 1: the list names the frequency, the page the same name and the town. Two stations or two pages that fit equally well: none, and both go into unsure-<cc>.json."""
import collections
import gzip
import hashlib
import html
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "logos"), os.path.join(HERE, "importers")]
import net  # noqa: E402
import stationdb as db  # noqa: E402
import website_leads  # noqa: E402
from na_names import khz_in, same_brand  # noqa: E402
from station_sites import NOT_OWN, domain  # noqa: E402
from websites import PARKED, SHARED, _attr  # noqa: E402

ALL = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache")
CACHE = os.path.join(ALL, "websites")
STREAMS = os.path.join(ALL, "core", "rb", "radiobrowser_stations_20261227_212851.json.gz")
DIRECTORY = re.compile(r"(^|\.)(laut\.fm|radioarg\.net|vagalume\.fm|zenolive\.com|mediastreamm?\.com|raddio\.net|radios\.com\.br|cxradio\.com\.br|radio-?online|emisoras?|radiosaovivo|"
                       r"radiosdelperu|radio-en-vivo|liveradio|onlineradio|internet-?radio|allradio|streamitter|radioguide|radiovolna|radiostationusa|radiomap|radyoph\.com|radio-philippines|radio-?(brasil|india|peru|colombia|argentina|chile)|surfmusi[ck]|"
                       r"radio\.org\.|radiosindia|tamilradios|radiobarfi|xcastradios|radios-chilenas|live24|amfmph|tudoradio|radio-south-africa|radio-uk|tunedradios|radioprehravac|raadiod|radioemu|top-?radio.(ru|me)|radiobitva|uradio|radio-internetowe|radio-polska|ouvirradios|radiosetv|ouvirradio|netmadeira|ecouter-en-direct|ecouterradio|radio-en-ligne|radio-live|radiofm|lyngsat|wikipedia|ardsounds|ardaudiothek|radio\.(de|net|fr|at|es|it|pt|pl|se|dk)$|phonostar|tunein|mytuner|radioplayer|onlineradiobox|pervii|expireddomains|imgur|gstatic|indiaradio|cloudfront|play\.google|apps\.apple|archive\.org|wikidata\.org|blogger\.com|sites\.google)", re.I)
RADIO = re.compile(r"radi|rádi|\bfm\b|fm\b|\bam\b|\bdy|\bdz|\bdw|\bdx|emisora|emissora|est[ée]reo|stereo|broadcast|\d{2,3}[.,]\d", re.I)
STOP = {"radio", "radyo", "rede", "fm", "am", "the", "de", "da", "do", "dos", "das", "del", "la", "el", "los", "las", "e", "y", "of", "and", "station", "stereo", "estereo", "emisora", "emissora",
        "comunitaria", "comunitario", "community", "crs", "sociedade", "network", "news", "city", "cidade", "ciudad", "nova", "nueva", "new"}
COMMON = set("argentina brasil brazil india peru chile capital infinito music musica gospel midia media educadora difusora cultura clube club sucesso liberdade alternativa universitaria voz web online portal noticias vale sul norte jovem total mais popular".split())
HOLDER = re.compile(r"(?i)\b(inc|corp|corporation|company|ltda?|s\.?a|eireli|e\.?i\.?r\.?l|s\.?a\.?c|foundation|fundac[aã]o|fundaci[oó]n|associa[cç][aã]o|asociaci[oó]n|society|trust|university|"
                    r"college|institute|samiti|sansthan|kendra|ministr\w+|prefeitura|government|diocese)\b")
LICENCE = re.compile(r"(RTRFM|ECRD|FM|OM) \d{4,6}|X[QR][A-Z]-?\d+|ZY[A-Z]\d{3}")
CAPITALS = {"PH-00": ["manila", "metro manila", "quezon city", "makati", "pasig", "mandaluyong"]}


# Cyrillic in Latin letters, so that a name, a page and an address can be compared whatever they are written in
CYRILLIC = {ord(c): l for c, l in zip("абвгдежзиклмнопрстуфхцчшщъыьэюяіјљњћџѕђґєў", "a b v g d e zh z i k l m n o p r s t u f h c ch sh sht a y  e yu ya i j lj nj c dj dz dj g ye u".split(" "))}


def plain(t):
    t = unicodedata.normalize("NFKD", t)
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c)).lower().translate(CYRILLIC).replace("’", "'"))


def leads(cc):
    """address -> where it was named"""
    out = {}

    def add(url, told, name=""):
        url = (url or "").strip()
        host = net.host_of(url)
        if not re.match(r"https?://[^\s/]+\.[a-z]{2,}", url, re.I) or NOT_OWN.search("." + host) or SHARED.search(host) or DIRECTORY.search(host):
            return
        key = re.sub(r"^https?://(www\.)?", "", url.split("#")[0], flags=re.I).rstrip("/").lower()
        x = out.setdefault(key, {"url": url.split("#")[0], "told": told, "names": []})
        if x["url"] != url.split("#")[0] and (kept(x["url"]) or {}).get("status") != 200 and (kept(url.split("#")[0]) or {}).get("status") == 200:
            x["url"] = url.split("#")[0]  # another spelling of the address answered already
        if x["told"] == "guess":
            x["told"] = told  # a list that names it says more than a guess
        if name and name not in x["names"]:
            x["names"].append(name)
    mine = os.path.join(CACHE, f"leads-{cc}.txt")
    if os.path.exists(mine):
        for line in open(mine, encoding="utf-8"):
            if line.strip() and not line.startswith("#"):
                url, *told = line.split()
                add(url, told[0] if told else "")
    for i, url in told_by_hand().items():
        if i.startswith(cc + "-"):
            add(url, "known")
    more = os.path.join(CACHE, f"guess-{cc}.txt")
    if os.path.exists(more):
        for line in open(more, encoding="utf-8"):
            add(line.split()[0], "guess")
    old = os.path.join(ALL, "apac", "wd", cc.upper() + ".json")
    if os.path.exists(old):
        for x in json.load(open(old, encoding="utf-8")):
            add(x.get("web"), "wikidata", x.get("iLabel") or "")
    for e in json.load(gzip.open(STREAMS)):
        if (e["iso_3166_1"] or "").lower() == cc:
            add(e["url_homepage"], "radio-browser", e["name"] or "")
    for url, _, _ in website_leads.wikidata(cc, one_form).values():
        add(url, "known")
    return out


def barred(url):
    """A page that may not be a source: its host is closed to programs, or a source of that host is blocked (as tools/check.py has it)."""
    global _barred
    if _barred is None:
        _barred = {net.host_of(r["address"]) for r in db.blocked().values() if r["status"] in ("forbidden", "refuses-programs", "asked", "removed")}
    return db.closed(url) or net.host_of(url) in _barred or net.host_of(url).removeprefix("www.") in {r["host"] for r in db.table("lost_hosts")}


_barred = None


def kept_in_any_form(url):
    """The page as it was asked for: with or without www, as http or https; one that answered first."""
    rest = re.sub(r"^https?://(www\.)?", "", url)
    pages = [kept(url)] + [kept(way + rest) for way in ("https://www.", "https://", "http://www.", "http://")]
    return next((p for p in pages if p and p["status"] == 200), pages[0])


def told_by_hand():
    """station: page, of the lines "station is <address>" in data/_tables/website_decisions.txt: a person read the page and knows it to be this station's; the page still has to answer."""
    with open(os.path.join(db.REPO, "data", "_tables", "website_decisions.txt"), encoding="utf-8") as f:
        return {p[0]: p[2] for p in map(str.split, f) if len(p) == 3 and p[1] == "is"}


def by_eye(p):
    """A page that is all script says nothing to a program: its address then comes from a list alone."""
    return "read by eye" if len(p["title"]) > 4 or p["says"] else "a silent page"


def text_of(a):
    enc = re.search(rb"charset=[\"']?([\w-]+)", a.data[:4000])
    try:
        return a.data.decode(enc[1].decode() if enc else "utf-8", "replace")
    except LookupError:
        return a.data.decode("utf-8", "replace")


def digest(page, url):
    """The parts of a page the judge needs."""
    def words(v):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", v))).strip()
    t = re.sub(r"(?is)<!--.*?-->|<(script|style|svg|noscript)\b.*?</\1>", " ", page)
    title = re.search(r"(?is)<title[^>]*>(.*?)</title>", t)
    out = {"title": words(title[1])[:300] if title else "", "says": [], "text": words(re.sub(r"(?is)<title.*?</title>", " ", t))[:60_000]}
    for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
        k = (_attr(tag, "property") or _attr(tag, "name")).lower()
        if k in ("og:site_name", "application-name", "apple-mobile-web-app-title", "og:title", "description", "og:description"):
            v = words(_attr(tag, "content"))[:400]
            if v:
                out["says"].append([k, v])
    host, plan, live = domain(url), [], []
    for m in re.finditer(r"(?is)<a\b([^>]*)>(.*?)</a>", t):
        said, u = plain(words(m[2])), urllib.parse.urljoin(url, _attr("<a " + m[1] + ">", "href")).split("#")[0]
        if u.startswith("http") and domain(u) == host and u.rstrip("/") != url.rstrip("/") and not re.search(r"\s", u):
            if re.fullmatch(r"(nossa |a |our |the |la |nuestra )?(programacao|programacion|program(me)? (schedule|guide|grid|lineup)|schedule|programas|programs|programmes|grade( de programacao)?|parrilla)", said):
                plan.append(u)
    for tag in re.findall(r"(?is)<(?:audio|source)\b[^>]*>", page):
        u = _attr(tag, "src")
        if re.match(r"https?://\S+$", u) and not re.search(r"\.(mp4|webm|ogv|jpe?g|png|webp)|/wp-content/", u, re.I):
            live.append(u)
    out["schedule"] = list(dict.fromkeys(plan))[:3]
    out["stream"] = list(dict.fromkeys(live))[:3]
    return out


def page_file(url):
    return os.path.join(CACHE, "pages", hashlib.sha1(url.encode()).hexdigest()[:20] + ".json.gz")


def kept(url):
    try:
        with gzip.open(page_file(url), "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, EOFError, ValueError):  # not asked yet, or cut off while it was written
        return None


def asked(url):
    """Asked before. A page left out when rules about other programs still counted for us (no "rule" in its file) is asked again."""
    p = kept(url)
    return bool(p) and (p["why"] != "robots.txt" or "rule" in p)


def wanted(cc):
    """Can this lead be a station that has no website yet? By a word of its name, its frequency or its town in the name the list gives or in the address: spares thousands of web radios a request."""
    every = [s for s in stations(cc).values() if not s["has"]]
    words = {w for s in every for n in s["spoken"] for w in tokens(n) if len(w) > 2}
    joined = {"".join(tokens(n)) for s in every for n in s["spoken"]} - {""}
    towns = {w for s in every for _, where, _ in s["on"] for w in where if len(w) > 3}
    on = {k for s in every for k, _, _ in s["on"]}
    calls = {c.lower() for s in every for c in s["calls"]}

    def may(x):
        said = " ".join(x["names"]) + " " + re.sub(r"[-_/.?=&]+", " ", x["url"])
        own, host = set(tokens(said)), re.sub(r"[^a-z0-9]", "", net.host_of(x["url"]).removeprefix("www."))
        return x["told"] == "known" or not x["names"] or bool(own & (words | calls)) or bool({k for n in x["names"] for k in khz_in(n)} & on) or any(w == own or len(w) > 3 and w in host for w in joined) or any(t in plain(said) for t in towns)
    return may


def fetch(cc, part=None):
    """part "1/2": only the sites that fall to this one of two processes, so that no host is asked by both."""
    groups, may, left = collections.defaultdict(list), wanted(cc), 0
    for x in leads(cc).values():
        if not may(x):
            left += 1
        elif not asked(x["url"]):
            groups[domain(x["url"])].append(x["url"])
    if part:
        mine, of = map(int, part.split("/"))
        groups = {d: u for d, u in groups.items() if int(hashlib.sha1(d.encode()).hexdigest(), 16) % of == mine - 1}
    print(cc, sum(map(len, groups.values())), "pages of", len(groups), "sites to ask;", left, "addresses in the lists are no station still wanted", flush=True)
    ask_all(cc, groups)


def ask_all(cc, groups):
    """[groups]: domain -> its addresses, asked one after the other; twelve domains at a time. A page that once answered stays when the site does not answer now."""
    count = collections.Counter()

    def one(urls, job):
        for url in urls[:80]:
            job.update(url=url, since=time.monotonic())
            a = net.get(url, limit=3_000_000, timeout=15)
            if a.status == 0 and url.startswith("http://") and a.why not in ("no such host", "needs a contact"):
                a = net.get("https://" + url[7:], limit=3_000_000, timeout=15)
            if job.get("left"):
                return
            r = {"url": url, "final": a.url or url, "status": a.status, "why": a.why, "seen": DAY, "rule": "own name and *"}
            if a.status == 200:
                r.update(digest(text_of(a), a.url or url))
            if a.status == 200 or (kept(url) or {}).get("status") != 200:
                with gzip.open(page_file(url), "wt", encoding="utf-8") as f:
                    json.dump(r, f, ensure_ascii=False)
            count[a.status if a.status > 0 else a.why] += 1
    os.makedirs(os.path.join(CACHE, "pages"), exist_ok=True)
    todo, busy, begun = sorted(groups.values(), key=len), [], 0

    def work(job):
        while not job.get("left"):
            try:
                urls = todo.pop()
            except IndexError:
                return
            try:
                one(urls, job)
            except Exception as e:  # one odd page does not end the run
                print(cc, urls[0], type(e).__name__, e, flush=True)
    while todo or any(t.is_alive() for t, _ in busy):
        for t, job in busy:
            if t.is_alive() and time.monotonic() - job.get("since", time.monotonic()) > 120:  # a stream without end, or "come back in 15 minutes": the site is left
                job["left"] = True
                with gzip.open(page_file(job["url"]), "wt", encoding="utf-8") as f:
                    json.dump({"url": job["url"], "final": job["url"], "status": 0, "why": "too slow", "seen": DAY, "rule": "own name and *"}, f)
                count["too slow"] += 1
        busy = [(t, job) for t, job in busy if t.is_alive() and not job.get("left")]
        while todo and len(busy) < 12:
            job = {}
            t = threading.Thread(target=work, args=(job,), daemon=True)
            busy.append((t, job))
            t.start()
        time.sleep(0.5)
        if len(groups) - len(todo) >= begun + 200:
            begun = len(groups) - len(todo)
            print(cc, begun, "sites", dict(count.most_common(6)), flush=True)
    print(cc, "done", dict(count), flush=True)


LATIN = set("mx co pe cl ar uy py bo ec ve cr gt sv hn ni pa do cu br".split())


def guess(cc):
    """guess-<cc>.txt: for every station without a page, the address its name would have in the country, and the home of a site found only by a page inside it.
    An address is only a place to look: judge() asks the page for the same proof as any other."""
    ends = {"gb": ["co.uk", "com"], "au": ["com.au", "org.au"], "nz": ["co.nz"], "ie": ["ie", "com"], "us": ["com"], "fr": ["fr", "com"], "ca": ["ca", "com"], "mx": ["com.mx"], "za": ["co.za"], "ua": ["ua", "com.ua"], "br": ["com.br"], "ar": ["com.ar"], "co": ["com.co", "com"], "pe": ["pe", "com.pe"],
            "uy": ["com.uy"], "py": ["com.py"], "bo": ["com.bo", "com"], "ph": ["com.ph", "com"], "in": ["in", "com"], "tr": ["com.tr"], "gh": ["com"], "th": ["com"], "ug": ["co.ug", "com"], "ve": ["com.ve"],
            "ec": ["ec", "com.ec"], "cr": ["com"], "gt": ["com"], "sv": ["com"], "hn": ["com"], "ni": ["com"], "pa": ["com"], "do": ["com"], "il": ["co.il"], "kr": ["co.kr"], "jp": ["jp"], "tw": ["com.tw"], "my": ["com.my", "my"], "ci": ["ci", "com"]}.get(cc, [cc])
    german = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "ø": "o", "æ": "ae", "å": "a"} if cc in ("de", "at", "ch", "li") else {"ø": "o", "æ": "ae", "å": "a", "ł": "l", "đ": "d", "ß": "ss", "ı": "i"})
    if cc == "ua":
        german |= str.maketrans({"г": "h", "и": "y", "щ": "shch", "ї": "i", "й": "i"})
    with open(os.path.join(CACHE, f"found-{cc}.json"), encoding="utf-8") as f:
        found = json.load(f)
    out, done = {}, {h["station"] for h in found}
    for h in found:
        u = urllib.parse.urlsplit(h["url"])
        if not h["has"] and h["near"].startswith("name: ") and (len(u.path) > 1 or u.hostname not in (domain(h["url"]), "www." + domain(h["url"]))):
            name = re.sub(r"[^a-z0-9]", "", domain(h["url"]).split(".")[0])
            if any(name in ("".join(re.findall("[a-z0-9]+", plain(n.lower().translate(german)))), "".join(tokens(n.lower().translate(german)))) for n in [h["name"]]):
                out[f"https://www.{domain(h['url'])}/"] = "home"
    for s in stations(cc).values():
        if s["has"] or s["id"] in done:
            continue
        for n in s["spoken"][:2] if cc == "au" else ():
            if m := re.fullmatch(r"(\d[A-Z]{2,3})(?: FM| AM)?", n):
                for end in (".com.au", ".org.au", "fm.com.au", ".com"):
                    out[f"https://www.{m[1].lower()}{end}/"] = "call sign"
            elif m := re.fullmatch(r"ABC (?:Radio )?([A-Z][A-Za-z ]+)", n):
                out[f"https://www.abc.net.au/{m[1].lower().replace(' ', '')}/"] = "name"
        for c in s["calls"] if cc in ("us", "ca") else ():  # a repeater (W225AH, VF2083, CBXZ-FM-1) has no page of its own
            c = c.lower().removesuffix("-fm").removesuffix("-am")
            low = c.endswith("-lp")
            c = c.removesuffix("-lp")
            if re.fullmatch(r"[kw][a-z]{2,3}|c[f-k][a-z]{2}", c):
                for end in {"us": ["lp.org", ".org", ".com"] if low else [".com", ".org", "fm.com"], "ca": [".ca", "fm.ca", ".com"]}[cc]:
                    out[f"https://www.{c}{end}/"] = "call sign"
        for n in s["spoken"][:2]:
            words = re.findall("[a-z0-9]+", plain(re.sub(r"[&+]", " ", n).lower().translate(german)))
            if cc in LATIN and 5 <= len("".join(words)) and len(words) <= 3 and not {"radio", "fm", "emisora", "estereo", "stereo"} & set(words):
                out[f"https://www.radio{''.join(words)}.{ends[0]}/"] = "name"
            if len("".join(words)) >= 5 and len(words) <= 5 and "/" not in n and (len(words) > 1 or len(words[0]) >= 6):
                for e in ends:
                    out[f"https://www.{''.join(words)}.{e}/"] = "name"
                if len(words) > 1:
                    out[f"https://www.{'-'.join(words)}.{ends[0]}/"] = "name"
    before = os.path.join(CACHE, f"guess-{cc}.txt")
    if os.path.exists(before):  # what an earlier run found this way still needs its address in the list
        with open(before, encoding="utf-8") as f:
            out = dict(x.split(maxsplit=1) for x in f.read().splitlines() if x.strip()) | out
    with open(os.path.join(CACHE, f"guess-{cc}.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{u} {why}\n" for u, why in sorted(out.items()))
    print(cc, len(out), "addresses to look at")


def tokens(t):
    return [w for w in re.findall(r"[a-z0-9]+", plain(t)) if w not in STOP and not re.fullmatch(r"\d+(fm|am)?", w)]


WORD = r"[^\W_]+(?:'[^\W_]+)?"


def places(site, region):
    out = [p for p in re.split(r"[/,(]| - ", plain(site).replace(")", "")) if len(p.strip()) >= 3]
    out += [re.sub(r"\s+city$|^city of |^ciudad de ", "", p.strip()) for p in out]
    for r in region.split():
        out += CAPITALS.get(r, []) if site else []
    return {" ".join(re.findall(WORD, p)) for p in out} - {""}


def mast_town(cc, site):
    """Poland writes "Chełm Kumowa Dolina": the town, then its mast."""
    word = plain(site).split(" ")[0]
    return {word} if cc == "pl" and len(word) >= 4 and word not in ("gora", "góra", "nowy", "nowa", "nowe", "stary", "stara", "stare", "biała", "wielka", "czarna", "swiety", "swieta", "zielona", "jelenia", "ostrow", "dolina") else set()


def stations(cc):
    also = collections.defaultdict(list)
    for r in db.read(cc, "names"):
        if r["kind"] != "short" and r["src"] != "own-websites":  # what this tool found itself proves nothing
            also[r["station"]].append(r["name"])
    region = {r["code"]: {plain(n) for n in (r["name"], r["name_latin"]) if n} for r in db.read(cc, "regions")}
    has = {r["station"] for r in db.read(cc, "facts") if r["website"] and r["src"] != "own-websites"}
    out, area = {}, {}
    for s in db.read(cc, "stations"):
        area[s["id"]] = s.get("area") or s.get("regional") or ""
        if not s["until"] and not s["replaced_by"]:
            out[s["id"]] = dict(id=s["id"], name=s["name"], owner=s["owner"], kind=s["kind"], names=[s["name"]] + also.get(s["id"], []), on=[], calls=set(), areas=set(), has=bool(s["website"]) or s["id"] in has)
    for system in ("fm", "am"):
        for b in db.read(cc, system):
            s = out.get(b["station"])
            if s and not b["until"] and b["freq_khz"]:
                s["areas"] |= {n for c in b["region"].split() for n in region.get(c, ())}
                s["on"].append((int(b["freq_khz"]), places(b["site"], b["region"]) | mast_town(cc, b["site"]), b["site"]))
                if b["callsign"]:
                    s["calls"].add(b["callsign"].upper())
    served = {(m["ecc"], m["eid"]): m.get("area") or m.get("label") or "" for m in db.read(cc, "ensembles")}
    zone = collections.defaultdict(list)
    for d in db.read(cc, "dab"):
        zone[d["station"]].append(served.get((d["ecc"], d["eid"]), ""))
    for s in out.values():
        said = " / ".join(zone[s["id"]] + [area.get(s["id"], "")])
        s["zone"] = {p.strip() for p in re.split(r"\s*(?:[/,;:&()]| and | og | und | et | y | e )\s*", plain(said)) if len(p.strip()) >= 4 and not VAGUE.search(p)} | s["areas"] | {w for _, where, _ in s["on"] for w in where}
        s["calls"] |= {n.upper() for n in s["names"] if cc == "ph" and re.fullmatch(r"D[WXYZ][A-Z]{2}(-(FM|AM))?", n) or LICENCE.fullmatch(n) and n.startswith("ZY")}
        s["calls"] = {re.sub(r"-(FM|AM)$", "", c) for c in s["calls"]}
        names = [n for n in s["names"] if not (db.CALL_SIGN.fullmatch(n) and cc in ("us", "ca", "mx") or LICENCE.fullmatch(n) or n.upper() in s["calls"] or HOLDER.search(n)
                                               or s["owner"] and db.plain_name(n) == db.plain_name(s["owner"]))]
        s["spoken"] = [n for n in names if tokens(n)]
        s["weak"] = not names
    return out


VAGUE = re.compile(r"\d|\b(dab|fm|areas?|small.scale|region\w*|local\w*|lokal\w*|national\w*|digital|multiplex|riksblokk|norway|suisse|schweiz|deutschland|france|uk|mux|smc|dig|srg)\b")
NUMBER = re.compile(r"(?<![\d.,/:-])(\d{2,3})(?:[.,](\d)0?)?(?![\d/:]|[.,]\d)")
AM = re.compile(r"(?<![\d.,/:-])(\d{3,4})(?![\d/:]|[.,]\d)")


def frequencies(t):
    """[(kHz, start, end)] for numbers written as a frequency: with FM, MHz, AM or kHz beside them."""
    out = []
    for m in NUMBER.finditer(t):
        khz = int(m[1]) * 1000 + int(m[2] or 0) * 100
        after, before = t[m.end():m.end() + 6], t[max(0, m.start() - 5):m.start()]
        if 76_000 <= khz <= 108_000 and (re.match(r"\s?-?(fm|mhz|f\.m)", after) or re.search(r"\bfm:?\s?$", before)):
            out.append((khz, m.start(), m.end()))
    for m in AM.finditer(t):
        khz = int(m[1])
        after, before = t[m.end():m.end() + 6], t[max(0, m.start() - 5):m.start()]
        if 520 <= khz <= 1710 and (re.match(r"\s?-?(am\b|khz|a\.m)", after) or re.search(r"\bam:?\s?$", before)):
            out.append((khz, m.start(), m.end()))
    return out


def towns_in(t, towns):
    """[(town, start, end)]: every place of the country's stations that the text names, the longest at each word."""
    words, out, n = [(m[0], m.start(), m.end()) for m in re.finditer(WORD, t)], [], 0
    while n < len(words):
        for k in (5, 4, 3, 2, 1):
            name = " ".join(w for w, _, _ in words[n:n + k])
            if n + k <= len(words) and name in towns:
                out.append((name, words[n][1], words[n + k - 1][2]))
                n += k - 1
                break
        n += 1
    return out


def strong(name):
    """A name that few share: a word of its own of four letters, or two words."""
    return len("".join(tokens(name))) >= 4


def fits_label(name, label, squeezed):
    own = tokens(name)
    return bool(own) and (set(own) <= set(tokens(label)) or len("".join(own)) >= 5 and "".join(own) in squeezed)


# Countries whose lists have few frequencies and towns: there a name that only one station of the country has, on a page of that country which calls itself so, is taken when
# the page also names a place the station serves (level 3), or when the list has no place at all or dozens (level 1: page and open list agree).
BY_NAME = set("de at ch fr be nl gb ie dk no se fi es it pt pl ro cz sk hu si hr rs ba me mk al xk bg md ua ee lv lt is lu mt cy au nz by".split())
LAND = dict(de="deutschland", at="osterreich", ch="schweiz|suisse|svizzera", fr="france", be="belgi|vlaanderen|wallonie|bruxelles", nl="nederland", gb="united kingdom|england|scotland|northern ireland|cymru", ie="ireland", dk="danmark", no="norge", se="sverige", fi="suomi", es="espana", it="italia", pt="portugal",
            cz="ceska", sk="slovensk", hu="magyarorszag", si="slovenij", hr="hrvatsk", rs="srbij", ba="bosn", mk="македониј", bg="българия", ua="украін", ee="eesti", lv="latvij", lt="lietuv", au="australia", nz="new zealand",
            ar="argentina", br="brasil", cl="chile", uy="uruguay", pe="peru", ph="philippines", gh="ghana", za="south africa", tr="turkiye", pl="polska", ro="romania", id="indonesia", gr="greece")


def key(name):
    """The words of a name for telling two apart: numbers count (WDR 2, WDR 3; hr3 = hr 3), a frequency, "radio" and "FM" do not."""
    said = re.sub(r"\b\d{2,3}[.,]\d\b", " ", plain(name).replace("ø", "o").replace("æ", "ae").replace("ß", "ss").replace("ł", "l"))
    return frozenset(w for w in re.findall(r"[^\W\d_]+|\d+", said) if w not in ("radio", "fm", "am", "dab", "the", "le", "la", "der", "die", "das", "and", "und", "et"))


def pieces(p):
    """The names a page gives itself: the parts of its title and site names, each as the set of its words (radio and the like left out), and its domain as one word."""
    out = set()
    for v in [p["title"]] + [v for k, v in p["says"] if "description" not in k]:
        for x in [v] + re.split(r"\s+[-–—|•·:»]+\s+|\s*[|•»:]\s*|[-–—,]\s", v):
            x = re.sub(r"(?i)\b(home ?page|home|accueil|startseite|start|forside|inicio|in[ií]cio|welcome to|bienvenue( sur)?|willkommen( bei)?|official|site|website|webradio|web|online|live|en direct|[ée]couter|listen|(im )?live ?stream|officiel|hem|index|dab\+?)\b", " ", x)
            if key(x):
                out.add(key(x))
                if "BBC" in v and "BBC" not in x:  # "Radio 2 - Listen Live - BBC Sounds"
                    out.add(key("BBC " + x))
    name = re.sub(r"[^a-z0-9]", "", domain(p["final"]).rsplit(".", 1)[0].removesuffix(".co").removesuffix(".com").removesuffix(".org"))
    return out, {name, name.removeprefix("radio"), name.removesuffix("radio"), name.removesuffix("fm"), name.removeprefix("radio").removesuffix("fm"), name.removesuffix("online")}


# Broadcasters whose own site holds a page for each of their stations: the page's title is enough, though it does not name the town.
NETWORKS = set("""bbc.co.uk hellorayo.co.uk viaplayradio.se radioplay.se rayo.dk rayo.no rayofinland.fi lydenavradio.no nationplayer.com globalplayer.com premier.plus radiofrance.fr ici.fr ndr.de wdr.de br.de mdr.de swr.de rbb-online.de orf.at srf.ch
    rts.ch rsi.ch rtbf.be vrt.be npo.nl rtve.es cadenaser.com cope.es ondacero.es raiplaysound.it rtp.pt dr.dk nrk.no sverigesradio.se yle.fi rte.ie polskieradio.pl rozhlas.cz
    stvr.sk mediaklikk.hu rnz.co.nz abc.net.au sbs.com.au""".split())
UMLAUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "ø": "oe", "æ": "ae", "å": "aa"})


def spelled(name):
    """The name as a domain would write it."""
    out = set()
    for n in (plain(name.lower().replace("ø", "o").replace("æ", "ae").replace("ł", "l")), plain(name.lower().translate(UMLAUT))):
        for m in (n, re.sub(r"&|\+", " and ", n)):
            out.add("".join(re.findall("[a-z0-9]+", m)))
    return out - {""}


TAKEN = re.compile(r"(?i)casino|เย็ด|โป๊|สล็อต|บาคาร่า|官网|官方网站|situs (online|resmi|slot)|link alternatif|strawberry farm|liability insurance|has moved!|decisiones diarias|informasi berita harian|melodi kehidupan|dispon[ií]vel para aquisi|checking your browser|captcha|just a moment|\btogel\b|\btoto\b|totomenang|\bslots?\b|\bpoker\b|bookmaker|sportsbook|apuestas|paris sportif|sportwetten|\bbetting\b|popular online games|"
                   r"\bescort|porn|viagra|payday loan|domainmarket|4l.com|expireddomains|domain (owner|is )?for|account suspended|suspendedpage|cuenta suspendida|conta suspensa|namebright|domain name [a-z0-9]+.com|spaceship.com|bluehost[.]com|^index of /|welcome to nginx|"
                   r"(is|est|esta|está) (for sale|a vendre|à vendre|a venda|à venda|en venta)|domaine? .{0,20}(a vendre|à vendre|zu verkaufen|te koop)|na sprzeda[zż]|buy this domain|domain welcome page")


def is_radio(p, listed):
    """The page is a radio's: it says so in its title or site name, or several times in its text; once is enough when a list of radios names the page. An address that a gambling page or a shop took over is not."""
    named = " | ".join([p["title"]] + [v for _, v in p["says"]])
    if TAKEN.search(named):
        return False
    said = plain(named + " " + p["text"])
    words = re.findall(r"\b(?:web)?radio\w*|\bfm\b|\d{2,3}[.,]\d ?fm\b|\bdab\b|\bmhz\b|\br[ae]di[oy]\b|радио|радіо|ραδιο", said)
    return bool(re.search(r"(?i)r[aáà]d[iíy]o|radyo|\bfm\b|\dfm|\w{3}fm\b|\bdab\b|радио|радіо", named)) or bool(re.search(r"(?i)antenne|\w*welle\b", named)) or len(words) >= (1 if listed else 4)


def own_word(name, areas):
    """A name that is more than a town, a region or words every station uses."""
    left = [w for w in key(name) if w not in COMMON and w not in areas]
    return len("".join(left)) >= 4 or len(key(name)) > 1 and any(w.isalpha() for w in left)


def judge(cc):
    every = stations(cc)
    called, spellings = collections.defaultdict(set), collections.defaultdict(set)
    for s in every.values():
        for n in s["spoken"]:
            called[key(n)].add(s["id"])
            spellings[s["id"]] |= {w for m in (n, re.sub(r"(?i)^radio | radio$", "", n)) for w in spelled(m) if len(w) >= 3}
    towns = {w for s in every.values() for _, where, _ in s["on"] for w in where} - {"radio", "central", "nova", "san", "santa", "online", "live", "saude", "feliz", "alegria", "progresso", "esperanca", "liberdade"}
    by_call = collections.defaultdict(list)
    for s in every.values():
        for c in {c.split("-")[0] for c in s["calls"]}:
            by_call[c].append(s)
    on, of_town, of_places = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(set)
    for s in every.values():
        for khz, where, site in s["on"]:
            on[khz].append((s, where, site))
            for w in where:
                of_town[w].append((s, khz, site))
                of_places[s["id"]].add(w)
    with open(os.path.join(db.REPO, "data", "_tables", "website_decisions.txt"), encoding="utf-8") as f:
        looked = {line.split()[0] for line in f if line.split()[1:2] == ["yes"]}  # a person found the page to be this station's
    areas = {w for r in db.read(cc, "regions") for w in tokens(r["name"] + " " + r["name_latin"])}
    hits, unsure, count = collections.defaultdict(list), [], collections.Counter()
    for x in leads(cc).values():
        p = kept(x["url"])
        if not p:
            continue
        if TAKEN.search(" | ".join([p.get("title", ""), p["final"]] + [v for q, v in p.get("says", []) if "description" not in q])):  # sold, or gone: the station's name may still be on it
            count["somebody else's now"] += 1
            continue
        if barred(p["final"]):  # closed since it was read
            count["no program"] += 1
            continue
        if p["status"] != 200:
            count["no answer or refused"] += 1
            continue
        host = net.host_of(p["final"])
        if NOT_OWN.search("." + host) or SHARED.search(host) or DIRECTORY.search(host) or PARKED.search(p["title"] + " " + p["text"][:3000]):
            count["not a station's own"] += 1
            continue
        head = " | ".join([p["title"]] + [v for _, v in p["says"]])
        label = plain(re.sub("(?i)listen live", "", " | ".join([p["title"]] + [v for k, v in p["says"] if "description" not in k])) + " | " + host)
        raw = head + " | " + p["text"]
        t = plain(raw)
        said = frequencies(t)
        head_end = len(plain(head)) + 3
        squeezed = re.sub(r"[^a-z0-9]", "", label)
        address = plain(re.sub(r"[-_/.?=&]+", " ", urllib.parse.unquote(urllib.parse.urlsplit(p["final"]).path + " " + urllib.parse.urlsplit(p["final"]).query)))
        in_head = {w for w, _, _ in towns_in(t[:head_end] + " | " + address, towns)}
        written, capitals = collections.defaultdict(list), set(re.findall(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]{2,6}(?![A-Za-z0-9])", raw))
        for w, c, d in towns_in(t, towns) if said or x["names"] else ():
            written[w].append((c, d))
        titled = [k for k, _, _ in frequencies(plain(p["title"]))]
        fits, own_land = {}, host.endswith((".uk", ".wales", ".scot") if cc == "gb" else "." + cc) or any(w in t for w in LAND.get(cc, "-").split("|"))
        for khz, a, b in said:
            beside = [(max(a - e, c - b, 0), w) for w, c, e in towns_in(t[max(0, a - 150):b + 150], towns) for c, e in [(c + max(0, a - 150), e + max(0, a - 150))]]
            nearest = {w for d, w in beside if d <= min(beside)[0] + 3}
            for s, where, site in on.get(khz, ()):
                near, many = 10 ** 6, len({k for k, _, _ in said})
                for w in where:
                    for c, d in written.get(w, ()):
                        near = min(near, 0 if c < head_end and (a < head_end or many <= 2) else max(a - d, c - b, 0))
                call = next((c for c in s["calls"] if c in capitals), "")
                named = next((n for n in s["spoken"] if fits_label(n, label, squeezed)), "")
                level = 0
                if call:
                    level = 4
                elif named and near < 10 ** 6 and (many <= 4 or near <= 80):
                    level = 3
                elif named and many <= 2 and not in_head and strong(named) and (own_land or any(n in t for n in s["areas"])) and not any(o["id"] != s["id"] and (o["weak"] or any(same_brand(m, named, set()) for m in o["spoken"]))
                                                                                       for o, _, _ in on[khz]):
                    level, near = 3, 999
                elif s["weak"] and RADIO.search(label) and (many <= 2 and (near <= 150 or in_head & where or s["id"] in looked and near < 10 ** 6) or near <= 40):
                    level = 2
                elif not s["weak"] and near <= 150 and many <= 2 and RADIO.search(label):
                    level = -1  # the right frequency and town under another name
                if 0 < level < 4 and (in_head and not in_head & where if a < head_end or many <= 2 else nearest and not nearest & where):
                    level = -1  # the page speaks of another town
                if 0 < level < 4 and titled and not any(k == khz or k % 1000 == 0 and k // 1000 == khz // 1000 for k in titled):
                    level = -1  # the page of a sister station, by the frequency in its title
                if level and abs(level) > abs(fits.get(s["id"], (0,))[0]):
                    said_as = raw if len(raw) == len(t) else t
                    fits[s["id"]] = (level, khz, site, said_as[max(0, a - 60):b + 60], many, call or named, near)
        if not said and in_head:
            def apart(n, where):  # the words of the name that are not the town's or the region's
                return [w for w in tokens(n) if w not in areas and w not in COMMON and not any(w in x.split() or x.startswith(w) for x in where)]
            here = [(s, khz, site) for w in in_head for s, khz, site in of_town.get(w, ())
                    if any(len("".join(apart(n, of_places[s["id"]]))) >= 4 and set(tokens(n)) <= set(tokens(label)) for n in s["spoken"])]
            told = {k for n in x["names"] for k in khz_in(n)}
            here = [(s, khz, site) for s, khz, site in here if not told or khz in told]
            if len({s["id"] for s, _, _ in here}) == 1:
                s, khz, site = here[0]
                fits[s["id"]] = (3, khz, site, "title or address: " + p["title"][:80], 1, "", 0)
        if not any(f[0] > 0 for f in fits.values()):
            for n in x["names"]:
                fit = {}
                for khz in khz_in(n):
                    for s, where, site in on.get(khz, ()):
                        places_said = {w for w, _, _ in towns_in(plain(n) + " | " + t[:head_end] + " | " + address, towns)}
                        if places_said & where and not places_said - where and any(w in written for w in where)                                 and same_brand(n, label, {str(khz // 100), str(khz // 1000), str(khz)} | {k for w in where for k in w.split()})                                 and (s["weak"] or any(same_brand(m, n, set()) for m in s["spoken"])):
                            fit[s["id"]] = (1, khz, site, "list: " + n, 1, n, 0)
                if len(fit) == 1:
                    fits = {**fits, **fit}
        if cc in ("us", "ca") and not any(f[0] > 0 for f in fits.values()) and RADIO.search(label):
            for call in set(re.findall(r"\b[KWC][A-Z]{3}\b", p["title"])):  # the call sign is the page's title: then the frequency as a bare number, or the town, anywhere on it is enough
                for s in by_call.get(call, ()):
                    for khz, where, site in s["on"]:
                        if titled and khz not in titled:
                            continue
                        bare = f"{khz / 1000:.1f}" if khz > 2000 else str(khz)
                        if re.search(r"(?<![\d.,])" + re.escape(bare) + r"(?![\d.,]\d|\d)", raw) or not said and any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", t) for w in where if len(w) >= 4):
                            fits[s["id"]] = (4, khz, site, "title: " + p["title"][:80], 1, call, 0)
                            break
        if cc in BY_NAME and not any(f[0] > 0 for f in fits.values()) and (own_land or x["told"] == "radio-browser") and is_radio(p, x["told"] != "guess"):
            said_names, domains = pieces(p)
            by_title = {i for k in said_names for i in called.get(k, ())}
            by_domain = {i for i, them in spellings.items() if them & domains}
            sure = {i for i in by_title | by_domain if any(own_word(n, areas | set(towns)) for n in every[i]["spoken"]) and (own_land or any(key(n) == key(m) for n in every[i]["spoken"] for m in x["names"]))}
            here = [i for i in sure | by_title & by_domain if not (titled and every[i]["on"] and not {k for k, _, _ in every[i]["on"]} & set(titled))]
            if len(here) > 1 and len(by_title & by_domain & set(here)) == 1:
                here = list(by_title & by_domain & set(here))
            if len(here) == 1 and len(called[key(every[here[0]]["name"])]) == 1:
                s = every[here[0]]
                place = next((z for z in sorted(s["zone"], key=len, reverse=True) if re.search(r"(?<![^\W_])" + re.escape(z) + r"(?![^\W_])", t)), "")
                wide = len({w for _, where, _ in s["on"] for w in where}) >= 8
                exact = own_land and s["id"] in by_title and any(w in domains for n in s["spoken"] for w in spelled(n)) and not in_head - s["zone"]  # title and address both are the station's whole name
                exact |= s["id"] in by_title and domain(p["final"]) in NETWORKS or s["id"] in looked
                if (place or wide or exact or not s["zone"]) and (place or exact or s["id"] in by_domain or max(len(key(n)) for n in s["spoken"]) > 1):  # one common word (Magic, Rock) needs the domain too
                    fits[s["id"]] = (3 if place else 1, 0, place, "name: " + p["title"][:80], 1, "", 0)
                else:
                    fits[s["id"]] = (-1, 0, "", "name: " + p["title"][:80], 1, "", 0)
        if len({plain(every[i]["owner"] or i) for i, f in fits.items() if f[0] > 0}) > 3:
            count["a directory"] += 1
            continue
        best = collections.defaultdict(list)
        for i, f in fits.items():
            best[f[1]].append((f[0], i))
        for khz, them in best.items():
            top = max(them)[0]
            those = [i for level, i in them if level == top]
            if 0 < top < 4 and len(those) > 1:  # the town written closest to the frequency
                close = min(fits[i][6] for i in those)
                those = [i for i in those if fits[i][6] == close]
            site = fits[those[0]][2]
            # A network's list may name two of its stations on one frequency, each beside its town.
            siblings = top > 0 and fits[those[0]][4] > 4 and len({plain(every[i]["owner"] or i) for i in those}) == 1 and all(fits[i][6] <= 40 for i in those)
            if top < 0 and any(u["why"] == "another name" and u["khz"] == khz and u["stations"] == those for u in unsure):
                continue
            if top < 0 or len(those) > 1 and top < 4 and not siblings:
                unsure.append(dict(url=p["final"], title=p["title"], why="another name" if top < 0 else "several stations", khz=khz, site=site, stations=those))
                continue
            for i in those:
                f = fits[i]
                hits[i].append(dict(station=i, name=every[i]["name"], owner=every[i]["owner"], weak=every[i]["weak"], has=every[i]["has"], level=f[0], khz=khz, site=site, near=f[3], many=f[4],
                                    proof=f[5], url=p["final"], told=x["told"], names=x["names"][:4], title=p["title"], says=p["says"], schedule=p["schedule"], stream=p["stream"], seen=p["seen"]))
        count["a station found" if any(f[0] > 0 for f in fits.values()) else "no proof"] += 1
    found = []
    for i, url in told_by_hand().items():
        p = kept_in_any_form(url) if i in every else None
        if p and p["status"] == 200 and not barred(p["final"]) and not TAKEN.search(p["title"]):
            hits[i] = [dict(station=i, name=every[i]["name"], owner=every[i]["owner"], weak=every[i]["weak"], has=every[i]["has"], level=4, khz=0, site="", near=by_eye(p), many=1, proof="", url=p["final"],
                            told="known", names=[], title=p["title"], says=p["says"], schedule=p["schedule"], stream=p["stream"], seen=p["seen"])]
    for i, them in hits.items():
        def about(h):  # the page's title or address says the town, the call sign or the frequency
            said = plain(h["title"] + " " + h["url"].split("/", 3)[-1])
            return not RADIO.search(said), not any(w and plain(w) in said for w in (h["site"], re.sub(" City$", "", h["site"]), h["proof"] if h["level"] == 4 else "", f"{h['khz'] / 1000:g}"))
        def own(h):  # by name: the site named like the station first, then the shortest address
            name = re.sub(r"[^a-z0-9]", "", domain(h["url"]).split(".")[0])
            words = "".join(re.findall("[a-z0-9]+", plain(h["name"])))
            return name not in spelled(h["name"]) | {"".join(tokens(h["name"])), words.replace("radio", "")}
        if any(h["near"].startswith("name: ") for h in them):
            about = own
        them.sort(key=lambda h: (-h["level"], about(h), h["many"], len(h["url"]), h["url"]))
        if about is own:  # the same site's home page, when it too says the name
            home = [h for h in them if domain(h["url"]) == domain(them[0]["url"]) and h["url"].count("/") == 3 and h["url"].endswith("/") and h["near"].startswith("name: ")]
            if home and domain(them[0]["url"]) not in NETWORKS:
                them[0] = dict(them[0], **{k: home[0][k] for k in ("url", "title", "says", "schedule", "stream", "seen")})
        top = [h for h in them if h["level"] == them[0]["level"]]
        top = [h for h in top if about(h) == about(top[0])]
        if about is own and len({domain(h["url"]) for h in top}) > 1:  # both are the station's by name: the one a list names, in the country's own domain, with a home page
            better = lambda h: (h["told"] == "guess", not domain(h["url"]).endswith("." + ("uk" if cc == "gb" else cc)), h["url"].count("/") > 3)  # noqa: E731
            top = [h for h in top if better(h) == min(map(better, top))]
            them.sort(key=lambda h: h not in top)
        if len({domain(h["url"]) for h in top}) > 1 and top[0]["level"] < 4:
            unsure.append(dict(why="several pages", stations=[i], khz=top[0]["khz"], site=top[0]["site"], url=" ".join(dict.fromkeys(h["url"] for h in top))[:400], title=top[0]["title"]))
            continue
        found.append(them[0])
    second_look(cc, every, found, unsure)
    found.sort(key=lambda h: h["station"])
    unsure.sort(key=lambda h: (h["stations"], h["url"]))
    for name, rows in (("found", found), ("unsure", unsure)):
        with open(os.path.join(CACHE, f"{name}-{cc}.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
    print(cc, dict(count), "| found", len(found), "new", sum(not h["has"] for h in found), "unsure", len(unsure), collections.Counter(h["level"] for h in found if not h["has"]))


def one_form(t):
    return flat(plain(t))


def second_look(cc, every, found, unsure):
    """Adds to [found] what tools/website_leads.py can prove for the stations still without a page, and writes listed-<cc>.json."""
    with open(os.path.join(db.REPO, "data", "_tables", "website_decisions.txt"), encoding="utf-8") as f:
        no = {line.split()[0] for line in f if line.split()[1:2] == ["no"]}
    done, pages, refusing = {h["station"] for h in found} | no, {}, set()
    used = {h["url"] for h in found if h["level"] < 4}  # a page a person gave to one station can be its sister's as well
    answers, closed = set(), set()
    for x in leads(cc).values():
        p = kept(x["url"])
        if db.closed(x["url"]):
            closed.add(net.host_of(x["url"]).removeprefix("www."))
        elif p and (p["status"] in (403, 401, 429) or p["status"] == -1 and p["why"] in ("robots.txt", "refused before")):
            refusing.add(net.host_of(x["url"]).removeprefix("www."))
        elif p and p["status"] == 200:
            answers.add(net.host_of(x["url"]).removeprefix("www."))
            host, head = net.host_of(p["final"]), " | ".join([p["title"]] + [v for _, v in p["says"]])
            if not (barred(p["final"]) or TAKEN.search(head) or NOT_OWN.search("." + host) or SHARED.search(host) or DIRECTORY.search(host) or PARKED.search(p["title"] + " " + p["text"][:3000])):
                pages[re.sub(r"^https?://(www\.)?", "", x["url"]).rstrip("/").lower()] = p

    def there(i, p):
        """In countries where every second town has a station of the same name, the page has to name the station's town as well."""
        if cc not in ("br", "ar", "mx", "co", "cl", "uy", "pe", "py", "bo", "ec", "ve", "ph", "in", "id", "tr", "za", "gh"):
            return True
        t = plain(" ".join([p["title"], p["final"], p["text"]] + [v for _, v in p["says"]]))
        return any(len(w) > 3 and re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", t) for _, where, _ in every[i]["on"] for w in where)

    def take(i, p, near):
        s = every[i]
        found.append(dict(station=i, name=s["name"], owner=s["owner"], weak=s["weak"], has=s["has"], level=3, khz=0, site="", near=near, many=1, proof="", url=p["final"], told="known", names=[], title=p["title"],
                          says=p["says"], schedule=p["schedule"], stream=p["stream"], seen=p["seen"]))
        done.add(i)
    asian = re.compile("[぀-ヿ一-鿿]{4}")
    for u in [u for u, p in pages.items() if cc == "us" and asian.search(p["title"])]:  # an American radio's address that somebody in Asia took over
        del pages[u]
    for i, (url, q, how) in website_leads.wikidata(cc, one_form).items():
        p = pages.get(re.sub(r"^https?://(www\.)?", "", url.split("#")[0]).rstrip("/").lower())
        if i in done or i not in every or not p or not there(i, p):
            continue
        head = one_form(" ".join([p["title"], net.host_of(p["final"])] + [v for _, v in p["says"]]))
        words = {one_form(c) for c in every[i]["calls"]} | {one_form(c) for c in re.findall(r"\b[A-Z]{4}\b", every[i]["name"])}
        name = website_leads.core(every[i]["name"], one_form)
        if any(len(c) > 3 and (c in head or re.search(rf"(?<![A-Z]){c.upper()}(?![A-Z])", p["text"])) for c in words):
            take(i, p, f"Wikidata {q} by {how}; the page says the call sign")
        elif len(name) >= 4 and name in head:
            take(i, p, f"Wikidata {q} by {how}; the page says the name")
        elif how == "facility" and network_page(p, every[i]):
            take(i, p, f"network: Wikidata {q} by facility")
            found[-1]["level"] = 1
        else:
            unsure.append(dict(why=f"Wikidata {q} by {how}", stations=[i], khz=0, site="", url=p["final"], title=p["title"]))
    named = {i: [x for x in them if there(i, x[0])] for i, them in website_leads.by_name(cc, pages.values(), one_form, used).items() if i not in done and i in every}
    wide = collections.Counter(u for them in named.values() for u in {p["final"] for p, _ in them})  # one page for more than two stations is a network's
    for i, them in named.items():
        them = [x for x in them if wide[x[0]["final"]] <= 2]
        if them:
            them.sort(key=lambda x: (x[1].startswith("text"), x[0]["final"].count("/") > 3, len(x[0]["final"])))
            same = {domain(p["final"]) for p, why in them if why.startswith(them[0][1].split()[0])}
            if len(same) > 1:
                unsure.append(dict(why="several pages by name", stations=[i], khz=0, site="", url=" ".join(sorted({p["final"] for p, _ in them}))[:400], title=them[0][0]["title"]))
            else:
                take(i, *them[0])
    save_listed(cc, refusing - answers | closed, done)


def network_page(p, s):
    """The page of a network, which names none of its stations: a radio's by its own words, with no call sign and no frequency of another station."""
    head = " | ".join([p["title"]] + [v for _, v in p["says"]])
    theirs = {k for k, _, _ in frequencies(plain(head))}
    return len(p["title"]) > 4 and "/story/" not in p["final"] and is_radio(p, False) and not re.search(r"\b[KW][A-Z]{2,3}\b(?<!WEB)(?<!WITH)", p["title"]) and not (theirs and not theirs & {k for k, _, _ in s["on"]})


def save_listed(cc, refusing, done):
    extra, path = {}, os.path.join(CACHE, f"lists-{cc}.json")
    if os.path.exists(path):  # {station: [address, source, page]} of the associations
        with open(path, encoding="utf-8") as f:
            extra = json.load(f)
    rows = [r for r in website_leads.listed(cc, lambda url: net.host_of(url).removeprefix("www.") in refusing | {"kbs.co.kr"}, one_form, extra) if r["station"] not in done]
    def opened(url):
        bare = re.sub(r"^https?://(www\.)?", "", url)
        return not db.closed(url) and any((kept(h + w + bare + e) or {}).get("status") == 200 for h in ("http://", "https://") for w in ("", "www.") for e in ("", "/"))
    lost = {r["host"] for r in db.table("lost_hosts")}
    rows = [r for r in rows if net.host_of(r["website"]).removeprefix("www.") not in lost and not STREAM_HOST.search(net.host_of(r["website"]))]
    rows = [r for r in rows if not opened(r["website"].rstrip("/"))]  # it answered under another spelling: no refusal
    with open(os.path.join(CACHE, f"listed-{cc}.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(cc, "refusing sites whose address a list gives:", len(rows))


def flat(t):
    """Japanese, Korean and Chinese are written without spaces, wide and narrow letters mixed: one form to compare."""
    t = unicodedata.normalize("NFKC", t).casefold().replace("臺", "台").replace("エフエム", "fm").replace("エフ・エム", "fm")
    return re.sub(r"[\W_]+", "", t)


# A machine that sends out the sound, not a page: s03.svrdedicado.org, 9322.brasilstream.com.br, vps1contabo.sensem.com.co.
STREAM_HOST = re.compile(r"(?i)^(\d{3,5}|s\d+|vps\w*|server\w*|servidor\w*|srv\d*|stream\w*|audio|radios|webradio|player|cast\w*)\.|fluidstream|brasilstream|brlogic|svrdedicado|citrus3|radio-browser")
FIRM = re.compile("株式会社|有限会社|特定非営利活動法人|一般社団法人|財團法人|股份有限公司|廣播事業基金會|廣播事業|調頻廣播|廣播電台|廣播|電台")


def judge_cjk(cc):
    """ea-<cc>-all.json {station: {address: [who names it for this station]}}: the page has to say the station's name, or its company, and its frequency; or its name
    when a broadcasters' association or the network itself leads from that station to this address. All else goes into unsure-<cc>.json to be read."""
    with open(os.path.join(CACHE, f"ea-{cc}-all.json"), encoding="utf-8") as f:
        lead = json.load(f)
    every, told, count = stations(cc), told_by_hand(), collections.Counter()
    on = collections.defaultdict(set)
    for kind in ("fm", "am"):
        if db.files(cc, kind):
            for r in db.read(cc, kind):
                on[r["station"]].add(int(r["freq_khz"]))
    latin = {s["id"]: s.get("name_latin") or "" for s in db.read(cc, "stations")}
    found, unsure = [], []
    for i, s in sorted(every.items()):
        names = [n for n in s["names"] + [latin[i]] if n]
        said = {w for n in names for w in (flat(n), flat(FIRM.sub("", n.replace("臺", "台"))), flat(re.sub(r"\s*(표준FM|음악FM|FM4U|파워FM|러브FM|FM|라디오)$", "", n))) if len(w) > (3 if w.isascii() else 1) and w not in ("fm", "radio", "コミュニティ")}
        firm = flat(FIRM.sub("", (s["owner"] or "").replace("臺", "台")))
        best = []
        for url, who in lead.get(i, {}).items():
            p = kept(url)
            if not p or p["status"] != 200:
                count["no answer"] += 1
                continue
            if barred(p["final"]) or TAKEN.search(p["title"]) or NOT_OWN.search("." + net.host_of(p["final"])):
                count["taken or shared"] += 1
                continue
            head = flat(p["title"] + " " + " ".join(v for _, v in p["says"]))
            raw = unicodedata.normalize("NFKC", p["title"] + " " + " ".join(v for _, v in p["says"]) + " " + p["text"])
            body = flat(raw)
            khz = next((k for k in sorted(on[i]) if re.search(rf"(?<![\d.]){re.escape(f'{k / 1000:g}' if k > 5000 else str(k))}(?:0)?(?![\d.]*\d)", raw)), 0)
            a, b, c = any(w in head for w in said), any(w in body for w in said), len(firm) > 1 and firm in body
            sure = {"jcba", "association", "febc.net", "tbn.or.kr", "smile"} & set(who)
            listed = sure or {"wikidata", "csra", "list", "radio-browser"} & set(who)  # these name the call sign or the frequency with the address
            level = 3 if (a or b or c) and khz or b and c and firm not in said or a and listed else 0
            near = " ".join(["name in the title"] * a + ["name on the page"] * (b and not a) + ["company"] * bool(c) + [f"{khz}"] * bool(khz) + sorted(set(who)))
            best.append(dict(station=i, name=s["name"], owner=s["owner"], weak=s["weak"], has=s["has"], level=level, khz=khz, site="", near=near, many=1, proof="", url=p["final"], told="known", names=[], title=p["title"],
                             says=p["says"], schedule=p["schedule"], stream=p["stream"], seen=p["seen"], sort=(-level, -bool(sure), -a, -bool(khz), len(p["final"]))))
        if i in told and any(h["url"] == told[i] for h in best):
            best = [dict(h, level=4, near=by_eye(h)) for h in best if h["url"] == told[i]]
        best.sort(key=lambda h: h.pop("sort"))
        if best and best[0]["level"]:
            found.append(best[0])
        elif best:
            unsure.append(dict(why="read it", stations=[i], khz=0, site="", url=" ".join(h["url"] for h in best), title=" / ".join(h["title"] for h in best), near=best[0]["near"]))
        else:
            count["station without an answering page"] += 1
    refusing = {net.host_of(u).removeprefix("www.") for who in lead.values() for u in who if (p := kept(u)) and (p["status"] in (403, 401, 429) or p["status"] == -1 and p["why"] in ("robots.txt", "refused before"))}
    save_listed(cc, refusing, {h["station"] for h in found})
    many = collections.Counter(h["url"] for h in found)
    for h in found:
        h["many"] = many[h["url"]]
    for name, rows in (("found", found), ("unsure", unsure)):
        with open(os.path.join(CACHE, f"{name}-{cc}.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
    print(cc, dict(count), "| found", len(found), "unsure", len(unsure))


DAY = "2026-12-29"

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    part = next((a for a in sys.argv[2:] if re.fullmatch(r"\d/\d", a)), None)
    for country in [a for a in sys.argv[2:] if a != part]:
        fetch(country, part) if sys.argv[1] == "fetch" else guess(country) if sys.argv[1] == "guess" else judge_cjk(country) if os.path.exists(os.path.join(CACHE, f"ea-{country}-all.json")) else judge(country)
