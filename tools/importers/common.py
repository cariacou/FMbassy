"""Shared by the importers: turning a regulator's rows into the source files, with ids that survive a new import.

An importer builds a Table: stations by a key of its own (facility id, programme name) and their bearers. Table.save() finds the ids they had
and writes through stationdb.save (what it keeps and closes: there)."""
import collections
import math
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stationdb as db  # noqa: E402

CACHE = os.environ.get("FMBASSY_CACHE", os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "core"))


def number(text):
    """"101,100" / "0.5495" / ".10" -> float, None when it is none."""
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return None


def khz(mhz, step=50):
    v = number(mhz)
    return None if v is None else round(v * 1000 / step) * step


def clean(text):
    try:  # UTF-8 read as Latin-1 at the source: "DoÃ±a Ana"
        text = text.encode("latin-1").decode("utf-8") if text and "Ã" in text else text
    except (UnicodeError, AttributeError):
        pass
    return unicodedata.normalize("NFC", re.sub(r"\s+", " ", str(text or "").replace("\u00a0", " ")).strip())


def plain(text):
    """For matching: no accents, lower case, letters and digits only."""
    t = unicodedata.normalize("NFKD", str(text)).replace("ł", "l").replace("Ł", "L")
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)).lower())


def dms(text):
    """"012E50 25", "47N26 09", "23E5608", "14E56'04\\"" -> degrees (W and S negative); None when unreadable."""
    m = re.fullmatch(r"\s*(\d{1,3})\s*([NSEW])\s*(\d{2})\D*(\d{2})\D*", str(text or "").strip().upper())
    if not m:
        return None
    v = int(m.group(1)) + int(m.group(3)) / 60 + int(m.group(4)) / 3600
    return -v if m.group(2) in "SW" else v


def coord(v):
    return "" if v is None else f"{v:.2f}"


def kw(v):
    """At most four significant digits, no exponent."""
    if not v or v <= 0:
        return ""
    t = f"{v:.{max(0, min(5, 3 - math.floor(math.log10(v))))}f}"
    return (t.rstrip("0").rstrip(".") if "." in t else t) or ""


def text_of(path, encodings=("utf-8-sig", "cp1250")):
    data = open(path, "rb").read()
    for e in encodings:
        try:
            return data.decode(e)
        except UnicodeDecodeError:
            continue
    return data.decode(encodings[-1], "replace")


def column(header, *starts):
    for want in starts:
        for h in header:
            if h and h.strip().lower().startswith(want.lower()):
                return h
    raise KeyError(f"no column {starts} in {header}")


def title(text):
    """"ORCHARD VALLEY" -> "Orchard Valley" (texts that are all upper case only)."""
    t = clean(text)
    return re.sub(r"[^\W\d_]+('S\b)?", lambda m: m.group(0).capitalize(), t) if t.isupper() else t


def km(a, b):
    la1, lo1, la2, lo2 = (math.radians(float(x)) for x in (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


def best_spelling(names):
    """The most frequent spelling, one with small letters before one in capitals only. [names]: a Counter."""
    return max(names, key=lambda n: (not n.isupper(), names[n], n))


class Table:
    def __init__(self, cc, src, lang):
        self.cc, self.src, self.lang = cc, src, lang
        self.seen = db.sources()[src]["fetched"]
        self.stations, self.bearers = {}, {k: [] for k in ("fm", "am", "dab")}
        self.ensembles, self.dabtx = [], []
        self.dropped = collections.Counter()

    def drop(self, why):
        self.dropped[why] += 1

    def station(self, key, name, **more):
        s = self.stations.setdefault(key, {"kind": "station", "name": name, "lang": self.lang})
        s.update({k: v for k, v in more.items() if v})
        return key

    def bearer(self, system, key, **cells):
        assert key in self.stations, key
        self.bearers[system].append({"station": key, **{k: str(v) for k, v in cells.items() if v not in (None, "")}})

    def _dedupe(self, system):
        """One row per transmitter: two permits or antennas of one mast are one; the stronger stays."""
        power = {"fm": "erp_kw", "am": "kw_day"}.get(system)
        best = {}
        for r in self.bearers[system]:
            key = (r["station"],) + db.place_of(r) + (r.get("lat", ""), r.get("lon", ""), r.get("pi", ""))
            if key not in best or power and float(r.get(power) or 0) > float(best[key].get(power) or 0):
                best[key] = r
        # The same call sign twice on one frequency at one place (an auxiliary antenna, a booster on the station's own mast) is one transmitter.
        out, near = [], collections.defaultdict(list)
        for r in sorted(best.values(), key=lambda r: (bool(re.search(r"-FM[0-9]+$", r.get("callsign") or "")), -float(r.get(power) or 0) if power else 0)):
            twin = r.get("callsign") and r.get("lat") and next((o for o in near[r["station"], r["freq_khz"]] if km(o, r) < 0.5
                                                                or self.cc == "ca" and o["callsign"] == r["callsign"] and km(o, r) < 10), None)
            if twin:
                self.drop("second record of a transmitter")
                continue
            out.append(r)
            if r.get("callsign") and r.get("lat"):
                near[r["station"], r["freq_khz"]].append(r)
        self.bearers[system] = out

    def save(self, split=False, forget=False):
        """[split]: files over 1MB are split by region (a station's: the region of its first transmitter)."""
        for system in self.bearers:
            self._dedupe(system)
        used = {r["station"] for rows in self.bearers.values() for r in rows}
        parents = {s.get("network") for s in self.stations.values()}
        self.stations = {k: s for k, s in self.stations.items() if k in used or k in parents}
        ids = db.find_ids(self.cc, self.stations, self.bearers)
        stamp = {"conf": "3", "src": self.src, "seen": self.seen}
        new = {k: [{**r, **stamp, "station": ids[r["station"]]} for r in rows] for k, rows in self.bearers.items()}
        new["stations"] = [{**s, **stamp, "id": ids[k], "network": ids[s["network"]] if s.get("network") else ""} for k, s in self.stations.items()]
        for kind in ("ensembles", "dabtx"):
            rows = {tuple(sorted(e.items())): e for e in getattr(self, kind)}.values()
            if rows:
                new[kind] = [{**e, **stamp} if kind == "dabtx" else {**e, "src": self.src, "seen": self.seen} for e in rows]
        region = {}
        for k in self.bearers:
            for r in db.read(self.cc, k) + new[k]:
                if r.get("region"):
                    region[r["station"]] = r["region"] if r in new[k] else region.get(r["station"], r["region"])

        filed = db.region_part(self.cc) if split else None  # a station of another program (HD) stays in the file it is in

        def part(r):
            code = region.get(r["id"], "") if "id" in r else r.get("region") or ""
            return code[3:6].strip().lower() or filed(r)
        report = db.save(self.cc, new, {self.src}, self.seen, part if split else None, keep_cells=True, forget=forget)
        print(f"{self.cc}: " + "; ".join(f"{k} {n} rows, {g} closed" for k, (n, g) in report.items() if n or g))
        for why, n in sorted(self.dropped.items()):
            print(f"  left out: {n} x {why}")


def regional(table, key, pis):
    """Marks a station that has several PIs with one network digit pair and regional second digits (4-F) as a regional network."""
    tails = {p[0] + p[2:] for p in pis if p[1] in "456789ABCDEF"}
    if len(pis) > 1 and len(tails) == 1:
        table.stations[key].update(kind="network", regional="1")


def anchors(rows, count=8):
    """A few points spread over a region, picked among its transmitter sites (farthest point first)."""
    points = sorted({(r["lat"], r["lon"]) for r in rows if r.get("lat")})
    if not points:
        return ""
    P = [{"lat": a, "lon": b} for a, b in points]
    mid = {"lat": sum(float(p["lat"]) for p in P) / len(P), "lon": sum(float(p["lon"]) for p in P) / len(P)}
    chosen = [min(P, key=lambda p: km(p, mid))]
    dist = [km(p, chosen[0]) for p in P]
    while len(chosen) < count and max(dist) > 20:
        i = max(range(len(P)), key=dist.__getitem__)
        chosen.append(P[i])
        dist = [min(d, km(p, P[i])) for d, p in zip(dist, P)]
    return " ".join(f"{p['lat']},{p['lon']}" for p in chosen)


def write_regions(cc, names, borders):
    """names: code -> (name, name_latin); borders: code -> neighbours. Anchors from the country's own transmitters."""
    rows = {}
    for system in ("fm", "am"):
        for r in db.read(cc, system):
            for code in r["region"].split():
                rows.setdefault(code, []).append(r)
    db.write(cc, "regions", [{"code": c, "name": n[0], "name_latin": n[1], "neighbours": " ".join(sorted(borders.get(c, "").split())),
                              "anchors": anchors(rows.get(c, []))} for c, n in names.items()])


def write_country(cc, **cells):
    db.write_country(cc, cells)
