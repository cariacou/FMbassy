"""Italy: the national networks' frequencies by province, from a third magazine's articles (<cache>/gaps/it/qm_*.md, quotidianomotori.com).

    python tools/importers/it_magazine.py [--dry]        after it_build.py and it_catasto.py

A frequency in provinces that touch is one row with all of them as its region: the lists say where it is received, not where it stands. The position is that of the largest of the
towns named, marked as a town. Confidence 1; 2 when a RadioDNS record has the network on the frequency.
That another magazine has the same row proves nothing: they copy one list. Compared on 2026-12-29 by province: Rai Radio 1 the same frequencies in 93 of 102, in the same order in 88; Radio 24 97 of 101; Radio Monte Carlo 101 of 106."""
import collections
import glob
import os
import re
import sys

import it_parse as p
from euwest_lib import source

import stationdb as db

SEEN = "2026-12-29"
CACHE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "it")
MINE = "it-quotidianomotori"
PAGES = {"frequenza-isoradio": "Rai Isoradio", "frequenze-discoradio-fm": "Discoradio", "frequenze-lattemiele": "LatteMiele", "frequenze-r101-fm": "R101", "frequenze-radio-1-fm": "Rai Radio 1", "frequenze-rai-radio-2-fm": "Rai Radio 2",
         "frequenze-rai-radio-3": "Rai Radio 3", "frequenze-radio-105-elenco-streaming": "Radio 105", "frequenze-radio-24-elenco-completo": "Radio 24", "frequenze-radio-kiss-kiss": "Radio Kiss Kiss", "frequenze-radio-maria": "Radio Maria",
         "frequenze-radio-monte-carlo-fm": "Radio Monte Carlo", "frequenze-radio-norba-2025-fm-dab-streaming": "Radio Norba", "frequenze-radio-sportiva-streaming": "Radio Sportiva", "frequenze-radio-subasio": "Radio Subasio",
         "frequenze-radiofreccia-fm": "Radiofreccia", "frequenze-rtl-102-5-elenco-completo": "RTL 102.5", "frequenze-virgin-radio": "Virgin Radio", "radio-zeta-frequenze-fm": "Radio Zeta", "frequenze-radio-italia": "Radio Italia",
         "frequenze-radio-capital": "Radio Capital", "frequenze-radio-deejay": "Radio Deejay", "frequenze-m2o-fm": "m2o", "frequenze-rds-elenco-streaming": "RDS 100% Grandi Successi"}


def main(dry=False):
    count = collections.Counter()
    stations, fm = db.read("it", "stations"), [r for r in db.read("it", "fm") if r["src"] != MINE]
    beside = {r["code"]: set(r["neighbours"].split()) for r in db.read("it", "regions")}
    active = {r["id"]: r for r in stations if not r["until"]}
    ids = {}
    for i, r in active.items():
        ids.setdefault(r["name"], i)
    taken = {r["id"] for r in stations} | set(db.read_ids("it"))
    for name in sorted(set(PAGES.values()) - set(ids)):
        ids[name] = db.new_id("it", taken)
        taken.add(ids[name])
        stations.append({**{c: "" for c in db.schema("stations")["x-columns"]}, **dict(id=ids[name], kind="station", name=name, lang="it", languages="it", conf="2", src=MINE, seen=SEEN)})
        active[ids[name]] = stations[-1]
        count["new stations"] += 1
    rows = collections.defaultdict(list)
    for r in fm:
        if not r["until"] and r["freq_khz"]:
            rows[r["station"], r["freq_khz"]].append(r)
    for path in sorted(glob.glob(os.path.join(CACHE, "qm_*.md"))):
        name = PAGES.get(os.path.basename(path)[3:-3])
        if not name:
            continue
        with open(path, encoding="utf-8") as f:
            text = re.sub(r"\]\([^)]*\)", "", f.read())
        text = re.sub(r"\*\*|\[|DAB\+? blocco[^\n]*", "", text[text.find("\n# "):])                # the list itself, not the summary above it
        text = "\n".join(l for l in text.split("\n") if not l.startswith("|") or "MHz" in l or re.search(r"\d[.,]\d", l))
        found = collections.defaultdict(dict)
        for (k, _, pv), (site, lat, lon, size, _) in p.rows(p.parse(text, tuple(p.REG), 400)[0]).items():
            if pv and "IT-" + pv in beside:
                found[k]["IT-" + pv] = site, lat, lon, size or 0
        i = ids[name]
        for k, at in sorted(found.items()):
            left = set(at)
            while left:                             # provinces that touch
                group, new = set(), {left.pop()}
                while new:
                    group |= new
                    new = {x for g in new for x in beside[g] if x in left}
                    left -= new
                mine = [r for r in rows[i, str(k)] if set(r["region"].split()) & group]
                dns = any(r["src"] == "it-radiodns-names" or r["pi"] for r in rows[i, str(k)])
                if mine:
                    count["there already"] += 1
                    continue
                best = max(group, key=lambda g: at[g][3])
                site, lat, lon, _ = at[best]
                r = {**{c: "" for c in db.schema("fm")["x-columns"]}, **dict(station=i, freq_khz=str(k), region=" ".join([best] + sorted(group - {best})), site=site, site_kind="town", lat=f"{lat:.2f}", lon=f"{lon:.2f}",
                                                                          conf="2" if dns else "1", src=MINE, seen=SEEN)}
                fm.append(r)
                count["added, " + ("with RadioDNS" if dns else "alone")] += 1
                count["  " + name] += 1
    print(dict(count))
    print("rows that count:", sum(1 for r in fm if not r["until"] and r["conf"] != "1" and r["freq_khz"]))
    if not dry:
        source(MINE, "Articles with the radio networks' frequencies by province", "Quotidiano Motori", "https://www.quotidianomotori.com/automobili/frequenze-radio-fm-dab/", "open-data", SEEN,
               terms="Single facts (network, frequency, province or town); no text taken. Confidence 2 only where a RadioDNS record has the network on the frequency. No terms against reuse found (3 pages read, 2026-12-29)")
        db.write("it", "stations", stations)
        db.write("it", "fm", fm)


if __name__ == "__main__":
    main("--dry" in sys.argv)
