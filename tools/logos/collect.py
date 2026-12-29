#!/usr/bin/env python3
"""Collects the stations' logos. See README.md in this folder.

  python -I collect.py lists   [--countries GB,FR]    reads the lists every match needs (once)
  python -I collect.py collect [--countries ..] [--sample N] [--start]    finds, fetches and judges; goes on where it stopped
"""
import argparse
import collections
import concurrent.futures as futures
import csv
import json
import os
import random
import re
import shutil
import sys
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doubt  # noqa: E402
import net  # noqa: E402
import packs  # noqa: E402
import pictures  # noqa: E402
import radiobrowser  # noqa: E402
import radiodns  # noqa: E402
import stations  # noqa: E402
import store  # noqa: E402
import text  # noqa: E402
import websites  # noqa: E402
import wikimedia  # noqa: E402

# The order of the contract. Group = where the picture came from, so a build can leave a whole group out.
TIERS = ("pin", "radiodns", "site", "wiki", "pack", "rb", "web")
GROUP = dict(radiodns="radiodns", site="identification", pack="pack", rb="radio-browser", pin="identification", web="web")
COLUMNS = ("hash station rank variant bg plate origin_url page_url etag fetched checked basis licence holder pin note").split()


def tier_of(c):
    return TIERS.index(c["tier"])


# ---- who is who ----

class Wiki:
    """Wikidata's stations by id, licence number, call sign and exact name."""

    def __init__(self):
        self.items = wikimedia.items()
        self.q, self.facility, self.call, self.name = {}, {}, collections.defaultdict(list), collections.defaultdict(list)
        for it in self.items:
            self.q[it["q"]] = it
            for f in it["facility"]:
                self.facility[f] = it
            for c in it["countries"]:
                for n in {re.sub(r"-(FM|AM|LP|LD|CA)\d*$", "", str(x).upper().strip()) for x in it["calls"]} | \
                         {m[1] for n in it["names"] for m in [re.fullmatch(r"([A-Z]{3,7})(-(FM|AM|LP)|\s*\((FM|AM)\))?", n)] if m}:
                    self.call[c, n].append(it)
                for n in {text.same(n) for n in it["names"]}:
                    self.name[c, n].append(it)

    def frequency_fits(self, it, s):
        """True / False when the item's frequency can be compared with the station's, else None."""
        ours = {text.mhz(k) for _, _, k in s["fm"] if k} | {str(k) for k in s["am"] if k}
        theirs = {re.sub(r"(\.\d)\d*$", r"\1", m) if "." in m else (m + ".0" if len(m) < 4 and int(m) < 109 else m) for m in it["mhz"] if re.fullmatch(r"\d+(\.\d+)?", m)}
        return None if not ours or not theirs else bool(ours & theirs)

    def of(self, s):
        """The items that are this station, with how that is known."""
        cc = s["country"]
        if s["wikidata"] in self.q:
            return [(self.q[s["wikidata"]], "wikidata id")]
        if cc == "US":
            got = [self.facility[f] for f in s["facilities"] if f in self.facility]
            if got:
                return [(got[0], "facility")]
        got = []
        if s["signs"]:
            for c in s["signs"]:
                every = self.call.get((cc, c), [])
                fits = [it for it in every if self.frequency_fits(it, s)]
                open_ = [it for it in every if self.frequency_fits(it, s) is None]
                got += [(it, "call sign and frequency") for it in fits] or ([(open_[0], "call sign")] if len(every) == len(open_) == 1 else [])
        if not got and (cc not in text.CALL_COUNTRIES):
            for n in stations.spoken(s)[:6]:
                every = self.name.get((cc, text.same(n)), [])
                every = [it for it in every if self.frequency_fits(it, s) or not common_name(s) and self.frequency_fits(it, s) is None or s["national"]]
                if len(every) > 1:  # an item with an article, before a bare one
                    every = [it for it in every if it["wiki"]] or every
                if len(every) == 1 and len(text.same(n)) >= 3:
                    got.append((every[0], "name"))
                    break
        return got[:1]


class Lists:
    """Everything the matching of a country needs."""

    def __init__(self, every, wiki, everyone=None):
        everyone = everyone or every  # how often a name occurs: over the whole country, also for a sample
        self.every, self.wiki = every, wiki
        self.packs = packs.index()
        self.rb = {cc: radiobrowser.index(cc) for cc in every}
        self.hosts = collections.defaultdict(set)  # home page's site -> the names that use it
        self.icons = collections.defaultdict(set)  # favicon -> the names that use it
        for cc in every:
            for e in radiobrowser.country(cc):
                h = net.host_of(e["homepage"]).removeprefix("www.")
                if h:
                    self.hosts[h].add(e["name"])
                if e["favicon"]:
                    self.icons[e["favicon"]].add(e["name"])
            for s in every[cc]:
                if s["website"]:
                    self.hosts[net.host_of(s["website"]).removeprefix("www.")].add(s["name"])
        for it in wiki.items:
            for u in it["site"][:1]:
                self.hosts[net.host_of(u).removeprefix("www.")].add(it["names"][0] if it["names"] else it["q"])
        self.cores = collections.Counter(k for cc, v in everyone.items() for s in v for k in
                                         {(cc, text.mhz(f), text.core(n)) for _, _, f in s["fm"] if f for n in stations.spoken(s)[:4]})
        self.call_signs = {c for v in everyone.values() for s in v for c in s["calls"]}
        self.names = collections.Counter((cc, text.same(s["name"])) for cc, v in everyone.items() for s in v)
        self.dns, hosts = {}, set(radiodns.HOSTS)
        for cc, v in every.items():
            got = radiodns.hosts_of(cc, v)
            self.dns.update(got)
            hosts |= {h for x in got.values() for h in x}
            print("  dns", cc, len(got), "of", len(v), flush=True)
        self.si = radiodns.Index(hosts)


def strangers(s, names, also=()):
    """How many of [names] are other stations'."""
    ours = stations.spoken(s) + list(also)
    out = set()
    for n in names:
        if s["calls"] and set(text.CALL.findall(n.upper())) & set(s["calls"]):
            continue
        if not any(text.agree(n, o) or text.child(n, o) for o in ours):
            out.add(text.plain(n))
    return len(out)


def entries(s, lists, sites):
    """Radio-Browser's entries that are this station."""
    names, calls, cores = lists.rb[s["country"]]
    ours = {text.mhz(k) for _, _, k in s["fm"] if k}
    out = []
    if s["calls"]:
        for c in s["calls"]:
            for e in calls.get(c, []):
                n = e["name"]
                said = text.frequencies(n)
                if c not in text.CALL.findall(n) and not said & ours:
                    continue  # "Word" and "Wind" are also words
                if text.HD_SIDE.search(n) or (said and not said & ours) or len(set(text.CALL.findall(n.upper()))) > 2:
                    continue
                if re.search(r"\bAM\b", n) and not s["am"] and not said:
                    continue
                out.append(e)
    if s["country"] not in text.CALL_COUNTRIES or not s["calls"]:
        if lists.names[s["country"], text.same(s["name"])] == 1:
            for n in dict.fromkeys(text.plain(x) for x in stations.spoken(s)):
                if len(n) >= 3:
                    out += [e for e in names.get(n, []) if e not in out and (not common_name(s) or placed(s, e["name"]) or text.cjk(e["name"]))]
        # The same name with the town, or with the very frequency, is good even for a name used in several towns.
        if s["city"]:
            out += [e for e in names.get(text.plain(s["name"]) + text.same(s["city"]), []) if e not in out]
        for m in ours:
            for n in dict.fromkeys(text.core(x) for x in stations.spoken(s)[:4]):
                if len(n) >= 3:
                    # Two stations of one name on one frequency: only the town tells them apart.
                    for k in ([n] if lists.cores[s["country"], m, n] <= 1 else []) + [n + text.same(s["city"])] * bool(s["city"]):
                        out += [e for e in cores.get((m, k), []) if e not in out]
        here = {net.host_of(e["homepage"]).removeprefix("www.") for e in out if e["homepage"]}
        known = {net.host_of(u).removeprefix("www.") for u in sites}
        if known & here:
            out = [e for e in out if net.host_of(e["homepage"]).removeprefix("www.") in known]
        elif len({h.split(".")[-2] if h.count(".") else h for h in here}) > 1:
            return []  # several stations of one name, or nobody knows which
    return out


COMPLETE = set(packs.ISO3.values()) | {"AU", "NZ", "SG", "JP", "KR", "TW", "HK", "IL"}  # their lists hold every station


def common_name(s):
    """True where a name alone does not say which station it is: a local one of a country whose list may miss its namesakes."""
    return not s["calls"] and s["country"] not in COMPLETE and not s["national"] and len({f for _, _, f in s["fm"]}) + len(s["am"]) <= 3


def of_another(s, url, calls):
    """True when an address names another station's call sign, or the AM sister of an FM station."""
    if not s["calls"]:
        return False
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.").split(".")[0]
    name = urllib.parse.unquote(parts.path.rstrip("/").rsplit("/", 1)[-1])
    said = set()
    for x in (host, name):
        said |= {m[0].upper() + "/" + m[1].lower() for m in re.findall(r"(?i)(?<![a-z])([kwcx][a-z]{3})[_-]?(fm|am|radio|)(?![a-z])", x)}
    signs = {x.split("/")[0] for x in said}
    if signs & set(s["calls"]):
        return bool(s["fm"]) and not s["am"] and any(x.split("/")[0] in s["calls"] and x.endswith("/am") for x in said)
    return bool((signs & calls) - WORDS)


WORDS = set("""WORD WAVE WIND WOLF WILD WEST WORK WALL WARM WAKE WEEK WISE WISH WOOD WOOL WING WINE WIRE WASH WARD WEBS WEAR WELL WENT WERE WHAT
WHEN WITH WILL WIDE WAIT WALK WANT KISS KING KICK KIDS KEEP KIND KNOW KOOL KILL KEYS KIWI COOL CITY CLUB CAFE CORE CASH CARE CHAT CLIP COPY CARD
CAMP CASA CALL CAST CODE COLD COME COST""".split())


def placed(s, said, mhz=()):
    """True when [said] or [mhz] names one of the station's frequencies or its town."""
    ours = {text.mhz(k) for _, _, k in s["fm"] if k}
    town = text.same(s["city"])
    return bool(ours & (text.frequencies(said) | set(mhz))) or len(town) >= 4 and town in text.same(said)


def twins_here(s, lists):
    """True when another station of the country has the same name on the same frequency."""
    return any(lists.cores[s["country"], text.mhz(f), text.core(s["name"])] > 1 for _, _, f in s["fm"] if f)


def owns(s, page, url, how, lists, also):
    """"" when the page is the station's own, else why it is not."""
    host = net.host_of(page["final"]).removeprefix("www.")
    if websites.shared(host):
        return "directory"
    if page.get("parked"):
        return "parked"
    if strangers(s, lists.hosts.get(host, ()), also) >= 2:
        return "shared site"
    said = [page.get("title", "")] + page.get("says", [])
    if s["calls"]:
        for c in s["calls"]:
            if c.lower() in host:
                return ""
        if any(re.search(r"(?<!\d)%d(?!\d)" % (k // 100), host) for _, _, k in s["fm"] if k):  # choix999.com
            return ""
        for c in s["calls"]:
            if c in page.get("calls", []) and (len(page["calls"]) <= 4 or any(c in x.upper() for x in said)):
                return ""
        if {text.mhz(k) for _, _, k in s["fm"] if k} & (text.frequencies(" ".join(said)) if len(page.get("mhz", [])) > 4 else set(page.get("mhz", []))) \
                and how != "radio-browser":
            return ""
        return "no call sign or frequency on it"
    if common_name(s) and how != "stations.csv" and not placed(s, " ".join(said), page.get("mhz", [])):
        return "a name of many stations, without this one's frequency or town"
    if common_name(s) and twins_here(s, lists) and (len(text.same(s["city"])) < 4 or text.same(s["city"]) not in text.same(" ".join(said))):
        return "another station has this name and frequency"
    label = text.same(host.rsplit(".", 1)[0].split(".")[-1])
    for n in stations.spoken(s) + list(also):
        k = text.same(n)
        if len(k) >= 4 and (k in text.same(host) or (len(label) >= 5 and label in k)):
            return ""
        for x in said:
            if any(text.agree(n, p) for p in re.split(r"\s+[-|–—•·:»/]+\s+|\|", x)[:6] if p.strip()):
                return ""
    return "its name is not on it"


OTHERS = re.compile(r"(?i)news|bulletin|podcast|weather|contest|event|alexa|award|text[ _-]?(and|&|to)?[ _-]?win|micro(ph|f)|headphone|screen|promo|sponsor|partner|facebook|instagram|whatsapp|playstore|appstore")
STOCK = re.compile(r"/images/favicon/(android-chrome|web-app-manifest|apple-touch|favicon)")
NEUTRAL = re.compile(r"(?i)logo(type|tipo|tip)?s?|white|blanco?|bianco|weiss|black|noir|negro|schwarz|dark|light|colou?r|header|head|site|main|web|small|medium|large|big|"
                     r"top|home|new|neu|nuevo|cropped|full|transparent|final|size|retina|default|desktop|mobile|image|img|brand|radio|copy|scaled|horizontal|"
                     r"vertical|square|clr|rgb|nav(bar)?|menu|png|svg|main|page|v\d+|\d+px|\d+x\d+|(?<![\d.])\d{1,2}(?![\d.])")


def about(s, url, page, also=(), named=False):
    """Whose logo a file's name says it is: "ours", "nobody" (logo.png) or "other" (a sponsor's, a programme's)."""
    parts = urllib.parse.urlsplit(url)
    inner = urllib.parse.parse_qs(parts.query).get("url", [""])[0]  # an image service's address names the file in it
    name = urllib.parse.unquote(urllib.parse.urlsplit(inner or url).path.rstrip("/").rsplit("/", 1)[-1])
    k = text.same(name.rsplit(".", 1)[0])
    ours = [text.same(n) for n in stations.spoken(s) + list(also)] + [c.lower() for c in s["calls"]] +         [w for n in stations.spoken(s) for w in text.telling(n) if len(w) >= 4 or len(w) == 3 and w.isdigit()] +         [text.mhz(f).replace(".", "") for _, _, f in s["fm"] if f]
    label = text.same(net.host_of(page["final"]).removeprefix("www.").rsplit(".", 1)[0].split(".")[-1]) if named else ""
    if OTHERS.search(name) and not any(OTHERS.search(n) for n in stations.spoken(s) + list(also)):
        return "other"
    if any(len(o) >= 3 and o in k for o in ours) or len(label) >= 4 and label in k:
        return "ours"
    rest = NEUTRAL.sub("", re.sub(r"[\s_.-]+", " ", name.rsplit(".", 1)[0]))
    return "nobody" if len(re.sub(r"[^\w]", "", rest)) <= 1 else "other"


GROUPS = re.compile(r"media|broadcast|communication|radiogroup|network|group|univers|college|\.edu|\.gov|church|school")


def deep(page):
    """True when the page is one of many on its site: the site's icon is then the site's."""
    parts = [p for p in urllib.parse.urlsplit(page["final"]).path.split("/") if p and not re.fullmatch(r"[a-z]{2}([-_][A-Za-z]{2})?|index\.\w+|home|inicio|accueil|start", p)]
    return bool(parts)


def matches(s, lists):
    """What the lists say about the station: wiki items, home pages with how they are known, entries, other names."""
    items = lists.wiki.of(s)
    si = lists.si.of(s, lists.dns.get(s["id"], []))
    homes, also = [], []
    if s["website"]:
        homes.append((s["website"], "stations.csv"))
    for it, _ in items:
        homes += [(u, "wikidata") for u in it["site"][:1]]
    homes += [(r["website"], "web search") for r in searched().get(s["id"], []) if r["website"]]
    for v in si:
        homes += [(u, "radiodns") for u in v["links"][:1]]
        also += v["names"]
    found = entries(s, lists, [h for h, _ in homes])
    homes += [(e["homepage"], "radio-browser") for e in found if e["homepage"]]
    also += [e["name"] for e in found[:3]]
    seen, pages = set(), []
    for u, how in homes:
        h = net.host_of(u).removeprefix("www.")
        if h and h not in seen and not websites.shared(h):
            seen.add(h)
            pages.append((u, how))
    return dict(items=items, si=si, pages=pages[:3], entries=found, also=list(dict.fromkeys(also))[:8])


_searched = {}


def searched():
    """What a person or a web search found for a station (<cache>/searched.csv: station, website, image, page, date, note): its site,
    which is checked like any other, or a picture on another page, looked at before it was written down."""
    f = store.path("searched.csv")
    if not _searched and os.path.exists(f):
        with open(f, encoding="utf-8", newline="") as a:
            for r in csv.DictReader(a):
                if r["image"] and store.held(r["image"], r["page"]):
                    continue  # nothing new from a site that forbids it; it counts again should the site leave held_sites.csv
                _searched.setdefault(r["station"], []).append(r)
    return _searched


def signed(s, url):
    """The file's name has the station's call sign or its frequency."""
    name = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]).lower()
    return any(len(c) >= 4 and re.search(r"(?<![a-z])%s(?![a-z])" % c.lower(), name.replace("_", "-")) for c in s["calls"]) or \
        any(re.search(r"(?<!\d)%d[.-]?%d(?!\d)" % divmod(k // 100, 10), name) for _, _, k in s["fm"] if k)


def on_commons(page):
    """The name of the file when [page] is a file page of Wikimedia Commons."""
    m = re.fullmatch(r"https://commons\.wikimedia\.org/wiki/File:(.+)", page or "")
    return urllib.parse.unquote(m[1]).replace("_", " ") if m else ""


def candidates(s, m, lists):
    """Every picture that may be the station's logo, the best first within each group."""
    out, spoken = [], stations.spoken(s) + s["calls"]

    def add(tier, url, how, **kw):
        if url and not (tier in ("site", "rb", "web") and (websites.GENERIC.search(url) or doubt.button(url, spoken))) and not any(c["url"] == url for c in out):
            out.append(dict(tier=tier, url=url, how=how, basis=kw.pop("basis", GROUP.get(tier)), **kw))
    for v in m["si"][:3]:
        for u in radiodns.best_logos(v):
            add("radiodns", u, "code", page=v["file"], licence=(v.get("terms") or "")[:80], alias=v["names"])
    for kind, u in s["links"]:
        if kind == "logo":
            add("site", u, "links.csv")
    for u, how in m["pages"]:
        page = websites.read(u)
        no = owns(s, page, u, how, lists, m["also"] if how != "radio-browser" else []) if page else "no page"
        if no == "shared site" and s["calls"] and how != "radio-browser":  # the site of a company: only a logo whose file name has the call sign or the frequency
            for i in page.get("logos", []):
                if signed(s, i) and not OTHERS.search(i.rsplit("/", 1)[-1]) and not of_another(s, i, lists.call_signs):
                    add("site", i, how + ", logo on the company's page", stated=0, page=page["final"])
                    break
        if no:
            continue
        host = net.host_of(page["final"]).removeprefix("www.")
        named = any(len(k) >= 3 and k in text.same(host) for k in [text.same(n) for n in stations.spoken(s) + s["calls"]])
        whole = not named and (deep(page) or bool(GROUPS.search(host)))  # the icon of a group, a university, a player
        foreign = of_another(s, page["final"].split("/", 3)[0] + "//" + net.host_of(page["final"]) + "/", lists.call_signs)
        # Some site builders put a stock picture (a microphone, a guitar) here; the page's own logo goes first.
        stock = [i for i in page.get("icons", []) if STOCK.search(i[0])]
        for i, side in sorted((i for i in page.get("icons", []) if i not in stock), key=lambda x: -x[1])[:3]:
            if of_another(s, i, lists.call_signs) or OTHERS.search(i.rsplit("/", 1)[-1]):
                continue
            if not whole and not foreign or about(s, i, dict(final="")) == "ours":
                add("site", i, how, stated=side, page=page["final"])
        for i in page.get("logos", []):
            whose = about(s, i, page, m["also"], named)
            if of_another(s, i, lists.call_signs):
                continue
            if whose == "ours" or not foreign and whose == "nobody" and named:
                add("site", i, how + ", page logo", stated=0, page=page["final"])
                break
        for i, side in sorted(stock, key=lambda x: -x[1])[:2]:
            if named and not foreign:
                add("site", i, how, stated=side, page=page["final"])
    for it, how in m["items"]:
        for u, where, f in wikimedia.candidates(it, s["country"]):
            add("wiki", u, how, basis="commons", where=where, file=f, page="https://%s/wiki/File:%s" % ("commons.wikimedia.org" if where == "commons" else where + ".wikipedia.org", f.replace(" ", "_")))
    codes = [pi for pi, _, _ in s["fm"] if pi] + [sid for sid, _, _ in s["dab"] if sid]
    for code in dict.fromkeys(codes):
        for f, u, name in lists.packs.get((s["country"], code), []):
            if name and not any(text.agree(name, n) for n in stations.spoken(s) + m["also"]):
                continue
            add("pack", u, "code", path=f, page="/".join(u.replace("raw.githubusercontent.com", "github.com").split("/")[:5]))
    for r in searched().get(s["id"], []):
        name = on_commons(r["page"])
        if name:
            for width in (960,) if name.lower().endswith(".svg") else (500, 250):
                add("wiki", wikimedia.address(name, "commons", width), "web search", basis="commons", where="commons", file=name, page=r["page"])
        elif r["image"]:
            add("site" if r["note"].startswith("newer") else "web", r["image"], "web search", page=r["page"])  # newer: seen beside the logo held
    for e in m["entries"]:
        if e["favicon"] and not of_another(s, e["favicon"], lists.call_signs) and strangers(s, lists.icons[e["favicon"]], m["also"]) == 0:
            add("rb", e["favicon"], "name" if not s["calls"] else "call sign", alias=[e["name"]], page="https://www.radio-browser.info/history/" + e["id"] if e.get("id") else "")
    return out


# ---- fetching: one queue per site, many sites at once ----

def by_site(urls, job, what, threads=12):  # with more, one process under load lets servers wait until they give up
    queues = collections.defaultdict(list)
    for u in urls:
        queues[net.site_of(net.host_of(u[0] if isinstance(u, tuple) else u))].append(u)
    order = sorted(queues.values(), key=len, reverse=True)
    began, n, total = time.time(), 0, sum(map(len, order))
    if not total:
        return
    print("%s: %d addresses on %d sites, the largest %d" % (what, total, len(order), len(order[0])), flush=True)

    def run(q):
        for u in q:
            try:
                job(u)
            except Exception as e:
                print("  failed", u, type(e).__name__, str(e)[:100], flush=True)
        return len(q)
    with futures.ThreadPoolExecutor(threads) as pool:
        last = began
        for f in futures.as_completed([pool.submit(run, q) for q in order]):
            n += f.result()
            if time.time() - last > 60:
                last = time.time()
                print("  %d of %d, %.0f min" % (n, total, (last - began) / 60), flush=True)
    print("  done in %.1f min" % ((time.time() - began) / 60), flush=True)


def keep(data, url, etag="", modified=""):
    """A picture's master, pack picture and facts; returns the row of `picture`."""
    day = store.today()
    try:
        raw, ext, im, side = pictures.master(data)
        h = pictures.name_of(raw)
        fault = pictures.faults(im)
        if side < pictures.SMALLEST:
            fault = fault or "too small"
        if max(im.size) > 7 * min(im.size):
            fault = fault or "too long"
        if not store.one("SELECT 1 FROM master WHERE hash=?", h):
            bg, plate, tile = pictures.background(im)
            packed = b""
            if not fault:
                packed = pictures.webp(pictures.square(im))
                write(store.path("masters", h[:2], h + "." + ext), raw)
                write(store.path("pack", h[:2], h + ".webp"), packed)
            store.put("master", h, ext, im.width, im.height, len(raw), pictures.phash(im), bg, plate, int(tile), fault, pictures.flatness(im), len(packed))
        store.put("picture", url, 200, "", h, side, etag, modified, day, day)
    except pictures.Refused as e:
        store.put("picture", url, 200, str(e), None, 0, etag, modified, day, day)


def write(f, data):
    part = "%s.%d.part" % (f, threading.get_ident())  # two addresses may give the same picture at once
    with open(part, "wb") as a:
        a.write(data)
    try:
        os.replace(part, f)
    except PermissionError:
        os.path.exists(f) and os.remove(part)


asked = set()  # in this run: an address whose server had a bad moment is asked again in the next one
UNSURE = (0, 429, 500, 502, 503, 504)


def fetch(item):
    url, local = item
    asked.add(url)
    if local:
        with open(local, "rb") as f:
            return keep(f.read(), url)
    if store.held(url):  # nothing new from there; here too, for sharper.py and webfind.py
        return None
    a = net.get(url, limit=pictures.MAX_BYTES, timeout=20)
    if a.status == 200:
        return keep(a.data, url, a.headers.get("etag", "")[:200], a.headers.get("last-modified", ""))
    if a.why != "needs a contact":
        store.put("picture", url, a.status, a.why, None, 0, "", "", store.today(), store.today())


def verdict(url):
    """None = not asked yet; else (hash or None, side, fault)"""
    r = store.one("SELECT p.status, p.hash, p.side, m.fault FROM picture p LEFT JOIN master m ON m.hash = p.hash WHERE p.url=?", url)
    if r is None:
        return (None, 0, "") if url in asked else None
    if r[0] in UNSURE and url not in asked:
        return None
    return (r[1], r[2] or 0, r[3] or "")


def usable(c):
    v = verdict(c["url"])
    if not v or not v[0] or v[2]:
        return False
    if c["tier"] == "site" and c.get("stated") != 0 and v[1] < 180:
        return False  # the contract: an icon of 180px or more, or an SVG
    return v[1] >= pictures.SMALLEST


DOUBTED = ("site", "rb", "web")  # where parts of a page come from; the other sources state that the file is the logo


def judge(s, got, banned):
    """For each group its first usable picture (128px or more before a smaller one), in the order of the contract."""
    out = {}
    for c in got:
        v = verdict(c["url"])
        if not usable(c) or v[0] in banned or (s["id"], v[0]) in banned or c["tier"] in DOUBTED and doubt.refused(v[0]):
            continue
        group = "held" if store.held(c["url"], c.get("page")) else c["basis"] if c["tier"] != "wiki" else "wiki"
        if group not in out or (out[group]["side"] < pictures.SMALL <= v[1]):
            out[group] = dict(c, hash=v[0], side=v[1])
    # A logo the pack may not show (the site's terms) comes last: any other source goes before it.
    return [out[g] for g in sorted(out, key=lambda g: (g == "held", out[g]["side"] < pictures.SMALL, tier_of(out[g])))]


BUILDERS = [0x0e071692525b490d007f2c24b6d2c36d]  # the shape of WordPress's own icon
TEMPLATE = [  # icons that come with a framework, a host or a template, and what a server shows when a picture is gone
    0x100080208410000000ff00ff000000f0, 0x8082a22b212aa282009c84984559007f, 0x0607133331e0160e00081c1477c1323e, 0x60609860912b936300c0104011481fc7,
    0x0661cb868a9ab2613e6143040c9ebe61, 0x80808a898888098affff00000000710e, 0x0100c2ea686c6c04007d070202000080, 0x70cc8603014d8ccc63c1808077630000,
    0x0f0311313061410300081c14b680c1f7, 0x80c08084919a9213e0c0821f05000200]


def banned():
    """Hashes a take-down or a person refused (blocked.csv: hash, station or empty, why, date)."""
    f = store.path("blocked.csv")
    if not os.path.exists(f):
        with open(f, "w", encoding="utf-8", newline="") as a:
            a.write("hash,station,why,date\n")
    with open(f, encoding="utf-8", newline="") as a:
        rows = list(csv.DictReader(a))
    out = {(r["station"], r["hash"]) if r["station"] else r["hash"] for r in rows}
    shapes = {h: int(shape, 16) for h, shape in store.rows("SELECT hash, phash FROM master") if shape}
    out |= {h for h, x in shapes.items() if any((x ^ g).bit_count() <= 14 for g in BUILDERS) or any((x ^ g).bit_count() <= 6 for g in TEMPLATE)}
    # The same picture in another size is refused too when it says nothing, is cut off or came from a foreign site; the logos of two sisters may be as alike as that.
    for station, h in {(r["station"], r["hash"]) for r in rows if r["station"] and r["hash"] in shapes and re.search("generic|icon|cut off|blurred|not the site|site that is not", r["why"])}:
        out |= {(station, o) for o, x in shapes.items() if (x ^ shapes[h]).bit_count() <= 6}
    return out


def prepare(every, everyone, only_pages=False):
    wiki = Wiki()
    lists = Lists(every, wiki, everyone)
    found = {s["id"]: matches(s, lists) for v in every.values() for s in v}
    pages = {u for m in found.values() for u, _ in m["pages"]}
    known = {u: st or day == store.today() for u, st, day in store.rows("SELECT url, status, fetched FROM page")}
    todo = [u for u in pages if not known.get(u)]
    random.shuffle(todo)
    by_site(todo, websites.read, "home pages")
    if only_pages:
        return
    got = {s["id"]: candidates(s, found[s["id"]], lists) for v in every.values() for s in v}
    return got, found


def closed(s, c):
    """The site is closed to us: its pictures on a shared picture server are left alone as well."""
    return any(net.refused(u) for u in (c.get("page"), s.get("website")) if u)


def collect(every, got):
    """Asks for each station's candidates, group by group, until each group gave a picture or has none left."""
    refused = banned()
    for turn in range(8):
        ask = {}
        for v in every.values():
            for s in v:
                groups = {}
                for c in got[s["id"]]:
                    groups.setdefault(c["basis"] if c["tier"] != "wiki" else "wiki", []).append(c)
                for g in groups.values():
                    for c in g:
                        v_ = verdict(c["url"])
                        if v_ is None and (closed(s, c) or store.held(c["url"], c.get("page"))):  # nothing new either from a site whose terms forbid its logo
                            continue
                        if v_ is None:
                            ask[c["url"]] = c.get("path")
                            break
                        if usable(c) and v_[1] >= pictures.SMALL and v_[0] not in refused:
                            break
        if not ask:
            break
        by_site(list(ask.items()), fetch, "pictures, turn %d" % (turn + 1))


# ---- the same picture under different names ----

def related(a, b, also):
    if a["network"] and a["network"] == b["network"] or a["network"] == b["id"] or b["network"] == a["id"]:
        return True
    x = {w for n in stations.spoken(a) + also[a["id"]] for w in text.telling(text.CALL.sub(" ", n.upper())) if len(w) >= 3 and not w.isdigit()}
    y = {w for n in stations.spoken(b) + also[b["id"]] for w in text.telling(text.CALL.sub(" ", n.upper())) if len(w) >= 3 and not w.isdigit()}
    return bool(x & y)


def platform_pictures(every, got, found, refused):
    """Pictures several unrelated stations carry: a site builder's, a directory's or a group's, nobody's own."""
    who = collections.defaultdict(list)
    for v in every.values():
        for s in v:
            for c in judge(s, got[s["id"]], refused):
                who[c["hash"]].append((s, c))
    also = {i: m["also"] for i, m in found.items()}
    out = set()
    for h, users in who.items():
        if len(users) < 2:
            continue
        weak = [(s, c) for s, c in users if c["tier"] in ("site", "rb")]
        for s, c in weak:
            others = [o for o, _ in users if o["id"] != s["id"] and not related(s, o, also)]
            if len(others) >= (2 if s["calls"] else 1):
                out.add((s["id"], h))
    return out


def settle(every, got, found):
    """The final choice: station id -> its pictures, ranked. Asks again where a shared picture fell out."""
    refused = banned()
    for _ in range(4):
        more = platform_pictures(every, got, found, refused) - refused
        if not more:
            break
        refused |= more
        print("  shared pictures refused: %d" % len(more), flush=True)
    return {s["id"]: judge(s, got[s["id"]], refused) for v in every.values() for s in v}


# ---- what comes out ----

def largest(c, refused, station):
    """The same picture at the larger address larger.py found, else [c]."""
    r = store.one("SELECT bigger FROM larger WHERE url=?", c["url"].replace(" ", "%20"))
    v = verdict(r[0]) if r else None
    if v and v[0] and not v[2] and v[1] > c["side"] and v[0] not in refused and (station, v[0]) not in refused:
        return dict(c, url=r[0], hash=v[0], side=v[1])
    return c


def export(every, chosen):
    """logos.csv: rank 1 is shown; higher ranks come from other groups, for a build that leaves one out."""
    f = store.path("logos.csv")
    keep_rows, old = [], {}
    if os.path.exists(f):
        with open(f, encoding="utf-8", newline="") as a:
            for r in csv.DictReader(a):
                old[r["station"], r["hash"]] = r
                if r["station"] not in chosen and not r["station"].startswith("x-") or r.get("pin"):
                    keep_rows.append(r)
    pinned = {r["station"] for r in keep_rows if r.get("pin")}
    alike = {}  # alike.py: two sources show the same logo
    if os.path.exists(store.path("work", "alike.csv")):
        with open(store.path("work", "alike.csv"), encoding="utf-8", newline="") as a:
            for r in csv.DictReader(a):
                if r["verdict"] == "same":
                    alike.setdefault(r["station"], {})[r["first"]] = r["other_from"]
                    alike[r["station"]][r["other"]] = r["first_from"]
    out, refused = list(keep_rows), banned()
    for v in every.values():
        for s in v:
            if s["id"].startswith("x-"):
                continue
            for n, c in enumerate(chosen[s["id"]], 2 if s["id"] in pinned else 1):
                c = largest(c, refused, s["id"])
                p = store.one("SELECT etag, fetched, checked FROM picture WHERE url=?", c["url"])
                m = store.one("SELECT bg, plate FROM master WHERE hash=?", c["hash"])
                note = c["how"] + (", %dpx" % c["side"] if c["side"] < pictures.SMALL else "")
                if c["hash"] in alike.get(s["id"], {}):
                    note += ", matches the logo from " + alike[s["id"]][c["hash"]]
                out.append(dict(hash=c["hash"], station=s["id"], rank=n, variant="", bg=m[0], plate=m[1], origin_url=c["url"].replace(" ", "%20"), page_url=(c.get("page") or "").replace(" ", "%20"), etag=p[0],
                                fetched=p[1], checked=p[2], basis=c["basis"], licence=c.get("licence") or "", holder=(s["owner"] or s["name"])[:120],
                                pin="", note=note))
    out.sort(key=lambda r: (r["station"], r["variant"], int(r["rank"] or 1), r["hash"]))
    with open(f + ".part", "w", encoding="utf-8", newline="") as a:
        w = csv.DictWriter(a, COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    os.replace(f + ".part", f)
    return len(out)


def report(every, chosen):
    pack = {r[0]: r[1] for r in store.rows("SELECT hash, packed FROM master")}
    lines = ["%-4s %8s %7s %6s %8s %9s  %s" % ("", "stations", "found", "share", "KB each", "pack MB", "first picture from")]
    total = [0, 0, set()]
    group = collections.Counter()
    lost = collections.Counter()
    for cc in sorted(every, key=lambda c: -len(every[c])):
        v = [s for s in every[cc]]
        got = {s["id"]: chosen[s["id"]] for s in v if chosen.get(s["id"])}
        first = {g[0]["hash"] for g in got.values()}
        all_ = {c["hash"] for g in got.values() for c in g}
        src = collections.Counter(g[0]["basis"] for g in got.values())
        group += src
        for g in got.values():
            for left in ("pack", "radiodns", "radio-browser", "identification"):
                lost[left] += all(c["basis"] == left for c in g)
        inherit = sum(1 for s in v if s["id"] not in got and s["network"] and chosen.get(s["network"]))
        lines.append("%-4s %8d %7d %5.0f%% %8.1f %9.2f  %s%s" % (
            cc, len(v), len(got), 100 * len(got) / max(1, len(v)), sum(pack[h] for h in first) / 1024 / max(1, len(first)),
            sum(pack[h] for h in all_) / 1e6, dict(src.most_common()), " + %d by their network" % inherit if inherit else ""))
        total[0] += len(v)
        total[1] += len(got)
        total[2] |= all_
    lines.append("all: %d of %d (%.0f%%), %d pictures, %.1fMB in the pack with every group" % (
        total[1], total[0], 100 * total[1] / max(1, total[0]), len(total[2]), sum(pack[h] for h in total[2]) / 1e6))
    lines.append("first picture by group: " + ", ".join("%s %d (%.0f%%)" % (k, n, 100 * n / max(1, total[1])) for k, n in group.most_common()))
    lines.append("stations without any logo if a group is left out: " + ", ".join("%s %d" % x for x in lost.most_common()))
    return "\n".join(lines)


def choose(every, n):
    """A sample of [n] stations, every country in it, the large ones held down."""
    rnd = random.Random(int(os.environ.get("SEED", "20261228")))
    size = {cc: min(len(v), max(12, round(n * len(v) ** 0.5 / sum(len(x) ** 0.5 for x in every.values())))) for cc, v in every.items()}
    return {cc: rnd.sample(v, size[cc]) for cc, v in every.items()}


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("step", choices=("lists", "pages", "collect"))
    a.add_argument("--countries", default="")
    a.add_argument("--sample", type=int, default=0)
    a = a.parse_args()
    shutil.disk_usage(net.CACHE).free > 3e9 or sys.exit("less than 3GB free on the disk")
    every = stations.load([c for c in a.countries.upper().split(",") if c])
    if a.step == "lists":
        packs.index()
        for lang in sorted({x for cc in every for x in (wikimedia.LANGS.get(cc, "en") + " en").split()}, key=lambda x: x == "en"):
            wikimedia.leads(lang)
        return
    every = {cc: sorted(v, key=lambda s: (not s["national"], -len(s["fm"]) - len(s["dab"]))) for cc, v in every.items()}  # the networks first
    everyone = every
    if a.sample:
        every = choose(every, a.sample)
    if a.step == "pages":
        return prepare(every, everyone, True)
    began = time.time()
    got, found = prepare(every, everyone)
    collect(every, got)
    chosen = settle(every, got, found)
    with open(store.path("work", "chosen%s.json" % ("-sample" if a.sample else "")), "w", encoding="utf-8") as f:
        json.dump({"stations": {s["id"]: dict(s, also=found[s["id"]]["also"]) for v in every.values() for s in v}, "chosen": chosen}, f, ensure_ascii=False)
    for v in chosen.values():
        for c in v:
            if c["tier"] == "wiki":
                c["basis"], c["licence"] = wikimedia.licence(c["where"], c["file"])
    if not a.sample:
        with open(store.path("work", "wanted-wikimedia.csv"), "w", encoding="utf-8", newline="") as f:  # for the day there is a contact address
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["station", "url", "has_other"])
            for v in every.values():
                for s in v:
                    u = next((c["url"] for c in got[s["id"]] if c["tier"] == "wiki"), None)
                    if u and not (verdict(u) or (None,))[0]:
                        w.writerow([s["id"], u, int(bool(chosen[s["id"]]))])
        print(export(every, chosen), "rows in logos.csv")
    print(report(every, chosen))
    print("%.0f min" % ((time.time() - began) / 60))


if __name__ == "__main__":
    main()
