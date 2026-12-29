#!/usr/bin/env python3
"""Finds stored websites whose domain went to somebody else: gambling, adult pages, parked or for sale, or a page that has nothing of the station.

    python -I tools/lost_websites.py [cc ...]            from the pages in the cache, all countries without a name; asks nobody
    python -I tools/lost_websites.py --clear [cc ...]    empties the website of every station whose host is in data/_tables/lost_hosts.csv
    python -I tools/lost_websites.py --fetch [cc ...]    first asks for the pages that are missing or older than --days (default 180), one request a site

"LOST": the title or description has the words of such a page and nothing of the station. "LOOK": it has such words and something of the station, or is in a script the
country does not use. "NOTHING", shown with --all: neither the page nor the address says a word of the station or of radio; often a local newspaper, a church or a school that runs it.
A person looks at every line. A domain that is lost goes into data/_tables/lost_hosts.csv, then --clear: tools/check.py refuses it from now on. One that is
fine goes into data/_tables/checked_hosts.csv and is not shown again. Exit code 1 while a LOST line is left."""
import collections
import gzip
import json
import os
import re
import sys
import time

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), p) for p in ("", "logos", "importers")]
import find_websites as fw
import stationdb as db

SIGNS = re.compile(
    r"(?i)\bcasinos?\b|\bcassinos?\b|\bkasinos?\b|\bkazino\b|казино|καζίνο|gambling|\bslots?\b|\bgacor\b|\btogel\b|\bjudi\b|\bsitus\b|\bpoker\b|sportsbook|bookmaker|\bbetting\b|\bapuestas\b|\bapostas\b"
    r"|\bpokies\b|\bjackpot\b|\bbahis\b|sportwetten|paris sportifs?|\bsbobet\b|\bparlay\b|aviator game|bonus code|\bbetway\b|\b1xbet\b|สล็อต|บาคาร่า|คาสิโน|แทงบอล|หวย|nhà cái|cá cược|博彩|娱乐城|彩票|体育官网|官方网站|网站登入"
    r"|\bporn|\bescorts?\b|\bxxx\b|\bhentai\b|\bviagra\b|\bcialis\b|payday loans?|replica watches|essay writing"
    r"|\bcuan\b|link alternatif|\bterpercaya\b|\bdaftar\b.{0,30}\b(resmi|online)\b|\b\w+(bet|slot|toto)(88|77|99|4d)?\b(?= \W)|\w+(88|4d)\b.{0,40}\b(online|resmi|login|hiburan|game)\b")
PARKED = re.compile(  # such a page names its own domain, and with it the station: that proves nothing
    r"(?i)domain (name )?(is |may be )?(for sale|parked|expired)|buy this domain|this domain|domain default page|\bparked\b|parking page|hugedomains|sedoparking|dan\.com|domaine? .{0,20}(à|a) vendre|dominio .{0,20}(en venta|in vendita)|domein .{0,20}te koop"
    r"|domain .{0,30}zu verkaufen|account suspended|cuenta suspendida|default web ?site page|example domain")
RADIO = re.compile(r"(?i)radio|rádio|ràdio|ράδιο|радио|радіо|رادیو|راديو|إذاعة|רדיו|วิทยุ|ラジオ|라디오|방송|廣播|广播|电台|電台|ռադիո|რადიო|\b(fm|am|dab|podcast|on.?air|broadcast\w*|station|emisora|emittente|sender|stream|streaming|webcast|listen|hits)\b")
SCRIPTS = {"han": "[㐀-鿿]", "kana": "[぀-ヿ]", "hangul": "[가-힯]", "thai": "[฀-๿]", "cyrillic": "[Ѐ-ӿ]", "arabic": "[؀-ۿ]", "greek": "[Ͱ-Ͽ]", "hebrew": "[֐-׿]"}
OF_LANG = {"zh": "han", "yue": "han", "ja": "han kana", "ko": "hangul han", "th": "thai", "ru": "cyrillic", "uk": "cyrillic", "be": "cyrillic", "bg": "cyrillic", "sr": "cyrillic", "mk": "cyrillic", "kk": "cyrillic", "ky": "cyrillic",
           "mn": "cyrillic", "tg": "cyrillic", "ar": "arabic", "fa": "arabic", "ur": "arabic", "ps": "arabic", "ku": "arabic", "el": "greek", "he": "hebrew", "yi": "hebrew"}


def key(url):
    return re.sub(r"^https?://(www\.)?", "", url or "", flags=re.I).split("#")[0].rstrip("/").lower()


def foreign(text, langs):
    """The scripts that carry the page's head and that no language of the station's country is written in."""
    letters = len(re.findall(r"[^\W\d_]", text)) or 1
    known = {s for lang in langs for s in OF_LANG.get(lang.split("-")[0], "").split()}
    return [name for name, chars in SCRIPTS.items() if name not in known and len(re.findall(chars, text)) > 0.4 * letters]


def number(khz):
    """98500 -> 98[.,]5; 99000 -> 99(?:[.,]0)?; 1269 -> 1269"""
    if khz < 2000:
        return str(khz)
    return f"{khz // 1000}[.,]{str(khz % 1000).zfill(3).rstrip('0')}" if khz % 1000 else f"{khz // 1000}(?:[.,]0)?"


def judge(page, words, frequencies=(), langs=(), host=""):
    """No text, "LOST", "LOOK" or "NOTHING". [page]: title, says (its descriptions), text. [words]: the names, towns and call signs of the station."""
    head = " | ".join([page.get("title") or ""] + [v for _, v in page.get("says") or ()])
    if len(head.strip(" |")) < 4 and not page.get("text"):
        return ""  # a page that is all script says nothing
    def of_station(text):
        text = fw.plain(text)
        whole = set(re.findall(r"\w+", text))
        return any(w in whole or len(w) > 4 and w in text for w in words) or any(re.search(rf"(?<![\d.,]){number(k)}(?!\d)", text) for k in frequencies)
    sign, other = bool(SIGNS.search(head)), foreign(head, langs)
    if PARKED.search(head):
        return "LOST"
    if sign:
        return "LOOK" if of_station(head) or RADIO.search(head) else "LOST"
    if other and not of_station(head):
        return "LOOK"
    body = head + " " + (page.get("text") or "")
    if len(body) < 60 or of_station(body) or RADIO.search(body) or any(len(w) > 3 and w.replace(" ", "") in host for w in words):
        return ""
    return "" if any(str(k // 100 if k > 2000 else k).rstrip("0") in host for k in frequencies) else "NOTHING"


def words_of(station, names, towns):
    """What a page of this station could say of it: words of its names, its towns, its call sign."""
    out = set()
    for n in [station["name"], station.get("name_latin") or ""] + names:
        out |= {w for w in re.findall(r"\w+", fw.plain(n)) if len(w) > 2 and w not in ("radio", "the", "fm", "am") and not w.isdigit()}
        call = re.match(r"([KWCX][A-Z]{2,4})(?:-(?:FM|AM|LP))?$", n)
        out |= {call[1].lower()} if call else set()
    for t in towns:
        t = fw.plain(re.split(r"[/(,]| - ", t)[0]).strip()
        out |= {t} if len(t) > 3 else set()
    return out


def pages():
    """address -> page, of tools/find_websites.py and of the North American names' run."""
    out = {}
    folder = os.path.join(fw.CACHE, "pages")
    for name in os.listdir(folder) if os.path.isdir(folder) else ():
        try:
            with gzip.open(os.path.join(folder, name), "rt", encoding="utf-8") as f:
                p = json.load(f)
        except (OSError, EOFError, ValueError):
            continue
        if p.get("status") == 200:
            p["text"] = (p.get("text") or "")[:4000]
            for u in (p["url"], p["final"]):
                if key(u) not in out or out[key(u)]["seen"] < p["seen"]:
                    out[key(u)] = p
    path = os.path.join(fw.ALL, "core", "wp", "sites.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for p in json.load(f).values():
                if isinstance(p, dict) and p.get("title"):
                    page = {"title": p["title"], "says": [("", str(p.get(k) or "")) for k in ("site_name", "og_title", "description")], "text": "", "seen": "2026-12-28", "final": p.get("url") or ""}
                    for u in (p.get("asked"), p.get("url")):
                        out.setdefault(key(u), page)
    return out


def websites(cc):
    """[(station's row, address, source, names, towns, frequencies)]"""
    stations = {s["id"]: s for s in db.read(cc, "stations")}
    names, on = collections.defaultdict(list), collections.defaultdict(list)
    for r in db.read(cc, "names") if db.files(cc, "names") else ():
        names[r["station"]].append(r["name"])
    for kind in ("fm", "am"):
        for r in db.read(cc, kind) if db.files(cc, kind) else ():
            on[r["station"]].append(r)
    rows = [(r["station"], r["website"], r["src"]) for r in db.read(cc, "facts") if r["website"]] if db.files(cc, "facts") else []
    rows += [(i, s["website"], s["src"]) for i, s in stations.items() if s["website"]]
    for i, url, src in rows:
        if not stations[i]["until"]:
            yield stations[i], url, src, names[i], [r["site"] for r in on[i] if r["site"]], {int(r["freq_khz"]) for r in on[i] if r["freq_khz"]}


def clear(countries):
    lost = {r["host"] for r in db.table("lost_hosts")}
    for cc in countries:
        for kind in ("facts", "stations"):
            rows = db.read(cc, kind) if db.files(cc, kind) else []
            hit = [r for r in rows if r["website"] and fw.net.host_of(r["website"]).removeprefix("www.") in lost]
            for r in hit:
                print(cc, kind, r.get("station") or r["id"], r["website"], r["src"])
                r["website"] = ""
            if hit:  # a row of facts that has nothing else goes
                db.write(cc, kind, rows if kind == "stations" else [r for r in rows if any(v for k, v in r.items() if k not in ("station", "conf", "src", "src2", "seen"))])


def fetch(countries, known, days):
    """One page of every site that is missing or old, asked under our name, robots.txt and the closed hosts respected."""
    old = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
    ask = {}
    for cc in countries:
        for _, url, _, _, _, _ in websites(cc):
            if known.get(key(url), {}).get("seen", "") < old and not fw.barred(url):
                ask.setdefault(fw.net.host_of(url), url)
    print(len(ask), "sites to ask", flush=True)
    fw.DAY = time.strftime("%Y-%m-%d")
    groups = collections.defaultdict(list)
    for url in ask.values():
        groups[fw.domain(url)].append(url)
    fw.ask_all("websites", groups)


def main(argv):
    days = int(next((a.split("=")[1] for a in argv if a.startswith("--days=")), 180))
    countries = [a for a in argv if not a.startswith("--")] or db.countries()
    if "--clear" in argv:
        clear(countries)
        return 0
    known = pages()
    if "--fetch" in argv:
        fetch(countries, known, days)
        known = pages()
    fine = {r["host"] for r in db.table("checked_hosts")}
    count, shown = collections.Counter(), {}
    for cc in countries:
        spoken = collections.Counter(s["lang"] for s in db.read(cc, "stations"))
        langs = {lang for lang, n in spoken.items() if n > 1} | ({"zh", "ko", "ja", "ru", "ar", "fa", "hy"} if cc in ("us", "ca", "au", "nz", "gb") else set())
        for s, url, src, names, towns, freqs in websites(cc):
            p, host = known.get(key(url)), fw.net.host_of(url).removeprefix("www.")
            count["pages" if p else "no page"] += 1
            if not p or host in fine:
                continue
            what = judge(p, words_of(s, names, towns), freqs, langs | {s["lang"]} | set((s["languages"] or "").split()), host)
            count[what] += bool(what)
            if what and (what != "NOTHING" or "--all" in argv):
                shown.setdefault((what, host), []).append((s["id"], s["name"], url, src, " | ".join([p["title"] or ""] + [v for _, v in p["says"]])[:150].replace("\n", " ")))
    for (what, host), them in sorted(shown.items(), key=lambda x: (x[0][0] != "LOST", x[0][1])):
        i, name, url, src, head = them[0]
        print(what, i + (f" and {len(them) - 1} more" if len(them) > 1 else ""), name, url, src, head, sep=" | ")
    print({k: n for k, n in count.items() if n})
    return 1 if count["LOST"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
