"""India. The ministry's lists of private FM channels (15.12.2026) and community stations (08.07.2025, with frequencies), and Akashvani's
rate card with the frequency of every station (Central Bureau of Communication, 11/2025) and its Vividh Bharati list. Tables were taken
out of the PDFs with pdfplumber into in/tables.json. The contact columns of the community list are not read."""
import collections
import difflib
import re

from apac_common import Country, coord, distance_km, load_json, norm, num, source
from apac_regions import town_region

SEEN = "2026-12-28"
STATE = {"andaman": "AN", "a n island": "AN", "andhra": "AP", "arunachal": "AR", "assam": "AS", "bihar": "BR", "chhatt": "CG", "chattis": "CG", "chandigarh": "CH", "dadra": "DH", "daman": "DH", "delhi": "DL", "nct": "DL", "goa": "GA", "gujarat": "GJ",
         "himachal": "HP", "haryana": "HR", "jharkhand": "JH", "jammu": "JK", "j k": "JK", "karnataka": "KA", "kerala": "KL", "ladakh": "LA", "lakshadweep": "LD", "maharashtra": "MH", "meghalaya": "ML", "manipur": "MN", "madhya": "MP",
         "mizoram": "MZ", "nagaland": "NL", "odisha": "OD", "orissa": "OD", "punjab": "PB", "pudu": "PY", "pondi": "PY", "rajasthan": "RJ", "sikkim": "SK", "telangana": "TS", "telengana": "TS", "tamil": "TN", "tripura": "TR", "uttar pradesh": "UP", "uttarakhand": "UK",
         "uttrakhand": "UK", "uttaranchal": "UK", "west bengal": "WB"}
BRAND = {"RADIO MIRCHI": "Mirchi", "MIRCHI": "Mirchi", "MIRCHI LOVE": "Mirchi Love", "RED FM": "Red FM", "BIG FM": "Big FM", "RADIO CITY": "Radio City", "MY FM": "My FM", "RADIO TADKA": "Radio Tadka", "FEVER": "Fever FM", "L FM": "L FM", "E FM": "E FM",
         "RADIO DHAMAAL": "Radio Dhamaal", "HELLO FM": "Hello FM", "SURYAN FM": "Suryan FM", "CLUB FM": "Club FM", "RADIO GUPSHUP 94.3": "Radio Gup-Shup", "MANGO FM": "Radio Mango", "RADIO MANGO": "Radio Mango", "INDIGO": "Radio Indigo",
         "HIT-FM": "Hit FM", "FRIENDS- FM": "Friends FM"}
OLD_TOWN = {"allahabad": "Prayagraj", "aurangabad": "Aurangabad", "cuddapah": "Kadapa", "nasik": "Nashik", "sholapur": "Solapur", "nowgong": "Nagaon", "puducherry": "Puducherry", "gulbarga": "Kalaburagi"}


def state(text):
    t = re.sub(r"[^a-z]+", " ", text.lower()).strip()
    return next(("IN-" + v for k, v in STATE.items() if t.startswith(k)), None)


def main():
    tab = load_json("in", "tables.json")
    tab["pvt"] = load_json("in", "pvt407.json")
    where = {}
    for name, la, lo, region, pop, other in town_region("IN"):
        for n in [name] + other:
            where.setdefault((region, norm(n)), (la, lo))
    c = Country("in", "in-mib-fm", SEEN, "3")

    def spot(region, town):
        t = re.sub(r"\s*\(.*", "", town).strip()
        at = where.get((region, norm(OLD_TOWN.get(t.lower(), t))))
        return dict(site=t.title() if t.isupper() else t, site_kind="town", lat=coord(at[0]), lon=coord(at[1])) if at else dict(site=t.title() if t.isupper() else t)

    owners = collections.defaultdict(set)
    for r in tab["pvt"]:
        if len(r) == 8 and r[0].strip(".").isdigit():
            owners[BRAND.get(r[6].replace(chr(10), " "), r[6].replace(chr(10), " ").title())].add(re.sub(r"^M/S\s+", "", r[5].replace(chr(10), " ")).title())
    odd = []
    for r in tab["pvt"]:
        if len(r) != 8 or not r[0].strip(".").isdigit():
            continue
        raw = r[6].replace(chr(10), " ")
        region = state(r[2])
        if not raw or not region or not re.fullmatch(r"\d+(\.\d)?", r[7]):
            odd.append(r)
            continue
        brand = BRAND.get(raw, raw.title())
        i = c.station("p" + brand, brand, "en", languages="", owner=min(owners[brand]) if len(owners[brand]) == 1 else "")
        c.add("fm", i, freq_khz=str(round(float(r[7]) * 1000)), region=region, **spot(region, r[1].replace(chr(10), " ")))
    # Akashvani
    region = None
    net = {"VB": ("Vividh Bharati", "oldies"), "FM Rainbow": ("FM Rainbow", "pop"), "FM Gold": ("FM Gold", "varied")}
    vb = {}
    for r in tab["vb2"]:
        m = re.fullmatch(r"\d{2,4}(\.\d)?", r[6].strip()) if len(r) > 6 else None
        if m:
            vb[norm(OLD_TOWN.get(r[1].lower(), r[1]))] = r[6].strip()
    for r in tab["akash"]:
        if len(r) != 9 or r[1] == "State":
            continue
        region = state(r[1]) or region
        channel, place = r[3].replace(chr(10), " "), re.sub(r"\s+", " ", r[4])
        found = re.findall(r"(\d{2,4}(?:\.\d+)?)\s*([kKmM])\s*[hH][zZ]", r[8])
        if not place or not found or "News" in channel or not region:
            continue
        if channel in net:
            name, genre = net[channel]
            i = c.station("a" + name, name, "en", genre=genre, languages="hi" if channel == "VB" else "hi en", owner="Prasar Bharati (Akashvani)", src="in-akashvani")
        else:
            town = re.sub(r"\s*\(.*", "", place)
            i = c.station(f"a{region}{norm(town)}", "Akashvani " + town, "en", genre="varied", owner="Prasar Bharati (Akashvani)", aka="All India Radio " + town, src="in-akashvani")
        for v, unit in found:
            if unit in "kK":
                khz = int(float(v))
                if not 526 <= khz <= 1710 or khz % 9:
                    odd.append((place, v, unit))
                    continue
                c.add("am", i, freq_khz=str(khz), region=region, src="in-akashvani")
            else:
                khz = round(float(v) * 1000)
                if not 87500 <= khz <= 108000:
                    odd.append((place, v, unit))
                    continue
                if channel == "VB" and vb.get(norm(OLD_TOWN.get(place.lower(), place)), v) not in (v, v.rstrip("0").rstrip(".")) and abs(float(vb[norm(OLD_TOWN.get(place.lower(), place))]) - float(v)) > 0.05:
                    odd.append((place, v, "list says", vb[norm(OLD_TOWN.get(place.lower(), place))]))
                c.add("fm", i, freq_khz=str(khz), region=region, src="in-akashvani", **spot(region, place))
    # Akashvani's transmitters of 31.05.2024: what the rate card does not have, above all the relays
    here, count = collections.defaultdict(list), collections.Counter()
    for band in ("fm", "am"):
        for r in c.rows[band]:
            here[band, r["freq_khz"], r["region"]].append(r)
    region = town = category = None
    for r in load_json("in", "tx.json"):
        v = [re.sub(r"\s+", " ", x) for x in r[1:]]
        m = next((re.match(r"([A-Z][A-Z &.,]+?)\s*[\[(]\s*\d+", x) for x in v if re.match(r"[A-Z][A-Z &.,]+?\s*[\[(]\s*\d+", x)), None)
        if m and state(m.group(1).replace("ARUNAN", "ARUNA")):
            region = state(m.group(1).replace("ARUNAN", "ARUNA"))
            continue
        k = next((k for k, x in enumerate(v) if re.match(r"[\d.]+ ?k?W,? ?(MW|FM|SW)", x, re.I)), None)
        if k is None:
            if any(v) and not re.match(r"Sl|EXIST|TOTAL", " ".join(v).strip()):
                count["line without a transmitter"] += 1
                odd.append(("tx", [x for x in v if x][:4]))
            continue
        head = [x for x in v[:k] if x]
        if head and re.fullmatch(r"\d+\.?", head[0]):
            town, category = (head[1] if len(head) > 1 else town), ""
            head = head[2:]
        category = head[-1] if head else ("RSC" if category in ("RAINBOW", "VBS", "GOLD") else category)
        band = "am" if re.search("MW", v[k], re.I) else "fm" if re.search("FM", v[k], re.I) else None
        f = next((re.match(r"([\d.]+) ?([kM])Hz", x, re.I) for x in v[k + 1:] if re.match(r"[\d.]+ ?[kM]Hz", x, re.I)), None)
        if not band or not f or not region or not town or (f.group(2) in "kK") != (band == "am"):
            count["short wave or no frequency"] += 1
            continue
        khz = round(float(f.group(1)) * (1000 if band == "fm" else 1))
        if band == "fm" and not (87500 <= khz <= 108000 and khz % 100 == 0) or band == "am" and not (526 <= khz <= 1710 and khz % 9 == 0):
            odd.append(("tx", town, f.group()))
            continue
        name = re.sub(r"\s*\(.*", "", town).strip().title()
        at = spot(region, town)
        same = [x for x in here[band, str(khz), region] if norm(x.get("site") or "") == norm(at["site"]) or difflib.SequenceMatcher(None, norm(x.get("site") or name), norm(name)).ratio() > 0.7 or band == "am"
                or at.get("lat") and x.get("lat") and distance_km(float(at["lat"]), float(at["lon"]), float(x["lat"]), float(x["lon"])) < 45]
        if same:
            count["already there"] += 1
            continue
        kw = float(re.match(r"[\d.]+", v[k]).group()) / (1 if re.match(r"[\d.]+ ?kW", v[k], re.I) else 1000)
        chan = {"VBS": "VB", "RAINBOW": "FM Rainbow", "GOLD": "FM Gold"}.get(category.replace(" EXCL.", ""))
        if chan:
            i = c.station("a" + net[chan][0], net[chan][0], "en", genre=net[chan][1], owner="Prasar Bharati (Akashvani)", src="in-akashvani-tx", conf="2")
        else:
            relay = category.startswith("REL")
            i = c.station(f"a{region}{norm(name)}", "Akashvani " + name, "en", kind="relay" if relay else "station", owner="Prasar Bharati (Akashvani)", src="in-akashvani-tx", conf="2")
        c.add(band, i, freq_khz=str(khz), region=region, src="in-akashvani-tx", conf="2", **at, **({"kw_day": num(kw)} if band == "am" else {}))
        here[band, str(khz), region].append(c.rows[band][-1])
        count["new " + band + (" relay" if category.startswith("REL") else "")] += 1
    print("transmitter list:", dict(count))
    # Community radio
    now = {norm(re.sub(r"[\d.]+|\bfm\b", "", r[4], flags=re.I)) for r in tab["crs26"] if len(r) == 6}
    by_org = {norm(r[2]): r[4] for r in tab["crs26"] if len(r) == 6 and r[4]}
    gone = 0
    for r in tab["crs25"]:
        if len(r) != 10 or not r[0].isdigit():
            continue
        r[5] = r[5] or by_org.get(norm(r[3])) or r[3]
        r[5] = r[5] if len(r[5]) <= 80 else r[5][:80].rsplit(" ", 1)[0]
        name = re.sub(r"\s*[-,(]?\s*\b\d{2,3}(\.\d+)?\s*(MHz|FM)?\)?\s*$", "", r[5], flags=re.I).strip(" -,") or r[5]
        name = name.title() if name.isupper() and len(name) > 6 else name
        region, m = state(r[1]), re.search(r"\d{2,3}(\.\d+)?", r[6])
        if not region or not m or not 87.5 <= float(m.group()) <= 108:
            odd.append((r[1], r[5], r[6]))
            continue
        current = norm(re.sub(r"[\d.]+|\bfm\b", "", r[5], flags=re.I)) in now
        gone += not current
        i = c.station("c" + r[0], name, "en", first=f"fm{round(float(m.group()) * 1000)}", genre="social", owner=re.sub(r"\s+", " ", r[3])[:120], src="in-mib-crs",
                      conf="1" if norm(name) == norm(r[3]) else "3" if current else "2")  # the holder is not the name on air
        c.add("fm", i, freq_khz=str(round(float(m.group()) * 1000)), region=region, src="in-mib-crs", conf="3" if current else "2", **spot(region, r[2]))
    print("left out:", len(odd), odd[:12], "community stations not found by name in the 2026 list:", gone)
    source("in-mib-fm", title="List of Operational Private FM channels as on 15/12/2026", publisher="Ministry of Information and Broadcasting", url="https://www.mib.gov.in/sites/default/files/2026-12/details-of-407-pvt-fm-operational-details-as-on-15-12-2026.pdf",
           kind="regulator", licence="none-stated", terms="Published by the ministry without a stated licence; only single facts.", fetched=SEEN)
    source("in-mib-crs", title="List of commissioned community radio stations in India as on 08.07.2025 (frequencies) and 31.07.2026 (still there)", publisher="Ministry of Information and Broadcasting",
           url="https://www.mib.gov.in/sites/default/files/2026-08/commissioned-crs-as-on-31.07.2026_0.pdf", kind="regulator", licence="none-stated", terms="No stated licence; only name, place, organisation and frequency; contact details not read.", fetched=SEEN)
    source("in-akashvani", title="Akashvani Gross Rates with Frequency; Vividh Bharati centres (31.05.2024)", publisher="Prasar Bharati / Central Bureau of Communication", url="https://cbcindia.gov.in/wp-content/uploads/2025/11/Akashvani-Gross-Rates-with-Frequency-FINAL-1.pdf",
           kind="broadcaster", licence="none-stated", terms="No stated licence; only station, place and frequency.", fetched=SEEN)
    source("in-akashvani-tx", title="List of existing stations and transmitters as on 31.05.2024", publisher="Prasar Bharati", url="https://prasarbharati.gov.in/wp-content/uploads/2025/03/19-LIST-OF-EXISTING-STATIONS-AND-TRANSMITTERS-310524.pdf",
           kind="broadcaster", licence="none-stated", terms="No stated licence; only station, place, frequency and power. conf 2 because it is of 2024.", fetched=SEEN)
    c.save(code="IN", name="India", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="most", fm_as_of=SEEN,
           fm_basis="Every private channel (407, December 2026) and community station of the ministry's lists; Akashvani's rate card of 2025 and its list of transmitters of May 2024", am_level="most", am_as_of=SEEN,
           am_basis="Akashvani's rate card of 2025 and its list of transmitters of May 2024", dab_level="n/a",
           notes="RDS is not settled: no source says who sends it, the RDS Forum was still arguing for it before the regulator in 2024. Digital radio in India is DRM on medium wave.")


if __name__ == "__main__":
    main()
