"""Lithuania: the regulator's table of FM frequencies (frequency, place, holder, programme, RDS PI code, power)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, day, khz, norm, rows, source, title, town  # noqa: E402

NAMES = {"LRT KLASIKA": "LRT Klasika", "LRT OPUS": "LRT Opus", "LRT RADIJAS": "LRT Radijas", "BBC WORLD SERVICE": "BBC World Service", "EASY FM": "Easy FM", "JAZZ FM": "Jazz FM", "MANO FM": "Mano FM",
         "RADIO FIESTA": "Radio Fiesta", "RADIO R": "Radio R", "RADIO3": "Radio3", "RELAX FM": "Relax FM", "ROCK FM": "Rock FM", "SAULĖS RADIJAS": "Saulės radijas", "SUPER FM": "Super FM", "Mažeikiai.FM": "Mažeikiai.FM"}
GENRE = {"LRT Klasika": "classical", "LRT Radijas": "news", "Žinių radijas": "news", "Marijos radijas": "religion", "XFM": "religion", "Jazz FM": "jazz", "Easy FM": "jazz", "Rock FM": "rock", "Power Hit Radio": "other-music",
         "M-1 Dance": "other-music", "ZIP FM": "other-music", "Baltupių radijas": "college", "Start FM": "college", "BBC World Service": "news"}
LANGUAGE = {"Radio R": "ru", "Znad Wilii": "pl be", "BBC World Service": "en"}


def main():
    b, missing = Build("lt", "lt"), set()
    src, seen = "lt-rrt-fm", day("lt", "rtv.html")
    source(src, "Radijas ir televizija – FM radijo dažniai", "Lietuvos Respublikos ryšių reguliavimo tarnyba",
           "https://rrt.lt/veiklos-sritys/elektroniniai-rysiai/radijo-spektras/radijas-ir-televizija", "regulator", seen,
           terms="Public table of the regulator; frequency, place, programme, PI code and power taken as facts")
    table = [r for r in rows(cached("lt", "rtv.html")) if len(r) == 9 and r[0][:1].isdigit() and r[3]]
    count = {}
    for r in table:
        count[r[3]] = count.get(r[3], 0) + 1
    for r in table:
        name = NAMES.get(r[3], r[3])
        owner = re.sub(r"^(.*?), (UAB|AB|VšĮ|MB)$", r"\1", r[2])
        if name.startswith("LRT "):
            owner = "Lietuvos nacionalinis radijas ir televizija"
        kw = dict(owner=owner, genre=GENRE.get(name, ""), languages=LANGUAGE.get(name, "lt"), key=norm(name))
        key = (b.network if count[r[3]] >= 5 else b.station)(name, src, 3, seen, **kw)
        base = re.sub(r"\s*\(.*", "", r[1])
        inner = re.search(r"\(([^)]+)\)", r[1])
        at = town("lt", base)
        if not at:
            missing.add(r[1])
        pi = r[4].upper() if re.fullmatch(r"[0-9A-F]{4}", r[4].upper()) else ""
        freq = float(r[0].replace(",", "."))
        if freq < 87.5:
            continue
        power = f"{10 ** (float(r[5].replace(',', '.')) / 10) / 1000:.3g}" if r[5] else ""
        b.fm(key, pi, khz(freq), src, 3, seen, site=r[1], erp_kw=power if "e" not in power else "", **at)
    b.write(dict(code="LT", name="Lithuania", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="complete", fm_as_of=seen,
                 fm_basis="The regulator's table of all FM frequencies with programme and PI code", am_level="none", dab_level="none", notes="Sites are town centres (GeoNames)."))
    print("no coordinates:", sorted(missing))


if __name__ == "__main__":
    main()
