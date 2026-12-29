#!/usr/bin/env python3
"""United States: the FCC's LMS public database files (a US Government work): AM, FM, translators, boosters, low power FM.

    python tools/importers/us_fcc.py [folder]     default: <cache>/lms

The folder holds the unzipped tables facility, license_filing_version, application_facility, app_location, app_am_antenna,
app_antenna, app_antenna_frequency (.dat, '|' separated), from the page of data/_sources/us-fcc-lms.yaml.

One station per licence (facility id). A translator or booster is a transmitter of its primary station (facility.primary_station,
followed through chains). kind=relay under its own call sign: one whose primary is not a licensed AM or FM station, and one
inside the area of its FM primary, which most often carries an HD2-HD8 programme with another name; the table does not say."""
import os
import re
import sys

import regions
from common import CACHE, Table, clean, coord, db, khz, km, kw, number, title, write_country, write_regions

LICENSED = {"LICEN", "LICSL", "LICRP"}  # licensed; and silent; and on reduced power
# A translator this near to its FM primary seldom repeats the main programme (it would be heard there anyway) but an HD2-HD8
# one with another name: it goes under its own call sign.
STATE = {"72111": "GA"}  # WAFS Atlanta: the file says CA
INSIDE_KM = 40
FULL, FILL = {"AM", "FM", "FL"}, {"FX", "FB"}
AUXILIARY = {"FS", "AX"}  # the reserve transmitter: often another site, with a fraction of the power


def rows(folder, table, *columns):
    with open(os.path.join(folder, table + ".dat"), encoding="latin-1", newline="") as f:
        at = {c: i for i, c in reversed(list(enumerate(f.readline().rstrip("\n").split("|"))))}
        want = [at[c] for c in columns]
        last = max(want)
        for line in f:
            p = line.rstrip("\n").split("|")
            if len(p) > last:
                yield [p[i] for i in want]


def degrees(d, m, s, side):
    v = number(d)
    if v is None:
        return None
    v += (number(m) or 0) / 60 + (number(s) or 0) / 3600
    return -v if side in ("S", "W") else v


def near(a, b):
    return km({"lat": a[1], "lon": a[2]}, {"lat": b[1], "lon": b[2]})


def main(folder):
    t = Table("us", "us-fcc-lms", "zxx")
    fac = {}
    for active, status, service, call, freq, city, state, fid, lid, primary in rows(
            folder, "facility", "active_ind", "facility_status", "service_code", "callsign", "frequency", "community_served_city",
            "community_served_state", "facility_id", "license_filing_id", "primary_station"):
        if active != "Y" or status not in LICENSED or service not in FULL | FILL:
            continue
        call = clean(call).upper()
        f = number(freq)
        f = None if f is None else round(f) if service == "AM" else khz(f, 100)
        if not re.fullmatch(r"[KW][A-Z0-9-]{2,9}", call) or not f:
            t.drop("no usable call sign or frequency")
            continue
        if not (530 <= f <= 1700 if service == "AM" else 87_500 <= f <= 108_000):
            t.drop("off the band")
            continue
        if f"US-{state}" not in regions.names("US"):
            t.drop("community outside the US")
            continue
        state = STATE.get(fid, state)
        fac[fid] = {"service": service, "call": call, "freq": f, "city": title(city), "state": state, "lid": lid, "primary": primary}
    by_lid = {f["lid"]: i for i, f in fac.items()}

    versions = {}
    for lid, active, ts, app, service, auth in rows(folder, "license_filing_version", "license_filing_id", "active_ind", "create_ts", "filing_version_id",
                                                    "service_code", "auth_type_code"):
        if lid in by_lid:
            versions.setdefault(by_lid[lid], []).append((service not in AUXILIARY, auth == "L", active == "Y", ts, app))
    # application -> [(rank, facility)]: the main transmitter before an auxiliary one, a licence before a permit, the current version, then the newest.
    wanted = {}
    for fid, vs in versions.items():
        for rank, (*_, app) in enumerate(sorted(vs, reverse=True)):
            wanted.setdefault(app, []).append((rank, fid))

    loc, recs = {}, {}
    for app, rec, seq, *lat in rows(folder, "app_location", "aloc_aapp_application_id", "aloc_loc_record_id", "aloc_loc_seq_id",
                                    "aloc_lat_deg", "aloc_lat_mm", "aloc_lat_ss", "aloc_lat_dir", "aloc_long_deg", "aloc_long_mm",
                                    "aloc_long_ss", "aloc_long_dir"):
        if app not in wanted:
            continue
        la, lo = degrees(*lat[:4]), degrees(*lat[4:])
        if la is None or lo is None:
            continue
        for rank, fid in wanted[app]:
            if db.outside("US-" + fac[fid]["state"], la, lo) > 1:  # a slip in one filing: another version may have it right
                t.drop("coordinates far outside the state")
                continue
            recs.setdefault(rec, []).append((rank, fid))
            key = (rank, int(seq) if seq.isdigit() else 0)
            if fid not in loc or key < loc[fid][0]:
                loc[fid] = (key, la, lo, rec)
    antenna = {}
    for rec, ant in rows(folder, "app_antenna", "aant_aloc_loc_record_id", "aant_antenna_record_id"):
        if rec in recs:
            antenna[ant] = recs[rec]
    # The strongest ERP of the best-ranked version that states one.
    erp = {}
    for ant, *power in rows(folder, "app_antenna_frequency", "aafq_aant_antenna_record_id", "aafq_power_erp_kw", "aafq_horiz_erp_kw",
                            "aafq_vert_erp_kw", "aafq_horiz_max_erp_kw", "aafq_vert_max_erp_kw"):
        v = max(number(p) or 0 for p in power)
        for rank, fid in antenna.get(ant, ()) if v else ():
            if fid not in erp or (rank, -v) < erp[fid]:
                erp[fid] = (rank, -v)

    # AM: site and power by mode, from the best-ranked application that has an antenna.
    am = {}
    for app, mode, power, *lat in rows(folder, "app_am_antenna", "aapp_application_id", "am_ant_mode_code", "power", "lat_deg", "lat_min",
                                       "lat_sec", "lat_dir", "long_deg", "long_min", "long_sec", "long_dir"):
        for rank, fid in wanted.get(app, ()):
            if fac[fid]["service"] != "AM":
                continue
            la, lo = degrees(*lat[:4]), degrees(*lat[4:])
            if la is None or lo is None:
                continue
            if fid not in am or rank < am[fid]["rank"]:
                am[fid] = {"rank": rank}
            if rank == am[fid]["rank"]:
                am[fid].setdefault(mode, (number(power), la, lo))

    # A booster without a primary in the file names it: WXBK-FM1 is WXBK's.
    full = {f["call"].split("-")[0]: i for i, f in fac.items() if f["service"] == "FM"}
    booster_of = {i: full.get(f["call"].split("-")[0]) for i, f in fac.items() if f["service"] == "FB"}

    def primary(fid):
        """The licensed full station a translator or booster repeats, through chains; None when there is none."""
        met = set()
        while fid in fac and fid not in met:
            if fac[fid]["service"] in FULL:
                return fid
            met.add(fid)
            fid = fac[fid]["primary"] or booster_of.get(fid)
        return None

    for fid, f in fac.items():
        if f["service"] in FULL:
            t.station(fid, f["call"])
    for fid, f in fac.items():
        key = primary(fid)
        if key and f["service"] == "FX" and fac[key]["service"] != "AM" and fid in loc and key in loc and near(loc[fid], loc[key]) < INSIDE_KM:
            key = None
            t.drop("(kept under its own call sign) translator inside the area of its FM primary")
        if key is None:
            key = t.station(fid, f["call"], kind="relay")
        cells = {"freq_khz": f["freq"], "callsign": f["call"], "facility": fid,
                 "region": "US-" + f["state"], "site": f["city"][:80].strip()}
        if f["service"] == "AM":
            modes = {m: v for m, v in am.get(fid, {}).items() if m != "rank"}
            day = modes.get("DAY") or modes.get("UNL") or modes.get("")
            night = modes.get("NIG") or modes.get("UNL")
            place = day or night
            if place is None and fid in loc:
                place = (None, loc[fid][1], loc[fid][2])
            if place:
                cells.update(lat=coord(place[1]), lon=coord(place[2]), site_kind="tx")
            t.bearer("am", key, kw_day=kw(day and day[0]), kw_night=kw(night and night[0]), **cells)
        else:
            if fid in loc:
                cells.update(lat=coord(loc[fid][1]), lon=coord(loc[fid][2]), site_kind="tx")
            t.bearer("fm", key, erp_kw=kw(-erp[fid][1] if fid in erp else None), **cells)
    t.save(split=True)
    write_regions("us", regions.names("US"), regions.borders("US"))
    basis = "Every licensed station of the FCC's LMS public database files; stations licensed but silent are included"
    write_country("us", code="US", name="United States", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="100", am_step_khz="10",
                  fm_level="complete", fm_as_of=t.seen, fm_basis=basis, am_level="complete", am_as_of=t.seen, am_basis=basis, dab_level="n/a",
                  notes="Names are call signs. The PI is computed from the call sign by the lookup, not listed. Channels are 200kHz apart from "
                        "88.1MHz; a few low power stations use 87.9MHz and below. A translator is filed under its primary station; one "
                        "within 40km of an FM primary keeps its own call sign, as it mostly carries an HD Radio programme with another name.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(CACHE, "lms"))
