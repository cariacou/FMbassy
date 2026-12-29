"""Raises rows that only a Wikipedia list gives (confidence 1) to 3 when the station's own site names the same frequency. The site is looked for at the address
Wikidata has, or at the station's name as a domain; a page counts only when it holds both the name and the frequency."""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from euwest_lib import tell  # noqa: E402
from nordeast_lib import cached, latin, norm, source  # noqa: E402
from nordeast_pages import get, on_page, plain  # noqa: E402

TLD = {"hr": ["hr"], "me": ["me"], "al": ["al", "com"], "ba": ["ba"], "rs": ["rs"], "tr": ["com.tr", "com"], "cy": ["com.cy", "com"], "mt": ["com.mt", "com"], "gr": ["gr"], "is": ["is"], "dk": ["dk"], "mk": ["mk", "com.mk"], "no": ["no"], "bg": ["bg"]}
# Lists of streams, not the station itself.
AGGREGATOR = re.compile(r"onlineradyo|canliradyo|724dinle|radio12345|onlineradiobox|tunein|streema|radiostream123|canlidinle")
GENERIC = {"radio", "fm", "radyo", "radjo", "ραδιο"}


def _ascii(name):
    return re.sub(r"[^a-z0-9]", "", norm(name).replace("đ", "d").replace("ı", "i").replace("ł", "l"))


def candidates(cc, name, roman, given):
    out = list(given)
    base = _ascii(roman or name)
    if len(base) >= 5:
        out += [f"https://www.{base}.{tld}/" for tld in TLD[cc]]
    return [u for u in out if not AGGREGATOR.search(u)][:3]


def confirm(b, cc, sites=None):
    """[sites]: {normalised name: [urls]}. Works on the Build before it is written."""
    given = {}
    for w in json.load(open(cached("wikidata.json"), encoding="utf-8")).get(cc.upper(), []):
        if w.get("web"):
            for lab in {w["label"], *[x.split(":", 1)[-1] for x in w.get("labels", "").split("|")]}:
                given.setdefault(norm(lab), []).append(w["web"])
    for n, u in (sites or {}).items():
        given[n] = u + given.get(n, [])
    todo = {}
    for (key, pi, freq, site), row in b._fm.items():
        if row["conf"] == "1" and freq:
            todo.setdefault(key, []).append((freq, row))
    stations = {k: b.st[k] for k in todo}

    def look(key):
        s = stations[key]
        name, roman = s["name"], s.get("name_latin", "")
        for url in candidates(cc, name, roman, given.get(norm(name), []) + given.get(norm(roman), [])):
            found = on_page(url) if get(url) else set()
            text = norm(plain(url)) if found else ""
            words = [w for w in re.split(r"[^\w]+", (roman or name)) if len(w) > 2 and norm(w) not in GENERIC and not w.isdigit()] or [name]
            if found & {f for f, _ in todo[key]} and any(norm(w) in text for w in words):
                return key, url, found
        return key, "", set()

    src, seen, raised = f"{cc}-station-pages", "2026-12-28", 0
    with ThreadPoolExecutor(12) as pool:
        for key, url, found in pool.map(look, list(stations)):
            for freq, row in todo[key]:
                if freq in found:
                    row.update(conf="3", src=src, seen=seen)
                    tell(row, src, 3, seen, ["freq_khz"])
                    raised += 1
            if url:
                b.st[key].update(conf="3", src=src, seen=seen, website=url)
                tell(b.st[key], src, 3, seen, ["name", "website"], url)
    if raised:
        source(src, "Frequencies on the stations' own sites", "The stations themselves (address in stations.csv)", "https://www.wikidata.org/", "broadcaster", seen,
               terms="Single facts: the frequency that the station's own page names, compared with the list that gave it first")
    print(cc, "confirmed on the stations' own pages:", raised, "of", sum(len(v) for v in todo.values()))
