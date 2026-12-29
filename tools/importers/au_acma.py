"""Australia: ACMA's list of licensed broadcasting transmitters (AM, FM), whole. Input: byhand/au/excel/BroadcastTransmitterExcel.xlsx, saved
by a person (acma.gov.au does not answer programs) and unpacked.

ACMA gives call signs, not the names on air. The name comes from Wikipedia's list of Australian stations when that has the same
frequency at the same place (within 150km of the transmitter); the national networks from the call sign's own ending. Without a
match the station keeps its call sign as its name (lang zxx), kind=relay when it has none of its own to go by.
Needs openpyxl."""
import collections
import re
import sys

import openpyxl

from apac_common import CACHE, Country, clean, coord, distance_km, dms, norm, num, os, read_text, source, wikitables
from apac_regions import town_region

SEEN = "2026-12-28"
AREAS = {"swslopes", "snowymountains"}       # place names, never a station's name; main() adds those of ACMA
STATES = {"Australian Capital Territory": "ACT", "New South Wales": "NSW", "Victoria": "VIC", "Queensland": "QLD", "South Australia": "SA",
          "Western Australia": "WA", "Tasmania": "TAS", "Northern Territory": "NT"}
ABC = "Australian Broadcasting Corporation"
SBS = "Special Broadcasting Service"
NATIONAL = [(r"\dABCRN|\dRN", "ABC Radio National", "varied", "https://www.abc.net.au/listen/radionational", ABC),
            (r"\dPNN|\dPB", "ABC NewsRadio", "news", "https://www.abc.net.au/listen/newsradio", ABC),
            (r"\dABCFM", "ABC Classic", "classical", "https://www.abc.net.au/listen/classic", ABC),
            (r"\dJJJ", "triple j", "pop", "https://www.abc.net.au/triplej", ABC),
            (r"\dSBSFM|\dEA", "SBS Radio", "varied", "https://www.sbs.com.au/audio", SBS)]


def tidy(name):
    name = re.sub(r"\s*\((?:previously|formerly|was|ex|relay|simulcast|network|radio)[^)]*\)", "", name, flags=re.I)
    name = name.replace("[", "").replace("]", "")
    name = re.sub(r"^[& ]*\d+(?:\.\d+)?\s*[km]Hz\s*|/T$|^FM Relay of ", "", name, flags=re.I)
    name = re.sub(r"^(?:relay|repeater|retransmission|rebroadcast|translator)(?: of| for)?:?\s*", "", name, flags=re.I)
    name = re.sub(r"\s+(?:relay|repeater)$", "", name, flags=re.I).strip(" –-*,.;:")
    name = re.sub(r"^\d[A-Z]{2,4}\|| from \d{1,2} \w+ \d{4}$", "", name)
    name = re.sub(r"^(.{6,}?)\s+\1.*$", r"\1", name)
    return re.sub(r"(FM \d+\.\d) FM$", r"\1", name)



def places():
    """Town -> coordinates by state."""
    out = {}
    for name, la, lo, region, _, other in town_region("AU"):
        for n in [name] + other:
            out.setdefault((region[3:], norm(n)), (la, lo))
    return out


def wiki():
    """[(band, kHz, place or None, coordinates or None, call sign, name)]"""
    towns, out = places(), []

    def find(state, place):
        for p in re.split(r"[,/&–-]| and ", place):
            if (state, norm(p)) in towns:
                return towns[state, norm(p)]
        return None

    text = read_text("wp", "en_List_of_radio_stations_in_Australia.txt")
    state = place = ""
    for line in text.split("\n"):
        m = re.fullmatch(r"(={2,4})\s*(.*?)\s*\1\s*", line)
        if m:
            t = clean(m.group(2))
            if len(m.group(1)) == 2:
                state = STATES.get(re.sub(r"\s*\(.*", "", t), state)
                place = ""
            else:
                place = re.sub(r" Area$", "", t)
            continue
        m = re.match(r"\*+\s*(\d{2,4}(?:\.\d+)?)\s*(MHz|kHz|FM|AM)?\s*(?:[–—:-]\s*)?(.*)", clean(line)) if line.startswith("*") else None
        if m and state:
            f = float(m.group(1))
            name = next((n for n in map(tidy, re.split(r"\s+[–—-]\s+|\s*\(", m.group(3).strip(" –-"))) if norm(n) not in AREAS), "")
            band = "fm" if 87 <= f <= 108.1 else "am" if 520 <= f <= 1710 else ""
            if band and name and len(name) <= 60:
                out.append((band, round(f * 1000) if band == "fm" else int(f), place, find(state, place), "", name))
    for page in ("en_List_of_radio_stations_in_Australia.txt", "en_List_of_Sydney_radio_stations.txt"):
        for heads, rows in wikitables(read_text("wp", page)):
            h = [clean(c) for c in rows[0]]
            if not any(c.startswith("Frequency") for c in h):
                continue
            ci, fi = h.index("Callsign"), [i for i, c in enumerate(h) if c.startswith("Frequency")][0]
            ni = [i for i, c in enumerate(h) if c.startswith(("Branding", "Station name"))][0]
            li = h.index("Location") if "Location" in h else None
            st = "NSW" if "Sydney" in page else next((v for k, v in STATES.items() if heads.startswith(k)), "")
            for r in rows[1:]:
                if len(r) < len(h):
                    continue
                m = re.match(r"\D*(\d{2,4}(?:\.\d+)?)", clean(r[fi]))
                name = tidy(clean(re.split(r"<br", r[ni])[0]))
                if not m or not name or len(name) > 60:
                    continue
                f = float(m.group(1))
                band = "fm" if 87 <= f <= 108.1 else "am" if 520 <= f <= 1710 else ""
                loc = clean(r[li]) if li is not None else ""
                xy = find(st, loc) or find("NSW", "Sydney" if "Sydney" in page + heads else "") or (find("ACT", "Canberra") if st == "ACT" else None)
                if band:
                    out.append((band, round(f * 1000) if band == "fm" else int(f), loc, xy, clean(r[ci]).upper(), name))
    return out


def main():
    book = openpyxl.load_workbook(os.path.join(os.path.dirname(CACHE), "byhand", "au", "excel", "BroadcastTransmitterExcel.xlsx"), read_only=True)
    rows = []
    for band in ("am", "fm"):
        it = book[band.upper()].iter_rows(values_only=True)
        head = next(it)
        for v in it:
            r = dict(zip(head, v))
            la, lo = (dms(*re.match(r"(\d+) (\d+) ([\d.]+)([NSEW])", r[k]).groups()) for k in ("Latitude", "Longitude"))
            f = round(r["Frequency(MHz)"] * 1000) if band == "fm" else int(r["Frequency(kHz)"])
            rows.append(dict(band=band, f=f, call=re.sub(r"/T$", "", (r["Callsign"] or "").strip().upper()), lat=la, lon=lo, r=r, lic=str(r["Licence Number"]),
                             purpose=r["Purpose"], area=r["Area Served"], state=r["State"]))
    AREAS.update(norm(re.sub(r"\s*\(.*", "", x["area"])) for x in rows)
    names = collections.defaultdict(list)
    for band, f, place, xy, call, name in wiki():
        names[band, f].append((place, xy, call, name))
    # What Wikipedia calls the station on this frequency at this place.
    for x in rows:
        hits = {}
        for place, xy, call, name in names[x["band"], x["f"]]:
            if call and x["call"] and call != x["call"] and x["purpose"] != "National" and re.fullmatch(r"\d[A-Z]{2,4}", call):
                continue  # the list says itself that this is another station
            d = distance_km(x["lat"], x["lon"], *xy) if xy else None
            same_place = norm(place) and (norm(place) in norm(x["area"]) or norm(x["area"]) in norm(place))
            if norm(name) == norm(place) or re.fullmatch(r"\d[A-Z]{2,4}", name) and x["call"] and name != x["call"] or re.fullmatch(r"ABC RR|\d+", name) \
                    or x["purpose"] in ("Commercial", "Community", "HPON") and re.match(r"ABC|SBS|triple j$|Radio National|NewsRadio", name, re.I) \
                    or x["purpose"] == "National" and not re.match(r"ABC|SBS|triple j|Radio National|NewsRadio", name, re.I):
                continue
            if call and x["call"] and call == x["call"] or (d is not None and d < (150 if x["purpose"] in ("National", "Commercial") else 60)) or (xy is None and same_place):
                hits.setdefault(norm(name), (0 if call and call == x["call"] else 1, d if d is not None else 100, name))
        best = sorted(hits.values())
        x["wiki"] = best[0][2] if best else ""
        x["weight"] = 0 if not best else (5 if best[0][0] == 0 else 1 / (1 + best[0][1] / 20))
    c = Country("au", "au-acma", SEEN, "3")
    # One call sign is one station: the name most of its transmitters have.
    votes = collections.defaultdict(collections.Counter)
    for x in rows:
        if x["call"] and x["wiki"]:
            main_one = x["purpose"] not in ("Retransmission", "s212 Retransmission")
            votes[x["call"]][x["wiki"]] += x["weight"] * (100 if main_one else 1)
    report = collections.Counter()
    for x in rows:
        call, r = x["call"], x["r"]
        first = x["band"] + str(x["f"])
        nat = next((n for n in NATIONAL if re.fullmatch(n[0], call)), None)
        if nat:
            s = c.station(nat[1], nat[1], "en", genre=nat[2], website=nat[3], owner=nat[4], languages="" if nat[4] == SBS else "en")
            report["national"] += 1
        elif re.fullmatch(r"\dABCRR", call):
            # One call sign for the relays of several ABC local stations: the name on that transmitter decides.
            local = x["wiki"] if x["wiki"].startswith("ABC ") and "National" not in x["wiki"] and "Classic" not in x["wiki"] else ""
            if local:
                s = c.station("abc:" + norm(local), local, "en", first=first, conf="2", src="au-wikipedia", owner=ABC, languages="en")
            else:
                s = c.station(call, "ABC Local Radio " + call, "en", first=first, owner=ABC, languages="en", kind="relay")
            report["abc local relay"] += 1
        elif call:
            top = [t for t in votes[call].most_common(1) if t[1] >= 10]
            if top:
                # Wikipedia and ACMA agree on call sign or place and frequency: 2.
                key = "abc:" + norm(top[0][0]) if x["purpose"] == "National" or top[0][0].startswith("ABC ") else call  # a relay at a mine is licensed as a retransmission
                s = c.station(key, top[0][0], "en", first=first, conf="2", src="au-wikipedia", owner=ABC if key.startswith("abc:") else "",
                              aka=call if norm(call) not in norm(top[0][0]) else "")
                report["named"] += 1
            else:
                s = c.station(call, call, "zxx", first=first)
                report["call sign only"] += 1
        elif x["wiki"]:
            s = c.station("open:" + norm(x["wiki"]), x["wiki"], "en", first=first, conf="2", src="au-wikipedia")
            report["narrowcast named"] += 1
        else:
            s = c.station("lic:" + x["lic"], f"{x['purpose']} {x['lic']}"[:80], "zxx", first=first, kind="relay")
            report["unnamed"] += 1
        row = dict(freq_khz=str(x["f"]), callsign=re.sub(r"[^A-Z0-9-]", "-", call), facility=x["lic"], region="AU-" + x["state"] if x["state"] != "EXT" else "", site=r["Site Name"].strip()[:80].strip() if r["Site Name"] else "",
                   site_kind="tx", lat=coord(x["lat"]), lon=coord(x["lon"]))
        row["site"] = re.sub(r"\s+", " ", x["area"] or row["site"])[:80]
        if x["band"] == "fm":
            c.add("fm", s, erp_kw=num((r["Maximum ERP (W)"] or 0) / 1000), **row)
        else:
            kw = num((r["Transmitter Power (W)"] or 0) / 1000)
            hours = (r["Hours of Operation"] or "").lower()
            c.add("am", s, kw_day="" if "night" in hours else kw, kw_night="" if "day" in hours else kw, **row)
    source("au-acma", title="List of transmitters with a licence to broadcast (October 2026)", publisher="Australian Communications and Media Authority",
           url="https://www.acma.gov.au/list-transmitters-licence-broadcast", kind="regulator", licence="CC-BY-2.5-AU",
           attribution="Based on Australian Communications and Media Authority (ACMA) data, CC BY 2.5 AU, processed.",
           terms="The page: This data is licensed under a Creative Commons Attribution 2.5 Australia Licence. You must attribute ACMA material released under Creative Commons. Extracted 2026-10-15, saved by a person.",
           fetched=SEEN)
    source("au-wikipedia", title="List of radio stations in Australia; List of Sydney radio stations", publisher="Wikipedia contributors",
           url="https://en.wikipedia.org/wiki/List_of_radio_stations_in_Australia", kind="open-data", licence="CC-BY-SA-4.0",
           attribution="Station names compared with Wikipedia.", terms="Text CC BY-SA 4.0; only single facts (the name on a frequency) are taken, each matched with ACMA's transmitter.",
           fetched=SEEN)
    c.save(part=lambda r: (r.get("region") or "AU-xx")[3:].split()[0].lower(), code="AU", name="Australia", rds="yes",
           fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9,
           fm_level="complete", fm_as_of="2026-10-15", fm_basis="ACMA's list of licensed broadcasting transmitters, whole. A licence does not prove the transmitter is on. Low-power open narrowcasting (87.6 to 88.0MHz, class licence) is not in ACMA's list.",
           am_level="complete", am_as_of="2026-10-15", am_basis="ACMA's list of licensed broadcasting transmitters, whole",
           dab_level="none",
           notes="RDS is used by many stations, but nobody allocates or registers the PI codes, some stations send FFFF or change them, and no open list exists: pi is empty, use frequency and site. DAB+ is on air in the capitals, Canberra, Darwin, Hobart and some regional areas; ensembles.csv and dabtx.csv hold ACMA's 23 multiplexes and 63 transmitters (July 2026) by licence number; no source that may be used gives ensemble or service ids. Names: conf 2 where Wikipedia's list and ACMA agree on call sign or place and frequency; elsewhere the call sign stands as the name; relays with a licence number as name are narrowcast services ACMA lists without a call sign.")
    print(report)
    if "-v" in sys.argv:
        for k, v in sorted(votes.items()):
            if len(v) > 1:
                print(k, {a: round(b) for a, b in v.most_common(4)})


if __name__ == "__main__":
    main()
