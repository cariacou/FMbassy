"""Shared by the importers of FR, DE, IT, ES, PT, NL, BE, LU, IE: collects stations and bearers of one country, keeps the ids
of data/<cc>/ and writes the files. Standard library only (reading RadioDNS files too)."""
import datetime
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stationdb as db  # noqa: E402

CACHE = os.environ.get("FMBASSY_CACHE", os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "euwest"))
ECC = {"de": "E0", "fr": "E1", "it": "E0", "es": "E2", "pt": "E4", "nl": "E3", "be": "E0", "lu": "E1", "ie": "E3"}


def plain(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", s)


def cached(*path):
    return os.path.join(CACHE, *path)


def cached_date(path):
    """The day a cached file was fetched."""
    return datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def tell(row, src, conf, seen, fields, url=""):
    """Notes that [src] gave these fields of a row under construction; origin_of() makes the lines of origins.csv of it."""
    for k in fields:
        row.setdefault("_told", {}).setdefault(k, {}).setdefault(src, (src, str(conf), seen, url))


def origin_of(row):
    """{field: its sources} for the fields the row's own src did not give. A field set without tell() counts as the row's own."""
    return {k: list(by.values()) for k, by in row.get("_told", {}).items() if row.get(k) and row["src"] not in by}


class Build:
    def __init__(self, cc, lang, own=()):
        """[own]: this importer's other sources that a run may have no row of, so that their rows are not taken for somebody else's."""
        self.cc, self.lang, self.own = cc, lang, set(own)
        self.st, self._fm, self._am, self._dab, self._ens, self._links = {}, {}, {}, {}, {}, {}
        self.keep = set()  # stations that stay without a transmitter: the regulator lists them

    def station(self, name, src, conf, seen, **kw):
        """One station per name (or per [key], when two stations have the same name); facts already there stay."""
        name = unicodedata.normalize("NFC", re.sub(r"\s+", " ", name).strip())
        key = kw.pop("key", None) or plain(name)
        s = self.st.get(key)
        if s is None:
            s = self.st[key] = {"key": key, "kind": "station", "name": name, "lang": kw.pop("lang", self.lang), "conf": str(conf), "src": src, "seen": seen}
        elif conf > int(s["conf"]):
            s.update(conf=str(conf), src=src, seen=seen)
        if name == s["name"]:
            tell(s, src, conf, seen, ["name"])
        for k, v in kw.items():
            if v and not s.get(k):
                s[k] = v
            if v and s[k] == v and k not in ("lang", "network"):
                tell(s, src, conf, seen, [k])
        return key

    def network(self, name, src, conf, seen, regional=False, **kw):
        key = self.station(name, src, conf, seen, **kw)
        self.st[key]["kind"] = "network"
        if regional:
            self.st[key]["regional"] = "1"
        return key

    def fm(self, key, pi, freq, src, conf, seen, **kw):
        if pi and pi.endswith("00"):  # no programme number: a code before one was assigned
            conf = 1
        row = self._fm.get((key, pi or "", freq or 0, kw.get("site", "")))
        if row is None:
            row = self._fm[(key, pi or "", freq or 0, kw.get("site", ""))] = {"conf": str(conf), "src": src, "seen": seen, "region": ""}
        elif conf > int(row["conf"]):
            row.update(conf=str(conf), src=src, seen=seen)
        tell(row, src, conf, seen, ["pi", "ecc", "freq_khz"] + ["site"] * bool(kw.get("site")))
        region = kw.pop("region", "")
        if region:
            tell(row, src, conf, seen, ["region"])
            row["region"] = " ".join(sorted(set(row["region"].split()) | set(region.split())))
        for k, v in kw.items():
            if v and not row.get(k):
                row[k] = v
            if v and row[k] == v and k != "keep":
                tell(row, src, conf, seen, [k])

    def am(self, key, freq, src, conf, seen, **kw):
        self._am.setdefault((key, freq, kw.get("site", "")), {"conf": str(conf), "src": src, "seen": seen, **kw})

    def dab(self, key, sid, ecc, eid, src, conf, seen, **kw):
        row = self._dab.setdefault((key, sid, ecc, eid or ""), {"conf": str(conf), "src": src, "seen": seen, **kw})
        if conf > int(row["conf"]):
            row.update(conf=str(conf), src=src, seen=seen)

    def ensemble(self, ecc, eid, src, seen, label="", blocks=(), area=""):
        e = self._ens.setdefault((ecc, eid), {"label": "", "blocks": set(), "area": "", "src": src, "seen": seen})
        e["blocks"] |= set(blocks)
        e["label"] = e["label"] or label
        e["area"] = e["area"] or area

    def link(self, key, kind, url, src, checked, **kw):
        self._links.setdefault((key, kind, url), {"src": src, "checked": checked, **kw})

    def owner_of(self, pi):
        """The stations that already have this FM or DAB code."""
        return {k[0] for k in list(self._fm) + list(self._dab) if k[1] == pi}

    def write(self, country, forget=False):
        """Through stationdb.save: what other sources say stays, what is no longer listed is closed ([forget]: a transmitter that never should have been listed goes)."""
        used = {k[0] for k in list(self._fm) + list(self._dab) + list(self._am)}
        for k in used & {k for k, s in self.st.items() if s.get("area")}:
            self.st[k].pop("area")  # its transmitters say where
        used |= self.keep | {k for k, s in self.st.items() if s.get("area")}
        used |= {self.st[k].get("network") for k in used} - {None, ""}
        # A code with frequencies needs no row without one, unless the caller gave one on purpose (site "*").
        fm = []
        with_freq = {(k[0], k[1]) for k in self._fm if k[2]}
        for (k, pi, f, site), r in self._fm.items():
            if not f and (k, pi) in with_freq and not r.get("keep"):
                continue
            fm.append({**r, "station": k, "pi": pi, "ecc": ECC[self.cc] if pi else "", "freq_khz": str(f) if f else ""})
        for r in fm:
            r["origin"] = origin_of(r)
        rows = {"fm": fm, "am": [{**r, "station": k, "freq_khz": str(f)} for (k, f, _), r in self._am.items()],
                "dab": [{**r, "station": k, "sid": s, "ecc": e, "eid": i} for (k, s, e, i), r in self._dab.items()]}
        ids = db.find_ids(self.cc, {k: self.st[k] for k in sorted(used)}, rows)
        new = {kind: [{**r, "station": ids[r["station"]]} for r in rs] for kind, rs in rows.items()}
        new["stations"] = [{**self.st[k], "origin": origin_of(self.st[k]), "id": i, "network": ids.get(self.st[k].get("network"), "")} for k, i in ids.items()]
        new["ensembles"] = [{**e, "ecc": k[0], "eid": k[1], "block": " ".join(sorted(e["blocks"], key=lambda b: (int(b[:-1].rstrip("ABCDEF") or b[:-1]), b)))} for k, e in self._ens.items()]
        new["links"] = [{**r, "station": ids[k], "kind": kind, "url": u} for (k, kind, u), r in self._links.items() if k in ids]
        own = self.own | {r["src"] for rs in new.values() for r in rs}
        day = max((r.get("seen") or "" for rs in new.values() for r in rs), default="")
        report = db.save(self.cc, new, own, day, forget=forget)
        db.write_country(self.cc, country)
        conf = lambda rs, c: {n: sum(1 for r in rs if r["conf"] == n) for n in "321"} if c else 0
        print(self.cc, "closed", {k: n for k, (_, n) in report.items() if n}, "stations", len(ids), conf(new["stations"], 1), "| fm rows", len(fm), conf(fm, 1), "PIs", len({r["pi"] for r in fm if r["pi"]}),
              "| dab rows", len(self._dab), conf(list(self._dab.values()), 1), "SIds", len({k[1] for k in self._dab}), "| ens", len(self._ens), "| am", len(self._am))


def source(id, title, publisher, url, kind, fetched, licence="none-stated", terms="Single facts read from the publisher's own page; no text, picture or whole list taken", attribution="", obtained="program"):
    """Writes data/_sources/<id>.yaml once."""
    db.refuse_blocked([id])
    path = os.path.join(db.ROOT, "data", "_sources", id + ".yaml")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(f"id: {id}\ntitle: {title}\npublisher: {publisher}\nurl: {url}\nkind: {kind}\nlicence: {licence}\n"
                    f"attribution: {attribution or publisher}\nterms: {terms}\nredistribute: yes\nfetched: {fetched}\nobtained: {obtained}\n")
    return id


SI_TERMS = "Codes and frequencies read as facts; names written by us. No logo, description or schedule taken (RadioDNS Metadata Terms of Use forbid keeping those)"


def si(path):
    """The services of one RadioDNS SI file: dicts of short, medium, long, lang, fm [(nibble+ecc, pi, khz or 0)], dab [(…, eid, sid)], links."""
    text = open(path, "rb").read()
    if b"<!ENTITY" in text:
        raise ValueError("entities in " + path)
    out = []
    for s in ET.fromstring(text).iter():
        if s.tag.split("}")[-1] != "service":
            continue
        d = {"short": "", "medium": "", "long": "", "lang": "", "fm": [], "dab": [], "links": []}
        for c in s:
            n = c.tag.split("}")[-1]
            if n in ("shortName", "mediumName", "longName"):
                d[n[:-4]] = d[n[:-4]] or (c.text or "").strip()
            elif n in ("bearer", "serviceID"):
                b = (c.get("id") or "").strip().lower()
                m = re.match(r"fm:([0-9a-f]{3})\.([0-9a-f]{4})\.(\d+|\*)", b)
                if m:
                    f = 0 if m[3] == "*" else int(m[3])
                    # Units of 10kHz; some files give kHz.
                    d["fm"].append((m[1].upper(), m[2].upper(), f if f > 20000 else f * 10))
                m = re.match(r"dab:([0-9a-f]{3})\.([0-9a-f]{4})\.([0-9a-f]{4})\.", b)
                if m:
                    d["dab"].append((m[1].upper(), m[2].upper(), m[3].upper()))
            elif n == "link":
                d["links"].append(c.get("uri") or c.get("url") or "")
        out.append(d)
    return out


def si_url(path):
    return open(path + ".url").read().strip()


BLOCKS = {174928 + 7000 * c + 1712 * i: f"{5 + c}{'ABCD'[i]}" for c in range(8) for i in range(4)}
BLOCKS.update({230784: "13A", 232496: "13B", 234208: "13C", 235776: "13D", 237488: "13E", 239200: "13F"})


def block(mhz):
    """Band III block (5A to 13F) of a centre frequency."""
    f = round(float(mhz) * 1000)
    k = min(BLOCKS, key=lambda x: abs(x - f))
    return BLOCKS[k] if abs(k - f) < 100 else ""


def onair(b):
    """Blocks and labels of ensembles we know, from the open scans of OnAir users (CC0): an ensemble there that carries at
    least three of our services of it and most of all we know of it."""
    import csv
    path = cached("dl", "lead", f"oa_{b.cc.upper()}.csv")
    src, heard = "", []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        if r.get("services") and block(r["freq_mhz"]):
            heard.append((block(r["freq_mhz"]), r["network"].strip(), {plain(x) for x in r["services"].split("|")}))
    found = {}
    for (ecc, eid), e in b._ens.items():
        ours = {k[0] for k in b._dab if (k[2], k[3]) == (ecc, eid)}
        names = [{plain(b.st[k]["name"]), plain(re.sub(r"(?i)^(npo )?radio |^npo ", "", b.st[k]["name"]))} for k in ours]
        good = [h for h in heard if sum(1 for x in names if x & h[2]) >= max(3, 0.6 * len(names))]
        if good and len({h[1] for h in good if h[1]}) == 1:
            found[(ecc, eid)] = (next(h[1] for h in good if h[1]), {h[0] for h in good})
    labels = [v[0] for v in found.values()]
    n = 0
    for k, (label, blocks) in found.items():
        if labels.count(label) == 1:  # else two of our ensembles look like the same one
            src = src or source(f"{b.cc}-onair-channels", f"OnAir-channels, DAB scans per city, {b.cc.upper()}", "OnAir users", "https://github.com/adswill/OnAir-channels", "observation", cached_date(path), licence="CC0-1.0", terms="CC0")
            b._ens[k]["blocks"] |= blocks
            b._ens[k]["label"] = b._ens[k]["label"] or label[:16]
            n += 1
    print(b.cc, "ensembles with a block from OnAir:", n, "of", len(b._ens))
