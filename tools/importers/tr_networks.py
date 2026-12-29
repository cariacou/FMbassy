"""Turkey: the frequency tables of the networks' own sites, by province and district (3). The media regulator publishes none.

    python tools/importers/tr_networks.py [--dry]        after nordeast_lists.py; a second run changes nothing

Reads <cache>/gaps/tr/: one page a network, and trt/<province>-<district>.html of TRT (its page frekanslar.js lists them). One frequency in several districts of a province is one row, at the
provincial capital when it is among them: the lists say where it is received. The place is the town by GeoNames (site_kind town)."""
import collections
import glob
import html
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fm_places import km  # noqa: E402
from nordeast_lib import source  # noqa: E402
from own_pages import text  # noqa: E402

import stationdb as db  # noqa: E402

GAPS = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "tr")
GEO = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "core", "gn", "raw", "TR.zip")
SEEN = "2026-12-29"
MHZ = r"(8[789]|9\d|10[0-7])(?:[.,](\d))?(?![\d.,]\d)"
SEATS = {"hatay": "Antakya", "sakarya": "Adapazarı", "kocaeli": "İzmit", "içel": "Mersin", "afyon": "Afyonkarahisar", "k.maraş": "Kahramanmaraş", "k.maras": "Kahramanmaraş", "urfa": "Şanlıurfa", "sanliurfa": "Şanlıurfa", "maraş": "Kahramanmaraş",
         "izmit": "İzmit", "antep": "Gaziantep", "içel mersin": "Mersin", "adapazarı": "Adapazarı"}
SKIP = {"kıbrıs", "kibris", "girne", "lefkoşa", "tekirdağ-çorlu"}  # Cyprus is another country here
# file -> source, publisher, page
NETWORKS = {"karnaval": ("tr-karnaval-frequencies", "Karnaval", "https://karnaval.com/frekanslar"), "kral": ("tr-kral-frequencies", "Kral FM / Kral Pop", "https://www.kralmuzik.com.tr/frekanslar"),
            "show": ("tr-showradyo-frequencies", "Show Radyo", "https://www.showradyo.com.tr/frekanslar"), "viva": ("tr-radyoviva-frequencies", "Radyo Viva", "https://www.radyoviva.com.tr/frekanslar"),
            "slow": ("tr-slowturk-frequencies", "SlowTürk", "https://www.slowturk.com.tr/frekanslar"), "semerkand": ("tr-semerkand-frequencies", "Semerkand Radyo", "https://www.semerkandradyo.com.tr/frekanslar"),
            "tgrt": ("tr-tgrtfm-frequencies", "TGRT FM", "https://tgrtfm.com.tr/frekanslar"), "turkuvaz": ("tr-turkuvaz-frequencies", "Turkuvaz Radyolar", "http://www.turkuvazradyolar.com/frekanslar"),
            "kafa": ("tr-kafaradyo-frequencies", "Kafa Radyo", "https://www.kafaradyo.com/frekanslar"), "x_akra_0": ("tr-akra-frequencies", "Akra FM", "https://www.akradyo.net/frekanslar.html"),
            "x_erkam_0": ("tr-erkam-frequencies", "Erkam Radyo", "https://www.erkamradyo.com/erkam-radyo-frekanslari.html"), "x_best": ("tr-bestfm-frequencies", "Best FM", "https://www.bestfm.com.tr/"),
            "x_spor_0": ("tr-radyospor-frequencies", "Radyo Spor", "https://www.radyospor.com/frekanslar"), "x_cnnturk_0": ("tr-cnnturk-frequencies", "CNN Türk", "https://www.cnnturk.com/frekanslar/"),
            "trt": ("tr-trt-frequencies", "TRT", "https://radyo.trt.net.tr/frekanslar")}
TRT = {"Radyo-1": "TRT Radyo 1", "TRT-FM": "TRT FM", "Radyo-3": "TRT Radyo 3", "Kurdî": "TRT Kurdî Radyo", "Antalya": "TRT Antalya Radyosu"}


def low(s):
    return s.replace("İ", "i").replace("I", "ı").lower().strip()


def khz(m, d):
    return int(m) * 1000 + int(d or 0) * 100


def pairs(t, split=None):
    """[(province, district, kHz)] of "Adana 98.0 MHz Afyon - Dinar 106.5 Muğla (Bodrum) 104.8"."""
    out = []
    for m in re.finditer(r"([A-ZÇĞİÖŞÜ][^\d|]{2,40}?)\s*:?\s*" + MHZ + r"\s*(?:MHz|MHZ|Mhz|FM)?", t):
        place = re.sub(r"^(?:MHz|MHZ|Mhz|FM)\s+|^.*\b(?:Frekanslar|FREKANSLAR|İllerimiz)\s+", "", m[1]).strip(" :-")
        a, _, b = re.sub(r"[()]", "", re.sub(r"\s*(?:\(|/| - )\s*", "|", place)).partition("|")
        out.append((a, b, khz(m[2], m[3])))
    return out


def read(name):
    """[(station, province, district, kHz)]"""
    if name == "trt":
        out = []
        for path in sorted(glob.glob(os.path.join(GAPS, "trt", "*.html"))):
            h = open(path, encoding="utf-8").read()
            part = h[h.find('id="tablefrekans"'):]
            part = part[:part.find("</table>")]
            head = re.search(r">\s*([^<>/]+)/([^<>]+?)\s*<table", part)
            for who, m, d in re.findall(r"<a>([^<]+)</a></td>\s*<td>\s*(\d+)[.,]?(\d)?", part):
                if head and 87 <= int(m) <= 107:
                    out.append((TRT.get(html.unescape(who).strip(), html.unescape(who).strip()), html.unescape(head[1]).strip(), html.unescape(head[2]).strip(), khz(m, d)))
        return out
    h = open(os.path.join(GAPS, name + ".html"), encoding="utf-8").read()
    t = text(h)

    def span(a, b):
        i = t.index(a) + len(a)
        return t[i:t.index(b, i)]
    one = lambda who, part: [(who, *p) for p in pairs(part)]  # noqa: E731
    if name == "karnaval":
        out = []
        for part in re.split(r"(?=<h2 class='description'>)", h)[1:]:
            who = re.match(r"<h\d[^>]*>\s*(.+?) <span>FREKANSLAR", part)
            who = {"JOYTÜRK": "JoyTürk", "SÜPER FM": "Süper FM", "VIRGIN RADIO TÜRKIYE": "Virgin Radio Türkiye", "METRO FM": "Metro FM", "JOY FM": "Joy FM"}.get(who and who[1])
            for city, m, d in re.findall(r"class='city'>([^<]+)</td><td class='frequency'>\s*(\d+)[.,]?(\d)? FM", part) if who else ():
                out.append((who, city, "", khz(m, d)))
        return out
    if name == "kral":
        return one("Kral FM", span("Kral FM Frekansları ", " Kral Pop")) + one("Kral Pop", span("Kral Pop Radyo Frekansları ", " Kral FM"))
    if name == "show":
        return one("Show Radyo", span("Tv100 Haber Frekanslar ", "Frekans:"))
    if name == "viva":
        return one("Radyo Viva", span("Tv100 Haber Frekanslar ", "Frekans:"))
    if name == "slow":  # "95.4 İSTANBUL"
        return [("SlowTürk Radyo", c, "", khz(m, d)) for m, d, c in re.findall(r"(\d+)\.(\d) ([^\d]+?)(?= \d| Frekanslar)", span("Sistem Ayarları Frekanslar ", "WhatsApp Hattı"))]
    if name == "semerkand":
        towns = {n: html.unescape(c).strip() for n, c in re.findall(r'<option value="(\d+)"[^>]*>([^<]+)</option>', h)}
        return [("Semerkand Radyo", towns[n], html.unescape(c).strip(), khz(m, d)) for n, m, d, c in re.findall(r'data-cityid="(\d+)">\s*<span[^>]*>\s*(\d+)[.,]?(\d)?\s*</span>\s*([^<]+)', h) if n in towns and 87 <= int(m) <= 107]
    if name == "tgrt":
        return one("TGRT FM", span("Şehir Frekans ", " Türksat"))
    if name == "turkuvaz":
        found = re.findall(r'"station":"([^"]+)","city":"([^"]+)","district":"([^"]*)","frequency":"(\d+)(?:[.,](\d))?', h.replace('\\"', '"'))
        return sorted({(w, a, b, khz(m, d)) for w, a, b, m, d in found})
    if name == "kafa":
        return one("Kafa Radyo", "Adana" + span("Kanal 408 Adana", " Kafa Radyo"))
    if name == "x_akra_0":
        return [("Akra FM", a, b, khz(m, d)) for a, b, m, d in re.findall(r"(\S+) ([^\d]{2,30}?) (\d+)\.(\d)\d? Mhz", span("Bölge Frekans ", "AKRA TELEV"))]
    if name == "x_erkam_0":
        out = []
        for city, part in re.findall(r"(\S+) \d+ verici (.*?)(?=\S+ \d+ verici|$)", span("121 verici ", "Aramanızla")):
            out += [("Erkam Radyo", city, c.strip(), khz(m, d)) for c, m, d in re.findall(r"([^\d]+?) (\d+)\.(\d)\.? FM", part) if 87 <= int(m) <= 107]
        return out
    if name == "x_best":
        return one("Best FM", span("Hizmetinizde! FREKANSLAR ", "Best Fm Türksat"))
    if name == "x_spor_0":
        return [("Radyo Spor", c, "", khz(m, d)) for c, m, d in re.findall(r"\d+ ([^\d]+?) (\d+)\.(\d)", span("Hakkımızda Frekanslar ", "CANLI"))]
    if name == "x_cnnturk_0":
        return [("CNN Türk Radyo", a, b, khz(m, d)) for a, b, m, d in re.findall(r"\d+ (\S+) ([^\d]+?) (\d+)[.,](\d) Mhz", span("CNN TÜRK Radyo Frekansları ", "Mhz ") + t[t.index("CNN TÜRK Radyo Frekansları") + 1:])]
    raise ValueError(name)


def gazetteer():
    """plain name -> [(lat, lon, people, province code, feature, name)]"""
    out = collections.defaultdict(set)
    with zipfile.ZipFile(GEO) as z, z.open("TR.txt") as f:
        for line in f:
            c = line.decode("utf-8").rstrip("\n").split("\t")
            if c[6] == "P" and c[7] not in ("PPLH", "PPLQ", "PPLW", "PPLX") or c[7] == "ADM2":
                for n in {c[1], *c[3].split(",")}:
                    if n:
                        out[db.plain_name(low(n)).replace("ı", "i")].add((float(c[4]), float(c[5]), int(c[14] or 0), c[10], c[7], c[1]))
    return out


def main(dry=False):
    geo, count, lost = gazetteer(), collections.Counter(), collections.Counter()
    get = lambda n: geo.get(db.plain_name(low(n)).replace("ı", "i"), ())  # noqa: E731

    def place(province, district):
        """-> (name, lat, lon, is it the capital), the district's town or the province's"""
        seat = SEATS.get(low(province), province)
        tops = sorted((x for x in get(seat) if x[4] in ("PPLA", "PPLC")), key=lambda x: -x[2]) or sorted((x for x in get(seat) if x[4][:3] == "PPL"), key=lambda x: -x[2])
        if not tops:
            return None
        if district and low(district) not in ("merkez", "genel", low(province)):
            here = sorted((x for x in get(district) if x[3] == tops[0][3]), key=lambda x: (x[4] != "PPLA2", x[4] == "ADM2", -x[2]))
            if here:
                return here[0][5], here[0][0], here[0][1], False
            return district, "", "", False
        return tops[0][5], tops[0][0], tops[0][1], True

    stations, fm = db.read("tr", "stations"), db.read("tr", "fm")
    by_name = {db.plain_name(s["name"]): s for s in stations if not s["until"]}
    taken = {s["id"] for s in stations}
    for f, (src, who, url) in NETWORKS.items():
        rows, best = read(f), {}
        for station, province, district, k in rows:
            if low(province) in SKIP or not 87500 <= k <= 108000:
                count["left out"] += 1
                continue
            at = place(province, district)
            if not at:
                lost[province] += 1
                continue
            key = station, low(SEATS.get(low(province), province)), k
            if key not in best or at[3] and not best[key][3]:
                best[key] = at
        print(f, len(rows), "->", len(best), dict(collections.Counter(k[0] for k in best)))
        if not dry and best:
            source(src, "Frequencies by province and district", who, url, "broadcaster", SEEN)
        for (station, _, k), (site, lat, lon, _) in best.items():
            s = by_name.get(db.plain_name(station))
            if not s:
                s = by_name[db.plain_name(station)] = dict(id=db.new_id("tr", taken), kind="station", name=station, lang="tr", languages="tr", conf="3", src=src, seen=SEEN)
                stations.append(s)
                count["new station"] += 1
            if s["conf"] != "3":
                s.update(conf="3", src=src, seen=SEEN)
            old = [r for r in fm if r["station"] == s["id"] and r["freq_khz"] == str(k) and not r.get("until")]
            near = [r for r in old if r.get("lat") and lat and km((float(r["lat"]), float(r["lon"])), (lat, lon)) < 45 or db.plain_name(low(r["site"])) == db.plain_name(low(site))]
            row = near[0] if near else dict(station=s["id"], freq_khz=str(k))
            if not near:
                fm.append(row)
            count["had" if near else "added"] += 1
            shown = site if not site.isupper() else " ".join(w[:1] + low(w[1:]) for w in site.split())
            row.update(conf="3", src=src, seen=SEEN, site=shown)
            if lat:
                row.update(lat=f"{lat:.2f}", lon=f"{lon:.2f}", site_kind="town", origin={"lat": [("geonames", "2", SEEN, "")]})
            else:
                count["no position"] += 1
    print(dict(count), "| no such province:", dict(lost))
    if not dry:
        db.write("tr", "stations", stations)
        db.write("tr", "fm", fm)


if __name__ == "__main__":
    main("--dry" in sys.argv)
