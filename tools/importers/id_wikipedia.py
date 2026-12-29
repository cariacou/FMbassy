"""Indonesia. The Indonesian Wikipedia's lists of radio stations per province and of RRI's transmitters. conf 2 where Radio-Browser or
Wikidata has the same name with the same frequency. A short RDS name in the lists' "RDS ID" column becomes the PS."""
import collections
import glob
import os
import re

from apac_common import CACHE, Country, clean, coord, norm, read_text, source, wikitables
from apac_regions import load, town_region
from apac_wiki import cell, records, second_source

SEEN = "2026-12-28"
CODES = {norm(v[0]): k for k, v in load("ID").items()} | {norm(v[1]): k for k, v in load("ID").items() if v[1]}
CODES |= {norm("Daerah Istimewa Yogyakarta"): "ID-YO", "jakarta": "ID-JK", norm("DKI Jakarta"): "ID-JK", "bangkabelitung": "ID-BB", norm("Kepulauan Bangka Belitung"): "ID-BB", norm("Kepulauan Riau"): "ID-KR"}
GONE = re.compile(r"off.?air|tidak aktif|berhenti|tutup|mati|nonaktif|dihentikan|frekuensi kosong|kosong", re.I)


def main():
    towns = {}
    for name, la, lo, region, pop, other in sorted(town_region("ID"), key=lambda x: x[4]):
        for n in [name] + other:
            towns[region, norm(n)] = (name, la, lo)
    two = second_source("ID")
    c = Country("id", "id-wikipedia", SEEN, "1")
    count, seen = collections.Counter(), set()

    def add(i, band, khz, region, town, conf, **more):
        if (i, khz) in seen:
            return
        seen.add((i, khz))
        t = towns.get((region, norm(re.sub(r"^(Kota|Kabupaten|Kab\.?)\s+|\s*\(.*|,.*", "", town)))) if town else None
        c.add(band, i, freq_khz=str(khz), region=region, conf=conf, **(dict(site=t[0], site_kind="town", lat=coord(t[1]), lon=coord(t[2])) if t else {}), **more)
        count[band + conf] += 1

    # RRI
    rri = c.station("rri3", "RRI Pro 3", "id", genre="news", languages="id", owner="LPP Radio Republik Indonesia")
    done = set()
    for heads, rows in wikitables(read_text("wp", "id_Daftar_stasiun_radio_RRI.txt")):
        if len(rows) < 3 or clean(rows[0][0]) != "Provinsi":
            continue
        top, sub = [clean(x) for x in rows[0]], [clean(x) for x in rows[1]]
        for r in rows[2:]:
            v = [clean(x) for x in r]
            region = CODES.get(norm(v[0]))
            if not region:
                count["RRI province? " + v[0]] += 1
                continue
            city = re.sub(r"\s*\(.*", "", v[1])
            for k in range(3, len(v)):
                m = re.fullmatch(r"(\d{2,4}(?:[.,]\d+)?)", v[k])
                if not m or not sub[k].startswith(("AM", "FM")):
                    continue
                band = sub[k][:2].lower()
                khz = round(float(m.group(1).replace(",", ".")) * (1000 if band == "fm" else 1))
                if not (87500 <= khz <= 108000 if band == "fm" else 526 <= khz <= 1710) or band == "am" and khz == 999 and region != "ID-JK":
                    continue
                pro = top[k]
                name = f"RRI {pro} {re.sub('^RRI (SP )?', '', v[2])}"
                i = rri if pro == "Pro 3" else c.station("r" + name, name, "id", genre={"Pro 1": "varied", "Pro 2": "pop", "Pro 4": "culture"}.get(pro, ""), languages="id", owner="LPP Radio Republik Indonesia")
                add(i, band, khz, region, city, "1")
                done.add((region, khz))
    for f in sorted(glob.glob(os.path.join(CACHE, "wp", "id_Daftar_stasiun_radio_di_*.txt"))):
        page = os.path.basename(f)[:-4]
        if re.search("fmlist|fmscan", read_text("wp", page + ".txt"), re.I):      # its data may not come in
            print("page cites FMLIST, left out:", page)
            continue
        prov = page[len("id_Daftar_stasiun_radio_di_"):].replace("_", " ")
        region = CODES.get(norm(prov)) or ("ID-KI" if "Nusantara" in prov and "Ibu" in prov and "ID-KI" in c.regions else None)
        if not region:
            print("province?", prov)
            continue
        for r in records(page, name_col=r"^(nama( stasiun| radio)*|stasiun|nama radio / slogan)$", skip=re.compile(r"tidak aktif|bekas|internet|daring|streaming|berhenti|mantan|digital|televisi|dab|tutup|off|luar negeri", re.I)):   # Luar Negeri: what is heard from Singapore and Malaysia
            text = " ".join(r["cells"].values())
            if GONE.search(text) or r["name"].lower().startswith(("eks ", "ex ")) or not (87500 <= r["khz"] <= 108000 or 526 <= r["khz"] <= 1710):
                continue
            name = re.sub(r"\s*[\d]{2,3}[.,]\d+\s*(FM|MHz)?|\s*\(.*", "", r["name"]).strip(" -–") or r["name"]
            if re.match("RRI|Radio Republik", name) and (region, r["khz"]) in done or len(name) < 2:
                continue
            origin = cell(r, r"^asal|^daerah|kota|wilayah") or r["heads"].split(" / ")[-1]
            if not towns.get((region, norm(re.sub(r"^(Kota|Kabupaten|Kab\.?)\s+", "", origin)))):
                origin = next((x for x in r["heads"].split(" / ") if towns.get((region, norm(re.sub(r"^(Kota|Kabupaten)\s+", "", x))))), origin)
            conf = "2" if two(name, r["khz"]) else "1"
            sign = re.sub(r"\W", "", cell(r, r"tanda panggi|call ?sign"))
            ps = cell(r, "^rds").strip()
            owner = cell(r, r"perusahaan|badan usaha|lisensi")
            i = c.station(f"{region}{norm(name)}{r['khz']}", name[:80], "id", first=f"{r['band']}{r['khz']}", owner=owner[:120] if len(owner) > 3 else "", conf=conf)
            add(i, r["band"], r["khz"], region, origin, conf, callsign=sign if re.fullmatch(r"P[A-Z0-9]{4,7}", sign) else "", **({"ps": ps} if r["band"] == "fm" and re.fullmatch(r"(?=.*[A-Za-z]{2})[\x20-\x7e]{2,8}", ps) else {}))
    print(dict(count))
    source("id-wikipedia", title="Daftar stasiun radio di … (38 provinces), Daftar stasiun radio RRI", publisher="Wikipedia contributors", url="https://id.wikipedia.org/wiki/Daftar_stasiun_radio_di_Indonesia", kind="open-data", licence="CC-BY-SA-4.0",
           attribution="Frequencies compared with Wikipedia.", terms="Text CC BY-SA 4.0; only single facts. conf 2 where Radio-Browser (public domain) or Wikidata (CC0) has the same name with the same frequency.", fetched=SEEN)
    c.save(code="ID", name="Indonesia", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="major", fm_as_of=SEEN, fm_basis="Wikipedia's lists of every province but East Java (that page cites FMLIST and is not used) and RRI's table of transmitters; no open regulator list",
           am_level="major", am_as_of=SEEN, am_basis="The same lists; many AM stations may be off the air", dab_level="none", notes="RDS is in use: the lists give the RDS name of some 200 stations. No list of PI codes. DAB+ of RRI in a few cities, without open service ids.")


if __name__ == "__main__":
    main()
