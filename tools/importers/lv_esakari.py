"""Latvia: the list of FM broadcasting stations of the state company that issues the radio permits (frequency, place, programme, licence holder)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, day, khz, norm, rows, source, title, town  # noqa: E402

NAMES = {"AUTORADIO LATVIJA": "Autoradio Latvija", "EHR Latviešu Hiti Sigulda": "EHR Latviešu Hiti", "EHR Superhits": "EHR SuperHits", "Eiropas Hītu Radio": "European Hit Radio", "RADIO SKONTO": "Radio Skonto",
         "RADIO SKONTO PLUS": "Radio Skonto Plus", "TOP RADIO": "TOP Radio", "TOP RADIO VIDZEME": "TOP Radio Vidzeme", "LOUNGE FM": "Lounge FM", "RADIO ROKS": "Radio Roks", "RADIO RĒZEKNE": "Radio Rēzekne",
         "RETRO FM LATVIJA": "Retro FM Latvija", "STAR FM": "Star FM", "Radio SWH GOLD": "Radio SWH Gold", "Radio SWH SPIN": "Radio SWH Spin", "Latvijas Radio 6": "Latvijas Radio 6 – Radio Naba"}
GENRE = {"Latvijas Radio 1": "news", "Latvijas Radio 2": "folk", "Latvijas Radio 3 - Klasika": "classical", "Latvijas Radio 5": "top-40", "Latvijas Radio 6 – Radio Naba": "college", "Radio SWH Rock": "rock",
         "European Hit Radio": "top-40", "Latvijas Kristīgais Radio": "religion", "Radio Marija Latvija": "religion", "Lounge FM": "easy", "BBC World Service": "news", "Relax FM Latvija": "easy", "Radio Roks": "rock"}
RUSSIAN = {"Autoradio Latvija", "EHR Plus", "Radio Skonto Plus", "Retro FM Latvija", "TOP Radio", "TOP Radio Vidzeme", "Radio SWH Plus", "Radio Roks", "Radio Melodija", "Radio Mix FM", "Radio Rēzekne", "Alise Plus"}


def main():
    b, missing = Build("lv", "lv"), set()
    src, seen = "lv-esakari-fm", day("lv", "fm.html")
    source(src, "FM apraides staciju saraksts", "SIA Elektroniskie sakari", "https://www.esakari.lv/lv/fm-apraides-staciju-saraksts", "regulator", seen,
           terms="Public list of the permits; frequency, place, programme and holder taken as facts")
    table, planned = [], False
    for r in rows(cached("lv", "fm.html")):
        if r[0].startswith("Nr"):
            planned = bool(table)  # The second table: permits of stations still to be built.
        elif len(r) == 6 and not planned:
            table.append(r)
    count = {}
    for r in table:
        count[NAMES.get(r[3], r[3])] = count.get(NAMES.get(r[3], r[3]), 0) + 1
    for r in table:
        name = NAMES.get(r[3], r[3])
        owner = re.sub(r"^(SIA|AS|SIA SIA|BO)\s+|\b(SIA|Akciju sabiedrība|Sabiedrība ar ierobežotu atbildību|Valsts sabiedrība ar ierobežotu atbildību)\b|\"", "", r[5]).strip()
        kw = dict(owner=re.sub(r"\s+", " ", title(owner, ("SWH", "LV", "EHR", "TEV", "QBS", "RNR", "RNI", "MG", "AS"))), genre=GENRE.get(name, ""), languages="en" if "BBC" in name else "ru" if name in RUSSIAN else "lv", key=norm(name))
        key = (b.network if count[name] >= 5 else b.station)(name, src, 3, seen, **kw)
        at = town("lv", r[2]) or town("lv", r[2].split(" ")[0])
        if not at:
            missing.add(r[2])
        b.fm(key, "", khz(r[1]), src, 3, seen, site=title(r[2]), **at)
    b.write(dict(code="LV", name="Latvia", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="complete", fm_as_of=seen,
                 fm_basis="The permit office's list of all FM stations; no PI codes", am_level="none", dab_level="none", notes="No PI code is published. Sites are town centres (GeoNames)."))
    print("no coordinates:", sorted(missing))


if __name__ == "__main__":
    main()
