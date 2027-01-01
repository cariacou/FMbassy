"""Shared by the tools and importers: paths, reading and writing the source files, ids. Standard library only."""
import csv
import difflib
import functools
import glob
import json
import os
import re
import secrets
import unicodedata
from urllib.parse import urlsplit

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Where data/ and logos/ are; the tests point it at their fixture. tools/schema/ and data/_tables/ are always the repository's.
ROOT = os.environ.get("FMBASSY_ROOT") or REPO
# 32 letters and digits without i, l, o, u.
ID_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
KINDS = ("stations", "facts", "names", "links", "fm", "am", "dab", "ensembles", "dabtx", "hd", "drm", "regions", "origins")
MAX_BYTES = 1_000_000


def schema(name, root=REPO):
    with open(os.path.join(root, "tools", "schema", name + ".schema.json"), encoding="utf-8") as f:
        return json.load(f)


COMMON_WORDS = {"radio", "rad", "fm", "am", "dab", "uk", "the", "north", "south", "east", "west", "wales", "scotland", "london", "digital", "extra", "xtra", "hits", "music",
                "60s", "70s", "80s", "90s", "00s", "10s", "de", "of", "and"}


def alike(a, b):
    """True when two labels may be one station's: "LGR" and "LondonGreekRadio", "Naion 80s" and "Nation 80s"; not "BRMB" and "Hope FM"."""
    split = [re.findall("[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+s?", "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c))) for x in (a, b)]
    words = [[w.lower() for w in x] for x in split]
    p, q = ("".join(x) for x in words)
    own = [{w for w in x if w not in COMMON_WORDS and not w.isdigit()} for x in words]
    if not p or not q or p in q or q in p or own[0] & own[1]:
        return True
    if any(len(x) >= 3 and y.startswith(x) or len(x) > 3 and x[:4] == y[:4] for m, n in (own, own[::-1]) for x in m for y in n):  # Cambs, Cambridge
        return True
    initials = ["".join(w[0] for w in x if w not in ("of", "the", "and")) for x in words]
    if any(len(w) >= 2 and i.startswith(w) for i, x in zip(initials, own[::-1]) for w in x):
        return True
    r, s = ("".join(w for w in x if w in o) for x, o in zip(words, own))
    return bool(r and s) and difflib.SequenceMatcher(None, r, s).ratio() >= 0.75


def groups(labels):
    """Labels sorted into those that may be one station's."""
    out = []
    for x in labels:
        near = [g for g in out if any(alike(x, y) for y in g)]
        out = [g for g in out if g not in near] + [[x] + [y for g in near for y in g]]
    return out


def countries(root=None):
    base = os.path.join(root or ROOT, "data")
    return sorted(d for d in os.listdir(base) if re.fullmatch(r"[a-z]{2}", d) and os.path.isdir(os.path.join(base, d)))


def files(cc, kind, root=None):
    """The CSV files of one kind: <kind>.csv, or its parts <kind>-<part>.csv."""
    found = glob.glob(os.path.join(root or ROOT, "data", cc, kind + "*.csv"))
    return sorted(p for p in found if re.fullmatch(re.escape(kind) + r"(-[a-z0-9]+)*\.csv", os.path.basename(p)))


def read_csv(path):
    """-> (header, rows as dicts of str). A row with too many or too few cells gets the key None / value None."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


def read(cc, kind, root=None):
    """All rows of one kind, missing optional columns filled with ""."""
    columns = schema(kind)["x-columns"]
    out = []
    for path in files(cc, kind, root):
        for r in read_csv(path)[1]:
            out.append({c: (r.get(c) or "") for c in columns})
    return out


TOTAL = ("fm_total", "fm_total_unit", "fm_total_year", "fm_total_kind", "fm_total_source", "fm_total_note")


def total_of(cc):
    """The lines of country.yaml about the country's FM total: written by hand, and kept by write_country."""
    path = os.path.join(ROOT, "data", cc, "country.yaml")
    old = read_flat(path) if os.path.isfile(path) else {}
    return {k: old[k] for k in TOTAL if old.get(k)}


def fm_share(cc):
    """How much of the country's FM total (country.yaml) is here: {percent, have, total, unit, year, kind, source}, None without a total or without rows.
    `have` counts what the packs take: active rows of confidence 2 and 3; as transmitters those with a frequency, as stations each station once."""
    c = total_of(cc)
    if not c.get("fm_total"):
        return None
    on = {r["id"] for r in read(cc, "stations") if not r["until"]}
    rows = [r for r in read(cc, "fm") if not r["until"] and r["conf"] != "1" and r["station"] in on]
    have = sum(1 for r in rows if r["freq_khz"]) if c["fm_total_unit"] == "transmitters" else len({r["station"] for r in rows})
    total = int(c["fm_total"])
    # Rounded down: 100 only when nothing is missing.
    return {"percent": have * 1000 // total / 10, "have": have, "total": total, "unit": c["fm_total_unit"], "whole": whole_total(c), "year": int(c["fm_total_year"]),
            "kind": c["fm_total_kind"], "source": c["fm_total_source"]} if have else None


def whole_total(c):
    """Does the total of country.yaml count every transmitter? One of stations says nothing of relays, an estimate mostly counts what we have."""
    return c["fm_total_unit"] == "transmitters" and c["fm_total_kind"] == "official"


def level_of(percent, word, whole=True):
    """The word for a percentage of a published total. Below half nobody can tell from the number: `national` where the national networks are in, else `some`. `complete`
    lets a lookup trust that nothing is missing: only against an official total of transmitters ([whole]), else at most `most`."""
    if percent >= 95 and whole:
        return "complete"
    return "most" if percent >= 80 else "major" if percent >= 50 else "national" if word == "national" else "some"


def sort_key(row, columns):
    return [(0, float(row.get(c) or 0), "") if c in ("freq_khz", "lat", "lon") else (1, 0.0, row.get(c) or "") for c in columns]


ORIGIN_TABLES = ("stations", "facts", "fm", "am", "dab")


GOES_WITH = {"lon": "lat", "site_kind": "lat", "ecc": "pi"}  # these get no line of their own


def origin_key(kind, r):
    """What names a row of [kind] within its station, for origins.csv."""
    if kind == "stations":
        return ""
    if kind == "facts":
        return r["conf"]
    if kind == "dab":
        return " ".join(x for x in (r["sid"], r.get("ecc"), r.get("eid")) if x)
    if r.get("facility"):
        return " ".join(x for x in (r.get("freq_khz"), r["facility"]) if x)
    return " ".join(x for x in (r.get("freq_khz"), r.get("lat") and f"{r['lat']},{r['lon']}", r.get("site"), r.get("pi")) if x)


def other_names(cc, root=None):
    """id -> the names of names.csv it is also found by (no short forms)."""
    out = {}
    for r in read(cc, "names", root):
        if r["kind"] != "short":
            out.setdefault(r["station"], []).append(r["name"])
    return out


CALL_SIGN = re.compile(r"[KWCXV][A-Z0-9]{2,6}(-(FM|AM|LP|HD[0-9]|FM[0-9]+))*")


def told(cc, kind, root=None):
    """-> a function: a row of [kind] -> what origins.csv says of it, {field: [(src, conf, seen, url)]}. For a program that gives a row an `origin` of its own and changes only
    some cells: {**told(row), field: ...}, asked before the row changes, for a code or place is part of its key."""
    out = {}
    for o in read(cc, "origins", root):
        if o["table"] == kind:
            out.setdefault((o["station"], o["key"]), {}).setdefault(o["field"], []).append((o["src"], o["conf"], o["seen"], o["url"]))
    return lambda r: {k: list(v) for k, v in out.get((r["id"] if kind == "stations" else r["station"], origin_key(kind, r)), {}).items()}


def _origins(cc, kind, was, rows, root):
    """The lines of origins.csv for [kind] after its rows went from [was] to [rows]. A row with an `origin` ({field: [(src, conf, seen, url)]},
    from an importer that keeps track) says all about itself. The lines of any other row stay while its field has the same value; they
    move along when the row's key changed, and go with the row."""
    def owner(r):
        return r["id"] if kind == "stations" else r["station"]
    out = {}
    now = {}
    for r in rows:
        now.setdefault(owner(r), []).append(r)
        for field, told in (r.get("origin") or {}).items():
            for src, conf, seen, url in told if r.get(field) and field not in GOES_WITH else ():
                line = dict(table=kind, station=owner(r), key=origin_key(kind, r), field=field, src=src, url=url or "", conf=str(conf), seen=seen)
                out[tuple(line[k] for k in ("station", "key", "field", "src"))] = line
    before = {}
    for r in was:
        before.setdefault((owner(r), origin_key(kind, r)), []).append(r)
    for line in read(cc, "origins", root):
        if line["table"] != kind:
            out[line["table"], line["station"], line["key"], line["field"], line["src"]] = line
            continue
        for old in before.get((line["station"], line["key"]), ()):
            mine = now.get(line["station"], ())
            same = [r for r in mine if origin_key(kind, r) == line["key"]] or \
                   [r for r in mine if old.get("facility") and r.get("facility") == old["facility"]] or \
                   [r for r in mine if kind in ("fm", "am") and not old.get("facility") and all((r.get(k) or "") == old.get(k, "") for k in ("freq_khz", "pi"))]
            if len({origin_key(kind, r) for r in same}) == 1 and all("origin" not in r and (r.get(line["field"]) or "") == old[line["field"]] != "" for r in same):
                line = dict(line, key=origin_key(kind, same[0]))
                out.setdefault(tuple(line[k] for k in ("station", "key", "field", "src")), line)
    return list(out.values())


def csv_format():
    """The number of the format of data/ with _sources/ and _tables/ (docs/CONTRACT.md, "Compatibility")."""
    with open(os.path.join(REPO, "tools", "schema", "version.txt"), encoding="ascii") as f:
        return int(f.read())


def keep_seen(cc, kind, rows, root=None):
    """`seen` says when a row last changed: one that is as it was, but for that date, keeps the earlier date. That the source still lists it says its `fetched`."""
    columns = schema(kind)["x-columns"]
    if "seen" not in columns:
        return rows
    others = [c for c in columns if c != "seen"]
    was = {}
    for r in read(cc, kind, root):
        was.setdefault(tuple(r[c] for c in others), r["seen"])
    old = [was.get(tuple(r.get(c) or "" for c in others)) for r in rows]
    return [dict(r, seen=d) if d and d < (r.get("seen") or "") else r for r, d in zip(rows, old)]


def split_kinds(cc, root=None):
    """`split` of country.yaml: the kinds that lie in one file per region (origins: per table)."""
    path = os.path.join(root or ROOT, "data", cc, "country.yaml")
    return read_flat(path).get("split", "").split() if os.path.exists(path) else []


def region_part(cc, root=None):
    """-> the part a row belongs to: the first region, in the order of the alphabet, that its station has a transmitter in: one on the air if there is any; for a
    subchannel of HD Radio that of the station it is sent with. "xx": none is known."""
    air, closed, of_facility = {}, {}, {}
    for system in ("fm", "am"):
        for r in read(cc, system, root):
            if r["region"]:
                (closed if r["until"] else air).setdefault(r["station"], set()).update(r["region"].split())
                of_facility.setdefault(r["facility"], set()).update(r["region"].split())
    for r in read(cc, "hd", root):
        closed.setdefault(r["station"], set()).update(of_facility.get(r["facility"], ()))
    first = {i: min(some) for i, some in (closed | air).items() if some}
    return lambda r: (r.get("region") or first.get(r.get("station") or r.get("id"), "")).split(" ")[0][3:].lower() or "xx"


TRACKING = re.compile(r"(utm_\w+|fbclid|gclid|igshid|mc_[ce]id)=")


def untracked(url):
    """An address without what tells who sent the visitor: ?utm_source=..., fbclid=..."""
    if not TRACKING.search(url or ""):
        return url
    head, _, rest = url.partition("?")
    query, hash_, fragment = rest.partition("#")
    query = "&".join(p for p in query.split("&") if not TRACKING.match(p))
    return head + ("?" + query if query else "") + hash_ + fragment


def write_country(cc, values, root=None):
    """Writes country.yaml in the schema's order. What an importer does not speak of stays: `split`, and the totals others published. A system with rows is never
    `none`: `some`, when the importer cannot say how many are missing."""
    path = os.path.join(root or ROOT, "data", cc, "country.yaml")
    was = read_flat(path) if os.path.exists(path) else {}
    of_importers = re.compile(r"(fm|am|dab)_(level|as_of|basis)|notes|rds")
    out = {k: v for k, v in was.items() if not of_importers.fullmatch(k)} | {k: str(v) for k, v in values.items() if v}
    for system in ("fm", "am", "dab"):
        if out.get(system + "_level") in ("none", "some"):
            out[system + "_level"] = "some" if any(not r["until"] for r in read(cc, system, root)) else "none"
    share = fm_share(cc) if not root and out.get("fm_total") else None
    if share:           # the number decides, not the importer; for `national` see what the file said before
        out["fm_level"] = level_of(share["percent"], was.get("fm_level") if out.get("fm_level") != "national" else "national", share["whole"])
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{k}: {out[k]}\n" for k in schema("country")["properties"] if out.get(k))


def write(cc, kind, rows, part=None, root=None):
    """Writes the rows as <kind>.csv, sorted, with every column of the schema. Where country.yaml names the kind in `split` it becomes one file per region, or per
    what [part](row) says; the earlier files of the kind are replaced. An unchanged row keeps its `seen`.
    A row's `origin` goes to origins.csv, which never keeps a line without its row: see _origins."""
    s = schema(kind)
    if kind in ORIGIN_TABLES and (files(cc, "origins", root) or any(r.get("origin") for r in rows)):
        lines = _origins(cc, kind, read(cc, kind, root), rows, root)
        write(cc, "origins", lines, lambda r: r["table"], root)
    if kind in ("stations", "facts"):
        rows = [dict(r, owner=without_person(r["owner"])) if r.get("owner") else r for r in rows]
    if kind in ("stations", "names"):
        rows = [dict(r, name=" ".join(r["name"].split())) for r in rows]
    if kind in ("stations", "facts", "links", "origins"):
        rows = [dict(r, **{k: untracked(r[k]) for k in ("website", "url") if r.get(k)}) for r in rows]
    rows = sorted(keep_seen(cc, kind, rows, root), key=lambda r: sort_key(r, s["x-sort"] + s["x-columns"]))
    columns = s["x-columns"]
    folder = os.path.join(root or ROOT, "data", cc)
    os.makedirs(folder, exist_ok=True)
    if kind == "stations":
        write_ids(cc, (r["id"] for r in rows), root=root)

    def text(rs):
        import io
        b = io.StringIO()
        w = csv.DictWriter(b, columns, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rs:
            w.writerow({c: r.get(c) or "" for c in columns})
        return b.getvalue().encode("utf-8")

    if kind not in split_kinds(cc, root):
        parts = {"": text(rows)}
    else:
        groups, part = {}, part or region_part(cc, root)
        for r in rows:
            groups.setdefault(part(r), []).append(r)
        parts = {"-" + k: text(v) for k, v in groups.items()}
    out = []
    for old in files(cc, kind, root):  # only now that the new text is there
        os.remove(old)
    for suffix, data in sorted(parts.items()) if rows else ():
        path = os.path.join(folder, kind + suffix + ".csv")
        with open(path, "wb") as f:
            f.write(data)
        out.append(path)
    return out


def read_flat(path):
    """country.yaml and data/_sources/*.yaml: `key: value` lines, # comments, optional quotes. Nothing else of YAML."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.fullmatch(r"([a-z_]+):(?:\s+(.*))?", line)
            if not m:
                raise ValueError(f"{path}:{n}: not a `key: value` line")
            if m.group(1) in out:
                raise ValueError(f"{path}:{n}: {m.group(1)} twice")
            v = (m.group(2) or "").strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            out[m.group(1)] = v
    return out


SHARE_ALIKE = "CC-BY-SA"
# Licence groups whose material may be in a pack under CC BY 4.0. The full pack also takes LIMITED ones; any other licence goes into no pack.
OPEN_LICENCES = {"CC0", "CC-BY", "CC-BY-AU", "OGL-UK", "OGL-CANADA", "OGDL-TAIWAN", "ETALAB", "LICENSEREF-PUBLIC-DOMAIN", "LICENSEREF-US-PUBLIC-DOMAIN",
                 "LICENSEREF-BR-PUBLIC-DOMAIN", "LICENSEREF-PDL", "LICENSEREF-KOGL", "LICENSEREF-OPENDATA-SWISS-OPEN-USE", "LICENSEREF-ZA-OFFICIAL-TEXT",
                 "LICENSEREF-PL-PUBLIC-SECTOR-INFORMATION", "LICENSEREF-HK-DATA-GOV-HK", "LICENSEREF-CZ-OPEN-DATA-NO-RIGHTS", "LICENSEREF-ES-MTDFP-REUSE",
                 "LICENSEREF-ES-BOE-REUTILIZACION"}
NONE_STATED = "NONE-STATED"        # no terms found, or only a general copyright notice
NON_COMMERCIAL = "NON-COMMERCIAL"  # reuse allowed for non-commercial purposes only, on the conditions quoted in `terms`
TERMS_FORBID = "TERMS-FORBID"      # the site's general terms forbid copying its contents; only single facts were taken, removable on request
LIMITED = (SHARE_ALIKE, NONE_STATED, NON_COMMERCIAL, TERMS_FORBID)


def licence_group(source):
    """CC-BY-SA-4.0 -> CC-BY-SA: a licence without its version."""
    return re.sub(r"-\d[\d.]*(?=-|$)", "", source["licence"]).upper()


def use_of(source):
    """The licence in one word, for the pack: open, share-alike, none-stated, non-commercial or terms-forbid."""
    return {SHARE_ALIKE: "share-alike", NONE_STATED: "none-stated", NON_COMMERCIAL: "non-commercial", TERMS_FORBID: "terms-forbid"}.get(licence_group(source), "open")


def from_wikipedia(source):
    return (urlsplit(source.get("url", "")).hostname or "").endswith("wikipedia.org")


def sources(root=None):
    """id -> source. What was read from Wikipedia's text is CC BY-SA, also where its file calls it single facts: a table of a page is more than that."""
    out = {os.path.basename(p)[:-5]: read_flat(p) for p in sorted(glob.glob(os.path.join(root or ROOT, "data", "_sources", "*.yaml")))}
    for s in out.values():
        if from_wikipedia(s) and licence_group(s) != SHARE_ALIKE:
            s["licence"] = "CC-BY-SA-4.0"
    return out


def private(root=None):
    """Is this the working tree with logos that were not cleared for the public? The exported copy has no such list."""
    return os.path.exists(os.path.join(root or ROOT, "logos", "held.csv"))


def logo_file(station, variant="", end=".webp"):
    """us-0a1b2 -> us/0/us-0a1b2.webp, a logo's path under logos/. The folders by the first character keep each below GitHub's advice of 3,000 entries."""
    return f"{station[:2]}/{station[3]}/{station}{'-dark' if variant else ''}{end}"


def table(name, root=REPO):
    return read_csv(os.path.join(root, "data", "_tables", name + ".csv"))[1]


@functools.lru_cache(None)
def region_boxes():
    return {r["region"]: tuple(float(r[k]) for k in ("south", "west", "north", "east")) for r in table("region_boxes")}


def outside(region, lat, lon):
    """How many degrees a point lies outside the box around its region; 0 inside. A region without a box has its country's."""
    box = region_boxes().get(region) or region_boxes().get(region[:2])
    if not box:
        return 0
    return max(box[0] - float(lat), float(lat) - box[2], box[1] - float(lon), float(lon) - box[3], 0)


def closed(url):
    """The host, or a domain above it, may be linked to but is no source: data/_tables/closed_hosts.csv (login, robots.txt, terms) and no_program.csv."""
    host = re.sub(r"^https?://|[/:?#].*$", "", (url or "").lower())
    parts = host.split(".")
    return any(".".join(parts[k:]) in _closed() for k in range(len(parts) - 1))


@functools.lru_cache(None)
def _closed():
    return {r["host"] for name in ("closed_hosts", "no_program") for r in table(name)}


def blocked():
    """data/_tables/blocked.csv: the sources we may not or cannot use, id -> row. docs/BLOCKED.md is the same for people."""
    return {r["id"]: r for r in table("blocked")}


def refuse_blocked(ids):
    """Stops an importer that uses a blocked source, with the reason."""
    for i in sorted(set(ids) & set(blocked())):
        r = blocked()[i]
        raise SystemExit(f"{i} may not be used ({r['status']}, {r['checked']}): {r['terms']} - {r['terms_address']}. Needed: {r['unblock']}")


def read_ids(cc, root=None):
    """data/<cc>/ids.txt: the retired ids -> True. Their stations were taken out on purpose; such an id is never used for another one.
    Every other id is in stations.csv, for ever: tools/check.py --base compares with an earlier commit."""
    path = os.path.join(root or ROOT, "data", cc, "ids.txt")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {line.split()[0]: line.split()[1:] == ["retired"] for line in f if line.strip()}


def write_ids(cc, ids, retired=(), root=None):
    """[retired] ids go on the list. [ids] have a station: the same station that came back is no longer retired."""
    out = ({i for i, gone in read_ids(cc, root).items() if gone} | set(retired)) - set(ids)
    path = os.path.join(root or ROOT, "data", cc, "ids.txt")
    if out:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(f"{i} retired\n" for i in sorted(out))
    elif os.path.exists(path):
        os.remove(path)


def place_of(r):
    """What stays the same for a transmitter between two imports: the regulator's number, the service id, else frequency, place and code."""
    if r.get("facility"):
        return ("facility", r["facility"], r.get("freq_khz") or "")
    if r.get("sid"):
        return ("sid", r["sid"], r.get("ecc") or "", r.get("eid") or "")
    return ("place", r.get("freq_khz") or "", r.get("lat") or "", r.get("lon") or "", r.get("pi") or "")


GIVEN_NAMES = frozenset("""
aaron abel adam adriana ageo ahmed alain alan alana alberto albino alejandro alex alexander alexis alfonso alfred alfredo ali alicia allan
allen allison alma alvin amador amanda ambrocio amie amy ana andre andrea andrew andy angela angie ann anne anthony antoine antonia
antonio araceli armando arthur arturo ashley aurelio aurio balwinder barbara baron barry baudelio beatrice becky belisario ben benjamin
bernadette bertha beth  betty beverly bhavna bhupinder bill billy bob bobby bonnie brad bradley brandon brannigan brenda brent
brett brian brittany brooke bruce bruno bryan byron cal cale calixto calvin cameron camille candelario carl carlos carmen carol caroline
carolyn casey catherine cathy cecilia celina cesar chad charanjit charles chelley chris christian christie christina christine christofer
christopher chuck clarence clarita claude claudia claudino claudio clayton cliff cody cole colette colleen collin connie cory courtney
craig creed cristian curt cynthia damon dan dane danette daniel daniela danielle danny darcy darrell darren darrin dave david dawn dean
deborah debra delbert della denis denisse dennis derek devon dewayne diane diego dilpreet dirk dominga don donald donna dorothy doug
douglas doyle duane duey earnest ed edson eduardo edward edwin efrain elaine elijah eliu elizabeth elliott emil emily emory enrico enrique
erasmo eric ericka erin ernest ernesto  estuardo eugene evelyn fabio felipe fernando ferris fiston fletcher floyd frances
francisca francisco frank fred freddy frederick gabriela gary gayla gentry george gerald geraldo gerardo geronimo gerry gilberto gilles
glasgow glenn gloria gordon graciela greg gregg gregory guilford guillermo gustavo halima harold harry hector helen henry howard howie
hoyt humberto ian ignacio ilmar irina isaac isabel ivan jack jacob jacqueline jacquelyn jacques jaime james jami jamie jana jane janet
janice jared jason javier jay jean jeanne jeff jeffery jeffrey jeffry jennifer jeremy jerry jesse jessica jesus jetre jim jimmy joan joann
joao joaquim joe joel joey john johnny jon jonathan jorge jose joseph josh joshua juan juana julie julio julissa justin kait kalani karen
karlee katherine kathy katlyn katrina kay keily keith kelli kelly kelsey ken kenneth ketra kevin kim kimberly kinion kirby kirk kongsue
kris kristi kristin kristine kristopher kurt kurtis kyle kyung lanny larry laura lauren laurie lawrence leah leon leonard leonor leroy
lester leticia letitia linda lindsey lisa lorena lorene lorenz lori lottie louie louis loy luann luc lucas lucia luis lyndell lynn manoel
manuel marc marcela marcelo marcia marcie marcio marco marcos marcus margaret maria maricel marie marilene mario mark martha martin marty
martyn marvin mary maryann matias matt matthew maureen melba melinda melix mercedes merri merry michael michel michelle mickey miguel mike
mildred miles mitchell mohammad mohammed monica monique monty morgan murel murell nancy natalia nathan neal neeti neil nellie nelson
nestor nicholas nicole nila noah noe noemy nora norberto norman ollie oralia oscar paige pam pamela patricia patrick paul paulino paulo
pedro perry pete peter philip philippe phuong pichir pierre poorvesh rafael raimundo ralph ramon randal randall randi randolph randy
ranjit raul ravi ray raymond rebecca reed regina rehan renate renato rhonda ricardo richard rick rob robert roberta roberto robin rocco
paula rochelle rodney rodrigo romeo roger rollye ron ronald roque rosa rosalie roscoe roy ruben russell rusty ruth rutilio ryan sabatino sadie sam
samuel sandra sandro sanford sanjiv sarabjit sarah satish saumil saundra scot scott sean sebastian sebastiao sergio seth shan shannon
 sharon shaunrita shawn sheila shelley shelly sheryl silvia simon stan stanislaus stanley stephanie stephen steve steven stu stuart
sukhdev suki susan suzanne sylvie tammy tania ted teresa terry theresa thomas tiffany tim timothy todd tom tomas toney tor tracy travis treana
tron twylla tyler val valerie valter vance vanessa veena venita vic vicki victor vikki vince vincent virginia vladimir walter wanda wayne
wendell wes wifredo wilfred wilfredo will william wilson woodrow yves zacarias""".split())


def is_person(owner):
    """Is this licence holder a private person, or a pair of them? Such a name goes into no file. Two to four words of letters, one of the first two a given
    name and none that a body would have; "X and Y Z", when each part starts with a given name; or a person who applies for a company to be formed (Canada's OBCI)."""
    if re.search(r"\bOBCI\b", owner or ""):
        return True
    if not owner or NOT_A_PERSON.search(owner):
        return False
    owner = re.sub(r"\([^()]*\)", " ", owner)
    owner = re.sub(r"(?i)^(dr|rev|reverend|sen|pastor|mrs?|ms)\b\.? |,? \b(sr|jr|iii?|iv)\b\.?|\b[A-Z]\b\.?", " ", owner)  # titles, generations, initials
    parts = [[plain_name(w) for w in re.findall(r"[^\W\d_]+", p)] for p in re.split(r"(?i),| (?:and|y|&|et|und|og|e) ", owner) if p.strip()]
    if re.search(r"[\d/]", owner) or not parts or any(not 1 <= len(p) <= 4 for p in parts) or not any(len(p) > 1 for p in parts):
        return False
    if len(parts) == 1 and len(parts[0]) == 4 and parts[0][2] in GIVEN_NAMES:  # a firm with its owner's name behind it
        return True
    return all(GIVEN_NAMES.intersection(p[:2] if len(p) > 1 else p) for p in parts)


NOT_A_PERSON = re.compile(r"(?i)\b(s\.? ?a|a\.? ?c|s\.? ?p\.? ?a|s\.? ?r\.? ?l|ltda?|inc|corp|llc|cv|ag|kg|gmbh|sas|fm|am|tv)\b|radio|rádio|media|comunica|communic|broadcast|"
                          r"network|group|grupo|church|igle|igreja|\bs[aã]o\b|saint|sainte|santa|santo|\bsan\b|\bst\b|parish|paroisse|parro|fabrique|college|colegio|school|univers|academ|instit|"
                          r"\baudio|cent(er|re|ro)|corporation|found|fund|socie|assoc|asoc|nation|council|band\b|town|city|hamlet|village|club|cultur|educa|trust|company|limit|entreprise|enterprise|"
                          r"empresa|emisora|produ|music|\bong\b|organiza|tabernac|heraldo|cadena|mahila|\bass\b|movim|family\b|familia|charit|evangel|\bdu\b|star\b|ministr|mission")


BODY = re.compile(r"(?i)\b(radio|broadcast\w*|media|médias?|medios|\w*communica\w*|\w*comunica\w*|fm|lpfm|inc|incorporated|llc|l\.l\.c|ltd|limited|limitada|universit\w*|universidad|corp\w*|compan\w+|co|"
                  r"communit\w*|comunidad\w*|church|chapel|school\w*|college|\w*associat\w*|asociac\w*|foundation|fundaci\w*|networks?|groupe?s?|grupo|ministr\w*|council|nations?|society|société|"
                  r"trust|partners\w*|holdings?|enterprises|entertainment|publishing|publications|systems?|sistema\w*|services?|district|city|ciudad|county|state|estado|government|gobierno|gouvernement|municip\w*|tribes?|"
                  r"band|cent(?:er|re|ro)|institut\w*|academy|baptist|catholic|christian|cristian\w*|gospel|bible|fellowship|temple|assembl\w+|congregation|diocese|archdiocese|licen[cs]\w+|capital|investments?|"
                  r"televis\w+|tv|telecast\w*|wireless|music|productions?|proyecto|project|co-?op\w*|coopérative|club|clube|board|department|s\.? ?a|a\.? ?c|c\.? ?v|iglesia|église|educa\w*|public\w*|station|"
                  r"studios?|news|noticias|telecom\w*|digital|marketing|management|bureau|commission|commander|library|museum|festival|arts|cultur\w*|house|hospital|bank|youth|student\w*|union|collective|movement|"
                  r"strategies|brands|sports|polytechnic|seminary|friends|families|voices?|international|industries|one|parish|paroisse|mission\w*|evangelis\w*|crusades|charities|cable|electronics|"
                  r"promo\w+|corporación|instituto|secretar\w+|consejo|patronato|fomento|desarrollo|network\w*)\b")


def is_body(owner):
    """Does this licence holder's name say that it is a company, a church, a school or the like? For owners written by anybody, as in Wikipedia's boxes: what neither
    says so nor is a single word may be a person whose given name we do not know."""
    return not is_person(owner) and (bool(BODY.search(owner)) or " " not in owner.strip())


TITLE = re.compile(r"(?i)(vice[- ])?(president|owner|manager|trustee|receiver|licensee|director|telecommunications manager|and (his|her) successors)")


LEGAL_FORM = re.compile(r"(?i)(inc|llc|l\.l\.c|ltda?|lda|l\.?p|co|corp|unipessoal|s\.? ?a|a\.? ?c|s\.? de)\b")


def without_person(owner):
    """The company of an owner like "Jane Doe / Doe Radio Inc.", "Jane Doe dba Doe Radio" or "Doe Radio Inc., Jane Doe, President"; "" for a person alone."""
    if not owner or is_person(owner):
        return ""
    whole = re.sub(r"^(.*?\bInc\.?),? [^\W\d_]+ [^\W\d_]+, President$", r"\1", owner)
    m = re.match(r"(?i)(.+?)\s+(?:d/?b/?a/?|o/a)\s+(.+)", whole)
    if m and is_person(m[1]):
        return m[2]
    m = re.fullmatch(r"(.+?) \((.+)\)", whole)
    if m and is_person(m[1]):
        return m[2]
    parts = re.split(r"(\s*/\s*|\s+-\s+|,\s*)", whole)
    keep = [i for i in range(0, len(parts), 2) if len(parts[i].split()) < 2 or not is_person(parts[i]) or re.search(r" (e|y) ", parts[i])
            or i + 2 < len(parts) and LEGAL_FORM.match(parts[i + 2])]  # "Tom S. Whitehead, Inc." is a company
    if len(keep) * 2 - 1 == len(parts):
        return whole
    keep = [i for i in keep if not TITLE.fullmatch(parts[i].strip())]
    return "".join(parts[i] if n == 0 else parts[i - 1] + parts[i] for n, i in enumerate(keep)).strip(" ,/-") if keep else ""


SLOGAN = re.compile(r"""(your|our)\ (?!classical)[^\d]*(\b(voice|choice|station|source|sound|alternative|music|home|variety|friend)$|\ (for|on|in|to)\ |\#1) |
                        (playing|where|listen\ to|everything|bringing|serving|sharing)\ | more\ music, | your\ \#1\ |
                        today['’]?s\ (best|hottest|biggest)\b[^\d]*$ | (the\ best\ (in|music|of|mix)|america['’]s\ (best|greatest))\b[^\d]*$ | 24/7\ | positive,?\ (and\ |&\ )?encouraging\b |
                        [\w. ]+['’]s\ [^\d]*\b(leader|station|choice|source|alternative|home\ (for|of)\ .*)$""", re.I | re.X)


def slogan(name):
    """Is it what a station says of itself, no name: "Your Trusted Voice", "Sydney's premier news and talk radio station"?"""
    return bool(SLOGAN.match(name.strip()))


def tells(place):
    """Does this place alone name one transmitter? A bare frequency does not."""
    return place[0] != "place" or bool(place[2] or place[4])


def plain_name(text):
    t = unicodedata.normalize("NFKD", str(text)).replace("ł", "l").replace("Ł", "L").casefold()
    return "".join(c for c in t if c.isalnum())


def find_ids(cc, stations, bearers):
    """caller's key -> the id the station had, or a new one. [stations]: key -> row (name), [bearers]: kind -> rows whose `station` is a key.
    The regulator's number says most (when a station's transmitters part, the one with its name keeps the id), then a name only one station has, then a name several have with the same transmitters or frequencies, then the same transmitters, then the name alone.
    Same transmitters but another call sign and another name: the frequency was given to somebody else, a new station."""
    every = read(cc, "stations")
    old = {s["id"]: s for s in every if not s["replaced_by"]}
    also = other_names(cc)
    taken = {s["id"] for s in every} | set(read_ids(cc))
    def told(kind, r):
        f = r.get("freq_khz") or r.get("sid")
        return {(kind, f), (kind, f, r.get("region") or "", r.get("site") or "")}
    on = {}, {}  # frequencies and service ids by id, and by key
    signs = {}, {}  # call signs by id, and by key
    votes = {True: {}, False: {}}  # by the regulator's number or not: key -> id -> how many transmitters
    for kind, rows in bearers.items():
        where, gone = {}, {}
        for r in read(cc, kind):
            on[0].setdefault(r["station"], set()).update(told(kind, r))
            signs[0].setdefault(r["station"], set()).update({r.get("callsign")} - {None, ""})
            if r["station"] in old and tells(place_of(r)):
                (gone if r.get("until") else where).setdefault(place_of(r), set()).add(r["station"])
        where = {**gone, **where}  # whose it was counts only where nobody has it now
        for r in rows:
            on[1].setdefault(r["station"], set()).update(told(kind, r))
            signs[1].setdefault(r["station"], set()).update({r.get("callsign")} - {None, ""})
            p = place_of(r)
            for i in where.get(p, ()):
                n = votes[p[0] == "facility"].setdefault(r["station"], {})
                n[i] = n.get(i, 0) + 1
    by_name = {}
    for s in old.values():
        for n in {plain_name(x) for x in [s["name"]] + also.get(s["id"], [])} - {""}:
            by_name.setdefault(n, set()).add(s["id"])
    names = {}
    for s in stations.values():
        names[plain_name(s["name"])] = names.get(plain_name(s["name"]), 0) + 1
    pairs = []
    for key, s in stations.items():
        n = plain_name(s["name"])
        same = by_name.get(n, ())
        for i in same:
            shared = len(on[0].get(i, set()) & on[1].get(key, set()))
            pairs.append((1 if len(same) == 1 and names[n] == 1 else 2 if shared else 4, -votes[False].get(key, {}).get(i, 0) - shared / 1000, str(key), i, key))
        pairs += [(0 if sure else 3, -count - (i in same) * 1000, str(key), i, key) for sure in votes for i, count in votes[sure].get(key, {}).items()
                  if sure or not (signs[0].get(i) and signs[1].get(key)) or signs[0][i] & signs[1][key]]
    ids, used = {}, set()
    for _, _, _, i, key in sorted(pairs, key=lambda p: p[:4]):
        if key not in ids and i not in used:
            ids[key] = i
            used.add(i)
    for key in stations:
        if key not in ids:
            ids[key] = new_id(cc, taken)
    return ids


BEARERS = ("fm", "am", "dab", "hd", "drm")


def _keep_told(cc, kind, rows, old, own):
    """Lays over an importer's fresh [rows] what other sources told of the same transmitters: a place, a code, a PS, that origins.csv has a line for. The same is a row of
    the station with its frequency and site; where two of [old] fit, or the importer says something itself, nothing is kept. A row that has an `origin` gets the line too."""
    told = {}
    for o in read(cc, "origins"):
        if o["table"] == kind and o["src"] not in own:
            told.setdefault((o["station"], o["key"]), {}).setdefault(o["field"], []).append((o["src"], o["conf"], o["seen"], o["url"]))

    def same(r):
        return r["station"], r.get("freq_khz") or "", plain_name(r.get("site") or "")

    def groups_of(some):
        out = {}
        for r in some:
            out.setdefault(same(r), []).append(r)
        return out
    earlier = groups_of(r for r in old if not r["until"])
    for key, fresh in groups_of(rows).items():
        was = earlier.get(key, ())
        if len(fresh) != 1 or len(was) != 1 or was[0]["src"] not in own:
            continue
        r, was = fresh[0], was[0]
        for field, lines in told.get((was["station"], origin_key(kind, was)), {}).items():
            if was.get(field) and not r.get(field):
                r.update({k: was.get(k, "") for k in (field, *(k for k, with_ in GOES_WITH.items() if with_ == field))})
                if "origin" in r:
                    r["origin"] = {**(r["origin"] or {}), field: lines}


def save(cc, new, own, today, part=None, keep_cells=False, forget=False):
    """The one way an importer writes a country. [new]: kind -> its rows, stations with their ids; [own]: the ids of all sources that are
    this importer's. -> {kind: (rows written by it, rows closed)}
    - A row of a source that is not [own] stays as it is, a person's correction above all; a new row for the same transmitter gives way.
    - What the importer no longer lists is closed (`until`), never dropped: transmitters, and a station with its last one.
      [forget]: transmitters it should never have listed go instead. A station whose transmitters (by the regulator's number) are all another's now is replaced by it.
    - A blocked source (data/_tables/blocked.csv) is refused; its earlier rows go, and the id of a station only it had is retired.
    - A changed name stays in names.csv as a former one. A station row's `aka` (names separated by " | ") goes there too, as call signs or other
      spellings. [keep_cells]: cells the importer leaves empty keep what was there.
    - A cell of a transmitter that another source filled (origins.csv) stays when the importer leaves it empty: see _keep_told."""
    removed, own = set(blocked()), set(own)
    refuse_blocked(r["src"] for rows in new.values() for r in rows if r.get("src"))
    old_stations = {s["id"]: s for s in read(cc, "stations")}
    gone_source = {i for i, s in old_stations.items() if s["src"] in removed}
    out = {i: dict(s) for i, s in old_stations.items() if i not in gone_source}
    listed, renamed = set(), {}
    for s in new.get("stations", ()):
        i = s["id"]
        listed.add(i)
        was = out.get(i)
        if was and was["src"] not in own:
            continue
        row = {**(was or {}), **{k: v for k, v in s.items() if v}} if keep_cells else dict(s)
        if was:
            row["until"] = s.get("until") or ""
            row["since"] = s.get("since") or was["since"]
            if plain_name(was["name"]) != plain_name(row["name"]) and was["name"].count("(") <= was["name"].count(")"):
                renamed[i] = was
        if is_person(row.get("owner")):
            row["owner"] = ""
        out[i] = row
    report, alive, had, had_number, number_at = {}, set(), set(), {}, {}
    for kind in BEARERS:
        old = [r for r in read(cc, kind) if r["src"] not in removed and r["station"] in out]
        had |= {r["station"] for r in old if not r["until"]}
        if kind == "hd" and kind not in new:  # na_hd.py writes them, from the same sources as the importers of the country
            alive |= {r["station"] for r in old if not r["until"]}
            continue
        others = [r for r in old if r["src"] not in own]
        new[kind] = [dict(r) for r in new.get(kind, ())]
        _keep_told(cc, kind, new[kind], old, own)
        taken = {place_of(r) for r in others if tells(place_of(r))} | {(r["station"],) + place_of(r) for r in others}
        mine = [r for r in new.get(kind, ()) if r["src"] not in removed and not {place_of(r), (r["station"],) + place_of(r)} & taken]
        now = {(r["station"],) + place_of(r) for r in mine}

        details = {}
        for r in mine:
            details.setdefault((r["station"], r.get("freq_khz") or "", r.get("sid") or ""), []).append(r)

        def told_better(r):
            """A transmitter whose code, place or ensemble is known now is the same one, not a closed one."""
            return not r.get("facility") and any(all(not r.get(k) or r[k] == n.get(k) for k in ("pi", "lat", "lon", "eid"))
                                                 for n in details.get((r["station"], r.get("freq_khz") or "", r.get("sid") or ""), ()))
        closed = [r for r in old if r["src"] in own and (r["station"],) + place_of(r) not in now and (r["until"] or not told_better(r))]
        fresh = 0
        for r in closed:
            fresh += not r["until"]
            r["until"] = r["until"] or today
        if forget:
            closed = [r for r in closed if r["until"] != today]
        rows = others + mine + closed
        alive |= {r["station"] for r in rows if not r.get("until")}
        for r in mine:
            if r.get("facility"):
                number_at[kind, r["facility"]] = r["station"]
        for r in closed:
            if r.get("facility") and r["until"] == today:
                had_number.setdefault(r["station"], set()).add((kind, r["facility"]))
        report[kind] = (len(mine), fresh)
        if rows or old:
            write(cc, kind, rows, part)
    parents = {s.get("network") for i, s in out.items() if i in alive}
    fresh = 0
    for i, s in out.items():
        if s["src"] in own and i in had and i not in alive and i not in parents and not s.get("until") and not s.get("replaced_by"):
            s["until"] = today
            fresh += 1
            heirs = {number_at.get(n) for n in had_number.get(i, ())}
            if len(heirs) == 1 and None not in heirs:  # all it had is one other station's now
                s["replaced_by"] = heirs.pop()
    report["stations"] = (len(listed), fresh)
    write_ids(cc, (), gone_source - listed)  # another source may still have the station
    write(cc, "stations", list(out.values()), part)
    for kind, key in (("ensembles", ("ecc", "eid", "mux")), ("dabtx", ("ecc", "eid", "mux", "block", "site", "lat", "lon")), ("links", ("station", "kind", "url"))):
        if kind in new:
            others = [r for r in read(cc, kind) if r["src"] not in own and r["src"] not in removed and r.get("station", next(iter(out), "")) in out]
            taken = {tuple(r.get(k) or "" for k in key) for r in others}
            write(cc, kind, others + [r for r in new[kind] if tuple(r.get(k) or "" for k in key) not in taken], part)
    _save_names(cc, new, own, removed, out, renamed, today)
    return report


def _save_names(cc, new, own, removed, stations, renamed, today):
    """names.csv: the importer's names take the place of its earlier ones; former names and other sources' stay."""
    calls = {}
    for kind in ("fm", "am"):
        for r in new.get(kind, ()):
            calls.setdefault(r["station"], set()).add(r.get("callsign"))
    mine = [dict(r) for r in new.get("names", ())]
    for s in new.get("stations", ()):
        for a in filter(None, (s.get("aka") or "").split(" | ")):
            mine.append(dict(station=s["id"], kind="callsign" if a in calls.get(s["id"], ()) or CALL_SIGN.fullmatch(a) else "other", name=a, conf=s["conf"], src=s["src"], seen=s["seen"]))
    for i, was in renamed.items():
        call = was["name"] in calls.get(i, ()) or CALL_SIGN.fullmatch(was["name"])
        mine.append(dict(station=i, kind="callsign" if call else "former", lang="" if call else was["lang"], name=was["name"], until="" if call else today, conf=was["conf"], src=was["src"], seen=was["seen"]))
    rows = {}
    for r in mine + [r for r in read(cc, "names") if r["src"] not in removed and (r["src"] not in own or r["kind"] in ("former", "callsign"))]:
        s = stations.get(r["station"])
        if s and (r["kind"] not in ("former", "other") or plain_name(r["name"]) != plain_name(s["name"])):
            rows.setdefault((r["station"], "short" if r["kind"] == "short" else "", r.get("lang") if r["kind"] == "official" else "", r["name"] if r["kind"] == "official" else plain_name(r["name"])), r)
    if rows or files(cc, "names"):
        write(cc, "names", list(rows.values()))


def new_id(cc, taken):
    """A fresh random id; [taken]: the ids of all stations of the country, closed and replaced ones too. It gets the new one."""
    ever = read_ids(cc)
    while True:
        i = cc + "-" + "".join(secrets.choice(ID_ALPHABET) for _ in range(5))
        if i not in taken and i not in ever:
            taken.add(i)
            return i
