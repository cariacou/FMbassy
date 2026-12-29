"""Hong Kong. The regulator's frequency table for analogue sound broadcasting (hk.pdf, PDF table read with pdfplumber) and its note on fill-ins."""
import csv
import os

from apac_common import CACHE, Country, num, source

SEEN = "2026-12-28"
NAMES = {  # name in the table: name, Latin name, languages, genre, owner
    "雷霆881商業一台": ("雷霆881 商業一台", "CR1", "yue", "affairs", "香港商業廣播"), "叱咜903商業二台": ("叱咤903 商業二台", "CR2 Ultimate 903", "yue", "pop", "香港商業廣播"), "AM864": ("AM 864", "", "en", "pop", "香港商業廣播"),
    "香港電台第一台": ("香港電台第一台", "RTHK Radio 1", "yue", "news", "香港電台"), "香港電台第二台": ("香港電台第二台", "RTHK Radio 2", "yue", "pop", "香港電台"), "香港電台第三台": ("香港電台第三台", "RTHK Radio 3", "en", "varied", "香港電台"),
    "香港電台第四台": ("香港電台第四台", "RTHK Radio 4", "en yue", "classical", "香港電台"), "香港電台第五台": ("香港電台第五台", "RTHK Radio 5", "yue", "culture", "香港電台"), "香港電台普通話台": ("香港電台普通話台", "RTHK Putonghua Channel", "cmn", "varied", "香港電台"),
    "香港電台香港之聲台": ("香港電台香港之聲", "RTHK Voice of Hong Kong", "yue", "varied", "香港電台"), "香港電台大灣區之聲台": ("香港電台大灣區之聲", "RTHK Radio The Greater Bay", "yue cmn", "varied", "香港電台"),
    "新城知訊台": ("新城知訊台", "Metro Info", "yue", "easy", "新城廣播"), "新城財經台": ("新城財經台", "Metro Finance", "yue", "finance", "新城廣播"), "新城采訊台": ("新城采訊台", "Metro Plus", "en", "varied", "新城廣播")}
FILL = [("第一台", 93600, "元朗"), ("第二台", 95600, "元朗"), ("第三台", 97900, "聶高信山"), ("第三台", 93100, "舂坎角"), ("第三台", 107800, "將軍澳"), ("第三台", 107800, "天水圍"), ("第四台", 98200, "元朗"), ("第五台", 92300, "天水圍"),
        ("第五台", 95200, "聶高信山"), ("第五台", 99400, "將軍澳"), ("第五台", 97300, "青山"), ("普通話台", 100900, "聶高信山"), ("普通話台", 100900, "青山"), ("普通話台", 91400, "將軍澳"), ("普通話台", 99400, "天水圍"), ("大灣區之聲台", 94600, "元朗")]


def main():
    import pdfplumber
    table = pdfplumber.open(os.path.join(CACHE, "hk.pdf")).pages[0].extract_tables()[0]
    rows = [[(x or "").replace("\n", "").replace(" ", "") for x in r] for r in table]
    sites = rows[1]
    kw = rows[-1]
    c = Country("hk", "hk-ofca", SEEN, "3")
    for r in rows[2:-1]:
        name, latin, lang, genre, owner = NAMES[r[1]]
        i = c.station(r[1], name, "zh-Hant", latin, genre=genre, languages=lang, owner=owner)
        for k in range(2, len(r)):
            if r[k].startswith("-"):
                continue
            if "." in r[k]:
                c.add("fm", i, freq_khz=str(round(float(r[k]) * 1000)), site=sites[k])
            else:
                c.add("am", i, freq_khz=r[k], kw_day=kw[k], kw_night=kw[k])
    for tail, khz, site in FILL:
        c.add("fm", c.keys["香港電台" + tail], freq_khz=str(khz), site=site)
    erp = {}                                   # the open data table: (band, kHz, licensee) -> ERP, where all sites of one frequency agree
    with open(os.path.join(CACHE, "hk", "am.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["MODULATION"] == "VHF/FM":
                erp.setdefault(round(float(r["FREQ"]) * 1000), set()).add(r["ERP"])
    for r in c.rows["fm"]:
        w = erp.pop(int(r["freq_khz"]), set())
        if len(w) == 1 and w != {""}:
            r["erp_kw"] = num(float(w.pop()) / 1000)
    print("in the open data only:", erp)
    c.add("am", c.keys["香港電台第三台"], freq_khz="1584", kw_day="0.1", kw_night="0.1")
    source("hk-ofca", title="香港模擬聲音廣播服務頻率表 (frequency table of analogue sound broadcasting)", publisher="Office of the Communications Authority", url="https://data.gov.hk/en-data/dataset/hk-ofca-ofca-ofca-dataset-21",
           kind="regulator", licence="LicenseRef-HK-data-gov-hk", attribution="Office of the Communications Authority, Hong Kong SAR Government, data.gov.hk", terms="data.gov.hk terms: free use, commercial or not, with the source named and the Government's ownership acknowledged.", fetched=SEEN)
    c.save(code="HK", name="Hong Kong", rds="yes", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="complete", fm_as_of=SEEN, fm_basis="The regulator's table with its fill-ins, tunnels excepted",
           am_level="complete", am_as_of=SEEN, am_basis="The regulator's table", dab_level="n/a", notes="RDS on air since 1991 (RDS Forum, milestones); no PI list is open. DAB closed in 2017.")


if __name__ == "__main__":
    main()
