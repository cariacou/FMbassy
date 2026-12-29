"""Malaysia, Singapore, Israel: Wikipedia's list articles (none of the three cites a frequency club's list), Israel's regional stations checked
against the Second Authority's page (il/r2.html). RTM, MCMC, IMDA and Kan have no list a program may read."""
import re
import sys

from apac_common import Country, clean, read_text, source, wikitables

SEEN = "2026-12-28"
PLACES = {"Kuala Lumpur": "14", "Selangor": "10", "Johor Bahru": "01", "Northern Johor": "01", "Eastern Johor": "01", "Kedah, Perlis": "02", "Baling": "02", "Langkawi": "02", "Bandar Baharu": "02", "Sik": "02", "Kota Bharu": "03", "Central Kelantan": "03", "Chiku": "03",
          "Gua Musang": "03", "Jeli": "03", "Eastern Kelantan": "03", "Central & South Penang": "07", "North Penang": "07", "Eastern Pahang": "06", "Western & Central Pahang": "06", "Maran": "06", "Cameron Highlands": "06", "Raub": "06", "Ipoh": "08", "Northern Perak": "08",
          "Tapah": "08", "Lenggong": "08", "Gerik": "08", "Tanjung Malim": "08", "Kuala Terengganu": "11", "Southern Terengganu": "11", "Kemaman": "11", "Northern Terengganu": "11", "Hulu Besut": "11", "Kuantan": "06", "Kuching": "13", "Sibu": "13", "Miri": "13",
          "Bintulu": "13", "Limbang": "13", "Kota Kinabalu": "12", "Seremban": "05"}
SINGLE = {"Langkawi FM": "02", "Melaka FM": "04", "Perlis FM": "09", "VOKFM Sabah": "12", "Sandakan FM": "12", "Tawau FM": "12", "Labuan FM": "15", "Keningau FM": "12", "Sibu FM": "13", "Miri FM": "13", "Bintulu FM": "13", "Sri Aman FM": "13", "Limbang FM": "13"}
LANGS = {"Malay": "ms", "English": "en", "Mandarin": "zh", "Cantonese": "yue", "Tamil": "ta", "Chinese": "zh", "Arabic": "ar", "Iban": "iba"}
IL_AREA = {"North and Upper Galilee": "IL-Z", "Tsfat area": "IL-Z", "Haifa area": "IL-HA", "Beit She'an area": "IL-Z", "Northern Jordan Valley": "IL-Z", "Netanya": "IL-M", "Central Israel": "IL-M", "Judea and Samaria Area": "", "Jerusalem and its region": "IL-JM",
           "Jerusalem and its area": "IL-JM", "Be'er Sheva area": "IL-D", "Central Negev": "IL-D", "Northern Arava": "IL-D", "Southern Arava": "IL-D", "Eilat": "IL-D"}


# the Second Authority's page of regional radio (seen 2026-12-28): name, name in Latin letters, region, licence area, MHz
RASHUT2 = [
    ("רדיו א-שמס", "Ashams", "IL-Z", "נצרת והצפון", "101"), ("רדיו א-שמס", "Ashams", "", "המשולש ומישור החוף", "98.1"), ("רדיו חיפה", "Radio Haifa", "IL-HA", "חיפה והקריות", "107.5"), ("חם אש", "HamEsh", "IL-HA", "הכרמל והמפרץ", "99.5"),
    ("רדיו נאס", "Radio Al-Nas", "IL-Z", "צפון", "103.3 107.8"), ("רדיו קול רגע", "Kol Rega", "IL-Z", "נצרת", "96"), ("רדיו קול רגע", "Kol Rega", "IL-Z", "טבריה ועמק הירדן", "91.5"), ("רדיו לוצ'שייה", "Muzyka 106.4 FM", "IL-Z", "עמקים", "106.4"),
    ("רדיו צפון", "Radio Tzafon", "IL-Z", "גליל עליון, אצבע הגליל, רמת הגולן", "104.5"), ('רדיו "התחנה"', "Radio Hatahana", "IL-Z", "צפון", "101.5"), ("רדיו 90", "Radio 90FM", "IL-M", "עמק חפר", "90 94.7"), ("רדיוס", "Radios 100FM", "IL-M", "השרון", "100 96.3"),
    ("אקו 99", "eco99fm", "IL-M", "השרון", "99"), ("103 רדיו ללא הפסקה", "103fm", "IL-TA", "גוש דן", "103 90.2"), ("רדיו תל אביב", "Radio Tel Aviv", "IL-TA", "גוש דן", "102 99.6"), ("רדיו קול חי", "Kol Chai", "IL-M", "המרכז", "93 92.8"),
    ("קול חי מיוזיק", "Kol Chai Music", "IL-M", "המרכז", "102.5"), ("רדיו לב המדינה", "Radio Lev HaMedina", "IL-M", "שפלת יהודה", "91 93.3"), ('רדיו "פרוויה"', "Pervoye Radio", "IL-M", "שפלת יהודה", "89.1"), ("רדיו קול ברמה", "Kol BaRama", "", "אזור התיכון", "92.1 105.7 104.3"),
    ("קול פליי", "Kol Play", "", "אזור התיכון", "107.6"), ("רדיו ירושלים", "Radio Jerusalem", "IL-JM", "ירושלים רבתי", "101 89.5"), ("גלי ישראל", "Galei Yisrael", "", "יהודה ושומרון", "94 89.3 106.5"), ("רדיו דרום", "Radio Darom", "IL-D", "נגב", "97 95.8 101.5"),
    ("רדיו קול הים האדום", "Radio Eilat", "IL-D", "אילת וחבל אילות", "102 101.1"),
]


def langs(text):
    return " ".join(dict.fromkeys(v for k, v in LANGS.items() if k in text))


def wiki(cc, title, langs_="en"):
    source(cc + "-wikipedia", title=title, publisher="Wikipedia contributors", url="https://en.wikipedia.org/wiki/" + title.replace(" ", "_"), kind="open-data", licence="CC-BY-SA-4.0", attribution=f"Wikipedia, {title}",
           terms="Text of the article: CC BY-SA 4.0. Station names, frequencies, owners and areas are taken as facts.", fetched=SEEN)


def malaysia():
    c = Country("my", "my-wikipedia", SEEN)
    text = read_text("wp", "en_List_of_radio_stations_in_Malaysia.txt")
    left = set()
    for heads, rows in wikitables(text[:text.index("==International radio stations")]):
        head = [clean(x).split("\n")[0].strip() for x in rows[0]]
        if "Station" not in head or not any(h.startswith("Frequency") for h in head) or "Country of origin" in head or "Internet" in heads:
            continue
        at = {k: next((i for i, h in enumerate(head) if h.startswith(k)), None) for k in ("Station", "Frequency", "Operator", "Language", "Coverage", "Area")}
        for r in rows[1:]:
            cells = [clean(x) for x in r]
            get = lambda k: cells[at[k]] if at[k] is not None and at[k] < len(cells) else ""
            name = get("Station").split("\n")[0].strip()
            text_ = re.sub(r"\s+", " ", get("Frequency").replace("\xa0", " "))
            found, wait = [], []
            for m in re.finditer(r"(\d{2,3}\.\d)|\(([^)]*)\)", text_):
                if m[1]:
                    wait.append(m[1])
                else:
                    k = next((v for p, v in PLACES.items() if m[2].startswith(p)), None)
                    left.update([m[2]] if k is None else [])
                    found += [(f, k) for f in wait]
                    wait = []
            klang = "Coverage" in " ".join(head)
            found += [(f, "14" if klang else SINGLE.get(name)) for f in wait]
            if not name or not found:
                continue
            i = c.station(name, name, "ms" if re.search("Malay", get("Language")) else "en", first=f"fm{round(float(found[0][0]) * 1000)}", owner=get("Operator").split("\n")[0].split("(")[0].strip(), languages=langs(get("Language")))
            for f, k in found:
                left.update([name] if not k else [])
                c.add("fm", i, freq_khz=str(round(float(f) * 1000)), region="MY-" + k if k else "")
    print("no state:", left)
    wiki("my", "List of radio stations in Malaysia")
    c.save(code="MY", name="Malaysia", rds="yes", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="major", fm_as_of=SEEN,
           fm_basis="Wikipedia's list; the Klang Valley in full, RTM's state stations and the networks of the east coast and Sarawak; the national networks' frequencies outside the Klang Valley are missing", am_level="n/a", dab_level="none",
           notes="RDS: the list marks nearly every Klang Valley station as sending it; no source gives a PI. The last medium wave station closed in 2015. RTM's and the regulator's sites give no list a program may read. No regular DAB+ service was found.")


def singapore():
    c = Country("sg", "sg-wikipedia", SEEN)
    text = read_text("wp", "en_List_of_radio_stations_in_Singapore.txt")
    owner = "Mediacorp"
    for heads, rows in wikitables(text[:text.index("==Internet stations==")]):
        for r in rows[1:]:
            cells = [clean(x).replace("\xa0", " ") for x in r]
            m = re.match(r"(\d+\.\d) MHz", cells[0])
            if not m:
                continue
            owner = "SPH Media" if "SPH" in heads else owner
            name = re.sub(r"\s*\(Partnered\)", "", cells[1].split("\n")[0]).strip()
            i = c.station(name, name, "en", first="fm" + str(round(float(m[1]) * 1000)), owner="" if name.startswith("BBC") else owner, languages=langs(cells[2]))
            c.add("fm", i, freq_khz=str(round(float(m[1]) * 1000)))
    wiki("sg", "List of radio stations in Singapore")
    c.save(code="SG", name="Singapore", rds="yes", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, fm_level="complete", fm_as_of="2025-11-01", fm_basis="Wikipedia's list of the 17 FM services of the two licensed broadcasters, November 2025", am_level="n/a", dab_level="n/a",
           notes="One area, no regions. RDS is reported for most stations by one weak source; no source gives a PI. Mediacorp's DAB ended on 1 December 2011.")


def israel():
    c = Country("il", "il-wikipedia", SEEN)
    done = set()
    for name, latin, region, area, mhz in RASHUT2:
        i = c.station(latin, name, "he", latin=latin, first="fm" + str(round(float(mhz.split()[0]) * 1000)), conf="3", src="il-rashut2")
        for f in mhz.split():
            done.add((latin, round(float(f) * 1000)))
            c.add("fm", i, freq_khz=str(round(float(f) * 1000)), region=region, site=area, conf="3", src="il-rashut2")
    text, area, part = read_text("wp", "en_List_of_radio_stations_in_Israel.txt"), "", ""
    for block in re.split(r"\n\|-", text[:text.index("==See also==")]):
        fr = re.findall(r"'''(\d+\.\d) FM'''", block)
        if fr:
            raw = [x for x in block.split("\n") if x.startswith("|")][1][1:]
            m = re.search(r"\{\{ill\|([^|}]+)\|(?:lt=([^|}]+)\|)?he\|([^|}#]+)", raw, re.I)
            section = re.search(r"\|he\|[^}]*#", raw)      # a part of another station's article: not this one's name
            latin = (m[2] or m[1]) if m else re.sub(r"\{\{efn.*", "", clean(re.sub(r"\{\{efn.*?\}\}", "", raw))).strip()
            hebrew = {"Galgalatz": "גלגלצ", "Army Radio": "גלצ"}.get(latin) or (m[3] if m and not section and re.search("[א-ת]", m[3]) else "")
            latin = re.sub(r" \(.*\)$", "", latin)
            i = c.station(latin, hebrew or latin, "he" if hebrew else "en", latin=latin if hebrew else "", owner="Kan" if latin.startswith("Kan ") or latin == "Makan" else "")
            for f in fr:
                khz = round(float(f) * 1000)
                if (latin, khz) in done:
                    continue
                c.add("fm", i, freq_khz=str(khz), region=IL_AREA[area], site=area)
        for m in re.finditer(r"\n(==+)\s*([^=\n]+?)\s*==+", block):
            part, area = (m[2], area) if m[1] == "==" else (part, m[2])
    wiki("il", "List of radio stations in Israel")
    source("il-rashut2", title="רדיו אזורי", publisher="הרשות השנייה לטלוויזיה ולרדיו (Second Authority for Television and Radio)", url="https://www.rashut2.org.il/גופי-השידור/רדיו-אזורי", kind="regulator", licence="none-stated", attribution="Second Authority for Television and Radio",
           terms="No licence stated. Frequencies of the regional licensees as facts; no contact data taken.", fetched=SEEN)
    c.save(code="IL", name="Israel", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="most", fm_as_of="2026-12-04", fm_basis="Wikipedia's list by reception area (it cites Kan's, Galatz's and the regulator's pages), the regional stations from the regulator's page",
           am_level="none", dab_level="none", notes="RDS: the public broadcaster's networks are reported to send it, others not settled; no source gives a PI. The rows are frequencies receivable per area, so one transmitter can stand in two areas. Kan's own PDF of frequencies refuses programs.")


if __name__ == "__main__":
    for f in sys.argv[1:] or ["malaysia", "singapore", "israel"]:
        globals()[f]()
