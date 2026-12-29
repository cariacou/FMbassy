"""New Zealand. Stations and transmitters: the regional lists of the English Wikipedia; checked against the frequency pages of the
broadcasters (nz/*.html: NZME's brands and MediaWorks' brands), which make a row conf 3. The regulator's register is not used (its terms
allow personal and in-house use only) and neither are RNZ's pages (closed to crawlers)."""
import collections
import re

from apac_common import Country, coord, norm, read_text, source
from apac_regions import town_region
from apac_wiki import cell, records

SEEN = "2026-12-28"
PAGES = {"Northland": "NTL", "Auckland": "AUK", "Waikato": "WKO", "Bay_of_Plenty": "BOP", "Gisborne": "GIS", "Hawke_s_Bay": "HKB", "Taranaki": "TKI", "Manawatū_Whanganui": "MWT", "Wellington": "WGN",
         "Nelson_and_Tasman": "NSN TAS", "Marlborough": "MBH", "the_West_Coast_Region": "WTC", "Canterbury": "CAN", "Otago": "OTA", "Southland": "STL"}
NZME, MW = "nz-nzme", "nz-mediaworks"
OWN = {"Newstalk ZB": ("zb", NZME), "The Hits": ("hits", NZME), "ZM": ("zm", NZME), "Radio Hauraki": ("hau", NZME), "Coast": ("coast", NZME), "More FM": ("r_more", MW), "The Breeze": ("r_breeze", MW),
       "The Rock": ("r_rock", MW), "The Edge": ("r_edge", MW), "The Sound": ("r_sound", MW), "Mai FM": ("r_mai", MW), "George FM": ("r_george", MW), "Magic": ("r_magic", MW)}
SAME = {"hauraki": "Radio Hauraki", "radiohauraki": "Radio Hauraki", "thecoast": "Coast", "magictalk": "Magic", "magicmusic": "Magic", "newstalkzb": "Newstalk ZB", "rnz": "RNZ National", "radionewzealandnational": "RNZ National", "nationalradio": "RNZ National",
        "radionewzealandconcert": "RNZ Concert", "amnetwork": "RNZ AM Network", "rnzamnetwork": "RNZ AM Network", "rhema": "Rhema", "goldam": "Gold", "goldfm": "Gold", "91zm": "ZM", "956zm": "ZM", "zmfm": "ZM", "radiorhema": "Rhema", "iheartcountry": "iHeartCountry New Zealand", "pmn531pi": "PMN 531", "radio531pi": "PMN 531", "pacificmedianetwork": "PMN 531", "thebreezefm": "The Breeze", "edge": "The Edge", "therockfm": "The Rock"}
GENRE = {"Newstalk ZB": "news", "RNZ National": "news", "RNZ Concert": "classical", "RNZ AM Network": "affairs", "The Hits": "pop", "ZM": "pop", "Radio Hauraki": "rock", "Coast": "oldies", "Gold": "oldies", "More FM": "pop", "The Breeze": "easy",
         "The Rock": "rock", "The Edge": "pop", "The Sound": "rock", "Mai FM": "pop", "George FM": "pop", "Magic": "oldies", "Rhema": "religion", "Life FM": "religion", "Sport Nation": "sport"}


def main():
    towns = collections.defaultdict(dict)
    for name, la, lo, region, pop, other in town_region("NZ"):
        towns[region].setdefault(name, (la, lo))
    own = {}
    for brand, (page, src) in OWN.items():
        t = re.sub(r"<script.*?</script>", "", read_text("nz", page + ".html"), flags=re.S)
        own[brand] = {round(float(x) * 1000) for x in re.findall(r"(?<![\d.])(8[89]\.\d|9\d\.\d|10[0-7]\.\d|1\d\d(?= ?FM))(?!\d)", t)} | {int(x) for x in re.findall(r"\b(\d{3,4}) ?AM\b", t)} \
            | {int(x) * 1000 for x in re.findall(r"\b(8[89]|9\d|10[0-7]) ?FM", t)}
    c = Country("nz", "nz-wikipedia", SEEN, "1")
    rows, count, confirmed = [], collections.Counter(), collections.defaultdict(set)
    barred = {p for p in PAGES if re.search("fmlist|fmscan", read_text("wp", f"en_List_of_radio_stations_in_{p}.txt"), re.I)}
    for page, codes in PAGES.items():
        for r in records("en_List_of_radio_stations_in_" + page):
            if r["band"] == "fm" and not 88700 <= r["khz"] <= 106700 or re.search(r"dead carrier|unlicen|unknown|vacant|off.?air|no longer|silent|not used|unused|^tba|^n/a|^ceased|^defunct|^decommission|licence|^independent|^name$|^more fm – x", r["name"], re.I):
                count["guard band or off air"] += 1      # 88 and 107MHz: unlicensed low power stations
                continue
            name = re.sub(r"\s*[(\[].*", "", r["name"]).strip()
            name = re.sub(r"^AM Network.*|^RNZ AM.*|.*Parliament.*", "RNZ AM Network", name)
            name = re.sub(r"(\s+FM)?\s+\d{2,3}[.-]\d(FM)?$", r"\1", name.split("#")[0])
            name = next((b for b in OWN if b != "Coast" and name.lower().startswith(b.lower() + " ")), name)
            name = SAME.get(norm(name).replace(" ", ""), name)
            place = cell(r, r"transmitter|^location|broadcast area")
            if page in barred:                  # the page cites FMLIST, whose data may not come in: only what the broadcaster's own page has too
                if r["khz"] not in own.get(name, ()):
                    count["left out, page cites FMLIST"] += 1
                    continue
                place = ""
            rows.append((name, r["band"], r["khz"], ["NZ-" + x for x in codes.split()], place, "" if page in barred else cell(r, "^owner")))
    seen = collections.Counter(x[0] for x in rows)
    for name, band, khz, region, place, owner in rows:
        ok = khz in own.get(name, ())
        src, conf = (OWN[name][1], "3") if ok else ("nz-wikipedia", "1")
        i = c.station(norm(name), name, "en" if not re.search("[āēīōūĀĒĪŌŪ]", name) else "mi", genre=GENRE.get(name, ""), owner=owner if seen[name] == 1 or name in OWN else "", src=src, conf=conf)
        if ok:
            confirmed[i].add(src)
        at = next(((r, t) for r in region for t in sorted(towns[r], key=len, reverse=True) if re.search(r"\b" + re.escape(t) + r"\b", place)), None)
        row = dict(freq_khz=str(khz), region=at[0] if at else " ".join(region), conf=conf, src=src)
        if band == "fm":
            la, lo = towns[at[0]][at[1]] if at else ("", "")
            row.update(site=re.sub(r"\s+", " ", place)[:60], **(dict(site_kind="town", lat=coord(la), lon=coord(lo)) if at else {}))
        c.add(band, i, **row)
        count[band + conf] += 1
    for s in c.rows["stations"]:
        if s["id"] in confirmed:
            s["conf"], s["src"] = "3", min(confirmed[s["id"]])
    got = collections.defaultdict(set)
    for x in rows:
        got[x[0]].add(x[2])
    print("pages that cite FMLIST:", sorted(barred))
    print(dict(count), "own pages only:", {b: len(v - got[b]) for b, v in own.items()})
    source("nz-wikipedia", title="Lists of radio stations in the regions of New Zealand", publisher="Wikipedia contributors", url="https://en.wikipedia.org/wiki/List_of_radio_stations_in_New_Zealand", kind="open-data", licence="CC-BY-SA-4.0",
           attribution="Frequencies compared with Wikipedia.", terms="Text CC BY-SA 4.0; only single facts (name, frequency, site).", fetched=SEEN)
    source(NZME, title="Frequency pages of Newstalk ZB, The Hits, ZM, Radio Hauraki and Coast", publisher="NZME Radio", url="https://www.newstalkzb.co.nz/info/newstalk-zbs-frequencies/", kind="broadcaster", licence="none-stated", terms="Used to confirm single frequencies.", fetched=SEEN)
    source(MW, title="Station pages with frequencies on rova", publisher="MediaWorks", url="https://www.rova.nz/radio/more-fm", kind="broadcaster", licence="none-stated", terms="Used to confirm single frequencies.", fetched=SEEN)
    c.save(code="NZ", name="New Zealand", rds="yes", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="major", fm_as_of=SEEN,
           fm_basis="The commercial networks of NZME and MediaWorks everywhere, from their own pages; all stations in Auckland, Wellington, Canterbury and Marlborough only (Wikipedia's lists of the other regions cite FMLIST and are not used), so RNZ and the local stations are missing elsewhere; the low power guard band (88 and 107MHz) left out", am_level="major", am_as_of=SEEN, am_basis="The same lists", dab_level="none",
           notes="Wikipedia (Radio in New Zealand) calls the commercial use of RDS widespread; no open list of PI codes. DAB+ was only ever a trial.")


if __name__ == "__main__":
    main()
