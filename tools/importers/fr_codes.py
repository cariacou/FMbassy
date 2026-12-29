"""France. The Journal officiel (open data of DILA, read by fr_jorf.py) gives the regulator's RDS code tables and the FM licences
with town, address and power; RadioDNS files and the broadcasters' own frequency pages add to it only
confirms or, alone, gives rows of confidence 1. ARCOM's own spreadsheet needs its consent, so nothing comes from it.
python tools/importers/fr_jorf.py extract <file>, then python tools/importers/fr_codes.py"""
import collections
import json
import os
import re

import fr_jorf
from euwest_lib import Build, SI_TERMS, cached, cached_date, plain, si, si_url, source
from euwest_codes import CODES

import stationdb as db

PAGES = {  # station: (cached page as text, publisher, address, source id)
    "Europe 1": ("europe1", "https://www.europe1.fr/frequences"), "RTL": ("rtl", "https://www.rtl.fr/frequences"), "RTL2": ("rtl2", "https://www.rtl2.fr/frequences"),
    "Fun Radio": ("funradio", "https://www.funradio.fr/frequences"), "Skyrock": ("skyrock", "https://www.skyrock.fm/frequences"),
    "Radio Classique": ("radioclassique", "https://www.radioclassique.fr/frequences/"),
}
MHZ = re.compile(r"(?<![\d.])((?:8[7-9]|9\d|10[0-7])(?:[.,]\d{1,2})?)(?![\d.])")
SMALL = {"de", "du", "des", "la", "le", "les", "en", "et", "sur", "sous", "aux", "au", "d", "l"}
BRANDS = ["NRJ", "Chérie FM", "Nostalgie", "RFM", "Europe 2", "Virgin Radio", "Fun Radio", "RTL2", "RTL 2", "M Radio", "Rire et Chansons"]
RENAMED = {"Virgin Radio": "Europe 2", "RTL 2": "RTL2", "Le Mouv'": "Mouv'", "100 %": "100%"}
ICI = {"parisiledefrance": ("paris", "iledefrance"), "normandiecalvadosorne": ("bassenormandie",), "normandieseinemaritimeeure": ("hautenormandie",), "bearnbigorre": ("bearn",),
       "champagneardenne": ("champagne",), "lorraine": ("lorrainenord",), "rcfm": ("frequenzamora", "corsefrequenzamora", "corsefrequenzaqmora")}
OVERSEAS = re.compile(r"antil|guyan|réunion|mayotte|polyn|cal[ée]doni|miquelon|wallis|martini|guadel", re.I)


def text(path):
    """Cells and paragraphs of an HTML page, one per line."""
    import html
    t = open(path, encoding="utf-8", errors="replace").read()
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    t = html.unescape(re.sub(r"<[^>]*>", "\n", t))
    return [x.strip() for x in t.split("\n") if x.strip()]


def towns(name, lines):
    out = []
    if name == "Skyrock":
        for i, x in enumerate(lines[:-2]):
            if re.fullmatch(r"\d\d|2[AB]|\d{3}", x) and not re.fullmatch(r"\d\d|2[AB]|\d{3}", lines[i + 1]):
                m = MHZ.match(lines[i + 2])
                if m:
                    out.append((lines[i + 1], m[1]))
        return out
    for a, x in zip(lines, lines[1:]):
        m = MHZ.fullmatch(re.sub(r"[()]|MHz|FM", "", x).strip())
        if m and float(m[1].replace(",", ".")) >= 87.5 and re.search(r"[A-Za-z]{2}", a) and not MHZ.search(a) and "DAB" not in a and len(a) < 60:
            out.append((a, m[1]))
    return out


def town(s):
    if s.isupper():
        s = "-".join(w if w.lower() in SMALL and i else w.capitalize() for i, w in enumerate(s.lower().split("-")))
        s = " ".join(w[:1].upper() + w[1:] for w in s.split(" "))
    return s


def same(a, b):
    a, b = plain(a).replace("et", "").replace("radio", "").replace("fm", ""), plain(b).replace("et", "").replace("radio", "").replace("fm", "")
    return a == b or min(len(a), len(b)) > 3 and (a in b or b in a)


class France(Build):
    """A station that was merged into another goes to that one, under any name the sources still use."""

    def __init__(self):
        super().__init__("fr", "fr")
        stations = db.read("fr", "stations")
        names = {s["id"]: s["name"] for s in stations if not s["until"]}
        on_air = {plain(n) for n in names.values()}
        self.merged = {plain(s["name"]): names[s["replaced_by"]] for s in stations if s["replaced_by"] in names and plain(s["name"]) not in on_air}

    def station(self, name, *a, **kw):
        return super().station(self.merged.get(plain(name), name), *a, **kw)


FILES = [os.path.join(db.ROOT, "data", "fr", k + ".csv") for k in ("stations", "fm", "origins", "names")]


def settle(before):
    """After a run: what others have changed since stays. A transmitter that is the same but for the spelling of its town, or for a code or place the Journal officiel does not print,
    keeps its row, with the new power; a name that differs only in capitals and accents stays as it was. [before]: the bytes of FILES."""
    fm, stations, lines, names = (db.read("fr", k) for k in ("fm", "stations", "origins", "names"))
    for path, was in zip(FILES, before):
        with open(path, "wb") as f:
            f.write(was)
    same = lambda r: (r["station"], r["freq_khz"], db.plain_name(r["site"]))  # noqa: E731
    old, new = collections.defaultdict(list), collections.defaultdict(list)
    for r in db.read("fr", "fm"):
        old[same(r)].append(r)
    for r in fm:
        new[same(r)].append(r)
    placed = {k[:2] for k, rows in old.items() if k[2] and any(not r["until"] for r in rows)}
    on_air = {k[:2] for k, rows in new.items() if any(not r["until"] for r in rows)}
    told = collections.defaultdict(lambda: collections.defaultdict(list))
    for o in lines:
        if o["table"] == "fm":
            told[o["station"], o["key"]][o["field"]].append((o["src"], o["conf"], o["seen"], o["url"]))
    out = []
    for k, rows in new.items():
        was, on = [r for r in old[k] if not r["until"]], [r for r in rows if not r["until"]]
        if on and was and all(any(all(not r[c] or not w[c] or r[c] == w[c] for c in ("pi", "ps")) for w in was) for r in on):
            if len(was) == len(on) == 1 and on[0]["erp_kw"]:
                was[0]["erp_kw"] = on[0]["erp_kw"]
            out += old[k]
        elif was and not on and k[1] and not k[2] and k[:2] in on_air:  # listed with its town now
            out += old[k]
        elif not old[k] and k[1] and not k[2] and k[:2] in placed:  # known with its town
            continue
        else:
            out += [{**r, "origin": dict(told[k[0], db.origin_key("fm", r)])} for r in rows]
    for k, rows in old.items():  # without its town, and dropped because the town is known: it stays
        if k not in new and k[:2] in on_air:
            out += rows
    db.write("fr", "fm", out)
    had = {s["id"]: s for s in db.read("fr", "stations")}
    for s in stations:
        w = had.get(s["id"])
        if w and not s["until"] and db.plain_name(w["name"]) == db.plain_name(s["name"]):
            s.update(name=w["name"], conf=max(s["conf"], w["conf"]), src=w["src"], seen=w["seen"])
    db.write("fr", "stations", stations)
    db.write("fr", "names", names)


def main():
    before = [open(path, "rb").read() for path in FILES]
    b, own = France(), {p: n[0] for p, n in CODES["fr"].items()}
    for dom, pub in {"radiovis.radio-screen.com": "Radio Screen, for its stations", "nostalgiefrance.nrjaudio.fm": "NRJ Group"}.items():
        path = cached("si", dom + ".xml")
        seen, url = cached_date(path), si_url(path)
        src = source("fr-" + plain(dom) + "-radiodns", f"RadioDNS service information of {pub}", pub.split(",")[0], url, "broadcaster", seen, terms=SI_TERMS)
        for s in si(path):
            fms, dabs = [x for x in s["fm"] if x[0] == "FE1"], [x for x in s["dab"] if x[0] == "FE1"]
            if not fms and not dabs:
                continue
            pi = (fms or [(0, dabs[0][2] if dabs else "", 0)])[0][1]
            key = b.station(own.get(pi) or (s["long"] or s["medium"]).replace("_", " "), src, 3, seen)
            for _, p, f in fms:
                if f % 100 == 0:  # one file has a frequency off the raster
                    b.fm(key, p, f, src, 3, seen, shared="1" if p == "F439" else "")  # F439: two stations of one owner
            for e, eid, sid in dabs:
                b.dab(key, sid, e[1:], eid, src, 3, seen)
                b.ensemble(e[1:], eid, src, seen)
            b.link(key, "radiodns_si", url, src, seen)

    given = jorf(b, own)
    seen = cached_date(cached("dl", "jorf_fm.jsonl"))
    for name, (f, url) in PAGES.items():
        path = next(cached("dl", x) for x in os.listdir(cached("dl")) if x.startswith(f"fr_https___www_{f}_f") and "frequences" in x)
        src = source(f"fr-{f}-frequences", f"Fréquences {name}", name, url, "broadcaster", cached_date(path))
        rows = set(towns(name, text(path)))
        key = b.station(name, src, 3, cached_date(path))
        for t, f_ in rows:
            khz = round(float(f_.replace(",", ".")) * 1000)
            if khz >= 87500 and (key, khz, plain(t)) not in given:
                b.fm(key, "", round(float(f_.replace(",", ".")) * 1000), src, 3, cached_date(path), site=town(t))
        b.link(key, "frequencies", url, src, cached_date(path))
        print(name, len(rows))
    for k in [k for k in b._fm if k[2] and not k[3]]:  # the same frequency with its town is there
        if any(o[0] == k[0] and o[2] == k[2] and o[3] and o[1] == k[1] for o in b._fm):
            del b._fm[k]
    users = collections.defaultdict(set)
    for k in b._fm:
        users[k[1]].add(k[0])
    for k, r in b._fm.items():
        r["shared"] = "1" if k[1] and len(users[k[1]]) > 1 else ""
    country = db.read_flat(os.path.join(db.ROOT, "data", "fr", "country.yaml"))  # dab_lists.py writes about DAB
    dab = {k: v for k, v in country.items() if k.startswith("dab_")}
    b.write({"code": "FR", "name": "France", "rds": "yes", "fm_low_khz": "87500", "fm_high_khz": "108000", "fm_step_khz": "100", "am_step_khz": "9", "fm_level": "most", "fm_as_of": seen,
             "fm_basis": "RDS code tables and FM licences of the regulator as printed in the Journal officiel, licences of private stations since 2021 and those of Radio France, without withdrawn ones; frequency pages of six broadcasters; RadioDNS files; our own list of names by PI",
             "am_level": "none", **dab,
             "notes": "Codes with a second digit 2 are national, 4 to F name a region. The local stations of ici share a few codes, so they need the frequency. "
                      "Local programmes of national brands are listed under the brand, without a code. Not here: the overseas departments and territories, temporary licences and their codes (F3xx). "
                      "Missing: most DAB service ids. The regulator's own spreadsheet needs its consent and was not used."})
    settle(before)


def brand(name):
    """(name to list, True when it is a local programme of a national brand)."""
    name = re.sub(r"\s+", " ", name).strip(" .")
    for n in BRANDS:
        if re.match(re.escape(n) + r"(?=$|[ /(-])", name, re.I) and not re.search("autoroute|vinci", name, re.I):
            return RENAMED.get(n, n), len(name) > len(n)
    return next((v for k, v in RENAMED.items() if plain(k) == plain(name)), name), False


def jorf(b, own):
    """The Journal officiel. Returns {(station, kHz, town)} of the licences written."""
    seen = cached_date(cached("dl", "jorf_fm.jsonl"))
    src = source(fr_jorf.SRC, "Journal officiel: decisions of CSA and ARCOM on RDS codes and FM licences", "DILA", "https://echanges.dila.gouv.fr/OPENDATA/JORF/", "regulator", seen,
                 licence="etalab-2.0", terms="Licence Ouverte 2.0 (Etalab), named in the presentation PDF beside the files: reuse free, source and date of the last update named",
                 attribution="Direction de l'information légale et administrative (DILA), Journal officiel de la République française, articles published up to 2026-11")
    codes, _ = fr_jorf.codes()
    lic = {}
    for (town_, khz), r in fr_jorf.licences().items():
        dep = re.findall(r"\((\d{2,3}|2[AB])\)", r["a"] + " " + r["z"])
        if fr_jorf.OVERSEAS.search("n° " + r["no"].replace("-", "-", 1)) or dep and dep[-1] >= "97" or not r["public"] and r["d"] < fr_jorf.FRESH or r["n"].casefold() in ("france bleu", ""):
            continue
        lic[(town_, khz)] = r

    ici = {plain(n)[3:]: n for (n, p), v in codes.items() if n.startswith("ici ") and v[2] >= "2024"}
    old = {o: ici[k] for k, v in ICI.items() for o in v if k in ici}

    def local(name):
        m = re.match(r"(?:france bleu|ici) (?!et maint)(.*)", name, re.I)
        if m:
            k = plain(m[1])
            return ici.get(k) or old.get(k) or "ici " + m[1]
        return ""

    names = {}  # plain name: as the licence prints it
    for r in lic.values():
        n = local(r["n"]) or brand(r["n"])[0]
        if plain(n) not in names or names[plain(n)].isupper():
            names[plain(n)] = n
    for n in own.values():
        if plain(n) in names:
            names[plain(n)] = n

    net = b.network("ici", src, 3, seen, regional=True)
    by, pis = collections.defaultdict(list), collections.defaultdict(set)
    for (n, p), (ps, where, d) in codes.items():
        if local(n):
            if n.startswith("ici ") and d >= "2024":
                key = b.station(n, src, 3, seen, network=net)
                b.fm(key, p, 0, src, 3, seen, shared="1", ps=stem(ps, d))
                pis[key].add(p)
        elif p[1] != "3" and not OVERSEAS.search(where):
            by[p].append((d, brand(n)[0], ps, where))
    odd = []
    have = {k[1] for k in b._fm}
    for p, c in sorted(by.items()):
        c.sort()
        live = [x for x in c if plain(x[1]) in names or x[0] >= fr_jorf.FRESH]
        where = lambda x: re.sub(r"ct[ar]|de", "", plain(x[3]))
        last = {where(x): x for x in live}
        last = {plain(x[1]): x for x in [*last.values(), *(x for x in live if p in own and same(own[p], x[1]) and plain(x[1]) in names)]}
        if last:
            for k, (d, n, ps, _) in last.items():
                key = b.station(names.get(k) or nice(n), src, 3, seen)
                b.fm(key, p, 0, src, 3, seen, shared="1" if len(last) > 1 else "", ps=stem(ps, d))
                pis[key].add(p)
            if p in own and not any(same(own[p], x[1]) for x in last.values()):
                odd.append((p, own[p], [x[:2] for x in last.values()]))
        elif p in have:
            continue
        elif p in own and any(same(own[p], x[1]) for x in c):
            b.fm(b.station(own[p], src, 2, seen), p, 0, src, 2, seen)
        elif p not in own:
            b.fm(b.station(nice(c[-1][1]), src, 1, seen), p, 0, src, 1, seen)
    print("our own list says otherwise:", len(odd), odd)

    given = set()
    for (_, khz), r in lic.items():
        n, part = local(r["n"]) or brand(r["n"])[0], not local(r["n"]) and brand(r["n"])[1]
        key = b.station(names.get(plain(n), n), src, 3, seen, network=net if local(r["n"]) else "")
        p = next(iter(pis[key])) if len(pis[key]) == 1 and not part else ""
        b.fm(key, p, khz, src, 3, seen, site=town(r["z"]), shared="1" if local(r["n"]) else "", erp_kw=f"{r['kw']:.5f}".rstrip("0").rstrip(".") if r["kw"] else "")
        given.add((key, khz, plain(r["z"])))
    print("licences written", len(given), "of", len({x[0] for x in given}), "stations; with a code", sum(1 for k in b._fm if k[1] and k[2] and k[3]))
    return given


def stem(ps, day):
    """The printed PS when it is a whole one (8 characters) and not older than ten years."""
    return ps.replace("_", " ").strip() if len(ps) == 8 and day >= "2016" else ""


def nice(name):
    """A name printed in capitals, as a name; short ones are mostly initials and stay."""
    return " ".join(w if len(w) < 4 and w.lower() not in SMALL else w.lower() if w.lower() in SMALL and i else w.capitalize() for i, w in enumerate(name.split())) if name.isupper() else name


if __name__ == "__main__":
    main()
