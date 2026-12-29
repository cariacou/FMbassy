#!/usr/bin/env python3
"""The stations' own websites and the names they use on air -> data/<cc>/facts.csv, names.csv (brand), links.csv, origins.csv

    python -I tools/import_websites.py [--dry] cc ...

Reads <cache>/websites/found-<cc>.json of tools/find_websites.py. data/_tables/website_decisions.txt holds what a person decided after looking:
"station no" (not this station's page), "station site <address>" (the page is right, this address of the site is the better one), "station is <address>" (a person knows this page to be the station's), "station yes" (it is, though the page names the town only in passing), "station name <name>" (the name as the page writes it), "station noname". Writes only rows of the source own-websites, and only for
stations that have no website from another source; everything else stays as it is. listed-<cc>.json: addresses of sites that refuse programs, as Wikidata or an association
gives them (sources listed-*, confidence 1): the site itself was never opened, and nothing else of it is taken. The same input gives the same files."""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "logos"), os.path.join(HERE, "importers")]
import stationdb as db  # noqa: E402
from find_websites import CACHE, HOLDER, plain, tokens  # noqa: E402

SRC = "own-websites"
LISTED = "listed-"  # sources that name the address of a site which refuses programs; the site itself was not opened
MEMBER_LISTS = ("br-amirt", "br-agert", "br-acaert")  # names of tools/importers/br_associations.py: the station's own page overrules them
EMPTY = re.compile(r"(?i)^(home( ?page)?|in[ií]cio|inicio|p[aá]gina (inicial|principal)|welcome.*|bem[- ]vindo.*|bienvenid.*|ao vivo|en vivo|live|listen.*|ou[cç]a.*|escuch.*|principal|index|"
                   r"site oficial|sitio oficial|official (web)?site|untitled.*|news|not[ií]cias|radio|r[aá]dio|a r[aá]dio.*|la radio.*|the .*(best|home) .*|.*(melhor|mejor|m[uú]sica|playlist|c[aâ]mara municipal|prefeitura|podcast|jornal|grupo|bem estar).*|.*\.(com|net|org|br|ph|in|pe).*|https?:.*)$")


def decided():
    out = collections.defaultdict(dict)  # station: {decision: the rest of the line}; a station may have several lines
    path = os.path.join(db.REPO, "data", "_tables", "website_decisions.txt")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            part = line.strip().split(None, 2)
            if len(part) >= 2 and not line.startswith("#"):
                out[part[0]][part[1]] = part[2] if len(part) > 2 else ""
    return out


def brand(h):
    """The name the page gives itself: the piece of its site name or title that the list's name shares a word with, else one that says radio."""
    said = [v for k in ("og:site_name", "application-name", "apple-mobile-web-app-title") for q, v in h["says"] if q == k] + [h["title"]] + [v for k, v in h["says"] if k == "og:title"]
    pieces = []
    for v in said:
        for p in re.split(r"\s+[-–—|•·:»]+\s+|\s*[|•»]\s*", v):
            p = re.sub(r"(?i)\b(official (web)?site|site oficial|s[ií]tio oficial|web oficial|home ?page)\b", " ", p)
            p = re.sub(r"(?i)[ ,:!-]*(ao vivo|en vivo|ou[cç]a( online| ao vivo)?|online|live stream(ing)?|streaming live.*|listen live)[ !]*$", "", p)
            p = re.sub(r"\s+", " ", p).strip(" \"“”':.,-–|")
            if 3 <= len(p) <= 45 and tokens(p) and not EMPTY.match(p) and not HOLDER.search(p) and not db.slogan(p) and p not in pieces:
                pieces.append(p)
    firm = set(tokens(h["owner"]))
    pieces = [p for p in pieces if not set(tokens(p)) <= firm or re.search(r"(?i)\d|\br[aá]d[iy]o\b|\b[fa]m\b", p)]
    known = [set(tokens(n)) for n in h["names"]]
    site = set(tokens(h["site"]))
    good = [(len(set(tokens(p)) & k), p) for p in pieces for k in known if set(tokens(p)) & k - site]
    if good:
        most = max(n for n, _ in good)
        return next(p for n, p in good if n == most)
    return next((p for p in pieces if re.search(r"(?i)\br[aá]d[iy]o\b|\bfm\b|\bam\b|\d\s?fm\b|est[ée]reo", p) and set(tokens(p)) - site), "")


def main(cc, dry):
    path = os.path.join(CACHE, f"found-{cc}.json")
    with open(path, encoding="utf-8") as f:
        found = json.load(f)
    said, count = decided(), collections.Counter()
    ids = any(r["src"] == "wikidata-ids" for r in db.read(cc, "facts"))  # rows with nothing but the item's number: no website, and written again at the end
    rows = {k: [dict(r) for r in db.read(cc, k) if r["src"] not in (SRC, "wikidata-ids") and not r["src"].startswith(LISTED)] for k in ("facts", "names", "links")}
    every = {s["id"]: s for s in db.read(cc, "stations")}
    have = {i for i, s in every.items() if s["website"]} | {r["station"] for r in rows["facts"] if r["website"]}
    sure = {r["station"] for r in rows["facts"] if r["conf"] == "3"}
    others = rows["facts"][:]  # one row per station and confidence
    weak = {r["station"] for r in rows["facts"] if r["conf"] == "1"}  # one row per station and confidence: it is there already, from another source
    named = {r["station"] for r in rows["names"] if r["kind"] == "brand" and r["src"] not in MEMBER_LISTS}
    linked = {(r["station"], r["kind"]) for r in rows["links"]}
    lang = collections.Counter(s["lang"] for s in every.values() if s["lang"] not in ("", "zxx")).most_common(1)[0][0]
    for h in found:
        i = h["station"]
        what = said.get(i, {})
        if "no" in what:
            count["taken out by a person"] += 1
            continue
        network = h["near"].startswith("network: ")  # Wikidata has the station by its facility number and gives this page, which is its network's
        by_name = h["level"] == 1 and h["near"].startswith("name: ")  # the page calls itself what the station's own source calls it
        if i in have or i in sure or h["level"] == 1 and h["told"] != "radio-browser" and not by_name and not network or i not in every or every[i]["until"]:
            count["has one already"] += 1
            continue
        page, seen, conf = h["url"], h["seen"], "1" if h["near"] == "a silent page" else "3" if h["level"] > 1 else "2"
        second = "radio-browser" if h["told"] == "radio-browser" else "listed-wikidata" if network else every[i]["src"] if by_name else ""
        if conf == "2" and second in ("", SRC):  # nothing but the page itself speaks for the station
            conf, second = "1", ""
        if conf == "1" and i in weak:
            count["confidence 1, but has such a row"] += 1
            continue
        article = re.search(r"/20\d\d/\d|/(noticias?|news|episodi?o?s?|podcast|category|patagonia)/", page)
        home = re.match(r"https?://[^/]+/?", page)[0] if article or "?" in page and h["many"] > 4 else page
        home = re.sub(r"^(https://[^/]+):443/", lambda m: m[1] + "/", re.sub(r"[?&](utm_|gad_|gclid|gbraid|fbclid).*", "", home))
        home = what.get("site", home)
        rows["facts"].append(dict(station=i, website=home, conf=conf, src=SRC, src2=second, seen=seen, origin={"website": [(SRC, conf, seen, page)]}))
        count["website"] += 1
        name = what["name"] if "name" in what else "" if "noname" in what or network or not h["weak"] else brand(h)
        if name and i not in named and plain(name) != plain(every[i]["name"]):
            rows["names"] = [r for r in rows["names"] if not (r["station"] == i and r["src"] in MEMBER_LISTS)]
            rows["names"].append(dict(station=i, kind="brand", lang=lang, name=name, conf=conf, src=SRC, src2="radio-browser" if conf == "2" else "", seen=seen))
            count["name"] += 1
        for kind in ("schedule", "stream"):
            if h[kind] and not network and h["many"] <= 2 and (i, kind) not in linked and len(h[kind]) == 1 and not re.search(r"(?i)[?&](zt|token|expires|session\w*|sig\w*)=", h[kind][0]):  # an address that expires is none
                rows["links"].append(dict(station=i, kind=kind, url=h[kind][0], src=SRC))
                count[kind] += 1
        if dry:
            print(i, h["level"], h["khz"], h["site"], "|", every[i]["name"], "|", h["owner"], "->", name or "-", "|", page, "|", h["title"][:70], "|", h["near"])
    path = os.path.join(CACHE, f"listed-{cc}.json")
    done = {r["station"] for r in rows["facts"] if r["website"]} | have
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for r in json.load(f):
                if (r["station"], r.get("conf", "1")) in {(x["station"], x["conf"]) for x in others}:
                    count["listed, but has a row of confidence 1"] += 1
                    continue
                if r["station"] in every and r["station"] not in done | sure and not every[r["station"]]["until"] and "no" not in said.get(r["station"], {}):
                    conf = r.get("conf", "1")
                    rows["facts"].append(dict(station=r["station"], website=r["website"], conf=conf, src=r["src"], src2=r.get("src2", ""), seen="2026-12-28", origin={"website": [(r["src"], conf, "2026-12-28", r["page"])]}))
                    count["from a list, site not opened"] += 1
                    if dry:
                        print(r["station"], "|", every[r["station"]]["name"], "| list ->", r["website"], r["page"], r["how"])
    print(cc, dict(count))
    if not dry:
        states = collections.defaultdict(set)  # a file past 1MB is split by state, as tools/importers/na_names.py does
        for t in ("am", "fm") if cc in ("us", "ca") else ():
            for r in db.read(cc, t):
                if not r["until"]:
                    states[r["station"]] |= set((r.get("region") or "").split())
        region = {i: min(x) for i, x in states.items() if x}
        for kind in rows:
            if rows[kind] or db.files(cc, kind):
                db.write(cc, kind, rows[kind], (lambda r: region.get(r["station"], "")[3:].lower() or "xx") if kind == "facts" else None)
        if ids:
            import wikidata_ids
            wikidata_ids.main()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    for country in [a for a in args if not a.startswith("-")]:
        main(country, "--dry" in args)
