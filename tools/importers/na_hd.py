"""HD Radio in the United States, Canada and Mexico -> data/<cc>/hd.csv

    python tools/importers/na_hd.py <LMS folder> <TAFL_Broadcast csv> <infoboxes.json of wikipedia.py> <Radio-Browser daily file .json.gz>

Subchannel 1, the station itself, confidence 3: US, the FCC's facility table says H (hybrid) or D (all digital) for a licensed AM or FM
station; Canada, the regulator's list has a digital transmitter "CKFM-HD" on the frequency of CKFM.
Subchannels 2 to 8, with stations of their own: the "Subchannels" line of the station's Wikipedia infobox ("HD2: Air1 (Christian) | HD3:
WSKP simulcast"). Confidence 1; 2 when a Radio-Browser entry with that name also carries the call sign or "HD2", or the state.
A line that states a format only ("HD2: Classic country") has no name, so it gives no row."""
import collections
import csv
import gzip
import json
import re
import sys

from common import clean, db, khz, number
from na_names import genre, tokens
from us_fcc import rows as lms

SIMULCAST = re.compile(r"\b(?:simulcasts?|simulcasting|relay|rebroadcasts?|repeats?)\b(?: (?:of|from))?", re.I)
CALL = re.compile(r"(?<![A-Z0-9])([KW][A-Z]{2,3}|C[BFHIJK][A-Z]{1,2}|X[EH][A-Z]{2,5})(?:[- ]?\(?(FM|AM)\)?)?(?![A-Za-z0-9])")
FORMAT = re.compile(r"\b(radio|music|format|station|programming|contemporary|hits?|adult|album|alternative|mainstream|modern|traditional|variety|talk|sports?|news|all|and|the|of|"
                    r"christian|catholic|religious|gospel|worship|praise|southern|urban|rhythmic|classic|soft|smooth|hot|top|active|progressive|deep|cuts?|tracks?|"
                    r"spanish|english|french|hindi|south|asian|latin|mexican|regional|tropical|vietnamese|korean|chinese|public|community|college|student|local|"
                    r"\d0s|\d+|ac|chr|aaa|edm|r|b|n|hip|hop|hiphop|automated|broadcasting|teaching|preaching|service|network|full|time|hour|comedy|sound|indie|new|old|"
                    r"language|weather|children|kids|instrumental|international|world|american|red|dirt|texas|easy|listening|beautiful|oriented|based|with|in|for|"
                    r"conservative|liberal|progressive|business|freeform|eclectic|lgbtq?\+?|pride|dj|mixes|mix|electronic|club|house|blues|programs?|programming|same|as|alternate|hd1|main|channel|various|hymns?|folk|bluegrass|reggae|metal|punk|standards)\b", re.I)


def services(text):
    """{subchannel: (name, call sign it repeats, what is said about it)}"""
    out = {}
    for m in re.finditer(r"HD ?-?([2-8])\s*[:\-–]\s*(.*?)(?=\s*(?:[|;,/]\s*)?HD ?-?[2-8]\s*[:\-–]|$)", text):
        n, said = m[1], clean(m[2]).strip(" |,;")
        if not said or re.search(r"\b(silent|off.?air|defunct|former|unknown|tba|inactive|n/a|dark)\b", said, re.I):
            continue
        call = CALL.search(said) if SIMULCAST.search(said) else None
        if call:
            out[n] = ("", call[1] + ("-" + call[2] if call[2] else ""), said)
            continue
        quoted = re.search(r"[\"“”]\s*(.+?)\s*(?:[\"“”]|$)", said)
        name = quoted[1] if quoted else re.sub(r"\s*\(.*?\)", "", said.split(" | ")[0])
        name = re.sub(r"\bHD ?[2-8]\b", "", re.sub(r"[\"“”']{2,}|[\"“”]", "", name)).strip(" -–,;:/()")
        left = re.findall(r"[^\W_]+", FORMAT.sub(" ", name))
        named = quoted or re.search(r"\d\.\d", name) or left and not SIMULCAST.search(name) and not (genre(name) and all(genre(w) for w in left))
        out[n] = (name if named and 2 <= len(name) <= 60 and "{" not in name else "", "", said)
    return out


def write(cc, found, names, today):
    """[found]: hd rows, `station` an id or ("new", facility, subchannel) with its name in [names]."""
    old = db.read(cc, "hd")
    was = {(r["facility"], r["subchannel"]): r["station"] for r in old}
    stations = {s["id"]: s for s in db.read(cc, "stations")}
    taken = set(stations) | set(db.read_ids(cc))
    for r in found:
        if isinstance(r["station"], tuple):
            s = names[r["station"]]
            i = was.get((r["facility"], r["subchannel"]))
            if not i or i not in stations or stations[i]["src"] != s["src"] or tokens(stations[i]["name"], ()) != tokens(s["name"], ()):
                i = db.new_id(cc, taken)
                taken.add(i)
            stations[i] = {**stations.get(i, {}), "id": i, **s}
            r["station"] = i
    now = {(r["station"], r["facility"], r["subchannel"]) for r in found}
    closed = [{**r, "until": r["until"] or today} for r in old if (r["station"], r["facility"], r["subchannel"]) not in now]
    alive = {r["station"] for k in db.BEARERS for r in (db.read(cc, k) if k != "hd" else found) if not r.get("until")}
    for r in closed:
        s = stations[r["station"]]
        if s["id"] not in alive and s["src"] == "en-wikipedia":
            s["until"] = s["until"] or today
    if found or old:
        db.write(cc, "hd", found + closed)
        by = collections.defaultdict(str)
        for k in ("fm", "am"):
            for r in db.read(cc, k):
                by[r["station"]] = by[r["station"]] or r["region"]
        near = {r["facility"]: r["region"] for k in ("fm", "am") for r in db.read(cc, k) if r["facility"]}
        for r in found + closed:
            by[r["station"]] = by[r["station"]] or near.get(r["facility"], "")
        db.write(cc, "stations", list(stations.values()), (lambda s: by[s["id"]][3:6].strip().lower() or "xx") if cc == "us" else None)


def main(folder, tafl, boxes, browser):
    today = db.sources()["us-fcc-lms"]["fetched"]
    held = {}  # facility -> its transmitter, licensed stations only
    by_call = collections.defaultdict(list)
    for cc in ("us", "ca", "mx"):
        relays = {s["id"] for s in db.read(cc, "stations") if s["kind"] == "relay"}
        for k in ("fm", "am"):
            for r in db.read(cc, k):
                if not r["until"] and r["station"] not in relays:
                    if r["facility"]:
                        held.setdefault((cc, r["facility"]), r)
                    base = r["callsign"].split("-")[0]
                    by_call[cc, base].append(r)
    found = {"us": [], "ca": [], "mx": []}
    count, digital = collections.Counter(), set()
    for fid, active, mode in lms(folder, "facility", "facility_id", "active_ind", "digital_operation"):
        r = held.get(("us", fid))
        if r and active == "Y" and mode in ("H", "D"):
            digital.add(("us", fid))
            found["us"].append(dict(station=r["station"], facility=fid, subchannel="1", freq_khz=r["freq_khz"], callsign=r["callsign"], conf="3", src="us-fcc-lms",
                                    seen=today))
    for t in csv.reader(open(tafl, encoding="utf-8-sig", errors="replace", newline="")):
        if len(t) > 57 and t[56].strip() in ("OP", "OOP") and "-HD" in t[33]:
            f = khz(number(t[1]), 100) if number(t[1]) > 2 else round(number(t[1]) * 1000)
            own = [r for r in by_call["ca", clean(t[33]).upper().split("-")[0]] if r["freq_khz"] == str(f)]
            if not own:
                count["ca digital transmitter without its station"] += 1
                continue
            r = own[0]
            if r["facility"] and ("ca", r["facility"]) not in digital:
                digital.add(("ca", r["facility"]))
                found["ca"].append(dict(station=r["station"], facility=r["facility"], subchannel="1", freq_khz=r["freq_khz"], callsign=r["callsign"], conf="3",
                                        src="ca-ised-tafl", seen=db.sources()["ca-ised-tafl"]["fetched"]))
    streams = collections.defaultdict(list)
    for e in json.load(gzip.open(browser)):
        if e.get("iso_3166_1") in ("US", "CA", "MX"):
            for w in set(tokens(e["name"], ())):
                streams[w].append(e)
    names, seen, wiki = {}, set(), db.sources()["en-wikipedia"]["fetched"]
    for b in json.load(open(boxes, encoding="utf-8")):
        if not b.get("subchannels"):
            continue
        call = (CALL.search((b.get("callsign") or "") + " " + (b.get("name") or "") + " " + b.get("title", "")) or [""])[0].strip()
        fid = re.sub(r"\D", "", b.get("facility_id", "").split(" | ")[0])
        r = held.get(("us", fid))
        cc = "us"
        if not r or r["callsign"].split("-")[0] != re.split(r"[- ]", call)[0]:
            r = None
            for cc in ("ca", "mx"):
                own = [x for x in by_call[cc, re.split(r"[- ]", call)[0]] if x["facility"] and len(x["freq_khz"]) > 4 and f"{int(x['freq_khz']) / 1000:.1f}" in b.get("frequency", "")]
                if own:
                    r = own[0]
                    break
        if not r:
            count["article without a licensed station here"] += 1
            continue
        for n, (name, repeats, said) in services(b["subchannels"]).items():
            if (cc, r["facility"], n) in seen:
                continue
            row = dict(facility=r["facility"], subchannel=n, freq_khz=r["freq_khz"], conf="1", src="en-wikipedia", seen=wiki)
            if repeats:
                base, _, band = repeats.partition("-")
                other = [x for x in by_call[cc, base] if not band or (len(x["freq_khz"]) > 4) == (band == "FM")]
                if len({x["station"] for x in other}) != 1:
                    count["simulcast of a station not found"] += 1
                    continue
                row["station"] = other[0]["station"]
                count["simulcast"] += 1
            elif name:
                want = set(tokens(name, ()))
                near = [e for w in want for e in streams.get(w, ()) if want <= set(tokens(e["name"], ()))]
                own = r["callsign"].split("-")[0].lower()
                if want and any(own in e["name"].lower() or own in (e["url_stream"] or "").lower() or re.search(rf"\bhd ?{n}\b", e["name"], re.I) and (e["iso_3166_2"] or "x") == r["region"][:6].strip()
                                for e in near):
                    row["conf"] = "2"
                    count["name confirmed"] += 1
                key = ("new", r["facility"], n)
                names[key] = {"kind": "station", "name": name, "lang": "es" if cc == "mx" or re.search("spanish|mexican", said, re.I) else "en", "genre": genre(said), "conf": row["conf"],
                              "src": "en-wikipedia", "seen": wiki}
                row["station"] = key
                count["with a name"] += 1
            else:
                count["a format only"] += 1
                continue
            seen.add((cc, r["facility"], n))
            found[cc].append(row)
            if (cc, r["facility"]) not in digital:
                count["subchannels, but no digital operation at the regulator"] += 1
    for cc, rows in found.items():
        write(cc, rows, names, today)
        print(cc, collections.Counter((r["subchannel"] == "1" and "HD1" or "HD2-8") + " conf " + r["conf"] for r in rows))
    print(dict(count))


if __name__ == "__main__":
    main(*sys.argv[1:5])
