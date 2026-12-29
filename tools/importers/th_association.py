"""Thailand: the list of an association's member stations with a trial broadcasting permission of the regulator, by province (page of 26 March 2022,
leads/world/th/chor.html), and Bangkok's and MCOT's stations whose listing in Radio-Browser carries place and frequency."""
import html
import os
import re

from apac_common import CACHE, Country, db, read_text, source

SEEN = "2026-12-28"
BROWSER = [("Voice of Navy", 88.5, "TH-10"), ("Top Radio", 93.5, "TH-10"), ("Thinking Radio", 96.5, "TH-10"), ("MCOT News Network", 100.5, "TH-10"), ("Smooth 105.5", 105.5, "TH-10"), ("Green Wave", 106.5, "TH-10"), ("สถานีวิทยุกระจายเสียงแห่งประเทศไทย", 92.5, "TH-10"),
           ("MCOT Chumphon", 104.75, "TH-86"), ("MCOT Loei", 100.0, "TH-42"), ("MCOT Buriram", 92.0, "TH-31"), ("Radio Trip", 89.75, "TH-83"), ("VYBE", 103.5, "TH-52")]


def main():
    s = re.sub(r"(?s)<(script|style).*?</\1>", "", read_text("..", "leads", "world", "th", "chor.html"))
    t = re.sub(r"[|\s]*\|[|\s]*", "|", re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", "|", s))))
    t = t[t.index("|01|"):]
    regions = {r["name"]: r["code"] for r in db.read("th", "regions")}
    regions.update({"ศรีษะเกษ": regions["ศรีสะเกษ"], "กาฬสินธ์": regions["กาฬสินธุ์"]})
    c, region, count, odd = Country("th", "th-chorsaard", SEEN), "", 0, []
    parts = t.split("|")
    k = 0
    while k < len(parts):
        p = parts[k].strip()
        k += 1
        if p.startswith("สถานี"):
            while not re.search(r"\d+(\.\d+)? ?MHz", p, re.I) and k < len(parts) and not parts[k].strip().startswith("สถานี") and len(p) < 140:
                p += " " + parts[k].strip()
                k += 1
            m = re.search(r"^(.*?)\s*(?:F\.?M\.?)?\s*(\d{2,3}(?:\.\d{1,3})?)\s*MHz", p, re.I)
            if not m or not 87 <= float(m[2]) <= 108:
                odd.append(p[:80])
                continue
            name = re.sub(r"^สถานีวิทยุ(กระจายเสียง)?\s*", "", m[1]).strip() or m[1]
            khz = round(float(m[2]) * 1000)
            i = c.station((name, khz, region), name, "th" if re.search("[ก-๙]", name) else "en", first=f"fm{khz}")
            c.add("fm", i, freq_khz=str(khz), region=region)
            count += 1
        else:
            if re.fullmatch(r"\d\d", p):       # the next province: never keep the last one for a name not known
                region = ""
            q = re.sub(r"^จังหวัด\s*", "", p).strip()
            if q in regions:
                region = regions[q]
            elif p.startswith("จังหวัด") and q:
                odd.append("? " + p[:60])
    for name, mhz, r in BROWSER:
        i = c.station(("rb", name), name, "th" if re.search("[ก-๙]", name) else "en", first="fm" + str(round(mhz * 1000)), src="radio-browser")
        c.add("fm", i, freq_khz=str(round(mhz * 1000)), region=r, src="radio-browser")
    print(count, "from the association;", len(odd), "not read:", odd[:12])
    source("th-chorsaard", title="รายชื่อสถานีวิทยุกระจายเสียง ระบบเอฟเอ็ม ที่ได้รับอนุญาตเพื่อการทดลองออกอากาศ จากสำนักงาน กสทช. (26 March 2022)", publisher="สมาคมสื่อช่อสะอาด", url=URL, kind="observation", licence="none-stated", attribution="สมาคมสื่อช่อสะอาด",
           terms="No terms of reuse found, only the notice \"สงวนลิขสิทธิ์ © สมาคมสื่อช่อสะอาด\" (2026-12-28). Names, provinces and frequencies as facts.", fetched=SEEN)
    c.save(code="TH", name="Thailand", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=250, am_step_khz=9, fm_level="none", am_level="none", dab_level="none",
           notes="Only the member stations of one association (trial permissions, list of 2022, low power, by province) and a dozen main stations. The regulator's data catalogue and lists refuse programs; Radio Thailand's, MCOT's and the army's networks are missing. RDS is not settled: no source found says which stations send it or with which PI. No regular DAB+ service was found.")


URL = "https://www.chorsaard.or.th/content/52823/"
if __name__ == "__main__":
    main()
