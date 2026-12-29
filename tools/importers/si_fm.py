"""FM frequencies from broadcasters' own RadioDNS files (<cache>/picodes/si/<domain>.xml): code and frequency of every transmitter the file names, without a place.

    python tools/importers/si_fm.py it es [--dry]

A frequency that the station has in our data already is left alone, but a row of confidence 1 for it becomes 2: two sources. The others are new rows with the PI."""
import collections
import glob
import html
import os
import re
import sys

from euwest_lib import SI_TERMS, plain, source

import stationdb as db

SEEN = "2026-12-29"
SI = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "picodes", "si")
SI = SI if os.path.isdir(SI) else os.path.join(os.path.dirname(os.path.dirname(db.REPO)), "fmbassy-cache", "picodes", "si")
FILES = {"it": ["radiosportiva.com", "piterpan.it", "belllaemonella.it", "giornaleradio.fm", "marilu.it", "radioclassica.fm", "radiodns.radiomarconi.info", "radioin102.it", "rdns.radiotaormina.it", "rtr99.it", "vibrafm.it"],
         "es": ["radiodns.novaradiolloret.org", "radiodns.radiofalset.fm"]}
NAME = {"GiRadio": "Giornale Radio", "GNetwork": "Giornale Radio", "GRadioFM": "Giornale Radio", "GR NEWS": "Giornale Radio", "Radio Marconi 2": "Radio Marconi", "Radio BeM": "Radio Bella & Monella", "Radio Vibra Fm": "Vibra FM", "Piterpan": "Radio Piterpan", "Sportiva": "Radio Sportiva", "Radio In Sicilia": "Radio In", "Marconi": "Radio Marconi", "Marilu": "Radio Marilù", "Classica": "Radio Classica"}


def main(cc, dry=False):
    count = collections.Counter()
    stations, fm = db.read(cc, "stations"), db.read(cc, "fm")
    active = {r["id"]: r for r in stations if not r["until"]}
    known = {}
    for i, r in active.items():
        known.setdefault(plain(r["name"]), i)
    for r in db.read(cc, "names"):
        if r["station"] in active:
            known.setdefault(plain(r["name"]), r["station"])
    taken = {r["id"] for r in stations} | set(db.read_ids(cc))
    for domain in FILES[cc]:
        path = os.path.join(SI, domain + ".xml")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            t = f.read()
        src = f"{cc}-{plain(domain)}-radiodns"
        for service in re.findall(r"<service\b.*?</service>", t, re.S):
            fms = sorted(set(re.findall(r"fm:([0-9a-f]{3}|[a-z]{2})\.([0-9a-f]{4})\.(\d{5})", service, re.I)))
            name = html.unescape((re.search(r"<mediumName[^>]*>([^<]+)", service) or re.search(r"<shortName[^>]*>([^<]+)", service) or [0, ""])[1]).strip()
            name = NAME.get(name, name)
            if not fms or not name:
                continue
            i = known.get(plain(name)) or known.get(plain("Radio " + name))
            if not i:
                i = db.new_id(cc, taken)
                taken.add(i)
                known[plain(name)] = i
                stations.append({**{c: "" for c in db.schema("stations")["x-columns"]}, **dict(id=i, kind="station", name=name[:80], lang="it" if cc == "it" else "ca", languages="it" if cc == "it" else "ca", conf="3", src=src, seen=SEEN)})
                count["new: " + name] += 1
            for gcc, pi, f in fms:
                k = str(int(f) * 10)
                if not 87500 <= int(k) <= 108000 or int(k) % 50:
                    count["not a frequency: " + k] += 1
                    continue
                mine = [r for r in fm if r["station"] == i and r["freq_khz"] == k and not r["until"]]
                for r in mine:
                    if r["conf"] == "1":
                        r["conf"] = "2"
                        count["confirmed: 1 to 2"] += 1
                if not mine:
                    fm.append({**{c: "" for c in db.schema("fm")["x-columns"]}, **dict(station=i, pi=pi.upper(), ecc=(gcc[1:] if len(gcc) == 3 else "E0" if cc == "it" else "E2").upper(), freq_khz=k, conf="3", src=src, seen=SEEN)})
                    count["added " + name] += 1
            if not dry:
                url = open(path[:-4] + ".url", encoding="utf-8").read().strip() if os.path.exists(path[:-4] + ".url") else f"https://{domain}/radiodns/spi/3.1/SI.xml"
                source(src, f"RadioDNS service information of {domain}", domain, url.split()[0], "broadcaster", SEEN, terms=SI_TERMS)
    print(cc, dict(count), "rows that count:", sum(1 for r in fm if not r["until"] and r["conf"] != "1" and r["freq_khz"]))
    if not dry:
        db.write(cc, "stations", stations)
        db.write(cc, "fm", fm)


if __name__ == "__main__":
    for cc in [a for a in sys.argv[1:] if a in FILES] or FILES:
        main(cc, "--dry" in sys.argv)
