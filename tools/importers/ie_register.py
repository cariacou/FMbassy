"""Ireland: Coimisiún na Meán's list of licensed stations and its list of temporary licences, both saved by a person (cnam.ie refuses programs).

<cache>/../byhand/ie/ie_stations.csv has names and a type, no frequencies: a station that has none elsewhere stays in stations.csv with its area
when the type says one. The PDF of temporary services (December 2026) gives place and "proposed" frequency, in lines that
match one to one: confidence 1, because the list says proposed and names applicants, some of which are not a station's name."""
import csv
import os

from euwest_lib import cached, source

SEEN = "2026-12-28"
TERMS = "No terms of reuse found (looked 2026-12-28): the site's disclaimer neither allows nor forbids it"
AREA = {"National": "National", "Regional": "Regional", "Multi-City": "Multi-City"}
# The regulator's spelling -> ours, where they differ by more than capitals.
SAME = {"Community Radio Castlebar": "Castlebar Community Radio", "Dundalk 100 FM": "Dundalk FM", "Limerick's Live 95FM": "Live 95", "Ros FM": "RosFM", "SPIN 103.8": "SPIN 1038",
        "Tipperary Mid-West Radio": "Tipperary Mid West Community Radio", "RTÉ Lyric FM": "RTÉ lyric fm", "Kfm": "KFM"}
# Applicant: place, kHz, county. The programme is only on air on some days of 2026 and 2027.
TEMPORARY = {
    "Bere Island": "Bere Island 100100 CO",
    "Christmas Radio": "Dublin 105200 D|Cork City 87700 CO|Limerick City 105200 LK|Kilkenny City 104300 KK|Wicklow Town 106600 WW|Wexford, Waterford, Kilkenny, Tipperary 103800 -|Galway City 87900 G|"
                       "Part Kildare 88100 KE|Bray 99500 WW|Longford 99800 LD|Cavan 92800 CN|Kerry 105000 KY|Clare 105500 CE|Waterford 105900 WD|Donegal 106200 DL|Sligo 95000 SO|North Cork 87900 CO|"
                       "Portlaoise 87700 LS|Louth 104200 LH|Mayo 106500 MO",
    "City of Cork ETB": "Coláiste Stiofáin, Cork 88700 CO",
    "Cork City Community Radio": "Cork City 100500 CO",
    "Donegal Sounds": "Ardara, Glenties 100800 DL",
    "Finn Valley FM": "Finn Valley 95800 DL",
    "Ireland's Love Radio": "Dublin 105200 D|Cork 87700 CO|Limerick 105500 LK|Galway 87900 G",
    "Lazer Hot Hits": "Dublin 105200 D|Cork 87700 CO|Limerick 105500 LK|Galway 87900 G",
    "Limerick City Community Radio": "Limerick City 92000 LK",
    "Together FM": "Ballyfermot 96000 D",
    "Tralee IT": "Tralee 104300 KY",
}


def build(b):
    src = source("ie-cnam-stations", "Broadcasters: licensed radio stations", "Coimisiún na Meán", "https://www.cnam.ie/general-public/tv-radio-on-demand/broadcasters/", "regulator", SEEN,
                 licence="none-stated", terms=TERMS, obtained="hand")
    tmp = source("ie-cnam-temporary", "Temporary Licences, December 2026", "Coimisiún na Meán", "https://www.cnam.ie/general-public/tv-radio-on-demand/broadcasters/", "regulator", SEEN,
                 licence="none-stated", terms=TERMS, obtained="hand")
    path = os.path.join(os.path.dirname(cached().rstrip("/\\")), "byhand", "ie", "ie_stations.csv")
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        name, kind = r["station_name"].strip(), r["service_type"]
        if name == "RTÉ" or kind == "Digital-only":  # the company; internet and DAB services that closed on DAB
            continue
        key = b.station(SAME.get(name, name), src, 3, SEEN)
        b.keep.add(key)
        if AREA.get(kind):
            b.st[key].setdefault("area", AREA[kind])
    for name, rows in TEMPORARY.items():
        key = b.station(name, tmp, 1, SEEN)
        for r in rows.split("|"):
            place, f, region = r.rsplit(" ", 2)
            b.fm(key, "", int(f), tmp, 1, SEEN, site=place, region="" if region == "-" else "IE-" + region)
