"""Shared by the importers of Asia, the Pacific, Latin America, Africa and the Middle East: wikitables, towns, ids that survive a
second run. Standard library only. Downloads lie outside the repository, in ../fmbassy-cache/apac."""
import csv
import html
import json
import math
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stationdb as db  # noqa: E402

CACHE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "apac")


def read_text(*path):
    with open(os.path.join(CACHE, *path), encoding="utf-8") as f:
        return f.read()


def norm(text):
    """Letters and digits only, no accents, lower case: for comparing names."""
    text = unicodedata.normalize("NFKD", text or "").casefold()
    return "".join(c for c in text if c.isalnum())


def clean(cell):
    """Wikitext of one cell -> plain text."""
    t = re.sub(r"<ref[^>/]*/>|<ref.*?</ref>|<!--.*?-->", "", cell, flags=re.S)
    t = re.sub(r"<br\s*/?>", " ", t, flags=re.I)
    t = re.sub(r"\[\[(?:File|Image|ファイル|画像|파일|文件|檔案):[^\]]*\]\]", "", t, flags=re.I)
    t = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\]", "", t)
    for _ in range(4):
        t = re.sub(r"\{\{\s*(?:lang|nihongo|illm?2?|仮リンク|link-\w+)\s*\|(?:\w{2,3}\s*\|)?([^{}|]*)(?:\|[^{}]*)?\}\}", r"\1", t, flags=re.I)
        t = re.sub(r"\{\{\s*(?:nowrap|small|smaller|center|centre|nobold|big|resize|color|0)\s*\|([^{}]*)\}\}", r"\1", t, flags=re.I)
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"-\{([^{}]*)\}-", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t).replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def wikitables(text):
    """-> [(heading path, rows)], rows as lists of raw cells with row and column spans filled in."""
    out, heads, table, depth = [], {}, None, 0
    for line in text.split("\n"):
        s = line.strip()
        m = re.fullmatch(r"(={2,6})\s*(.*?)\s*\1", s)
        if m and not depth:
            n = len(m.group(1))
            heads = {k: v for k, v in heads.items() if k < n}
            heads[n] = clean(m.group(2))
        if s.startswith("{|") or s.startswith(":{|"):
            depth += 1
            if depth == 1:
                table = []
                continue
        if depth:
            if s.startswith("|}"):
                depth -= 1
                if not depth:
                    out.append((" / ".join(heads[k] for k in sorted(heads)), _grid(table)))
                    table = None
                    continue
            table.append(line)
    return out


def _grid(lines):
    rows, cur = [], []
    for line in lines:
        s = line.strip()
        if s.startswith("|-"):
            rows.append(cur)
            cur = []
        elif s.startswith("|+"):
            continue
        elif s.startswith("|") or s.startswith("!"):
            body = s[1:]
            parts = re.split(r"\|\|" if s[0] == "|" else r"\|\||!!", body)
            cur += parts
        elif cur:
            cur[-1] += "\n" + line
    rows.append(cur)
    out, spans = [], {}
    for r in rows:
        if not r:
            continue
        row, i = [], 0
        cells = list(r)
        while cells or i in spans:
            if i in spans:
                left, text = spans[i]
                row.append(text)
                if left > 1:
                    spans[i] = (left - 1, text)
                else:
                    del spans[i]
                i += 1
                continue
            c = cells.pop(0)
            attr, text = "", c
            m = re.match(r"([^\[\]{}|]*=[^\[\]{}|]*)\|(?!\|)(.*)", c, re.S)
            if m:
                attr, text = m.groups()
            rs = re.search(r"rowspan\s*=\s*\"?\s*(\d+)", attr, re.I)
            cs = re.search(r"colspan\s*=\s*\"?\s*(\d+)", attr, re.I)
            for _ in range(int(cs.group(1)) if cs else 1):
                row.append(text)
                if rs and int(rs.group(1)) > 1:
                    spans[i] = (int(rs.group(1)) - 1, text)
                i += 1
        out.append(row)
    return out


def dms(d, m, s, hemi):
    v = int(d) + int(m) / 60 + float(s) / 3600
    return -v if hemi in "SW" else v


def coord(v):
    return f"{float(v):.2f}".rstrip("0").rstrip(".") if v not in ("", None) else ""


def num(v, digits=5):
    t = f"{float(v):.{digits}f}".rstrip("0").rstrip(".")
    return t if float(t) else ""


def spanish(s):
    """A name in capitals as Spanish writes it."""
    small, keep = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "al", "para"}, {"FM", "AM", "RCN", "BBN", "UFM", "UNAL", "SENA", "S.A.", "S.A", "SPA", "HCJB", "LT", "ADN", "TV", "II", "III", "IV"}
    out = []
    for i, w in enumerate(re.sub(r"\s+", " ", s).strip(" ,.-").split(" ")):
        b = w.strip('"()“”.,')
        out.append(w.upper() if b.upper() in keep else w.lower() if i and b.lower() in small else w if any(x.isdigit() for x in w) else re.sub(r"[^\W\d_]+", lambda m: m.group().capitalize(), w))
    return " ".join(out)


_towns = None


def towns(cc):
    """GeoNames places of 5000 people and more: [(name, other names, lat, lon, admin1, population, admin2)]."""
    global _towns
    if _towns is None:
        _towns = {}
        with open(os.path.join(CACHE, "geo", "cities5000.txt"), encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                _towns.setdefault(c[8].lower(), []).append((c[1], c[3].split(","), float(c[4]), float(c[5]), c[10], int(c[14] or 0), c[11]))
        for v in _towns.values():
            v.sort(key=lambda t: -t[5])
    return _towns.get(cc, [])


class Country:
    """Collects the rows of one country and writes them. A station has a key of this run until save() finds the id it had
    (stationdb.find_ids, which looks at all of them together)."""

    def __init__(self, cc, src, seen, conf="1", own=()):
        """[own]: this importer's other sources that a run may have no row of, so that their rows are not taken for somebody else's."""
        self.cc, self.src, self.seen, self.conf, self.own = cc, src, seen, conf, {src, *own}
        self.rows = {k: [] for k in ("stations", "names", "links", "fm", "am", "dab", "ensembles")}
        self.keys, self.known = {}, os.path.isdir(os.path.join(db.ROOT, "data", cc))
        self.regions = {r["code"]: r for r in db.read(cc, "regions")} if self.known else {}

    def station(self, key, name, lang, latin="", first="", kind="station", **more):
        """[key]: whatever tells this station from others in this run. [first] is not needed any more."""
        if key in self.keys:
            return self.keys[key]
        i = f"{self.cc}-{len(self.keys)}"
        self.keys[key] = i
        name = re.sub(r"\s*\([^()]*$", "", unicodedata.normalize("NFC", name.strip())) or name  # a bracket that never closes: the source cut it
        row = dict(id=i, kind=kind, name=name, lang=lang, name_latin=unicodedata.normalize("NFC", latin.strip()) if latin and latin.strip() != name else "",
                   conf=self.conf, src=self.src, seen=self.seen)
        row.update({k: v for k, v in more.items() if v})
        self.rows["stations"].append(row)
        return i

    def add(self, kind, station, **row):
        r = dict(station=station, conf=self.conf, src=self.src, seen=self.seen)
        r.update({k: v for k, v in row.items() if v not in (None, "")})
        self.rows[kind].append(r)

    def link(self, station, kind, url, note="", src=None):
        self.rows["links"].append(dict(station=station, kind=kind, url=url, note=note, src=src or self.src, checked=self.seen))

    def save(self, part=None, forget=False, **country):
        """Through stationdb.save: what other sources say stays, what is no longer listed is closed ([forget]: a transmitter that never should have been listed goes)."""
        new = {}
        for kind, rows in self.rows.items():
            columns = db.schema(kind)["x-columns"]
            seen, out = set(), []
            for r in rows:
                t = tuple(r.get(c) or "" for c in columns if c not in ("conf", "src", "seen", "facility", "erp_kw", "kw_day", "kw_night", "checked", "note"))
                if t not in seen:
                    seen.add(t)
                    out.append(r)
            new[kind] = out
        ids = db.find_ids(self.cc, {r["id"]: r for r in new["stations"]}, {k: new[k] for k in db.BEARERS if k in new}) if self.known else {}
        if not self.known:
            taken = set()
            ids = {r["id"]: db.new_id(self.cc, taken) for r in new["stations"]}
        for kind, rows in new.items():
            new[kind] = [{k: ids.get(v, v) if k in ("id", "station", "network", "replaced_by") else v for k, v in r.items()} for r in rows]
        own = self.own | {r["src"] for rows in new.values() for r in rows}
        report = db.save(self.cc, new, own, self.seen, part, forget=forget)
        if country:
            db.write_country(self.cc, country)
        print(self.cc, {k: len(v) for k, v in self.rows.items() if v}, "closed:", {k: n for k, (_, n) in report.items() if n})


def source(i, **v):
    """Writes data/_sources/<id>.yaml. What the file already says about the terms stays: a person looked at them."""
    db.refuse_blocked([i])
    order = list(db.schema("source")["properties"])
    path = os.path.join(db.ROOT, "data", "_sources", i + ".yaml")
    was = db.read_flat(path) if os.path.exists(path) else {}
    v = dict(v, id=i, **{k: was[k] for k in ("licence", "terms", "attribution", "obtained", "redistribute") if was.get(k)})
    v.setdefault("redistribute", "yes")
    v.setdefault("obtained", "program")
    v.setdefault("attribution", v.get("publisher"))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for k in order:
            if v.get(k):
                f.write(f"{k}: {v[k]}\n")


def distance_km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


def load_json(*path):
    return json.loads(read_text(*path))
