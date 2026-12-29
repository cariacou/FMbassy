#!/usr/bin/env python3
"""The own site of a station that lists none: addresses made of its name or call sign, kept only when the page itself proves it.

  python -I guess.py FILE [N]     FILE: station ids, one a line; writes <FILE>.pages for webfind.py look

Proof: in North America the call sign and the frequency on the page; elsewhere the name in the title or description, and the frequency or the
town on the page. A page for sale, a directory or a page without its own words never counts.
"""
import collections
import os
import re
import socket
import sys
import unicodedata
from concurrent import futures

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net  # noqa: E402
import stations  # noqa: E402
import text  # noqa: E402
import websites  # noqa: E402
from quiet import WORKERS  # noqa: E402

OWN = dict(GB="co.uk", AU="com.au", NZ="co.nz", ZA="co.za", TR="com.tr", BR="com.br", AR="com.ar", MX="mx", CO="com.co", JP="jp", CN="cn", IN="in", ID="co.id",
           PH="ph", UA="com.ua", MT="com.mt", IL="co.il", TW="com.tw", TH="com", KR="co.kr")


def latin(name):
    k = unicodedata.normalize("NFKD", name.replace("ı", "i").replace("ø", "o").replace("ß", "ss").replace("æ", "ae").replace("đ", "d").replace("ł", "l"))
    return re.sub(r"[^a-z0-9 ]", "", "".join(c for c in k if not unicodedata.combining(c)).lower().replace("-", " ").replace(".", ""))


def hosts(s):
    out = []

    def add(label, ends):
        out.extend(label + "." + e for e in ends if len(label) >= 4)
    if s["calls"]:
        ca = ["ca"] if s["country"] == "CA" else ["com.mx", "mx"] if s["country"] == "MX" else []
        for c in s["calls"][:2]:
            c = c.lower()
            add(c, ["com", "org"] + ca)
            for tail in ("radio", "fm" if s["fm"] else "am"):
                add(c + tail, ["com", "org"] + ca)
    own = [OWN.get(s["country"], s["country"].lower())]
    if s["country"] in ("TR", "UA", "PH", "MX", "ID", "BR", "AR", "CO"):
        own.append(s["country"].lower())
    for n in [n for n in stations.spoken(s) if not s["calls"] or n.upper()[:4] not in s["calls"]][:3]:
        w = latin(n).split()
        if not w or len("".join(w)) < 3:
            continue
        core = [x for x in w if x not in ("radio", "fm", "am", "the")]
        for label in dict.fromkeys(["".join(w), "".join(core) + "fm", "radio" + "".join(core), "".join(core) + "radio", "".join(core), "-".join(w)]):
            add(label, own + ["com", "fm"] if not s["calls"] else ["com"])
    return [h for h in dict.fromkeys(out) if not websites.shared(h)][:24]


def there(host):
    for h in ("www." + host, host):
        try:
            socket.getaddrinfo(h, 443)
            return h
        except (OSError, UnicodeError):
            pass
    return None


def proof(s, page):
    if page.get("parked") or page.get("length", 0) < 200:
        return False
    said = " ".join([page.get("title", "")] + page.get("says", []))
    mhz = {text.mhz(k) for _, _, k in s["fm"] if k}
    on = bool(mhz & set(page.get("mhz", [])))
    if s["calls"]:
        khz = {str(k) for k in s["am"] if k}
        return bool(set(s["calls"]) & set(page.get("calls", []))) and len(page["calls"]) <= 25 and (on or any(k in said for k in khz))
    town = text.same(s["city"])
    named = any(len(text.same(n)) >= 3 and text.agree(n, p) for n in stations.spoken(s) for p in re.split(r"\s+[-|–—•·:»/]+\s+|\|", said)[:12] if p.strip())
    return named and (on or len(town) >= 4 and town in text.same(said))


def main():
    file = sys.argv[1]
    with open(file, encoding="utf-8") as f:
        ids = [x.split()[0] for x in f if x.strip()][:int(sys.argv[2]) if len(sys.argv) > 2 else None]
    every = {s["id"]: s for v in stations.load().values() for s in v}
    todo = {i: hosts(every[i]) for i in ids if i in every}
    asked = sorted({h for v in todo.values() for h in v})
    with futures.ThreadPoolExecutor(96) as pool:
        real = dict(zip(asked, pool.map(there, asked)))
    print("%d addresses of %d stations, %d exist" % (len(asked), len(todo), sum(map(bool, real.values()))), flush=True)
    wanted = [h for h in asked if real[h]]
    # One process asks, so that no site gets two requests at once; others read the pages.
    with futures.ProcessPoolExecutor(WORKERS) as readers, futures.ThreadPoolExecutor(64) as pool:
        websites.reader = lambda page, url: readers.submit(websites.facts, page, url).result(60)
        got = dict(zip(wanted, pool.map(read, ["https://%s/" % real[h] for h in wanted])))
    found, use = [], collections.Counter()
    for i, v in todo.items():
        for h in v:
            if got.get(h) and proof(every[i], got[h]):
                found.append((i, got[h]["final"]))
                use[net.host_of(got[h]["final"])] += 1
                break
    found = [(i, u) for i, u in found if use[net.host_of(u)] <= 3]
    with open(file + ".pages", "w", encoding="utf-8") as f:
        f.writelines("%s %s\n" % x for x in found)
    print("%d stations with a page of their own: %s.pages" % (len(found), file))


def read(url):
    try:
        return websites.read(url)
    except Exception:
        return {}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
