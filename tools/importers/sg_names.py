"""Singapore: the frequency each station has in its name, by the stations' own pages (3) and by the regulator's list of stations (2, with Wikipedia's list).

    python tools/importers/sg_names.py        after my_sg_il_wikipedia.py; a second run changes nothing

The media regulator's list of 2017 (IMDA, annex B) names "CAPITAL 95.8FM", "GOLD 905", "938LIVE"; Wikipedia's list of November 2025 gives the same frequencies. All stand on one island: the place is the city."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import source  # noqa: E402

import stationdb as db  # noqa: E402

SEEN = "2026-12-29"
OWN = {"89300": "https://www.moneyfm893.sg/", "91300": "https://www.onefm.sg/", "96300": "https://www.onefm.sg/", "100300": "https://www.ufm1003.sg/"}  # SPH's pages name all four
LIST = {"88900", "89700", "90500", "92000", "92400", "93300", "93800", "94200", "95000", "95800", "96800", "97200", "98700"}

source("sg-sph-stations", "Pages of the radio stations of SPH Media", "SPH Media", "https://www.moneyfm893.sg/", "broadcaster", SEEN)
source("sg-imda-stations", "List of current radio stations (annex B of a press release of 2017)", "Infocomm Media Development Authority", "https://www.imda.gov.sg/-/media/imda/files/about/media-releases/2017/annex-b---list-of-current-radio-stations.pdf", "regulator", SEEN,
       terms="Single facts (names with their frequency); no text taken")
stations, fm = db.read("sg", "stations"), db.read("sg", "fm")
better = {}
for r in fm:
    if r["until"] or r["freq_khz"] not in OWN and r["freq_khz"] not in LIST:
        continue
    own = r["freq_khz"] in OWN
    r.update(conf="3" if own else "2", src="sg-sph-stations" if own else "sg-imda-stations", seen=SEEN, site="Singapore", lat="1.35", lon="103.82", site_kind="town")
    better[r["station"]] = r["conf"], r["src"]
for s in stations:
    if s["id"] in better and s["conf"] == "1":
        s.update(conf=better[s["id"]][0], src=better[s["id"]][1], seen=SEEN)
db.write("sg", "stations", stations)
db.write("sg", "fm", fm)
print(len(better), "of", sum(not r["until"] for r in fm))
