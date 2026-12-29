"""Positions for FM rows that name a town or mountain only, by GeoNames (CC BY 4.0) -> lat, lon, site_kind.

    python tools/importers/geo_places.py pt hr gr kr [--dry]        after the country's own importers; a second run changes nothing

Reads <cache>/gn/raw/<CC>.zip (download.geonames.org). A name counts when it means one place: inside the row's region when the row has one, else in the whole country. The seat of a
municipality goes before a village of that name (the regulators' lists name the municipality), a town before a mountain. Of several towns the largest is taken only if it has 5,000 people and
eight times those of the next. Everything else stays without a position. A mountain is the transmitter's place (tx), a town its middle (town)."""
import collections
import io
import os
import re
import sys
import zipfile

from common import CACHE, db
from fm_places import km

SEATS = {"PPLC", "PPLA", "PPLA2", "PPLA3"}
# site as the list writes it -> (GeoNames' name, where the broadcaster's page puts it: the middle of that island or district, and how far around it a place still counts).
FAIAL, PICO, FLORES, MIGUEL, MADEIRA = (38.58, -28.71, 12), (38.45, -28.30, 25), (39.55, -31.17, 25), (37.80, -25.50, 40), (32.74, -17.00, 30)
ALSO = {"pt": {"Lousã": ("Serra da Lousã", (40.10, -8.20, 30)), "Pico Alto St.ª Maria": ("Pico Alto", (36.98, -25.09, 10)), "Funchal (Monte)": ("Monte", MADEIRA), "Leiria (Maunça)": ("Maunça", (39.70, -8.80, 20)),
               "Montejunto": ("Serra de Montejunto", None), "Marofa": ("Serra da Marofa", None), "Minhéu": ("Serra do Alvão - Monte Minhéu", None), "Bornes": ("Bornes", (41.60, -6.90, 40)),
               "Monsanto": ("Monsanto", (38.72, -9.14, 12)), "Tróia": ("Tróia", (38.52, -8.89, 10)), "Montargil": ("Montargil", (39.20, -7.80, 50)), "Moledo": ("Moledo", (41.80, -8.80, 25)),
               "Monte das Cruzes": ("Monte das Cruzes", FLORES), "Cabeço Gordo": ("Cabeço Gordo", FAIAL), "Cabeço Verde": ("Cabeço Verde", FAIAL), "Arrife": ("Arrife", PICO), "Povoação": ("Povoação", MIGUEL),
               "Mosteiros": ("Mosteiros", MIGUEL), "Calheta": ("Calheta", MADEIRA), "Calheta (Madeira)": ("Calheta", MADEIRA), "Pico do Facho": ("Pico do Facho", MADEIRA), "Santa Clara": ("Santa Clara", MADEIRA),
               "Cabo Girão": ("Cabo Girão", MADEIRA), "Porto Santo": ("Vila Baleira", None)},
        "hr": {"Srđ": ("Srđ", (42.65, 18.09, 10)), "Vidova gora (Brač)": ("Vidova Gora", None), "Blato na Korčuli": ("Blato", (42.95, 16.80, 20)), "Vrgorac Gomila": ("Vrgorac", None)}, "gr": {}, "es": {},
        # The licence list writes a town without the word for its kind; the hill of Hwasun and Gwangju has a namesake in the west of the province.
        "kr": {**{s: (s + k, None) for k, names in (("시", "속초 원주 김천 용인 군산 양산 안동 경주 구미 파주"), ("군", "기장 울릉 평창 서천 정선 강화 양양 고창 무주 영월 장흥"), ("읍", "정관 벌교 가은"), ("면", "설천 기린"), ("동", "녹산")) for s in names.split()},
               "백령": ("백령도", (37.96, 124.68, 15)), "진촌": ("백령도", (37.96, 124.68, 15)), "영종": ("영종도", (37.49, 126.53, 15)), "무등산": ("무등산", (35.13, 127.00, 10)), "노고단": ("노고단", (35.29, 127.53, 10))}}
NOT = {("kr", "구봉산"), ("kr", "금오산"), ("kr", "백령"), ("kr", "진촌")}  # only namesakes of these hills; the island lies outside our shape of Incheon


def names(cc):
    out = collections.defaultdict(set)
    with zipfile.ZipFile(os.path.join(CACHE, "gn", "raw", cc.upper() + ".zip")) as z:
        for line in io.TextIOWrapper(z.open(cc.upper() + ".txt"), encoding="utf-8"):
            x = line.rstrip("\n").split("\t")
            if len(x) > 14 and (x[6] == "P" and x[7] not in ("PPLH", "PPLQ", "PPLW", "PPLX") or x[7] in ("ADM2", "ADM3") and cc == "kr" or x[6] == "T" and x[7] in ("ISL", "MT", "MTS", "PK", "HLL", "HLLS", "RDGE", "PKS", "CLF")):
                for n in {x[1]} | set(x[3].split(",")):
                    if n:
                        out[db.plain_name(n)].add((float(x[4]), float(x[5]), int(x[14] or 0), x[7], x[6]))
    return out


def one(found):
    """The place these entries mean, if it is one."""
    apart = []
    for t in sorted(found, key=lambda t: -t[2]):
        if all(km(t, o) > 5 for o in apart):
            apart.append(t)
    if len(apart) == 1 or apart and apart[0][2] >= 5000 and apart[0][2] >= 8 * max(apart[1][2], 1):
        return apart[0]
    return None


def find(places, cc, site, regions):
    name, near = ALSO[cc].get(site, (site, None))
    inside = [t for t in places.get(db.plain_name(name), ()) if (km(t, near) <= near[2] if near else not regions or any(not db.outside(r, t[0], t[1]) for r in regions))]
    seats, towns, hills = [t for t in inside if t[3] in SEATS], [t for t in inside if t[4] in "PA"], [t for t in inside if t[4] == "T"]
    if near and hills or name.startswith("Serra "):
        return one(hills)
    if not regions and not near and not seats:
        apart = [t for t in towns + hills if km(t, (towns + hills)[0]) > 5]
        if apart:
            return None  # nothing says which of them
    return (one(seats) if seats else None) or (one(towns) if towns else one(hills))

def main(cc, dry=False):
    places, rows, count, left = names(cc), db.read(cc, "fm"), collections.Counter(), collections.Counter()
    lines = collections.defaultdict(lambda: collections.defaultdict(list))
    for o in db.read(cc, "origins"):
        if o["table"] == "fm":
            lines[o["station"], o["key"]][o["field"]].append((o["src"], o["conf"], o["seen"], o["url"]))
    day = db.sources()["geonames"]["fetched"]
    for r in rows:
        if r["lat"] or r["until"] or not r["site"] or (cc, r["site"]) in NOT:
            continue
        at = find(places, cc, r["site"], r["region"].split())
        if not at:
            count["no place, or several"] += 1
            left[r["site"]] += r["conf"] != "1"
            continue
        key = (r["station"], db.origin_key("fm", r))
        r.update(lat=f"{at[0]:.2f}", lon=f"{at[1]:.2f}", site_kind="tx" if at[4] == "T" and at[3] != "ISL" else "town")
        r["origin"] = {**lines.get(key, {}), "lat": [("geonames", "2", day, "")]}
        count[r["site_kind"]] += 1
    print(cc, dict(count), "| left:", ", ".join(f"{s} {n}" for s, n in left.most_common(60) if n))
    if not dry:
        db.write(cc, "fm", rows)


if __name__ == "__main__":
    for c in [a for a in sys.argv[1:] if not a.startswith("--")]:
        main(c, "--dry" in sys.argv)
