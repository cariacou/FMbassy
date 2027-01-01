#!/usr/bin/env python3
"""The reference lookup (docs/CONTRACT.md, Lookup) on a built pack. Every rule returns nothing when it is not sure.

    python tools/lookup.py build/fmbassy-world.sqlite fm --pi C202 --khz 89100 --country GB [--ps "BBC R2"] [--ecc E1]
    python tools/lookup.py PACK fm --khz 80000 --country JP --region JP-13        (no code: by place or region)
    python tools/lookup.py PACK am --khz 640 --country US --lat 34.0 --lon -118.2
    python tools/lookup.py PACK dab --sid C221 --ecc E1 [--eid CE15] [--label "BBC Radio 1"]
    python tools/lookup.py PACK ensemble --eid CE15 --ecc E1
    python tools/lookup.py PACK call --call KPBS [--khz 89500]
    python tools/lookup.py PACK facility --facility 58823 --country US

tools/tests/vectors.json holds cases with their answers for other languages."""
import argparse
import json
import math
import os
import re
import sqlite3
import sys

AMERICAS = ("US", "CA", "MX")
NEIGHBOURS_COUNT = ("most", "complete")  # completeness of the own country that lets a neighbour's station, at a known distance, be the answer
BY_REGION = ("complete",)  # completeness that "the only one in this region" rests on: a missing station would make it a wrong name


def plain(text):
    return re.sub(r"[\W_]", "", text or "").lower()


def same_text(sent, listed):
    """PS or label against the listed one: letters and digits only, case ignored."""
    return plain(sent) == plain(listed)


def pi_to_callsign(pi, special):
    """NRSC-4-B annex D: a US PI's call sign, None when it has none. [special]: pi -> three-letter call sign."""
    n = int(pi, 16)
    if n & 0xFFF0 == 0xAFA0 and n & 0xF < 0xA:
        n = (n & 0xF) << 12
    elif n & 0xFF00 == 0xAF00:
        n = (n & 0xFF) << 8
    elif n & 0xF000 == 0xA000:
        n = (n & 0x0F00) << 4 | n & 0x00FF
    if f"{n:04X}" in special:
        return special[f"{n:04X}"]
    if not 0x1000 <= n <= 0x994F:
        return None
    first, n = ("K", n - 0x1000) if n < 0x54A8 else ("W", n - 0x54A8)
    return first + "".join(chr(65 + n // d % 26) for d in (676, 26, 1))


CANADA = ("CF", "CH", "CI", "CJ", "CK")
CANADA_SPECIAL = {"CEC4": "VOAR", "CEC5": "VOCM"}


def pi_to_canadian(pi):
    """The Canadian regulator's rule: the calls CFA, CFAA to CFZZ, CHA to CKZZ in their order from C101 on, no code ending in 00; None when it has none."""
    n = int(pi, 16)
    if pi in CANADA_SPECIAL:
        return CANADA_SPECIAL[pi]
    if not 0xC101 <= n <= 0xCEC3 or n & 0xFF == 0:
        return None
    n = (n - 0xC100 >> 8) * 255 + (n & 0xFF) - 1
    third, last = n % 702 // 27, n % 27
    return CANADA[n // 702] + chr(65 + third) + (chr(64 + last) if last else "")


def canadian_to_pi(call):
    """The other way round, for the station and its rebroadcasters (CJRS-FM-1 sends the code of CJRS-FM); None for CBC's calls, whose networks have codes of their own, and VF."""
    call = re.sub(r"-.*", "", call.upper())
    for pi, c in CANADA_SPECIAL.items():
        if c == call:
            return pi
    m = re.fullmatch(r"(CF|CH|CI|CJ|CK)([A-Z])([A-Z]?)", call)
    if not m:
        return None
    n = CANADA.index(m[1]) * 702 + (ord(m[2]) - 65) * 27 + (ord(m[3]) - 64 if m[3] else 0)
    return f"{0xC100 + (n // 255 << 8) + n % 255 + 1:04X}"


def callsign_to_pi(call, special):
    """The other way round; None for a call sign without a code (translators)."""
    call = re.sub(r"-(FM|LP|AM|FM\d+)$", "", call.upper())
    for pi, c in special.items():
        if c == call:
            return pi
    if not re.fullmatch(r"[KW][A-Z]{3}", call):
        return None
    a, b, c = (ord(x) - 65 for x in call[1:])
    n = (0x1000 if call[0] == "K" else 0x54A8) + 676 * a + 26 * b + c
    if n & 0x0F00 == 0:  # P1 0 P3 P4 -> A P1 P3 P4
        n = 0xA000 | (n & 0xF000) >> 4 | n & 0xFF
    if n & 0xFF == 0:  # P1 P2 0 0 -> A F P1 P2
        n = 0xAF00 | n >> 8
    return f"{n:04X}"


def distance_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


OTHER_CODES = {"UK": "GB", "EL": "GR"}  # what people write for a country whose code is another


class Pack:
    def __init__(self, path):
        if not os.path.isfile(path):
            raise ValueError(f"{path}: there is no such file")
        with open(path, "rb") as f:
            start = f.read(16)
        if start[:2] == b"\x1f\x8b":
            raise ValueError(f"{path} is compressed: unpack it first (gzip -d {os.path.basename(path)}, or 7-Zip on Windows)")
        if start != b"SQLite format 3\0":
            raise ValueError(f"{path} is no SQLite file")
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.con.row_factory = sqlite3.Row
        if self.con.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("unknown schema: keep the pack you have")
        self.special = {r["pi"]: r["callsign"] for r in self.con.execute("SELECT * FROM rbds_special")}

    def close(self):
        self.con.close()

    def known_country(self, country):
        """The two letters as the pack writes them; ValueError for a country it does not have."""
        code = country.strip().upper()
        if self.con.execute("SELECT 1 FROM country WHERE code=?", (code,)).fetchone():
            return code
        meant = OTHER_CODES.get(code) or next((c for c, name in self.con.execute("SELECT code, name FROM country") if plain(name) == plain(country)), None)
        raise ValueError(f"unknown country {country}: " + (f"did you mean {meant}?" if meant else "this file has none with that code; it takes two letters, as in GB, FR, US"))

    def rows(self, where, *args):
        return self.con.execute("SELECT b.*, s.network, s.kind, s.regional FROM bearer b JOIN station s ON s.id=b.station "
                                f"WHERE {where} AND b.until IS NULL AND s.status='active' ORDER BY b.id", args).fetchall()

    def around(self, country):
        return {country} | {r[0] for r in self.con.execute("SELECT other FROM neighbour WHERE country=?", (country,))}

    def countries(self, nibble, ecc, country):
        """The countries a code's first digit can mean here."""
        if ecc:
            return {r[0] for r in self.con.execute("SELECT country FROM rds_country WHERE nibble=? AND ecc=?", (nibble, ecc))}
        may = {r[0] for r in self.con.execute("SELECT country FROM rds_country WHERE nibble=?", (nibble,))}
        return may & self.around(country) if country else set()

    def answer(self, station, certainty, conf=None, mismatch=False):
        """[mismatch]: the text sent is none of the station's: the code may be old or reused. The caller decides what to show."""
        if station is None:
            return None
        s = self.con.execute("SELECT * FROM station WHERE id=?", (station,)).fetchone()
        out = {"id": s["id"], "name": s["name"], "certainty": certainty, "conf": conf or s["conf"], "logo": s["logo"]}
        if s["logo"] and s["logo_inherited"]:
            out["logo_from"] = s["network"]  # it has none of its own: this is its parent's
        if s["name"] == s["callsign"]:
            out["nameless"] = True  # nobody knows what it calls itself: a call sign, or what its licence says
        return dict(out, text_mismatch=True) if mismatch else out

    @staticmethod
    def parent(rows):
        """The one parent of these rows' stations: a network, or a normal station that others name in `network`, itself among them or not. None: they have no
        parent in common. One level only: a parent has none itself."""
        heads = {r["network"] or r["station"] for r in rows}
        return heads.pop() if len(heads) == 1 else None

    @staticmethod
    def one(rows):
        """(station, certainty) when one station is left, under its own name, or the parent of several; else (None, None)."""
        ids = {r["station"]: r for r in rows}
        if len(ids) == 1:
            return rows[0]["station"], "exact"
        parent = Pack.parent(rows)
        return (parent, "network") if parent else (None, None)

    @staticmethod
    def contradicts(rows, text):
        """The receiver's steady text is none of those listed: a stale or reused code. No listed text: no comparison."""
        listed = [t for r in rows for t in (r["text"], r["text_short"]) if t]
        return bool(plain(text)) and bool(listed) and not any(same_text(text, t) for t in listed)

    def fm(self, khz=None, pi=None, ecc=None, country=None, ps=None, lat=None, lon=None, region=None):
        """[ps]: only a steady one. A PI that is 0000 or absent: by place or region."""
        if not pi or int(pi, 16) == 0:
            return self.by_frequency("fm", khz, country, lat, lon, region)
        pi = pi.upper()
        found = self.by_code(khz, pi, ecc, country, ps, lat, lon)
        if found or self.knows(khz, pi, ecc, country):
            return found
        # The pack has no station with this code here: many lists come without codes. As if none was heard, but only among rows without a code, for another code is
        # another station; only in the countries the code can mean; and never surer than "region".
        found = self.by_frequency("fm", khz, country, lat, lon, region, self.countries(pi[0], ecc, country))
        return found and dict(found, certainty="region")

    def knows(self, khz, pi, ecc, country):
        """Does the pack know whose this code is, here? Then no answer by code is the answer."""
        listed = self.rows("b.system='fm' AND b.code=?", pi)
        if country in AMERICAS:  # one that stands for a call sign says whose it is
            return bool(pi_to_callsign(pi, self.special) or pi_to_canadian(pi)) or any(r["country"] in AMERICAS and khz and r["freq_khz"] and abs(r["freq_khz"] - khz) <= 50 for r in listed)
        where = self.countries(pi[0], ecc, country)
        return any(r["country"] in where for r in listed) or bool(self.regional(pi, where))

    def by_code(self, khz, pi, ecc, country, ps, lat, lon):
        if country in AMERICAS:
            listed = [r for r in self.rows("b.system='fm' AND b.code=?", pi)
                      if r["country"] in AMERICAS and khz and r["freq_khz"] and abs(r["freq_khz"] - khz) <= 50]
            station, certainty = self.one(listed) if listed else (None, None)
            if listed:
                return self.answer(station, certainty, max(r["conf"] for r in listed), self.contradicts(listed, ps))
            return self.by_call(pi, khz, lat, lon) if khz else None
        where = self.countries(pi[0], ecc, country)
        rows = [r for r in self.rows("b.system='fm' AND b.code=?", pi) if r["country"] in where]
        # A row that has the tuned frequency says more than one without any, which only fits because it says nothing.
        rows = [r for r in rows if khz and r["freq_khz"] and abs(r["freq_khz"] - khz) <= 50] or rows
        if not rows:
            return self.regional(pi, where)
        station, certainty = self.one(rows)
        listed = rows
        if station and any(r["key_class"] == "ambiguous" for r in rows):
            station = None
        if station is None and ps:
            rows = [r for r in rows if same_text(ps, r["text"])]
            station, certainty = self.one(rows) if rows else (None, None)
        if station is None and lat is not None:
            station, certainty = self.nearest([r for r in rows if r["key_class"] != "ambiguous"], lat, lon), "exact"
        if station is None:  # not to be told apart, but all of one network
            parent = self.parent(listed) if len({r["station"] for r in listed}) > 1 or listed[0]["kind"] == "network" or listed[0]["network"] else None
            if parent:
                station, certainty, rows = parent, "network", listed
        return self.answer(station, certainty, max(r["conf"] for r in rows), self.contradicts(rows, ps)) if station else None

    def by_call(self, pi, khz, lat, lon):
        """North America, a PI nobody has listed: the station on this frequency whose call sign gives it. A first digit 1 may also stand for the call sign's own
        (NRSC-4-B D.7.4, for traffic data). More than one such station: the place decides, or nothing does."""
        fits = lambda call: (canadian_to_pi(call) if call[0] in "CV" else callsign_to_pi(call, self.special)) or "none"  # noqa: E731
        rows = [r for r in self.rows("b.system='fm' AND b.freq_khz BETWEEN ? AND ? AND b.callsign<>''", khz - 50, khz + 50) if r["country"] in ("US", "CA")]
        own = [r for r in rows if fits(r["callsign"]) == pi]
        rows = own + ([r for r in rows if pi[0] == "1" and r["callsign"][0] in "KW" and fits(r["callsign"])[1:] == pi[1:] and r not in own])
        # A translator has another call sign than the station whose code it sends.
        call = pi_to_callsign(pi, self.special) or pi_to_canadian(pi)
        parent = self.call(call, khz, "fm") if call else None
        if parent:                      # a booster (KPCC-FM2) is no rival of its station
            rows = [r for r in rows if not re.search(r"^[KW].*-FM\d+$", r["callsign"])]
        stations = {r["station"] for r in rows} | ({parent["id"]} if parent else set())
        if len(stations) > 1:
            station = self.nearest(rows, lat, lon) if lat is not None else None
            return self.answer(station, "exact", max(r["conf"] for r in rows)) if station else None
        return parent or (self.answer(rows[0]["station"], "exact", max(r["conf"] for r in rows)) if rows else None)

    def regional(self, pi, where):
        """A regional variant (second digit 4-F) that no row lists: its network. Known by the network's own code or by the
        regional codes of its stations, all but the second digit the same. Two networks: none."""
        if pi[1] in "0123":
            return None
        networks = {r[0] for r in self.con.execute("SELECT id FROM station WHERE kind='network' AND regional=1 AND status='active'")}
        found = set()
        for r in self.rows("b.system='fm' AND b.code LIKE ?", f"{pi[0]}_{pi[2:]}"):
            if r["country"] not in where:
                continue
            if r["station"] in networks:
                found.add(r["station"])
            elif r["network"] in networks and r["code"][1] not in "0123":
                found.add(r["network"])
        return self.answer(found.pop(), "network") if len(found) == 1 else None

    @staticmethod
    def nearest(rows, lat, lon):
        """The station within its reach here, when the next one is at least twice as far in reaches (a town's centre: 3 times)."""
        best = {}
        for r in rows:
            if r["lat"] is None or not r["reach_km"]:
                continue
            d = distance_km(lat, lon, r["lat"], r["lon"]) / r["reach_km"]
            if r["station"] not in best or d < best[r["station"]][0]:
                best[r["station"]] = (d, r["site_kind"])
        ranked = sorted((d, kind or "", i) for i, (d, kind) in best.items())
        if not ranked or ranked[0][0] > 1:
            return None
        margin = 3 if ranked[0][1] == "town" else 2
        if len(ranked) > 1 and ranked[1][0] < margin * max(ranked[0][0], 0.05):
            return None
        return ranked[0][2]

    def by_frequency(self, system, khz, country, lat=None, lon=None, region=None, uncoded=None):
        """[uncoded]: countries; only their rows, and only those without a code."""
        if not khz or not country:
            return None
        # Only the receiver's own list tells what is on a frequency here: a neighbour's station counts where that list is nearly whole.
        own = self.con.execute(f"SELECT {system}_level FROM country WHERE code=?", (country,)).fetchone()
        whole = bool(own) and own[0] in NEIGHBOURS_COUNT
        where = self.around(country) if whole else {country}
        rows = [r for r in self.rows("b.system=? AND b.freq_khz BETWEEN ? AND ?", system, khz - (50 if system == "fm" else 1),
                                     khz + (50 if system == "fm" else 1))
                if r["country"] in where and (uncoded is None or r["country"] in uncoded and not r["code"])]
        if lat is not None:
            station = self.nearest(rows, lat, lon)
            if station and station[:2] != country.lower() and any(r["country"] == country and r["lat"] is None for r in rows):
                return None  # a station of this country without a known place may be the nearer one
            if station:
                return self.answer(station, "exact", max(r["conf"] for r in rows if r["station"] == station))
            within = {r["station"] for r in rows if r["lat"] is not None and distance_km(lat, lon, r["lat"], r["lon"]) <= (r["reach_km"] or 0)}
            if len(within) > 1:
                return None
            region = region or self.region_of(lat, lon, country)
        if not region or region[:2] != country or not whole:
            return None
        near = {region} | {r[0] for r in self.con.execute("SELECT other FROM region_neighbour WHERE region=?", (region,))}
        # Every country the region's surroundings lie in must be listed completely.
        for c in {r[:2] for r in near}:
            level = self.con.execute(f"SELECT {system}_level FROM country WHERE code=?", (c,)).fetchone()
            if not level or level[0] not in BY_REGION:
                return None
        # A row without a region may be anywhere in its country: it counts as here.
        here = [r for r in rows if r["country"] in {c[:2] for c in near} and self.region_fits(r["id"], near)]
        station, _ = self.one(here) if here else (None, None)
        return self.answer(station, "region", max((r["conf"] for r in here), default=None))

    def region_fits(self, bearer, near):
        found = {r[0] for r in self.con.execute("SELECT region FROM bearer_region WHERE bearer=?", (bearer,))}
        return not found or bool(found & near)

    def region_of(self, lat, lon, country):
        """The region of the nearest anchor of this country; None when it has none: never a neighbour's region."""
        rows = self.con.execute("SELECT a.region, a.lat, a.lon FROM region r JOIN region_anchor a ON a.region=r.code WHERE r.country=?", (country,)).fetchall()
        return min(rows, key=lambda r: (distance_km(lat, lon, r["lat"], r["lon"]), r["region"]))["region"] if rows else None

    def am(self, khz, country, lat=None, lon=None, region=None):
        return self.by_frequency("am", khz, country, lat, lon, region)

    def dab(self, sid, ecc=None, eid=None, country=None, label=None):
        sid = sid.upper()
        where = self.countries(sid[0], ecc, country)
        rows = [r for r in self.rows("b.system='dab' AND b.code=?", sid) if r["country"] in where and (not ecc or r["ecc"] == ecc)]
        exact = [r for r in rows if eid and r["scope"] == eid.upper()]
        rows = exact or [r for r in rows if r["scope"] is None] or rows
        if not rows or any(r["key_class"] == "ambiguous" for r in rows):
            return None
        station, certainty = self.one(rows)
        # The label may be another ensemble's spelling of the same service.
        texts = self.rows("b.system='dab' AND b.station=?", station) if station else []
        return self.answer(station, certainty, max(r["conf"] for r in rows), self.contradicts(texts, label))

    def ensemble(self, eid, ecc=None, country=None):
        """The multiplex with this ensemble id. One the pack knows only by its regulator's key (mux) has none: never an answer."""
        if not eid or int(eid, 16) == 0:
            return None
        where = self.countries(eid[0].upper(), ecc, country)
        rows = [r for r in self.con.execute("SELECT * FROM ensemble WHERE eid=?", (eid.upper(),)) if r["country"] in where and (not ecc or r["ecc"] == ecc)]
        if len({(r["ecc"], r["label"]) for r in rows}) != 1:
            return None
        return {"label": rows[0]["label"], "block": rows[0]["block"], "country": rows[0]["country"]}

    def call(self, call, khz=None, system=None):
        """By call sign; when the tuned frequency is known, only a station with a transmitter on it (a translator's too:
        it sends its parent's code). WINS and WINS-FM are two stations: the exact call sign first, then the same letters with another suffix."""
        base = re.sub(r"-(FM|AM|LP)$", "", call.upper())
        rows = self.rows("b.callsign IN (?,?,?,?)", base, base + "-FM", base + "-LP", base + "-AM")
        if not khz:
            rows = [r for r in rows if r["callsign"] == call.upper()] or rows
        else:
            ids = sorted({r["station"] for r in rows})
            rows = [r for i in ids for r in self.rows("b.station=?", i) if r["freq_khz"] and abs(r["freq_khz"] - khz) <= (50 if r["system"] == "fm" else 1)]
        rows = [r for r in rows if system in (None, r["system"])]
        station, certainty = self.one(rows) if rows else (None, None)
        return self.answer(station, certainty, rows and max(r["conf"] for r in rows))

    def facility(self, facility, country, subchannel=1):
        """[subchannel]: of HD Radio, 2 to 8 are other programmes. One that is not known gives nothing, never the main programme."""
        rows = [r for r in self.rows("b.facility=?", facility) if r["country"] == country and int(r["scope"] if r["system"] == "hd" else 1) == subchannel]
        station, certainty = self.one(rows) if rows else (None, None)
        return self.answer(station, certainty, rows and max(r["conf"] for r in rows))


def name_for(pack, station, languages, can_draw=lambda text: True):
    """The name to show: one in the first of [languages] there is, else the station's own if the device can draw it, else Latin."""
    s = pack.con.execute("SELECT * FROM station WHERE id=?", (station,)).fetchone()
    names = {r["lang"]: r["name"] for r in pack.con.execute("SELECT lang, name FROM name WHERE station=? AND kind='official' AND lang IS NOT NULL", (station,))}
    names[s["lang"]] = s["name"]
    for tag in languages:
        for t in (tag, tag.split("-")[0]):
            if t in names:
                return names[t]
    return s["name"] if can_draw(s["name"]) or not s["name_latin"] else s["name_latin"]


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("pack")
    a.add_argument("system", choices=("fm", "am", "dab", "ensemble", "call", "facility"))
    for k in ("pi", "ecc", "country", "ps", "region", "sid", "eid", "label", "call", "facility"):
        a.add_argument("--" + k)
    a.add_argument("--khz", type=int)
    a.add_argument("--subchannel", type=int)
    a.add_argument("--lat", type=float)
    a.add_argument("--lon", type=float)
    args = {k: v for k, v in vars(a.parse_args()).items() if v is not None}
    try:
        pack, system = Pack(args.pop("pack")), args.pop("system")
        if "country" in args:
            args["country"] = pack.known_country(args["country"])
        if "ecc" in args:
            args["ecc"] = args["ecc"].upper()
        found = getattr(pack, system)(**args)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    print(json.dumps(found, ensure_ascii=False))
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
