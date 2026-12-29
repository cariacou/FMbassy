"""Gulf states: stations whose own page prints the frequency, read on 2026-12-29 (<cache>/gaps/gulf/). No regulator there has an open list.

    python tools/importers/gulf_own.py        after gulf_broadcasters.py; a second run changes nothing"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import source  # noqa: E402

import stationdb as db  # noqa: E402

SEEN = "2026-12-29"
CH4 = ("ae-ch4-stations", "Pages of Channel 4 Radio Network", "Channel 4 Radio Network", "https://www.ch4.ae/")
ROWS = {"ae": [("Channel 4 FM", "en", "104800", "Ajman", "AE-AJ", CH4), ("Al Rabia FM", "en", "107800", "Ajman", "AE-AJ", CH4), ("Gold 101.3 FM", "en", "101300", "Ajman", "AE-AJ", CH4), ("89.1 Radio 4 FM", "en", "89100", "Ajman", "AE-AJ", CH4)],
        "qa": [("Radio Olive", "en", "106300", "Doha", "", ("qa-olive", "Home page of Radio Olive", "Radio Olive", "https://www.olive.qa/")),
               ("QBS Radio", "en", "97500", "Doha", "", ("qa-qbs", "Home page of QBS Radio", "Qatar Media Corporation", "https://www.qbsradio.qa/"))]}
SPOKEN = {"Al Rabia FM": "ar", "Gold 101.3 FM": "ml", "89.1 Radio 4 FM": "hi", "Radio Olive": "hi"}
AT = {"Ajman": ("25.41", "55.44"), "Doha": ("25.29", "51.53")}

for cc, rows in ROWS.items():
    stations, fm = db.read(cc, "stations"), db.read(cc, "fm")
    taken, by = {s["id"] for s in stations}, {s["name"]: s for s in stations}
    for name, lang, khz, town, region, src in rows:
        source(src[0], *src[1:], "broadcaster", SEEN)
        s = by.get(name)
        if not s:
            s = dict(id=db.new_id(cc, taken), kind="station", name=name, lang=lang, languages=SPOKEN.get(name, "en"))
            stations.append(s)
        s.update(conf="3", src=src[0], seen=SEEN)
        r = next((r for r in fm if r["station"] == s["id"] and r["freq_khz"] == khz), None)
        if not r:
            fm.append(r := dict(station=s["id"], freq_khz=khz, region=region))
        r.update(conf="3", src=src[0], seen=SEEN, site=town, site_kind="town", lat=AT[town][0], lon=AT[town][1])
    db.write(cc, "stations", stations)
    db.write(cc, "fm", fm)
