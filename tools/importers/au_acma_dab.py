"""Australia, DAB+. ACMA "Digital Radio by Area Served" (byhand/au/acma-digital-radio-by-area.pdf), lines read by position with pdfplumber.
A multiplex is one licence number (column mux). The document gives no ensemble id and names no services: dab_si.py has them."""
import collections
import os
import re

from apac_common import CACHE, coord, db, distance_km, num, source
from apac_regions import town_region

SEEN = "2026-12-28"
PDF = os.path.join(os.path.dirname(CACHE), "byhand", "au", "acma-digital-radio-by-area.pdf")
# Ensemble ids: the broadcasters' own service file (au-radiodnsradioapiio-radiodns) names the programmes of each id; scans (onair-channels) show which multiplex of the city carries them.
EID = {"1901419": "1004", "1901420": "1005", "1901421": "F003", "1901422": "F004", "1901423": "1006", "1901424": "1007", "1901330": "F051", "1901331": "F061", "10503410": "1300", "10503674": "1340",
       "10501814": "1380", "10675046": "62C0", "1911855": "3000", "1911854": "3100", "1911853": "3200"}
START = {5: 174.928, 6: 181.936, 7: 188.928, 8: 195.936, 9: 202.928, 10: 209.936, 11: 216.928, 12: 223.936}      # block A of each channel
MHZ = {f"{n}{x}": round(v + 1.712 * k, 3) for n, v in START.items() for k, x in enumerate("ABCD")}
ROW = re.compile(r"^(?P<area>.*?)\s*(?:DAB)?(?P<block>\d{1,2}[A-D])\s+Category (?P<cat>[123])\s+(?P<mhz>\d{3}(?:\.\d+)?)\s+(?P<pol>[A-Z])\s+(?P<pat>OD|DA)\s+(?P<w>[\d.]+k?)\s+(?P<la>-\d+ \d+ [\d.]+)\s+(?P<lo>\d+ \d+ [\d.]+)\s+(?P<lic>\d+)$")
SKIP = re.compile(r"^(Digital Radio by|Area Served|uency|Block Site|acma \||\d+ \| acma|Radio and Television|\(Internet)|acma \| \d+$")


def degrees(t):
    d, m, s = t.split()
    return (-1 if d.startswith("-") else 1) * (abs(int(d)) + int(m) / 60 + float(s) / 3600)


def parse():
    import pdfplumber
    out, left, area = [], [], ""
    for page in pdfplumber.open(PDF).pages[2:]:
        for line in page.extract_text(layout=True).split("\n"):
            t = re.sub(r"\s+", " ", line).strip()
            if not t or SKIP.search(t):
                continue
            m = ROW.match(t)
            if m:
                area = m["area"] or area
                w = m["w"]
                out.append(dict(area=area, block=m["block"], category=m["cat"], mhz=float(m["mhz"]), kw=float(w[:-1]) if w[-1] == "k" else float(w) / 1000, lat=degrees(m["la"]), lon=degrees(m["lo"]), licence=m["lic"], site=""))
            elif re.search(r"\d{3}\.\d|Category", t) or not out:
                left.append(t)
            else:
                out[-1]["site"] += (" " if out[-1]["site"] else "") + t
    return out, left


def main():
    rows, left = parse()
    wrong = [r for r in rows if abs(MHZ[r["block"]] - r["mhz"]) > 0.0005]
    towns = [(la, lo, r) for _, la, lo, r, _, _ in town_region("AU")]
    blocks = collections.defaultdict(set)
    for r in rows:
        blocks[r["licence"]].add(r["block"])
        r["region"] = min(((distance_km(r["lat"], r["lon"], a, b), x) for a, b, x in towns))[1]
    print("transmitters", len(rows), "areas", len({r["area"] for r in rows}), "multiplexes", len(blocks), "sites", len({(r["lat"], r["lon"]) for r in rows}))
    print("block against MHz wrong:", wrong, "lines not read:", left, "licences on two blocks:", {k: v for k, v in blocks.items() if len(v) > 1})
    print(collections.Counter(r["block"] for r in rows), collections.Counter(r["region"] for r in rows), collections.Counter(r["category"] for r in rows))
    mux = {}
    for r in sorted(rows, key=lambda r: -r["kw"]):            # the strongest transmitter names the multiplex's area
        m = mux.setdefault(r["licence"], dict(ecc="F0", eid=EID.get(r["licence"], ""), mux=r["licence"], block=r["block"], area=r["area"], src="au-acma-dab", seen=SEEN))
        m["block"] = " ".join(sorted(set(m["block"].split()) | {r["block"]}))
    others = [e for e in db.read("au", "ensembles") if e["src"] != "au-acma-dab" and e["eid"] not in EID.values()]
    db.write("au", "ensembles", others + sorted(mux.values(), key=lambda m: m["mux"]), None)
    db.write("au", "dabtx", [dict(ecc="F0", eid=EID.get(r["licence"], ""), mux=r["licence"], block=r["block"], region=r["region"], site=r["site"][:80], site_kind="tx", lat=coord(r["lat"]), lon=coord(r["lon"]), erp_kw=num(r["kw"]), conf="3", src="au-acma-dab", seen=SEEN)
                             for r in sorted(rows, key=lambda r: (r["licence"], r["area"]))], None)
    source("au-acma-dab", obtained="hand", title="Radio and Television Broadcasting Stations, Internet Edition, July 2026, section 6: Digital Radio by Area Served", publisher="Australian Communications and Media Authority",
           url="https://www.acma.gov.au/sites/default/files/2026-07/6%20Digital%20Radio%20by%20Area%20Served.pdf", kind="regulator", licence="none-stated", attribution="Australian Communications and Media Authority",
           terms="No licence is written in this document (ACMA's transmitter file, au-acma, is CC BY 2.5 AU). Saved by hand; the multiplex key is ACMA's licence number, the document gives no ensemble id and no services.", fetched=SEEN)


if __name__ == "__main__":
    main()
