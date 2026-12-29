#!/usr/bin/env python3
"""Second look at the stations find_websites.py left without a page; judge() calls it.

wikidata(cc)   which entry of the Wikidata copy (CC0, <cache>/logos/work/wikidata.json.gz) is which station: by the US facility number, by the call sign, or by a name
               only one station and one entry of the country have, with no other frequency given
by_name(...)   a page kept already whose title or address is the station's name and that says the station's own frequency, when nobody else has that name there
listed(cc)     listed-<cc>.json: sites that refuse programs, or whose robots.txt gave no answer (which counts as a no). The address is taken from Wikidata or a broadcasters' association; the site itself is never opened"""
import collections
import gzip
import json
import os
import re

import net
import stationdb as db

COPY = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "logos", "work", "wikidata.json.gz")
STREAMS = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "core", "rb", "radiobrowser_stations_20261227_212851.json.gz")
CALLS = ("us", "ca", "mx", "ph", "jp", "au", "br", "ar", "cl")
_copy = []


def copy():
    if not _copy:
        with gzip.open(COPY, "rt", encoding="utf-8") as f:
            _copy.extend(e for e in json.load(f) if e["site"])
    return _copy


def missing(cc):
    """The stations without a website, and the rows of their transmitters."""
    on = collections.defaultdict(list)
    for kind in ("fm", "am"):
        if db.files(cc, kind):
            for r in db.read(cc, kind):
                if not r.get("until"):
                    on[r["station"]].append(r)
    have = {r["station"] for r in db.read(cc, "facts") if r["website"] and r["src"] != "own-websites" and not r["src"].startswith("listed-")} if db.files(cc, "facts") else set()
    return [s for s in db.read(cc, "stations") if not s["until"] and not s["replaced_by"] and not s.get("website") and s["id"] not in have and not s.get("network")], on


def wikidata(cc, one):
    """station: (address, entry, how). [one] writes a name in one form."""
    todo, on = missing(cc)
    every = collections.Counter(one(s["name"]) for s in db.read(cc, "stations") if not s["until"])
    by = {k: collections.defaultdict(list) for k in ("facility", "call", "name")}
    for e in copy():
        if cc.upper() in e["countries"]:
            for f in e["facility"]:
                by["facility"][f].append(e)
            for c in {c.upper().strip() for c in e["calls"] + [n for n in e["names"] if re.fullmatch(r"[KWCV][A-Z]{2,3}(-FM|-AM|-LP)?", n)]}:
                by["call"][c].append(e)
            for n in {one(n) for n in e["names"]}:
                by["name"][n].append(e)
    out = {}
    for s in todo:
        rows, name = on[s["id"]], one(s["name"])
        hit, how = [], "facility"
        if cc == "us":
            hit = [e for f in {r.get("facility") for r in rows} if f for e in by["facility"].get(f, [])]
        if not hit and cc in CALLS:
            how = "call sign"
            hit = [e for c in {(r.get("callsign") or "").upper() for r in rows} | {s["name"].upper()} if re.fullmatch(r"[A-Z0-9]{3,5}(-[A-Z]{2})?", c) for e in by["call"].get(c, [])]
        if not hit and len(name) >= 3 and every[name] == 1:
            how = "name"
            hit = by["name"].get(name, [])
        if len({e["q"] for e in hit}) != 1:
            continue
        e = hit[0]
        theirs, ours = {round(float(x), 1) for x in e.get("mhz") or [] if re.fullmatch(r"\d+(\.\d+)?", str(x))}, {round(int(r["freq_khz"]) / 1000, 1) for r in rows if r["freq_khz"]}
        if how == "name" and theirs and ours and not theirs & ours:
            continue
        if cc == "us":  # call signs move from station to station: the entry has to know today's, and without the facility number the frequency too
            calls = {(r.get("callsign") or "").upper().split("-")[0] for r in rows} | {s["name"].upper().split("-")[0]}
            known = {re.split(r"[- ]", c.upper())[0] for c in e["calls"] + e["names"]}
            if not calls & known or how != "facility" and not theirs & ours and not re.fullmatch(r"[KW]\d{3}[A-Z]{2}", s["name"]):
                continue
        out[s["id"]] = (e["site"][0], e["q"], how)
    return out


NONE = {"live", "online", "player", "webradio", "home", "music", "news"}
PLAIN = {"musica", "musique", "hits", "station", "local", "sport", "info", "life", "more", "best", "city", "nova", "rock", "classic", "love"}


def core(name, one):
    return one(re.sub(r"(?i)\b\d{2,4}([.,]\d+)?\b|\bfm\b|\bam\b|\bradio\b", " ", name))


def by_name(cc, pages, one, used):
    """{station: [(page, why)]}: the name in the title, the site's name or the address; the frequency with its decimal in the title, or beside FM or MHz in the text;
    no other frequency in the title; no other station with this name on this frequency."""
    todo, on = missing(cc)
    mine = {s["id"]: {int(r["freq_khz"]) for r in on[s["id"]] if r["freq_khz"] and int(r["freq_khz"]) > 60000} for s in todo}
    names = collections.defaultdict(list)  # everybody on a frequency, by the bare name
    for s in db.read(cc, "stations"):
        if not s["until"]:
            for k in {int(r["freq_khz"]) for r in on[s["id"]] if r["freq_khz"]}:
                names[k].append((s["id"], core(s["name"], one)))
    kept = []
    for p in pages:
        title = " ".join([p["title"]] + [v for k, v in p["says"] if "desc" not in k])
        head = " ".join([p["title"]] + [v for _, v in p["says"]])
        said = {round(float(m.replace(",", ".")) * 1000) for m in re.findall(r"(?<![\d.,])(\d{2,3}[.,]\d)0?(?![\d])", title)}
        near = {round(float((a or b).replace(",", ".")) * 1000) for a, b in re.findall(r"(?i)(?<![\d.,])(\d{2,3}[.,]\d)0? ?(?:fm|mhz)|(?:fm|mhz) ?(\d{2,3}[.,]\d)(?!\d)", head + " " + p["text"])}
        kept.append((p, one(title), one(net.host_of(p["final"]).removeprefix("www.").rsplit(".", 1)[0]), said, near))
    out = collections.defaultdict(list)
    for s in todo:
        name = core(s["name"], one)
        if len(name) < 4 or not mine[s["id"]]:
            continue
        for p, title, host, said, near in kept:
            if p["final"] in used or not (name in title and name not in NONE and (said or name not in PLAIN) or host in (name, name + "fm", "radio" + name, name + "radio", one(s["name"]))):
                continue
            fits = mine[s["id"]] & (said or near)
            if fits and not any(name in n for k in fits for i, n in names[k] if i != s["id"]) and (said or len(near) <= 12):
                out[s["id"]].append((p, f"{'title' if said else 'text'} with its name and {min(fits) / 1000:g}"))
    return out


def radio_browser(cc, one):
    """station: the home page Radio-Browser's daily file gives it, by the same name, or in North America by its call sign; only where all its entries agree on the host."""
    todo, _ = missing(cc)
    names = collections.defaultdict(set)
    for s in todo:
        names[one(s["name"])].add(s["id"])
    for r in db.read(cc, "names") if db.files(cc, "names") else ():
        if r["kind"] == "brand" and r["station"] in {s["id"] for s in todo}:
            names[one(r["name"])].add(r["station"])
    calls = {re.sub(r"-(FM|AM|LP)$", "", s["name"]): s["id"] for s in todo if cc in CALLS and re.fullmatch(r"[KWCX][A-Z]{2,5}(-(FM|AM|LP))?", s["name"])}
    out = collections.defaultdict(set)
    with gzip.open(STREAMS, "rt", encoding="utf-8") as f:
        for e in json.load(f):
            url = (e["url_homepage"] or "").strip()
            if (e["iso_3166_1"] or "").lower() != cc or not re.match(r"https?://[^\s/]+\.[a-z]{2,}", url):
                continue
            hit = names.get(one(e["name"] or ""), set())
            found = {calls[c] for c in re.findall(r"\b[KWCX][A-Z]{2,5}\b", e["name"] or "") if c in calls}
            for i in found if len(found) == 1 else hit if len(hit) == 1 else ():
                out[i].add(url)
    return {i: min(urls, key=len) for i, urls in out.items() if len({re.sub(r"^https?://(www\.)?|/.*$", "", u.lower()) for u in urls}) == 1}


def listed(cc, refuses, one, extra):
    """[extra]: {station: (address, source, page)} of an association's list."""
    rows = {}
    for i, (url, q, how) in wikidata(cc, one).items():
        if refuses(url):
            rows[i] = dict(station=i, website=url, src="listed-wikidata", page=f"https://www.wikidata.org/wiki/{q}", how=how)
    for i, url in radio_browser(cc, one).items():
        if refuses(url):
            same = i in rows and re.sub(r"^https?://(www\.)?", "", rows[i]["website"]).rstrip("/").lower() == re.sub(r"^https?://(www\.)?", "", url).rstrip("/").lower()
            if same:  # two lists that know nothing of each other
                rows[i].update(src2="listed-radio-browser", conf="2")
            elif i not in rows:
                rows[i] = dict(station=i, website=url, src="listed-radio-browser", page="https://backups.radio-browser.info/", how="name")
    for i, (url, src, page) in extra.items():
        if refuses(url):
            rows[i] = dict(station=i, website=url, src=src, page=page, how="list")
    return [rows[i] for i in sorted(rows)]
