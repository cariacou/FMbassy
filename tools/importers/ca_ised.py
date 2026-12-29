#!/usr/bin/env python3
"""Canada: ISED's "Spectrum Management System Authorization Data Extract, Broadcast" (TAFL, Open Government Licence - Canada).

    python tools/importers/ca_ised.py [TAFL_Broadcast-LTAF_RadioDiff.csv]

No header. Fields used, from 0: 1 MHz, 14 ERP in dBW, 15 transmitter power in W, 27 class, 31 town, 33 call sign, 39 province,
40 latitude and 41 longitude (WGS84), 47 licence, 54 owner, 56 status, 57 class. Kept: OP (FM in operation) and OOP (AM: one
row per operating mode; the table does not say day or night, so the strongest is kw_day and a second, weaker one kw_night).
A rebroadcaster ("CBF-FM-16") is a transmitter of its parent ("CBF-FM"); one written "CBU-2-FM" of the AM station CBU."""
import csv
import os
import re
import sys

import regions
from common import CACHE, Table, clean, coord, khz, kw, number, title, write_country, write_regions


def parent(call, am=()):
    """"CBF-FM-16" -> "CBF-FM", "CBRZ" -> itself. "CBU-2-FM" is an FM relay of the AM station CBU when there is one in [am], not of CBU-FM, another programme;
    else "CFGP-1-FM" -> "CFGP-FM"."""
    m = re.fullmatch(r"([A-Z]{3,4})(?:-(FM))?(?:-(\d+))?(?:-(FM))?", call)
    if m and m[3] and m[4] and not m[2] and m[1] in am:
        return m[1]
    return m and m[1] + ("-FM" if m[2] or m[4] else "")


def main(path):
    t = Table("ca", "ca-ised-tafl", "zxx")
    am = {}
    rows = [r for r in csv.reader(open(path, encoding="utf-8-sig", errors="replace", newline="")) if len(r) >= 58 and r[56].strip() in ("OP", "OOP")]
    # The AM stations by their letters; also one of which only an AM relay ("CKSB-2") is left: its "CKSB-10-FM" carries Première, CKSB-FM is ICI Musique.
    on_am = {clean(r[33]).upper().split("-")[0] for r in rows if 0.5 < (number(r[1]) or 0) < 1.71}
    for r in rows:
        mhz, lat, lon = number(r[1]), number(r[40]), number(r[41])
        call = clean(r[33]).upper()
        if mhz is None or not (0.5 < mhz < 1.71 or 87.5 <= mhz <= 108):
            continue
        if re.search(r"-HD", call):
            t.drop("HD Radio transmitter of a station listed already")
            continue
        name = call if re.fullmatch(r"VF\d+[A-Z]?|C[A-Z]\d+[A-Z]?", call) else parent(call, on_am)
        region = "CA-" + r[39].strip()
        if not name or lat is None or lon is None or region not in regions.names("CA"):
            t.drop("no readable call sign, place or province")
            continue
        f = round(mhz * 1000) if mhz < 2 else khz(mhz, 100)
        t.station(name, name, owner=clean(r[54]))
        cells = dict(freq_khz=f, callsign=call, region=region, site=title(r[31])[:80].strip(), site_kind="tx",
                     lat=coord(lat), lon=coord(lon))
        if mhz < 2:
            am.setdefault((name, f, call, region), []).append((number(r[15]) or 0, cells))
        else:
            dbw = number(r[14])
            t.bearer("fm", name, facility=clean(r[47]), erp_kw=kw(10 ** (dbw / 10) / 1000 if dbw is not None else None), **cells)
    for (name, *_), modes in am.items():
        modes.sort(key=lambda m: -m[0])
        t.bearer("am", name, kw_day=kw(modes[0][0] / 1000), kw_night=kw(modes[-1][0] / 1000) if len(modes) > 1 else "", **modes[0][1])
    t.save()
    write_regions("ca", regions.names("CA"), regions.borders("CA"))
    basis = "Every transmitter in operation in ISED's broadcast authorization extract"
    write_country("ca", code="CA", name="Canada", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="100", am_step_khz="10",
                  fm_level="complete", fm_as_of=t.seen, fm_basis=basis, am_level="complete", am_as_of=t.seen, am_basis=basis,
                  dab_level="n/a", notes="Names are call signs; -FM stays in the name where an AM station may have the same letters.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(CACHE, "ca", "TAFL_Broadcast-LTAF_RadioDiff.csv"))
