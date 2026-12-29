"""ISO 3166-2 regions from coordinates, for countries whose tables do not name a transmitter's region (GB, CH, CZ, FI), and which
regions touch, across borders too (also for AT and PL).

Shapes: Natural Earth 1:10m admin-1 (public domain), in <cache>/ne/. Its codes are partly old; the names and codes used here are
those of ISO 3166-2 as of 2026 (CZ and PL by number, the Northern Irish districts of 2015, BCP, the two halves of
Northamptonshire). Needs shapely."""
import functools
import os
import struct
import zipfile

try:
    import shapely
    from shapely.geometry import MultiPoint, Point, Polygon
except ImportError:  # the unit tests run without it
    shapely = None

from common import CACHE, anchors

ZIP = os.path.join(CACHE, "ne", "ne_10m_admin_1_states_provinces.zip")
NAME = "ne_10m_admin_1_states_provinces"

CZ = {"PR": ("10", "Praha"), "ST": ("20", "Středočeský kraj"), "JC": ("31", "Jihočeský kraj"), "PL": ("32", "Plzeňský kraj"), "KA": ("41", "Karlovarský kraj"),
      "US": ("42", "Ústecký kraj"), "LI": ("51", "Liberecký kraj"), "KR": ("52", "Královéhradecký kraj"), "PA": ("53", "Pardubický kraj"),
      "VY": ("63", "Kraj Vysočina"), "JM": ("64", "Jihomoravský kraj"), "OL": ("71", "Olomoucký kraj"), "ZL": ("72", "Zlínský kraj"),
      "MO": ("80", "Moravskoslezský kraj")}
FI = {"01": "Ahvenanmaan maakunta", "02": "Etelä-Karjala", "03": "Etelä-Pohjanmaa", "04": "Etelä-Savo", "05": "Kainuu", "06": "Kanta-Häme",
      "07": "Keski-Pohjanmaa", "08": "Keski-Suomi", "09": "Kymenlaakso", "10": "Lappi", "11": "Pirkanmaa", "12": "Pohjanmaa", "13": "Pohjois-Karjala",
      "14": "Pohjois-Pohjanmaa", "15": "Pohjois-Savo", "16": "Päijät-Häme", "17": "Satakunta", "18": "Uusimaa", "19": "Varsinais-Suomi"}
CH = {"LU": "Luzern"}
PL = {"DS": "02", "KP": "04", "LU": "06", "LB": "08", "LD": "10", "MA": "12", "MZ": "14", "OP": "16", "PK": "18", "PD": "20", "PM": "22", "SL": "24",
      "SK": "26", "WN": "28", "WP": "30", "ZP": "32"}
# GB, current code: (name, codes of the shapes it is made of)
NO = {"19": "55", "20": "56"}  # Troms and Finnmark, 2024
GB_MERGED = {"ANN": ("Antrim and Newtownabbey", "ANT NTA"), "AND": ("Ards and North Down", "ARD NDN"),
             "ABC": ("Armagh City, Banbridge and Craigavon", "ARM BNB CGV"), "BFS": ("Belfast", "BFS"),
             "CCG": ("Causeway Coast and Glens", "CLR BLY LMV MYL"), "DRS": ("Derry and Strabane", "DRY STB"), "FMO": ("Fermanagh and Omagh", "FER OMH"),
             "LBC": ("Lisburn and Castlereagh", "LSB CSR"), "MEA": ("Mid and East Antrim", "BLA LRN CKF"), "MUL": ("Mid Ulster", "CKT DGN MFT"),
             "NMD": ("Newry, Mourne and Down", "NYM DOW"), "BCP": ("Bournemouth, Christchurch and Poole", "BMH POL")}
GB_NAMES = {"WRL": "Wirral", "SHN": "St Helens", "LND": "City of London", "NAY": "North Ayrshire", "PKN": "Perth and Kinross", "RCT": "Rhondda Cynon Taf",
            "WNM": "Windsor and Maidenhead", "DUR": "County Durham", "AGY": "Isle of Anglesey", "ORK": "Orkney Islands", "EDH": "City of Edinburgh",
            "GLG": "Glasgow City", "DND": "Dundee City", "ABE": "Aberdeen City"}
# Northamptonshire's halves (2021): each side of the towns
NTH = {"NNH": ("North Northamptonshire", [(-0.70, 52.49), (-0.73, 52.40), (-0.69, 52.30), (-0.47, 52.48), (-0.60, 52.29)]),
       "WNH": ("West Northamptonshire", [(-0.90, 52.24), (-1.16, 52.26), (-0.99, 52.13), (-1.15, 52.03)])}


def _records():
    """(attributes, shape) of the file inside the zip"""
    if not shapely:
        raise SystemExit("this importer needs shapely: python -m pip install shapely")
    z = zipfile.ZipFile(ZIP)
    b = z.read(NAME + ".dbf")
    n, start, size = struct.unpack("<IHH", b[4:12])
    fields, o = [], 32
    while b[o] != 13:
        fields.append((b[o:o + 11].split(b"\0")[0].decode(), b[o + 16]))
        o += 32
    attributes = []
    for i in range(n):
        q, row = start + i * size + 1, {}
        for name, length in fields:
            row[name] = b[q:q + length].decode("utf-8", "replace").strip(" \0")
            q += length
        attributes.append(row)
    b, o = z.read(NAME + ".shp"), 100
    for row in attributes:
        length = struct.unpack(">i", b[o + 4:o + 8])[0] * 2
        c = b[o + 8:o + 8 + length]
        o += 8 + length
        if struct.unpack("<i", c[:4])[0] == 0:
            continue
        parts, points = struct.unpack("<ii", c[36:44])
        begin = list(struct.unpack(f"<{parts}i", c[44:44 + 4 * parts])) + [points]
        xy = struct.unpack(f"<{2 * points}d", c[44 + 4 * parts:44 + 4 * parts + 16 * points])
        rings = [Polygon([(xy[2 * k], xy[2 * k + 1]) for k in range(a, e)]) for a, e in zip(begin, begin[1:]) if e - a > 3]
        # Even-odd: a hole's ring lies inside another one.
        yield row, functools.reduce(lambda x, y: x.symmetric_difference(y), (r.buffer(0) for r in rings))


@functools.lru_cache(1)
def shapes():
    """code -> (name, shape), all countries"""
    raw = {}
    for a, shape in _records():
        code = a["iso_3166_2"]
        if len(code) > 3 and code[2] == "-" and "~" not in code:
            name, old = raw.get(code, (a["name"], None))
            raw[code] = (name, shape if old is None else old.union(shape))
    out = {}
    for code, (name, shape) in raw.items():
        cc, tail = code.split("-", 1)
        if cc == "CZ":
            tail, name = CZ[tail]
        elif cc == "FI":
            name = FI[tail]
        elif cc == "CH":
            name = CH.get(tail, name)
        elif cc == "PL":
            tail = PL.get(tail, tail)
        elif cc == "NO":
            tail = NO.get(tail, tail)
        elif cc == "GB":
            name = GB_NAMES.get(tail, name)
        out[f"{cc}-{tail}"] = (name, shape)
    for tail, (name, parts) in GB_MERGED.items():
        found = [out.pop("GB-" + p)[1] for p in parts.split()]
        out["GB-" + tail] = (name, shapely.union_all(found))
    whole = out.pop("GB-NTH")[1]
    towns = [(p, tail) for tail, (_, points) in NTH.items() for p in points]
    cells = shapely.voronoi_polygons(MultiPoint([p for p, _ in towns]), extend_to=whole.buffer(1)).geoms
    for tail, (name, _) in NTH.items():
        out["GB-" + tail] = (name, shapely.union_all([c for c in cells if any(t == tail and c.contains(Point(p)) for p, t in towns)]).intersection(whole))
    if "AX-01" not in out and "FI-01" not in out:  # Åland is a country of its own in the file
        islands = [s for a, s in _records() if a["iso_a2"] == "AX"]
        out["FI-01"] = (FI["01"], shapely.union_all(islands))
    return out


@functools.lru_cache(None)
def _of(cc):
    return {c: s for c, (_, s) in shapes().items() if c.startswith(cc + "-")}


def locate(cc, lat, lon, km=25):
    """The region a transmitter stands in; off the drawn coast the nearest within [km]; else ""."""
    p = Point(float(lon), float(lat))
    found = _of(cc)
    for code, shape in found.items():
        if shape.contains(p):
            return code
    code, shape = min(found.items(), key=lambda kv: kv[1].distance(p))
    return code if shape.distance(p) * 111 < km else ""


def touching(cc, near=0.03):
    """code -> neighbours (a common border, or water of about 3km between them), other countries' regions included"""
    everything = shapes()
    codes, tree = list(everything), shapely.STRtree([s for _, s in everything.values()])
    out = {}
    for code, shape in _of(cc).items():
        out[code] = sorted(codes[i] for i in tree.query(shape, "dwithin", near) if codes[i] != code)
    return out


def spread(shape):
    """Anchor points: a few places spread over the region's area."""
    x0, y0, x1, y1 = shape.bounds
    n = 24
    grid = [Point(x0 + (x1 - x0) * (i + .5) / n, y0 + (y1 - y0) * (j + .5) / n) for i in range(n) for j in range(n)]
    inside = [p for p in grid if shape.contains(p)] or [shape.representative_point()]
    return anchors([{"lat": f"{p.y:.2f}", "lon": f"{p.x:.2f}"} for p in inside])


def regions(cc):
    """The rows of regions.csv"""
    border = touching(cc)
    return [{"code": c, "name": shapes()[c][0], "neighbours": " ".join(border[c]), "anchors": spread(s)} for c, s in _of(cc).items()]
