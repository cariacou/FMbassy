"""Frequency tables of Wikipedia list articles -> plain records, for the countries whose regulator has no open list. One record per
frequency: dict(khz, band, name, heads, cells) where cells maps the lower-case column title to the cleaned text."""
import re

from apac_common import clean, read_text, wikitables

FREQ = re.compile(r"freq|mhz|khz|frek|คลื่น|ความถี่|頻率|频率|频点|频道|波段|frecuencia|التردد|תדר|^fm$|^am$", re.I)
NAME = re.compile(r"^(station|name|radio station|radio name|brand|branding|station name|channel|station / brand|radio stations?|nama|nama stasiun( radio)?|stasiun radio|sebutan( di udara)?|電台.*|(ชื่อ)?สถานี.*|名稱|频率名称|emisora|nombre|radio|broadcast name)$", re.I)
OLD = re.compile(r"decommission|former|defunct|internet|stream|online|closed|low.?power|lpfm|digital|dab|previous|gone|television|satellite|shortwave|不再|已停|tidak aktif", re.I)


def freqs(text, band=None):
    """[(band, kHz)] written in [text]; a bare number is read by its size, or as [band]."""
    out = []
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(\d)[,·](\d)", r"\1.\2", text)
    for m in re.finditer(r"(?<![\d.])(\d{2,4}(?:\.\d{1,3})?)(?![\d.]*\d)", text):
        v = float(m.group(1))
        if 76 <= v <= 108 and band != "am":
            out.append(("fm", round(v * 1000)))
        elif 526 <= v <= 1710 and "." not in m.group(1) and band != "fm":
            out.append(("am", int(v)))
    return list(dict.fromkeys(out))


def records(page, name_col=None, freq_col=None, skip=OLD, band_of=None):
    """[page]: file name in the cache's wp folder, without .txt."""
    for heads, rows in wikitables(read_text("wp", page + ".txt")):
        if not rows or skip and skip.search(heads):
            continue
        while len(rows) > 1 and len({clean(c) for c in rows[0]}) == 1:      # a title row across the table
            rows = rows[1:]
        head = [clean(c).lower().replace(chr(10), " ").strip() for c in rows[0]]
        fi = [i for i, h in enumerate(head) if (re.search(freq_col, h, re.I) if freq_col else FREQ.search(h)) and not re.search("previous|former|broadcasting on|since", h)]
        ni = [i for i, h in enumerate(head) if (re.search(name_col, h, re.I) if name_col else NAME.search(h))]
        if not fi or not ni:
            continue
        for r in rows[1:]:
            cells = [clean(c) for c in r]
            if len(cells) < len(head):
                continue
            name = cells[ni[0]].split(chr(10))[0].strip(" *'\"")
            if not name or cells == head:
                continue
            for i in fi:
                h = head[i]
                band = "am" if re.search(r"khz|\bam\b|中波|調幅|调幅", h) and "fm" not in h else "fm" if re.search(r"mhz|\bfm\b|調頻|调频", h) and "am" not in h.split() else None
                if band_of:
                    band = band_of(heads, h) or band
                for b, khz in freqs(cells[i], band):
                    yield dict(band=b, khz=khz, name=name, heads=heads, cells=dict(zip(head, cells)), raw=dict(zip(head, r)))


def cell(rec, pattern):
    return next((v for k, v in rec["cells"].items() if re.search(pattern, k, re.I)), "")


GENERIC = set("fm am radio the station live online hd stereo music network".split())


def second_source(cc):
    """Returns f(name, khz) -> True when Radio-Browser's listing (names written by many people) or Wikidata carries the name with this frequency."""
    import collections

    from apac_common import load_json, norm
    known = collections.defaultdict(set)

    def words(n):
        return {w for w in re.findall(r"[^\W\d_]{2,}", n.lower()) if w not in GENERIC}
    for r in load_json("rb", cc.upper() + ".json"):
        for m in re.findall(r"(?<![\d.])(\d{2,3}[.,]\d)(?!\d)|(?<![\d.])(\d{3,4}) ?(?:khz|am)\b", r["name"], re.I):
            known[round(float(m[0].replace(",", ".")) * 1000) if m[0] else int(m[1])].add(frozenset(words(r["name"])))
    for r in load_json("wd", cc.upper() + ".json"):
        m = re.fullmatch(r"\+?([\d.]+) (mega|kilo)hertz", r.get("f") or "")
        if m:
            known[round(float(m.group(1)) * (1000 if m.group(2) == "mega" else 1))].add(frozenset(words(r["iLabel"]) | words(r.get("en", ""))))
    return lambda name, khz: any(words(name) and len(words(name) & k) * 2 >= len(words(name)) for k in known.get(khz, ()))


def by_frequency(country):
    """[(kHz, name, text after the name)] of the English Wikipedia's pages per frequency ("98.8 FM"), section [country]."""
    import glob
    import os

    from apac_common import CACHE
    for f in glob.glob(os.path.join(CACHE, "wp", "en_*_FM.txt")):
        m = re.fullmatch(r"en_(\d{2,3})_(\d)_FM\.txt", os.path.basename(f))
        if not m or f.endswith("en_108_0_FM.txt"):      # that page cites FMSCAN
            continue
        khz = int(m.group(1)) * 1000 + int(m.group(2)) * 100
        with open(f, encoding="utf-8") as h:
            text = re.sub(r"<!--.*?-->|<ref[^>]*/>|<ref.*?</ref>", "", h.read(), flags=re.S)
        s = re.search(r"\n=+ *\[*" + country + r"[^=\n]*=+ *\n(.*?)(?=\n=|\Z)", text, re.S)
        for line in s.group(1).split("\n") if s else ():
            if line.startswith("*"):
                t = clean(line.lstrip("*: "))
                m2 = re.match(r"(.+?)\s+(?:in|at|for|serving|\(|–|-|,)\s*(.*)", t)
                yield khz, (m2.group(1) if m2 else t).strip(), (m2.group(2) if m2 else "").strip(" ()")
