#!/usr/bin/env python3
"""Draws the front page: every picture under docs/images/ and the country table of README.md, from docs/numbers.json, docs/COVERAGE.md and the
CSV files, so that no number and no picture is written by hand. Standard library only; the same input gives the same bytes.

  python tools/frontpage.py                 writes the pictures and fills README.md (python tools/readme.py does it after a build)
  python tools/frontpage.py --png           also docs/images/social.png from social.svg, with a Chromium browser found on this computer
  python tools/frontpage.py --world FILE    writes tools/frontpage_world.py again from Natural Earth's ne_110m_admin_0_countries.geojson

A share is of our own stations (with a logo, with a website, with an RDS code). How much of a country's FM is here is a percentage only where
docs/numbers.json has a sourced total for it (fm_percent: official, or an estimate, which is marked); elsewhere a dash. The map shows the level
of each country.yaml in words, as docs/COVERAGE.md prints it."""
import functools
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

import build
import lookup
import stationdb as db

IMAGES = "docs/images"
SITE = "https://cariacou.github.io/FMbassy/"  # the address of docs/map.html; empty: no button on the page, and the map leads nowhere
TAGLINE = "The world's radio stations, open and offline"
TOP = 20
LEVELS = ["some", "national", "major", "most", "complete"]  # the levels of docs/CONTRACT.md that mean stations, least first; a country without FM has none
PLACE = {"some": 8, "national": 30, "major": 60, "most": 87, "complete": 98}  # where a level stands on the map's scale when the country has no percentage
CONTINENTS = {
    "Europe": "AL AD AT BY BE BA BG HR CY CZ DK EE FO FI FR DE GI GR GG HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SE CH UA GB VA AX SJ",
    "North America": "AI AG AW BS BB BZ BM BQ VG CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR BL KN LC MF PM VC SX TT TC US VI",
    "South America": "AR BO BR CL CO EC FK GF GY PY PE SR UY VE",
    "Asia": "AF AM AZ BH BD BT BN KH CN GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP KP OM PK PS PH QA SA SG KR LK SY TW TJ TH TL TR TM AE UZ VN YE",
    "Africa": "DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU YT MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW",
    "Oceania": "AS AU CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV VU WF"}
CONTINENT = {cc: name for name, codes in CONTINENTS.items() for cc in codes.split()}

# Colours. Two grounds: GitHub's light and dark page. INK, SOFT, LINE, CARD, ACCENT, NEEDLE, then the ground of the banner.
LIGHT = {"ink": "#13212a", "soft": "#4d5f68", "line": "#cfd9dc", "card": "#f6f9fa", "accent": "#0b5563", "needle": "#cf3616", "banner": ("#0b5563", "#083b46")}
DARK = {"ink": "#e6edef", "soft": "#a3b3b9", "line": "#2c3a41", "card": "#141d22", "accent": "#7fcfdd", "needle": "#ff7a59", "banner": ("#12313a", "#0c1f26")}
GROUNDS = ("#ffffff", "#0d1117")
# The map: ONE scale for both grounds, from few stations to all of them, blue = good. Colours between these are mixed in OKLab, so the way from one to the
# next looks even. Another scale is this one line; the test asks that every colour stands out from both grounds and that the scale grows darker and bluer.
RAMP = ["#ffd34d", "#9ad07a", "#35b0b8", "#2563eb"]
EDGE = "#8b949e"   # outlines, and the whole drawing of a land without stations: seen on white and on black
WORDS = "#7d8590"  # letters in a picture that is the same on both grounds
BOTH = {"fill": RAMP[-1], "rest": "#8b949e"}  # for the small pictures that are the same on both grounds: 3:1 or more against each
DIAL = "'DIN Alternate',Bahnschrift,'Roboto Condensed','Arial Narrow',system-ui,sans-serif"
TEXT = "system-ui,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def path(name):
    return os.path.join(db.REPO, *name.split("/"))


def read(name):
    with open(path(name), encoding="utf-8") as f:
        return f.read()


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def num(x):
    """A coordinate as short as it can be written: 12, 12.5, -0.3."""
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def share(part, whole):
    """A share of our own rows in per cent, None without rows; a part that is not nothing is never written 0, one that is not all never 100."""
    if not whole:
        return None
    p = round(100 * part / whole)
    return 1 if part and not p else 99 if p == 100 and part < whole else p


def step(p):
    """The bar picture for a share: steps of 5, the first step for anything above nothing, the full bar for 100 only."""
    return 5 if 0 < p < 5 else 95 if 95 < p < 100 else 5 * round(p / 5)


# ---------------------------------------------------------------- what is counted

def countries():
    """cc -> the fields of its country.yaml that the page needs."""
    out = {}
    for cc in db.countries(db.REPO):
        y = dict(m.groups() for m in re.finditer(r"^(\w+): *(.*)$", read(f"data/{cc}/country.yaml"), re.M))
        out[y["code"]] = {"name": y["name"].strip("\"'"), "rds": y.get("rds", ""), "folder": cc}
    return out


def coverage(text):
    """The rows of docs/COVERAGE.md: name, stations, per system its stations and word, hd, logos, websites."""
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) < 8 or not cells[1].isdigit():
            continue
        r = {"name": cells[0], "stations": int(cells[1]), "hd": int(cells[5] or 0), "logos": int(cells[6] or 0), "websites": int(cells[7] or 0)}
        for system, cell in zip(("fm", "am", "dab"), cells[2:5]):
            n, _, word = cell.partition(", ")
            r[system], r[system + "_level"] = int(n or 0), word
        rows.append(r)
    return rows


def signal(folder):
    """One country's CSV files: (stations on FM, those whose RDS code is known, the middle of its transmitters or None). A code is known when a row
    lists the PI, or when the call sign gives it (United States, Canada: the lookup computes it)."""
    on = {r["id"] for r in db.read(folder, "stations", db.REPO) if not r.get("until")}
    fm, coded, lat, lon = set(), set(), [], []
    for file in db.files(folder, "fm", db.REPO):
        for r in db.read_csv(file)[1]:
            if r["station"] not in on:
                continue
            fm.add(r["station"])
            if r.get("pi") or r.get("callsign") and call_pi(r["callsign"]):
                coded.add(r["station"])
            if r.get("lat") and r.get("lon"):
                lat.append(float(r["lat"]))
                lon.append(float(r["lon"]))
    middle = (sorted(lon)[len(lon) // 2], sorted(lat)[len(lat) // 2]) if lat else None
    return len(fm), len(coded), middle


@functools.lru_cache(None)
def special():
    return {r["pi"]: r["callsign"] for r in db.table("rbds_special")}


@functools.lru_cache(None)
def call_pi(call):
    return lookup.callsign_to_pi(call, special()) or lookup.canadian_to_pi(call)


@functools.lru_cache(None)
def rows():
    """Every country of docs/COVERAGE.md with its code, continent and shares, the one with most stations first."""
    by_name = {c["name"]: (code, c) for code, c in countries().items()}
    percent = json.loads(read("docs/numbers.json")).get("fm_percent", {})
    out = []
    for r in coverage(read("docs/COVERAGE.md")):
        code, c = by_name[r["name"]]
        fm, coded, middle = signal(c["folder"])
        out.append(r | {"code": code, "continent": CONTINENT[code], "middle": middle, "logo_pct": share(r["logos"], r["stations"]), "website_pct": share(r["websites"], r["stations"]),
                        "rds_pct": None if c["rds"] == "no" else share(coded, fm), "level": r["fm_level"] if r["fm_level"] in LEVELS else None, "folder": c["folder"],
                        "fm_pct": percent.get(code, {}).get("percent"), "fm_kind": percent.get(code, {}).get("kind")})
    return sorted(out, key=lambda r: (-r["stations"], r["name"]))


# ---------------------------------------------------------------- README.md

NONE = "–"  # the one sign for "nothing to say here": no credible total, or the country has no RDS


def rough(n):
    """A count for reading, not for sums: two digits, but never coarser than a hundred, always rounded down (18,196 is 18,100; 424 is 420; 85 stays)."""
    unit = min(100, 10 ** max(0, len(str(n)) - 2))
    return f"{n // unit * unit:,}"


def bar(p):
    """A share as its number over its bar; the one sign where there is nothing to say. The bar stands in a <picture>, which GitHub does not turn into a link."""
    if p is None:
        return NONE
    return f'{p}%<br><picture><img src="{IMAGES}/bar-{step(p):03}.svg" width="30" height="5" alt=""></picture>'


def fm_coverage(r):
    """How many of a country's FM stations are here: against an official total or an estimate, and a dash where no credible total
    exists. Never a number of our own guessing: docs/numbers.json, fm_percent, is where the sourced totals arrive."""
    if r.get("fm_pct") is None or r.get("fm_kind") not in ("official", "estimate"):
        return NONE
    return bar(min(100, math.floor(r["fm_pct"])))  # rounded down: 100 only when nothing is missing


def table(some):
    """Narrow columns: it fits GitHub's page without scrolling sideways, and on a phone the bars come first."""
    out = ["| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Country | Stations | FM<br><sub>coverage</sub> | Logo | Website | RDS<br><sub>code</sub> | FM | AM | DAB | HD |", "|:--|:--|--:|:--|:--|:--|:--|--:|--:|--:|--:|"]
    for r in some:
        n = [rough(r[k]) if r[k] else "" for k in ("stations", "fm", "am", "dab", "hd")]
        name = r["name"].replace(" ", "&nbsp;") if len(r["name"]) <= 16 else r["name"]  # a long name may break, so that the table stays narrow
        # The flag has a column of its own: beside the name a browser may break the line between the two, whatever stands there.
        # Its heading is five spaces that do not break: they keep the column as wide as the flag, which alone would shrink to nothing on a phone.
        country = f'<picture><img src="{IMAGES}/flags/{r["folder"]}.png" width="20" height="15" alt=""></picture> | [{name}](data/{r["folder"]})'
        out.append(f"| {country} | {n[0]} | {fm_coverage(r)} | {bar(r['logo_pct'])} | {bar(r['website_pct'])} | {bar(r['rds_pct'])} | {' | '.join(n[1:])} |")
    return out


def block(n, all_rows=None):
    """The lines of README.md between the two `coverage` marks: what the columns mean, the top countries, and the others by continent."""
    all_rows = rows() if all_rows is None else all_rows
    top, rest = all_rows[:TOP], all_rows[TOP:]
    out = [f"The {TOP} countries with the most stations, of {len(all_rows)}; the others follow by continent. Version {n['version']} of {n['date']}.", "",
           "<details>", "<summary>What the columns mean</summary>", "",
           "- **Stations** include a relay when its source doesn't name its main station. Every other relay is one more transmitter of its station.",
           "- **FM coverage** says how much of a country's FM is here, counted in transmitters or stations as its source counts them:"
           " an official total where there is one, else an estimate. It is rounded down.",
           "- **Logo, Website, RDS code** are shares of the stations listed here: those with a logo, those with a website, and of the stations on FM those whose RDS code"
           " we know (in the United States and Canada the code follows from the call sign).",
           f"- **{NONE}** means nothing to say: no credible total for the country, or no RDS there.",
           "- **FM, AM, DAB, HD** count the stations on each; HD is HD Radio. A name leads to the country's files.",
           "- Counts are rounded down for reading; [docs/COVERAGE.md](docs/COVERAGE.md) has the exact ones.", "", "</details>", "",
           "On a phone, swipe the table sideways.", "", *table(top), ""]
    for continent in CONTINENTS:
        here = sorted((r for r in rest if r["continent"] == continent), key=lambda r: r["name"])
        if here:
            out += ["<details>", f"<summary><b>{continent}</b>: {len(here)} more, {rough(sum(r['stations'] for r in here))} stations</summary>", "", *table(here), "", "</details>", ""]
    return out + ["Every country with AM and DAB in words, and the sources we know but may not use: [docs/COVERAGE.md](docs/COVERAGE.md)."]


# ---------------------------------------------------------------- the pictures

def svg(w, h, body, title=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"' + (f' role="img" aria-label="{esc(title)}"' if title else "")
            + ">" + (f"<title>{esc(title)}</title>" if title else "") + body + "</svg>\n")


def arc(cx, cy, r, a):
    """A wave: the part of a circle [a] degrees to each side of east."""
    dx, dy = r * math.cos(math.radians(a)), r * math.sin(math.radians(a))
    return f"M{num(cx + dx)} {num(cy - dy)}A{r} {r} 0 0 1 {num(cx + dx)} {num(cy + dy)}"


def emblem(pale, needle, clip):
    """The mark without its ground, drawn in a square of 64: a mast that is a flagpole and a dial's needle, its flag made of waves, the world below."""
    return (f'<g fill="none" stroke-linecap="round"><circle cx="32" cy="80" r="34" stroke="{pale}" stroke-width="3.4" clip-path="url(#{clip})" opacity=".55"/>'
            f'<path d="{arc(21, 23, 9, 42)}{arc(21, 23, 17.5, 42)}{arc(21, 23, 26, 42)}" stroke="{pale}" stroke-width="3.8"/>'
            f'<path d="M21 13V47" stroke="{needle}" stroke-width="4.2"/></g>')


def mark():
    return svg(64, 64, '<clipPath id="c"><rect width="64" height="64" rx="14"/></clipPath><rect width="64" height="64" rx="14" fill="#0b5563"/>' + emblem("#e3f3f6", "#ff7a59", "c"),
               "FMbassy")


def dial(x0, x1, y, pale, needle, size=1.0, at=89.1, every=2):
    """A tuning scale from 87.5 to 108MHz with the needle on one frequency."""
    def x(mhz):
        return x0 + (mhz - 87.5) / 20.5 * (x1 - x0)
    ticks = "".join(f"M{num(x(87.5 + i / 2))} {y}v{-(22 if i % 4 == 1 else 10) * size:g}" for i in range(42))
    labels = "".join(f'<text x="{num(x(m))}" y="{y + 24 * size:g}" text-anchor="middle">{m}</text>' for m in range(88, 109, every))
    return (f'<path d="{ticks}" stroke="{pale}" stroke-width="{2 * size:g}" stroke-linecap="round" opacity=".5"/>'
            f'<g font-family="{DIAL}" font-size="{15 * size:g}" fill="{pale}" opacity=".6">{labels}</g>'
            f'<path d="M{num(x(at))} {y + 8 * size:g}V{y - 38 * size:g}" stroke="{needle}" stroke-width="{4 * size:g}" stroke-linecap="round"/>'
            f'<circle cx="{num(x(at))}" cy="{y - 38 * size:g}" r="{6 * size:g}" fill="{needle}"/>')


def banner(c):
    top, bottom = c["banner"]
    return svg(960, 260, f'<defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>'
               '<clipPath id="c"><rect width="64" height="64"/></clipPath></defs><rect width="960" height="260" rx="24" fill="url(#g)"/>'
               f'<g transform="translate(56 26) scale(1.55)">{emblem("#e3f3f6", "#ff7a59", "c")}</g>'
               f'<text x="172" y="108" font-family="{DIAL}" font-size="92" font-weight="700" fill="#f2fafb" letter-spacing="1">FMbassy</text>'
               f'<text x="64" y="166" font-family="{TEXT}" font-size="29" fill="#cfe6ea">{esc(TAGLINE)}</text>' + dial(64, 896, 222, "#e3f3f6", "#ff7a59"),
               f"FMbassy. {TAGLINE}")


def banner_phone(c):
    """The banner for a narrow screen: the same things, with the tagline on two lines and fewer, larger numbers on the dial."""
    top, bottom = c["banner"]
    first, second = TAGLINE.split(", ")
    return svg(480, 330, f'<defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>'
               '<clipPath id="c"><rect width="64" height="64"/></clipPath></defs><rect width="480" height="330" rx="24" fill="url(#g)"/>'
               f'<g transform="translate(22 26) scale(1.5)">{emblem("#e3f3f6", "#ff7a59", "c")}</g>'
               f'<text x="130" y="102" font-family="{DIAL}" font-size="78" font-weight="700" fill="#f2fafb" letter-spacing="1">FMbassy</text>'
               f'<text font-family="{TEXT}" font-size="27" fill="#cfe6ea"><tspan x="30" y="162">{esc(first)},</tspan><tspan x="30" y="196">{esc(second)}</tspan></text>'
               + dial(30, 450, 274, "#e3f3f6", "#ff7a59", 1.45, every=4), f"FMbassy. {TAGLINE}")


CARDS = [("stations", "stations and relays"), ("countries", "countries and territories"), ("logos", "with a logo"), ("websites", "with a website"),
         ("fm", "FM transmitters"), ("am", "AM transmitters"), ("dab", "DAB services"), ("hd", "HD Radio services")]  # key of docs/numbers.json, its words


def stats(c, n, phone=False):
    """The eight numbers as one picture: four in a row, and for a narrow screen two in a row with larger letters."""
    cols, w, h, gap, big, small = (2, 232, 104, 16, 42, 17.5) if phone else (4, 228, 96, 16, 36, 15.5)
    body = ""
    for i, (key, words) in enumerate(CARDS):
        x, y = (w + gap) * (i % cols), (h + gap) * (i // cols)
        body += (f'<rect x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" rx="12" fill="{c["card"]}" stroke="{c["line"]}"/>'
                 f'<path d="M{x + 18} {y + 22}V{y + h - 22}" stroke="{c["needle"]}" stroke-width="3.5" stroke-linecap="round"/>'
                 f'<text x="{x + 34}" y="{y + h / 2 + 2:g}" font-family="{DIAL}" font-size="{big}" font-weight="700" fill="{c["ink"]}">{n[key]:,}</text>'
                 f'<text x="{x + 34}" y="{y + h - 20}" font-family="{TEXT}" font-size="{small}" fill="{c["soft"]}">{esc(words)}</text>')
    rows_ = len(CARDS) // cols
    return svg(cols * w + (cols - 1) * gap, rows_ * h + (rows_ - 1) * gap, body, said(n))


def said(n):
    """The eight numbers in words, for the picture's alt text."""
    return ", ".join(f"{n[key]:,} {words}" for key, words in CARDS)


def button(words, icon, x, solid):
    """A link drawn as a button; the solid one is the first thing to do on the page."""
    fill, ink = ("#0e7c8f", "#ffffff") if solid else ("none", BOTH["fill"])
    return svg(248, 52, f'<rect x="1.5" y="1.5" width="245" height="49" rx="24.5" fill="{fill}" stroke="{"#0e7c8f" if solid else BOTH["fill"]}" stroke-width="2"/>'
               f'<path d="{icon}" fill="none" stroke="{ink}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
               f'<text x="{x}" y="32" font-family="{TEXT}" font-size="17" font-weight="600" fill="{ink}">{esc(words)}</text>', words)


def bar_picture(p):
    w = 60 * p / 100
    return svg(60, 10, f'<rect width="60" height="10" rx="5" fill="{BOTH["rest"]}" opacity=".3"/>' + (f'<rect width="{max(w, 10):g}" height="10" rx="5" fill="{BOTH["fill"]}"/>' if p else ""))


# Equal Earth (Savric, Patterson, Jenny 2018): equal areas, so a country's colour weighs what its land does.
def project(lon, lat):
    t = math.asin(math.sqrt(3) / 2 * math.sin(math.radians(lat)))
    t2, t6 = t * t, t ** 6
    x = math.radians(lon) * math.cos(t) / (math.sqrt(3) / 2 * (1.340264 - 3 * 0.081106 * t2 + t6 * (7 * 0.000893 + 9 * 0.003796 * t2)))
    return x, t * (1.340264 - 0.081106 * t2 + t6 * (0.000893 + 0.003796 * t2))


MAP_W, NORTH, SOUTH = 960, 84, -58
SCALE = MAP_W / (2 * project(180, 0)[0])
MAP_H = round((project(0, NORTH)[1] - project(0, SOUTH)[1]) * SCALE)


def spot(lon, lat):
    x, y = project(lon, max(SOUTH, min(NORTH, lat)))
    return MAP_W / 2 + x * SCALE, (project(0, NORTH)[1] - y) * SCALE


def outline(rings):
    """Rings of "lon,lat" in tenths of a degree -> one SVG path, relative, without the rings too small to see."""
    d = []
    for ring in rings.split(";"):
        pts = []
        for p in ring.split():
            lon, lat = p.split(",")
            x, y = spot(int(lon) / 10, int(lat) / 10)
            q = (round(x * 10), round(y * 10))
            if not pts or q != pts[-1]:
                pts.append(q)
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if len(pts) < 3 or max(xs) - min(xs) < 12 and max(ys) - min(ys) < 12:
            continue
        d.append(f"M{num(pts[0][0] / 10)} {num(pts[0][1] / 10)}l" + " ".join(f"{num((b[0] - a[0]) / 10)} {num((b[1] - a[1]) / 10)}" for a, b in zip(pts, pts[1:])) + "z")
    return "".join(d)


def oklab(colour):
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    l, m, s = ((0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3), (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3),
               (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3))
    return 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s


def shade(percent, ramp=None):
    """The colour of the scale at 0 to 100."""
    ramp = ramp or RAMP
    t = max(0, min(100, percent)) / 100 * (len(ramp) - 1)
    i = min(int(t), len(ramp) - 2)
    lab = [a + (b - a) * (t - i) for a, b in zip(oklab(ramp[i]), oklab(ramp[i + 1]))]
    l, m, s = ((lab[0] + 0.3963377774 * lab[1] + 0.2158037573 * lab[2]) ** 3, (lab[0] - 0.1055613458 * lab[1] - 0.0638541728 * lab[2]) ** 3,
               (lab[0] - 0.0894841775 * lab[1] - 1.291485548 * lab[2]) ** 3)
    rgb = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)
    return "#" + "".join(f"{round(255 * max(0, min(1, 12.92 * v if v <= 0.0031308 else 1.055 * max(v, 0) ** (1 / 2.4) - 0.055))):02x}" for v in rgb)


def place(r):
    """Where a country stands on the scale: its FM percentage where a total is known, else the place of its level; None without FM stations."""
    if r.get("fm_pct") is not None and r.get("fm_kind") in ("official", "estimate"):
        return min(100, math.floor(r["fm_pct"]))
    return PLACE.get(r["level"])


def world_map(all_rows):
    """One map for both grounds: no sea, no grid; a land without stations is its outline alone."""
    import frontpage_world
    where = {r["code"]: place(r) for r in all_rows if place(r) is not None}
    body = f'<g stroke="{EDGE}" stroke-width=".5" stroke-linejoin="round" fill-rule="evenodd">'
    empty = "".join(outline(rings) for code, rings in sorted(frontpage_world.WORLD.items()) if code not in where)
    body += f'<path d="{empty}" fill="none"/>'
    for code, rings in sorted(frontpage_world.WORLD.items()):
        if code in where and outline(rings):
            body += f'<path d="{outline(rings)}" fill="{shade(where[code])}"/>'
    small = [r for r in all_rows if r["code"] in where and not outline(frontpage_world.WORLD.get(r["code"], "")) and r["middle"]]
    body += "</g>" + f'<g stroke="{EDGE}" stroke-width=".8">' + "".join(
        f'<circle cx="{num(spot(*r["middle"])[0])}" cy="{num(spot(*r["middle"])[1])}" r="3.4" fill="{shade(where[r["code"]])}"/>' for r in sorted(small, key=lambda r: r["code"])) + "</g>"
    return svg(MAP_W, MAP_H, body, f"World map of FM coverage: {len(where)} countries and territories coloured from yellow, a few stations, to blue, all of them")


def legend(phone=False):
    """The scale as one bar from few stations to all, and an empty box for a land without stations. For a narrow screen the box goes below, so that the
    letters can be large."""
    stops = "".join(f'<stop offset="{i / 20:g}" stop-color="{shade(5 * i)}"/>' for i in range(21))
    size, bar = (17, 150) if phone else (15, 300)
    left = 4 + round(size * 6.2)
    body = (f'<defs><linearGradient id="g">{stops}</linearGradient></defs><text x="{left - 10}" y="20" text-anchor="end">few stations</text>'
            f'<rect x="{left}" y="6" width="{bar}" height="18" rx="9" fill="url(#g)"/><text x="{left + bar + 10}" y="20">all</text>')
    if phone:
        body += f'<rect x="{left + .5}" y="40.5" width="43" height="17" rx="8.5" fill="none" stroke="{EDGE}"/><text x="{left + 54}" y="54">none yet</text>'
        width, height = left + bar + 10 + round(size * 1.8), 64
    else:
        x = left + bar + 10 + round(size * 1.8) + 36
        body += f'<rect x="{x + .5}" y="6.5" width="43" height="17" rx="8.5" fill="none" stroke="{EDGE}"/><text x="{x + 54}" y="20">none yet</text>'
        width, height = x + 54 + round(size * 4.6), 30
    return svg(width, height, f'<g font-family="{TEXT}" font-size="{size}" fill="{WORDS}">{body}</g>', "Colours of the map: from yellow, few stations, to blue, all; an empty outline: none yet")


def social(n):
    stats = "".join(f'<g transform="translate({96 + 280 * i} 0)"><path d="M0 372V440" stroke="#ff7a59" stroke-width="5" stroke-linecap="round"/>'
                    f'<text x="22" y="408" font-family="{DIAL}" font-size="58" font-weight="700" fill="#f2fafb">{n[k]:,}</text>'
                    f'<text x="22" y="442" font-family="{TEXT}" font-size="24" fill="#cfe6ea">{esc(w.replace(" and territories", ""))}</text></g>' for i, (k, w) in enumerate(CARDS[:4]))
    return svg(1280, 640, '<clipPath id="c"><rect width="64" height="64"/></clipPath><rect width="1280" height="640" fill="#0b5563"/>'
               f'<g transform="translate(92 84) scale(2.6)">{emblem("#e3f3f6", "#ff7a59", "c")}</g>'
               f'<text x="286" y="196" font-family="{DIAL}" font-size="132" font-weight="700" fill="#f2fafb" letter-spacing="1">FMbassy</text>'
               f'<text x="290" y="256" font-family="{TEXT}" font-size="38" fill="#cfe6ea">{esc(TAGLINE)}</text>' + stats + dial(96, 1184, 560, "#e3f3f6", "#ff7a59", 1.35),
               f"FMbassy. {TAGLINE}")


def pictures(n, all_rows):
    """name under docs/images/ -> the text of every SVG picture."""
    out = {"mark.svg": mark(), "social.svg": social(n), "button-search.svg": button("Search the map", "M50 24.5a7.5 7.5 0 1 1 0-.1M48.5 30.5l5.5 5.5", 66, True),
           "button-release.svg": button("Download the database", "M30 15v15m-6-6 6 6 6-6M22 37h16", 48, not SITE)}
    for name, c in (("light", LIGHT), ("dark", DARK)):
        out[f"banner-{name}.svg"] = banner(c)
        out[f"banner-phone-{name}.svg"] = banner_phone(c)
        out[f"stats-{name}.svg"] = stats(c, n)
        out[f"stats-phone-{name}.svg"] = stats(c, n, True)
    out.update({"map.svg": world_map(all_rows), "legend.svg": legend(), "legend-phone.svg": legend(True)})
    out.update({f"bar-{p:03}.svg": bar_picture(p) for p in range(0, 101, 5)})
    return out


def picture(name, alt, width, phone=False, both=False):
    """A picture with its light and its dark drawing, as GitHub shows them; [phone]: and a drawing of its own for a narrow screen; [both]: one drawing
    for the light and the dark page."""
    if both:
        narrow = f'<source media="(max-width: 600px)" srcset="{IMAGES}/{name}-phone.svg">' if phone else ""
        return f'<picture>{narrow}<img src="{IMAGES}/{name}.svg" width="{width}" alt="{esc(alt)}"></picture>'
    narrow = (f'<source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="{IMAGES}/{name}-phone-dark.svg">'
              f'<source media="(max-width: 600px)" srcset="{IMAGES}/{name}-phone-light.svg">') if phone else ""
    return (f'<picture>{narrow}<source media="(prefers-color-scheme: dark)" srcset="{IMAGES}/{name}-dark.svg">'
            f'<img src="{IMAGES}/{name}-light.svg" width="{width}" alt="{esc(alt)}"></picture>')


def top(n):
    """The lines of README.md between the two `banner` marks."""
    return ['<p align="center">', picture("banner", f"FMbassy. {TAGLINE}", 960, True), "</p>"]


def head(n, all_rows):
    """The lines of README.md between the two `frontpage` marks: the buttons, what they give, the numbers, the map and what its colours mean."""
    count = {w: sum(r["level"] == w for r in all_rows) for w in LEVELS}
    search = [f'<a href="{SITE}"><img src="{IMAGES}/button-search.svg" width="248" height="52" alt="Search the map"></a>'] if SITE else []
    return ['<p align="center">', *search,
            f'<a href="{build.RELEASES}/latest/download/fmbassy-world.sqlite"><img src="{IMAGES}/button-release.svg" width="248" height="52" alt="Download the database"></a>', "</p>", "",
            # The two lines under the buttons: what the download is, and where to write.
            '<p align="center">', f"One file, {n['size']}, free for personal and other non-commercial use. <a href=\"#which-file\">Commercial use and smaller files</a>", "<br>",
            'Something wrong, or you want it removed? Use a <a href="../../issues/new/choose">form</a> (this needs a free GitHub account) or write to <a href="mailto:appsupportapp@gmail.com">appsupportapp@gmail.com</a>', "</p>", "",
            '<p align="center">', picture("stats", said(n), 960, True), "</p>", "", '<p align="center">',
            (f'<a href="{SITE}">' if SITE else "") + picture("map", f"World map of FM coverage: {sum(place(r) is not None for r in all_rows)} countries and territories coloured from yellow, a few stations, to blue, all of them", 960, both=True) + ("</a>" if SITE else ""),
            "<br>", picture("legend", "Colours of the map: from yellow, few stations, to blue, all; an empty outline: none yet", 560, True, both=True), "</p>", "",
            f"**Complete or nearly complete for {count['complete'] + count['most']} countries; for {count['some']} others only a few stations so far.** The table below says which.",
            "On the map, blue is every FM station on the regulator's list and yellow only a few so far; an empty outline has none yet."]


BANNER = ("<!-- banner: python tools/frontpage.py -->", "<!-- /banner -->")
HEAD = ("<!-- frontpage: python tools/frontpage.py -->", "<!-- /frontpage -->")
COVERAGE = ("<!-- coverage: python tools/readme.py -->", "<!-- /coverage -->")


def between(text, marks, lines):
    return re.sub(re.escape(marks[0]) + ".*?" + re.escape(marks[1]), lambda m: "\n".join([marks[0], *lines, marks[1]]), text, flags=re.S)


def filled(text, n):
    """README.md with its pictures and its country table; readme.filled calls this and writes the single numbers of the text."""
    if HEAD[0] not in text and COVERAGE[0] not in text:
        return text
    all_rows = rows()
    return between(between(between(text, BANNER, top(n)), HEAD, head(n, all_rows)), COVERAGE, block(n, all_rows))


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def stamp(png, source):
    """The PNG with the hash of the SVG it was drawn from as its only text, so a test can tell an old one."""
    parts, at = [], 8
    while at < len(png):
        size, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind in (b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS"):
            parts.append((kind, png[at + 8:at + 8 + size]))
        at += 12 + size
    parts.insert(1, (b"tEXt", b"Source\0" + hashlib.sha256(source.encode()).hexdigest().encode()))
    return png[:8] + b"".join(chunk(k, d) for k, d in parts)


def png_of(svg_text, w, h):
    """Draws an SVG with a Chromium browser of this computer; fonts are the computer's, so this is done by hand and not by the tests."""
    browser = next((p for p in (shutil.which("msedge"), shutil.which("chrome"), shutil.which("chromium"), os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
                                os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if p and os.path.exists(p)), None)
    if not browser:
        raise SystemExit("no Chromium browser found for the PNG")
    with tempfile.TemporaryDirectory() as d:
        page, out = os.path.join(d, "p.html"), os.path.join(d, "p.png")
        with open(page, "w", encoding="utf-8") as f:
            f.write(f'<!doctype html><meta charset="utf-8"><body style="margin:0;overflow:hidden">{svg_text}')
        subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={os.path.join(d, 'u')}", f"--window-size={w},{h}",
                        "--force-device-scale-factor=1", f"--screenshot={out}", "file:///" + page.replace(os.sep, "/")], check=True, capture_output=True, timeout=120)
        with open(out, "rb") as f:
            return f.read()


def world(geojson):
    """tools/frontpage_world.py from Natural Earth's 1:110m countries: outlines to a tenth of a degree, without Antarctica."""
    with open(geojson, encoding="utf-8") as f:
        features = json.load(f)["features"]
    out, spare = {}, 0
    for f in sorted(features, key=lambda f: f["properties"]["ADMIN"]):
        code, g = f["properties"]["ISO_A2_EH"], f["geometry"]
        if code == "AQ":
            continue
        if not re.fullmatch("[A-Z]{2}", code):  # a land without an ISO code of its own is drawn, and never coloured
            spare += 1
            code = f"-{spare}"
        rings = []
        for polygon in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
            for ring in polygon:
                pts = []
                for lon, lat in ring:
                    p = f"{round(lon * 10)},{round(lat * 10)}"
                    if not pts or p != pts[-1]:
                        pts.append(p)
                if len(pts) > 3:
                    rings.append(" ".join(pts))
        out[code] = ";".join(rings)
    text = ('"""The outlines of the countries for the map of tools/frontpage.py: code -> rings of "lon,lat" in tenths of a degree, rings parted by ";".\n\n'
            "Made with Natural Earth, 1:110m Admin 0 Countries, version 5.1.2 (naturalearthdata.com; public domain), by `python tools/frontpage.py --world FILE`:\n"
            "rounded to a tenth of a degree, Antarctica left out, the ISO code of each land as Natural Earth gives it (ISO_A2_EH); a land without one has a number.\n"
            'Not edited by hand."""\nWORLD = {\n' + "".join(f' "{k}": "{v}",\n' for k, v in sorted(out.items())) + "}\n")
    with open(path("tools/frontpage_world.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(len(out), "lands,", len(text), "bytes")


def main(args):
    if args[:1] == ["--world"]:
        return world(args[1])
    n = json.loads(read("docs/numbers.json"))
    all_rows = rows()
    os.makedirs(path(IMAGES), exist_ok=True)
    drawn = pictures(n, all_rows)
    for name, text in drawn.items():
        with open(path(f"{IMAGES}/{name}"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if "--png" in args:
        with open(path(f"{IMAGES}/social.png"), "wb") as f:
            f.write(stamp(png_of(drawn["social.svg"], 1280, 640), drawn["social.svg"]))
    import readme
    text = readme.filled(read("README.md"), n)
    with open(path("README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"{len(drawn)} pictures, {sum(len(t.encode()) for t in drawn.values()):,} bytes; {len(all_rows)} countries")


if __name__ == "__main__":
    main(sys.argv[1:])
