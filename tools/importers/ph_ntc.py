"""Philippines. The regulator's lists of FM and AM stations of October 2026 (byhand/ph/*.pdf): region, company, frequency, town, province; the table's
own cells are read, so a company cannot slip to the next line. They name neither station nor call sign. Call signs: the regulator's office
of Region 7 (ph/r7.html), Wikidata (ph/wd.json: same frequency, same place, and the same owner where it states one), the per-frequency
pages of the English Wikipedia (same frequency and town). Names on air: the Metro Manila list there, Radio-Browser (frequency and town in the name)."""
import collections
import html
import os
import re
import unicodedata

from apac_common import CACHE, Country, coord, load_json, read_text, source, wikitables, clean
from apac_regions import load, town_region
from apac_wiki import by_frequency

SEEN = "2026-12-28"
FIX = {"ausan del sur": "agusan del sur", "compostela valley": "davao de oro", "dinagat island": "dinagat islands", "dsurigao del sur": "surigao del sur", "sueigao del sur": "surigao del sur", "iloos sur": "ilocos sur",
       "north cotabato": "cotabato", "north cotbato": "cotabato", "mt. province": "mountain province", "tawi tawi": "tawi-tawi"}
STOP = set("inc corp corporation company broadcasting network system service services radio of the phils philippines philippine incorporated co and media mass bctg foundation for group networks communications city".split())
RB = {}      # names seen in Radio-Browser that must not be used: old brands of a licence that has changed hands
OLD = re.compile(r"\bMOR\b|HD\d|My Only Radio", re.I)


def plain(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"[-,/.()]", " ", "".join(x for x in t if not unicodedata.combining(x))))


def words(t):
    return {w for w in plain(t).split() if w not in STOP and len(w) > 2}


def rows():
    """[(band, page, region, company, kHz or None, town, province)], every data row of the two lists."""
    import pdfplumber
    out = []
    for band in ("fm", "am"):
        for page in pdfplumber.open(os.path.join(os.path.dirname(CACHE), "byhand", "ph", band.upper() + "_102026.pdf")).pages:
            for table in page.extract_tables():
                for r in table:
                    v = [re.sub(r"\s+", " ", x or "").strip() for x in r][:5]
                    if len(v) < 5 or not v[1] or not v[3] or v[0] == "REGION":
                        continue
                    khz = round(float(v[2]) * (1000 if band == "fm" else 1)) if re.fullmatch(r"\d+(\.\d+)?", v[2]) else None
                    out.append((band, page.page_number, v[0], v[1], khz, v[3], v[4]))
    return out


def region7():
    out = []
    for tr in re.findall(r"(?s)<tr.*?</tr>", read_text("ph", "r7.html")):
        v = [re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", x))).strip() for x in re.findall(r"(?s)<t[dh].*?</t[dh]>", tr)]
        m = next((re.match(r"([\d.]+)\s*([km])hz", x, re.I) for x in v if re.match(r"[\d.]+\s*[km]hz", x, re.I)), None)
        call = next((x[:4].upper() for x in v if re.match(r"D[WXYZ][A-Z]{2}\b", x, re.I)), "")
        if m and call:
            out.append((round(float(m.group(1)) * (1000 if m.group(2).lower() == "m" else 1)), call, " ".join(v)))
    return out


def wikidata():
    items = collections.defaultdict(lambda: collections.defaultdict(set))
    for x in load_json("ph", "wd.json"):
        for k, v in x.items():
            items[x["i"]["value"]][k].add(v["value"])
    out = []
    for q, x in items.items():
        calls = {c[:4].upper() for c in x["cs"] | x["iLabel"] if re.match(r"D[WXYZ][A-Z]{2}\b", c)}
        text = " ".join(x["f"]) + " " + " ".join(x["alt"])
        freqs = {round(float(f) * (1000 if float(f) < 110 else 1)) for f in re.findall(r"(?<![\d.])(\d{2,3}\.\d|\d{3,4})(?![\d.])", text) if 87 < float(f) < 110 or 530 <= float(f) <= 1705}
        if len(calls) == 1:
            out.append((q.rsplit("/", 1)[-1], calls.pop(), freqs, " ".join(x["locLabel"]), " ".join(x["ownLabel"])))
    return out


def main():
    code = {plain(v[0]): k for k, v in load("PH").items()}
    towns = collections.defaultdict(dict)
    for t, la, lo, r, _, other in town_region("PH"):
        for n in {t, re.sub(r" City$|^City of ", "", t)}:
            towns[r].setdefault(plain(n), (la, lo))
    c, count = Country("ph", "ph-ntc", SEEN, "3"), collections.Counter()
    seven, wd, wiki = region7(), wikidata(), collections.defaultdict(set)
    for khz, name, place in by_frequency("Philippines"):
        m = re.match(r"D[WXYZ][A-Z]{2}\b", name)
        if m and not re.search("inactive|defunct|off.air|non-renewal", place):
            wiki[khz].add((m.group(), plain(place)))
    manila = []
    for _, table in wikitables(read_text("wp", "en_List_of_radio_stations_in_Metro_Manila.txt")):
        head = [clean(x).lower() for x in table[0]]
        if "branding" in " ".join(head):
            b, o = next(i for i, x in enumerate(head) if "branding" in x), next(i for i, x in enumerate(head) if "owner" in x)
            for r in table[1:]:
                m = re.match(r"\D*(\d+(?:\.\d+)?)", clean(r[0]))
                if m and len(r) > o:
                    f = float(m.group(1))
                    manila.append((round(f * 1000) if f < 200 else round(f), re.sub(r"\s+", " ", clean(r[b])).strip(), clean(r[o])))
    browser = collections.defaultdict(list)
    for r in load_json("rb", "PH.json"):
        for m in re.findall(r"(?<!\d)(\d{2,3}\.\d)(?!\d)", r["name"]):
            if r["lastcheckok"] and not OLD.search(r["name"]):
                browser[round(float(m) * 1000)].append((re.sub(r"\s+", " ", r["name"]).strip(), plain(r["name"] + " " + r["state"]), r["stationuuid"], r["homepage"]))
    seen, listed, named = set(), rows(), []
    for band, page, reg, company, khz, town, province in listed:
        count[band + " rows"] += 1
        if khz is None:
            print("no frequency on page", page, company, town)
            count["no frequency"] += 1
            continue
        if (band, khz, company, town, province) in seen:
            count["same row twice"] += 1
            continue
        seen.add((band, khz, company, town, province))
        if band == "fm" and (khz % 100 or not 87500 <= khz <= 108000) or band == "am" and not 520 <= khz <= 1710:
            print("off the raster", khz, company, town)
            count["off the raster"] += 1
            continue
        p = plain(province)
        p = plain(FIX.get(province.lower(), province))
        code_ = {"maguindanao": "PH-MGN PH-MGS", "kalinga apayao": "PH-KAL PH-APA", "metro manila": "PH-00"}.get(p) or code.get(p)
        if not code_:
            print("province?", province)
        t = plain(re.sub(r"\bCity( of)?\b", "", town.split(",")[-1] if "," in town and plain(town.split(",")[-1]) != p else town.split(",")[0])).strip()
        at = next((towns[r][t] for r in (code_ or "").split() if t in towns[r]), None)
        region = " ".join(dict.fromkeys((["PH-00"] if reg == "NCR" else []) + (code_ or "").split()))
        own, place = words(company), {t, p} - {""}
        near = lambda text: any(re.search(rf"\b{re.escape(x)}\b", text) for x in ({t} if t else place))
        call, name, nsrc, cs, link = "", "", "", "", None
        r7 = {x[1] for x in seven if x[0] == khz and reg in ("7", "NIR") and (own & words(x[2]) or near(plain(x[2])))}
        q = [x for x in wd if khz in x[2] and (near(plain(x[3])) or reg == "NCR" and re.search("manila|quezon|makati|pasig|mandaluyong", plain(x[3]))) and (not words(x[4]) or words(x[4]) & own)]
        w = {x[0] for x in wiki[khz] if band == "fm" and (near(x[1]) or reg == "NCR" and "manila" in x[1])}
        if len(r7) == 1:
            call, cs = r7.pop(), "ph-ntc7"
        elif len({x[1] for x in q}) == 1:
            call, cs = q[0][1], "ph-wikidata"
        elif len(w) == 1:
            call, cs = w.pop(), "ph-wikipedia"
        if reg == "NCR":
            m = [x for x in manila if x[0] == khz and x[1] and words(x[2]) & own]
            if len(m) == 1:
                name, nsrc = m[0][1], "ph-wikipedia"
        if not name and band == "fm":
            b = [x for x in browser[khz] if near(x[1]) or reg == "NCR" and re.search("manila|capital", x[1])]
            if b and len({x[0].lower() for x in b}) == 1:
                name, nsrc, link = b[0][0], "ph-radio-browser", b[0]
                named.append((khz, company, town, name))
        more = dict(owner=company)
        if name:
            i = c.station((band, khz, company, town), name[:80], "en", first=band + str(khz), src=nsrc, conf="2" if nsrc == "ph-wikipedia" else "1", **more)
            count["named"] += 1
        elif call:
            i = c.station((band, khz, company, town), call, "zxx", first=band + str(khz), src=cs, conf="3" if cs == "ph-ntc7" else "2" if cs == "ph-wikidata" and words(q[0][4]) else "1", **more)
            count["call sign from " + cs] += 1
        else:
            i = c.station((band, khz, company, town), company, "en", first=band + str(khz), kind="relay", conf="1", **more)  # the holder is not the name on air
            count["company only"] += 1
        if link:
            c.link(i, "radio_browser", link[2], src="ph-radio-browser")
        c.add(band, i, freq_khz=str(khz), callsign=call if cs in ("ph-ntc7", "ph-wikidata") else "", region=region, site=town, **(dict(site_kind="town", lat=coord(at[0]), lon=coord(at[1])) if at else {}))
        count[band] += 1
        count["with town co-ordinates"] += bool(at)
    print(dict(count))
    print(*named, sep="\n")
    source("ph-ntc", obtained="hand", title="FM radio stations, AM radio stations, as of October 2026", publisher="National Telecommunications Commission, Philippines", url="https://ntc.gov.ph/wp-content/uploads/2026/BSD/FM_102026.pdf", kind="regulator", licence="none-stated",
           attribution="National Telecommunications Commission (AM list: AM_102026.pdf beside it)", terms="Saved by hand; no licence in the files. Facts only. Call signs on its rows come from ph-ntc7 or ph-wikidata.", fetched=SEEN)
    source("ph-ntc7", title="Radio and TV broadcast stations, Region 7", publisher="National Telecommunications Commission, Region 7", url="https://region7.ntc.gov.ph/elementor-2962/regional-profile/radio-and-tv-broadcast-station/", kind="regulator", licence="none-stated",
           terms="No licence seen; call signs only.", fetched=SEEN)
    source("ph-wikidata", title="Radio stations of the Philippines", publisher="Wikidata contributors", url="https://www.wikidata.org/", kind="open-data", licence="CC0-1.0", terms="CC0.", fetched=SEEN)
    source("ph-radio-browser", title="Radio-Browser, stations of the Philippines", publisher="Radio-Browser community", url="https://www.radio-browser.info/", kind="open-data", licence="LicenseRef-public-domain", terms="Public domain as its site says. Only names that hold the frequency and the town of a licence.", fetched=SEEN)
    source("ph-wikipedia", title="Pages per FM frequency; List of radio stations in Metro Manila", publisher="Wikipedia contributors", url="https://en.wikipedia.org/wiki/List_of_radio_stations_in_Metro_Manila", kind="open-data", licence="CC-BY-SA-4.0", attribution="Call signs and station names from Wikipedia.",
           terms="Text CC BY-SA 4.0; only the call sign or name of a frequency in a town that the regulator lists.", fetched=SEEN)
    c.save(code="PH", name="Philippines", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="complete", fm_as_of="2026-10-31", fm_basis="Every row of the regulator's FM list of October 2026; places are towns, not transmitters; many stations have no known name",
           am_level="complete", am_as_of="2026-10-31", am_basis="Every row of the regulator's AM list of October 2026", dab_level="n/a", notes="RDS is sent by some stations (Wikipedia's Metro Manila list has a column for the RDS name); no source gives a PI.")


if __name__ == "__main__":
    main()
