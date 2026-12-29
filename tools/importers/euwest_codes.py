"""IT, ES, PT, NL, BE, LU, IE: the broadcasters' RadioDNS files (confidence 3), then our own list of names by PI
(euwest_codes.txt) weighed by its evidence: a name record in DNS for that code and frequency, or a transmitter table of the
German Wikipedia with the same code and name (2). A code that only the list has is left out: data/_tables/blocked.csv, car-radio-logo-packs.  python tools/importers/euwest_codes.py [cc ...]"""
import collections
import csv
import json
import os
import sys

from euwest_lib import Build, db, SI_TERMS, cached, cached_date, onair, plain, si, si_url, source
from euwest_be import csa, vrm
import es_licences
import es_pages
import euwest_sites
import ie_register
import lu_ilr
import nl_local
from euwest_es import ministry, regions
from euwest_pt import erc, pages

HERE = os.path.dirname(os.path.abspath(__file__))
LANG = {"es": "es", "pt": "pt", "nl": "nl", "be": "nl", "lu": "lb", "ie": "en"}
GCC = {"es": "EE2", "pt": "8E4", "nl": "8E3", "be": "6E0", "lu": "7E1", "ie": "2E3"}
SI = {
    "pt": {"rr.pt": "Rádio Renascença", "rfm.pt": "RFM", "megahits.fm": "Mega Hits"},
    "nl": {"npo.radiodns.metadata.radio": "NPO", "talpa_network_radio.radiodns.metadata.radio": "Talpa Network Radio", "qmusic.radiodns.metadata.radio": "Qmusic",
           "business_nieuws_holding_b_v.radiodns.metadata.radio": "Business Nieuws Holding", "radio_corp.radiodns.metadata.radio": "Radio Corp",
           "sublime.radiodns.metadata.radio": "Sublime", "kink.radiodns.metadata.radio": "KINK"},
    "be": {"vrt.radiodns.metadata.radio": "VRT"},
    "lu": {"100komma7.lu": "Radio 100,7", "radiovis.radio-screen.com": "Radio Screen"},
}
# Names of services the code list does not have, as their broadcaster writes them.
FIX = {"8205": "NPO Radio 5", "8206": "NPO Soul & Jazz", "8214": "NPO Campus Radio", "410E": "Radio Vaticana Italia", "5298": "RTL 102.5 Best",
       "5296": "RTL 102.5 Romeo & Juliet", "5295": "RTL 102.5 News", "631A": "Klara Continuo", "4DFD": "LuxRadio", "4DEC": "M Le Média"}
LANGS = {"6351": "fr", "6352": "fr", "6353": "fr", "6354": "fr", "6370": "fr", "6315": "fr", "6380": "fr", "6381": "fr", "6217": "fr", "6300": "fr", "6482": "fr", "6334": "fr",
         "68E7": "fr", "6314": "fr", "6333": "fr", "6366": "de", "6367": "de", "6369": "de", "5404": "de", "7111": "de", "7446": "pt", "2204": "ga", "5146": "de", "5465": "de",
         "5F37": "de", "5400": "de", "5F0B": "de", "5F1F": "de", "5F51": "de", "5F54": "de", "5F55": "de", "5FCD": "de", "4DFD": "fr", "4DEC": "fr",
         "E231": "ca", "E232": "ca", "E234": "ca", "E250": "ca", "E251": "ca", "E2A0": "ca", "E314": "ca", "E301": "eu", "E066": "eu", "E4E0": "gl", "E4E1": "gl"}

CODES = collections.defaultdict(dict)
GUIDE = os.path.join(HERE, "euwest_codes.txt")  # not in the public tree: without it the codes of broadcasters' own files remain
for line in open(GUIDE, encoding="utf-8") if os.path.exists(GUIDE) else ():
    if line[0] != "#" and "x" not in line.split()[1]:
        c, pi, name = line.strip().split(" ", 2)
        CODES[c.lower()][pi] = [x.strip() for x in name.split("|")]


def dns(cc):
    """{pi: [kHz, or 0 when only the code is certain]} from the cached answers of radiodns.org."""
    out = collections.defaultdict(set)
    for q, v in json.load(open(cached("dns_cache.json"))).items():
        p = q.split(".")
        if v and v != "ERR" and q.endswith(".fm.radiodns.org") and p[2].upper() == GCC[cc]:
            out[p[1].upper()].add(int(p[0]) * 10)
    # A host that answers for every frequency tells nothing about them.
    return {p: ([0] if len(f) >= 200 or v_all(p) else sorted(f)) for p, f in out.items()}


def v_all(pi):
    return pi in ("E2CA", "E2CE", "E2CF", "E2DC")


def wiki():
    out = collections.defaultdict(set)
    for pi, khz, *_ in json.load(open(cached("wikirows.json"), encoding="utf-8")):
        out[pi].add(khz)
    return out


def build(cc):
    b, codes, up = Build(cc, LANG[cc]), CODES[cc], cc.upper()

    def station(pi, name, src, conf, seen):
        n = codes.get(pi) or [name]
        kw = {"lang": LANGS[pi]} if pi in LANGS else {}
        if len(n) > 1:
            # Regional codes of one network: one station, all codes.
            return b.network(n[1], src, conf, seen, **kw)
        return b.station(n[0], src, conf, seen, **kw)

    for dom, pub in SI.get(cc, {}).items():
        path = cached("si", dom + ".xml")
        if b"radiodns.org/terms/metadata" in open(path, "rb").read():  # only for a receiver that fetches it itself: data/_tables/blocked.csv
            continue
        seen, url = cached_date(path), si_url(path)
        src = None
        for s in si(path):
            fms = [x for x in s["fm"] if x[0] == GCC[cc] or x[1] == "410E"]
            dabs = [x for x in s["dab"] if x[0][1:] == GCC[cc][1:] and (cc != "lu" or x[0] == "7E1")]  # 4E1 is Switzerland: filed there
            if not fms and not dabs:
                continue
            src = src or source(f"{cc}-{plain(dom.replace('.radiodns.metadata.radio', ''))}-radiodns", f"RadioDNS service information of {pub}", pub, url, "broadcaster", seen, terms=SI_TERMS)
            pis = [p for _, p, _ in fms if p != "6302"] + [x[2] for x in dabs]
            pi = next((p for p in pis if p in codes), pis[0])
            key = station(pi, FIX.get(pi) or s["long"] or s["medium"], src, 3, seen)
            if s["long"].startswith("Radio 2 ") and cc == "be":
                net = b.network("Radio 2", src, 3, seen, regional=True)
                b.st[key]["network"] = net
            for _, p, f in fms:
                b.fm(net if p == "6302" else key, p, f, src, 3, seen)
            for e, eid, sid in dabs:
                b.dab(key, sid, e[1:], eid, src, 3, seen)
                b.ensemble(e[1:], eid, src, seen)
            b.link(key, "radiodns_si", url, src, seen)
    hits, wk = dns(cc), wiki() if cc in ("nl", "be", "lu") else {}  # PI codes repeat between countries; the tables read are of these four
    today = cached_date(cached("dns_cache.json"))
    for pi, n in codes.items():
        done = [k for k in b._fm if k[1] == pi]
        if done and not (pi in hits):
            continue
        if pi in hits:
            src, conf = source(f"{cc}-radiodns-names", f"RadioDNS name records of stations in {up}", "RadioDNS", "https://radiodns.org/", "observation", today,
                               terms="Only the public answers of the name system: a code and frequency that exist; the spelling of the station's name was compared with public lists of received codes"), 2
        elif pi in wk:
            src, conf = source(f"{cc}-wikipedia-de", "Transmitter tables of the German Wikipedia (programme, RDS PS, PI, frequency)", "Wikipedia contributors",
                               "https://de.wikipedia.org/wiki/Liste_bekannter_Sendeanlagen", "open-data", cached_date(cached("wikirows.json")),
                               terms="Text CC BY-SA 4.0; only single facts (code and frequency) taken, each compared with our own list"), 2
        else:
            continue
        key = done[0][0] if done else station(pi, n[0], src, conf, today)
        for f in hits.get(pi) or sorted(wk.get(pi, ())) or [0]:
            b.fm(key, pi, f, src, conf, today)
        if pi in hits and pi in wk:
            for f in wk[pi]:
                b.fm(key, pi, f, src, conf, today)
    if cc == "be":
        vrm(b, codes)
        csa(b)
    if cc == "pt":
        extra_pt(b, codes)
        pages(b)
        erc(b)
    if cc == "es":
        ministry(b)
        regions(b)
        es_pages.build(b)
        lic = es_licences.licences()
        es_licences.src()
        es_licences.place(b, lic)
        es_licences.local(b, lic)
    if cc in ("nl", "be", "lu"):
        onair(b)
    if cc == "nl":
        nl_local.local(b)
    if cc in ("ie", "lu"):
        euwest_sites.build(b)
    if cc == "ie":
        ie_register.build(b)
    if cc == "lu":
        dabtx = lu_ilr.build(b)
    b.write(COUNTRY[cc])
    if cc == "nl":
        db.write("nl", "dabtx", nl_local.dabtx())
    if cc == "lu":
        db.write("lu", "dabtx", dabtx)


def extra_pt(b, codes):
    p = cached("dl", "wd_bearers.csv")
    src = source("pt-wikidata", "Wikidata, RadioDNS bearer of stations (P7576)", "Wikidata contributors", "https://www.wikidata.org/wiki/Property:P7576", "open-data", cached_date(p), licence="CC0-1.0", terms="CC0")
    for r in csv.reader(open(p, encoding="utf-8")):
        if len(r) > 5 and r[2].startswith("fm:8e4."):
            _, pi, f = r[2].split(".")
            pi, khz = pi.upper(), int(f) * 10
            if 87500 <= khz <= 108000 and pi in codes:
                key = next((k[0] for k in b._fm if k[1] == pi), None) or b.station(codes[pi][0], src, 1, cached_date(p))
                b.fm(key, pi, khz, src, 1, cached_date(p))


def country(code, name, fm, fm_basis, dab, dab_basis, notes, step="100", am="none"):
    d = cached_date(cached("dns_cache.json"))
    return {"code": code, "name": name, "rds": "yes", "fm_low_khz": "87500", "fm_high_khz": "108000", "fm_step_khz": step, "am_step_khz": "9", "fm_level": fm, "fm_as_of": d,
            "fm_basis": fm_basis, "am_level": am, "dab_level": dab, "dab_as_of": d if dab_basis else "", "dab_basis": dab_basis, "notes": notes}


R, W = "the broadcasters' RadioDNS files", "RadioDNS name records with our own list of names"
COUNTRY = {
    "nl": country("NL", "Netherlands", "major", f"{R} (NPO, Talpa, Qmusic, BNR, Radio Corp): every national network with PI and frequencies; {W} for Simone FM; the regional public broadcasters and about 85 local ones from their own sites (or Dutch Wikipedia), each frequency compared with the regulator's antenna register", "major",
                  "The same files: public ensemble 8001 and the private ones their services are on; the public ensemble's transmitters from the regulator",
                  "Missing: Radio Drenthe's frequency, more than 100 local public stations whose site names no frequency, most small private ones, PI codes of the regional and local stations (the regulator publishes none), ids of the regional and local DAB ensembles. Medium wave: five of about 110 low power stations, the regulator's list has no names.", am="none"),
    "be": country("BE", "Belgium", "major", f"Flanders: the regulator's lists of VRT, national, network and all recognised local private radio with town and frequency; codes from {R} (VRT) and {W}; the French-speaking part: RTBF and the big private networks from {W}, independent stations from the regulator's 2019 plan; BRF from transmitter tables", "none",
                  "Only VRT's ensemble, from its RadioDNS file", "Missing: PI codes of the local stations (neither regulator publishes them), changes in the French Community since 2019, DAB of RTBF and the private networks (their files need a key)."),
    "lu": country("LU", "Luxembourg", "complete", f"The regulator's list of every transmitter of 2026-11-04 with place and power; codes of Radio 100,7 from its RadioDNS file, of the other networks from {W}", "none", "The regulator's list of the one national multiplex; Radio 100,7 and Opus from the RadioDNS file",
                  "The regulator's list may be reused for non-commercial purposes only. A row with a place has no code, the station's code stands in the row of the same frequency. Missing: PI codes of L'essentiel Radio, RTL Today Radio and the local stations, the service ids of nine of the eleven DAB programmes."),
    "ie": country("IE", "Ireland", "none", f"28 local, regional and special stations from their own sites, 14 more from Wikipedia articles only (confidence 1); Today FM and Newstalk from {W}; the RTÉ codes from one list only", "none", "", "Missing: the frequencies of RTÉ's networks and of Classic Hits, iRadio, Beat, C103, 96FM, Red FM, SPIN South West, Midwest Radio and Radio Maria (their sites name none or refuse programs; the regulator's list of licensed stations, all here, has no frequencies), all PI codes but the national ones, DAB."),
    "es": country("ES", "Spain", "national", f"Frequency pages of RNE, COPE, Cadena 100, Rock FM, MegaStar, Dial, Radiolé, Kiss FM, Hit FM, Canal Sur, À Punt, RAC1, RAC105 and others; the Generalitat's transmitter table of Catalunya Ràdio; {W}; the ministry's lists of regional public transmitters", "none", "",
                  "A row without a code comes from a page that names no code; the station's codes stand in rows without a frequency. Medium wave: only what COPE and Radio Popular name. About 105 local stations are read on their own sites and tied to the ministry's licence of their town. Missing: the names of most of the other municipal and private licences (the ministry lists towns, not names), RNE's medium wave transmitters, DAB ids, the full frequency lists of SER, LOS40, Onda Cero and Europa FM."),
    "pt": country("PT", "Portugal", "most", "The media regulator's list of every radio service of 2026-12-02 with frequency, municipality and registered PS; frequency pages of RTP, Comercial, M80, Smooth and RFM; codes of the Renascença group from its RadioDNS files, the other codes from one list only", "n/a", "",
                  "Missing: PI codes of nearly all local stations and a second source for those of RTP, Comercial, M80 and TSF; the regulator that assigns them publishes no list. The PS is the registered one.", am="none"),
}

if __name__ == "__main__":
    for c in sys.argv[1:] or COUNTRY:
        if c not in COUNTRY:
            sys.exit(f"{c}: not built here")
        build(c)
