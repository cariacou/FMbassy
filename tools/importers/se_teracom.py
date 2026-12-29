"""Sweden: Teracom's tables of Sveriges Radio's transmitters (site, programme, frequency, county), the RadioDNS files of Sveriges Radio (PI, DAB ids) and
of Viaplay Group Radio (RIX FM with its frequencies, the DAB programmes), and the media authority's licences from 1 August 2026."""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import SI_TERMS, Build, cached, county, day, khz, near, rows, si, source, town  # noqa: E402

SR, SR_WEB = "Sveriges Radio", "https://www.sverigesradio.se/"
ISO = {"blekinge": "SE-K", "dalarna": "SE-W", "gotland": "SE-I", "gavleborg": "SE-X", "halland": "SE-N", "jamtland": "SE-Z", "jonkoping": "SE-F", "kalmar": "SE-H", "kronoberg": "SE-G",
       "norrbotten": "SE-BD", "skane": "SE-M", "stockholm": "SE-AB", "sodermanland": "SE-D", "uppsala": "SE-C", "varmland": "SE-S", "vasterbotten": "SE-AC", "vasternorrland": "SE-Y",
       "vastmanland": "SE-U", "vastra-gotaland": "SE-O", "orebro": "SE-T", "ostergotland": "SE-E"}
SEAT = {"blekinge": "Karlskrona", "dalarna": "Falun", "gotland": "Visby", "gavleborg": "Gävle", "halland": "Halmstad", "jamtland": "Östersund", "jonkoping": "Jönköping", "kalmar": "Kalmar",
        "kronoberg": "Växjö", "norrbotten": "Gällivare", "skane": "Lund", "stockholm": "Stockholm", "sodermanland": "Nyköping", "uppsala": "Uppsala", "varmland": "Karlstad", "vasterbotten": "Lycksele",
        "vasternorrland": "Sollefteå", "vastmanland": "Västerås", "vastra-gotaland": "Göteborg", "orebro": "Örebro", "ostergotland": "Linköping"}
P2 = {"SR P2": "EC02", "SR P2 Språk och musik": "E402", "SR P2 Norr": ""}
AREA = {"E002": "Stockholm", "E102": "Uppsala", "E103": "Norrbotten", "E104": "Göteborg", "E105": "Malmö"}
# Viaplay's programmes: name, genre. Of the FM codes only those of programmes that still have an FM licence.
KILO = {"RIX FM": ("RIX FM", "top-40"), "STAR FM": ("STAR FM", "adult-hits"), "BANDIT ROCK": ("Bandit Rock", "rock"), "LUGNA FAVORITER": ("Lugna Favoriter", "soft-rock"), "POWER HIT RADIO": ("Power Hit Radio", "top-40"),
        "DISCO 54": ("Disco 54", "oldies"), "RETRO FM": ("Retro FM", "oldies"), "GO COUNTRY": ("Go Country", "country"), "HITMIX 90'S": ("Hit Mix 90's", "oldies"), "SONIC": ("Sonic", "rock"),
        "RIX FM FRESH": ("RIX FM Fresh", "top-40"), "SKÄRGÅRDSRADION": ("Skärgårdsradion", "other-music"), "DANSBANDSKANALEN": ("Dansbandskanalen", "folk"), "GULDKANALEN": ("Guldkanalen", "oldies")}


def place(site, lan):
    seat = town("se", SEAT[lan])
    code = county("se", {"vastra-gotaland": "Västra Götaland", "ostergotland": "Östergötland", "orebro": "Örebro", "jamtland": "Jämtland", "jonkoping": "Jönköping", "gavleborg": "Gävleborg", "skane": "Skåne",
                         "sodermanland": "Södermanland", "varmland": "Värmland", "vasterbotten": "Västerbotten", "vasternorrland": "Västernorrland", "vastmanland": "Västmanland"}.get(lan, lan))
    parts = [site, *site.split("/"), *re.split(r"[/ ]", site)]
    for p in parts:
        t = town("se", p, code) if code else {}
        if t:
            return t
    for p in parts:
        t = near("se", p, float(seat["lat"]), float(seat["lon"]), 250)
        if t:
            return t
    return {}


def main():
    b, missing = Build("se", "sv"), set()
    src, seen = "se-teracom-radio", day("se", "teracom", "blekinge.html")
    source(src, "Frekvenstabeller radio, per län", "Teracom AB", "https://driftstatus.teracom.se/radio/frekvenstabeller", "broadcaster", seen,
           terms="The transmitter operator's public tables; programme, site and frequency taken as facts")
    kw = dict(owner=SR, website=SR_WEB)
    p1 = b.network("Sveriges Radio P1", src, 3, seen, genre="talk", key="P1", **kw)
    p2 = b.network("Sveriges Radio P2", src, 3, seen, genre="classical", key="P2", **kw)
    p3 = b.network("Sveriges Radio P3", src, 3, seen, genre="pop", key="P3", **kw)
    p4 = b.network("Sveriges Radio P4", src, 3, seen, regional=True, genre="varied", key="P4", **kw)
    psrc, pseen = "se-sr-radiodns", day("se", "spi.playsr.com.xml")
    source(psrc, "RadioDNS service information of Sveriges Radio", SR, "http://spi.playsr.com/radiodns/spi/3.1/SI.xml", "broadcaster", pseen, terms=SI_TERMS)
    keys, pis = {}, {}
    names = {"P1 Sveriges Radio": p1, "P2 Sveriges Radio": p2, "P2 Språk och musik": p2, "P3 Sveriges Radio": p3, "P4 Sveriges Radio": p4}
    for s in si(cached("se", "spi.playsr.com.xml")):
        name = s["long"]
        if not s["fm"] and not s["dab"]:
            continue
        if name in names:
            key = names[name]
        elif name.startswith("P4 "):
            key = keys["SR " + name] = b.station("Sveriges Radio " + name, psrc, 3, pseen, network=p4, genre="varied", **kw)
            pis["SR " + name] = s["fm"][0][1]
        else:
            key = b.station({"P6 Sveriges Radio": "Sveriges Radio P6", "Finska Sveriges Radio": "Sveriges Radio Finska", "P3 Din Gata": "Sveriges Radio P3 Din Gata"}[name], psrc, 3, pseen,
                            key=name, languages="fi" if "Finska" in name else "", genre={"P6 Sveriges Radio": "language", "P3 Din Gata": "hip-hop"}.get(name, ""), **kw)
        for _, pi, _ in s["fm"]:
            b.fm(key, pi, 0, psrc, 3, pseen)
        for _, eid, sid in s["dab"]:
            b.dab(key, sid, "E3", eid, psrc, 3, pseen)
            b.ensemble("E3", eid, psrc, pseen, area=AREA.get(eid, ""))
        b.link(key, "radiodns_si", "http://spi.playsr.com/radiodns/spi/3.1/SI.xml", psrc, pseen)
    for f in sorted(glob.glob(cached("se", "teracom", "*.html"))):
        lan, site = os.path.basename(f)[:-5], ""
        for r in rows(f):
            if len(r) < 4 or r[1] == "Radiokanal":
                continue
            site = r[0] or site
            what = r[1]
            if "tunneln" in site:
                continue
            if what in ("SR P1", "SR P3"):
                key, pi = (p1, "E201") if what == "SR P1" else (p3, "E203")
            elif what in P2:
                key, pi = p2, P2[what]
            elif what == "SR P6":
                key, pi = "P6 Sveriges Radio", "E035"
            elif what == "SR Din Gata":
                key, pi = "P3 Din Gata", ""
            elif what.endswith("_"):
                key, pi = keys[what[:-1]], ""  # A second programme feed whose code nobody gives.
            else:
                key, pi = keys[what], pis[what]
            at = place(site, lan)
            if not at:
                missing.add((lan, site))
            b.fm(key, pi, khz(r[2]), src, 3, seen, site=site, region=ISO[lan], **at)
    src, seen = "se-viaplay-radiodns", day("se", "rdns.khz.se.xml")
    source(src, "RadioDNS service information of Viaplay Group Radio (Kilohertz AB)", "Viaplay Group Radio", "http://rdns.khz.se/radiodns/spi/3.1/SI.xml", "broadcaster", seen, terms=SI_TERMS)
    for s in si(cached("se", "rdns.khz.se.xml")):
        name, genre = KILO[s["medium"]]
        make = b.network if name in ("RIX FM", "STAR FM", "Bandit Rock") else b.station
        key = make(name, src, 3, seen, genre=genre, owner="Viaplay Group Radio", **({"regional": True} if make == b.network else {}))
        b.link(key, "radiodns_si", "http://rdns.khz.se/radiodns/spi/3.1/SI.xml", src, seen)
        if make == b.network:
            for _, pi, freq in s["fm"]:
                # The file is from January 2025: the national network kept its frequencies in the licences of August 2026, the regional ones changed hands.
                b.fm(key, pi, freq if name == "RIX FM" else 0, src, 3, seen)
        for _, eid, sid in s["dab"]:
            b.dab(key, sid, "E3", eid, src, 3, seen)
            b.ensemble("E3", eid, src, seen)
    src, seen = "se-radiodns-radioplayer", "2026-12-28"
    source(src, "RadioDNS name records of Swedish commercial radio (host c752.radioplayer.org)", "RadioDNS / Radioplayer Sweden", "https://radiodns.org/", "observation", seen,
           terms="Only the public answers of the name system: a code that exists; the station's name is from a second list")
    mix = b.network("Mix Megapol", src, 2, seen, genre="adult-hits", owner="Bauer Media")
    nrj = b.network("NRJ", src, 2, seen, genre="top-40", owner="Bauer Media")
    b.fm(mix, "E243", 0, src, 2, seen)
    for eid in ("E301", "E302", "E303"):
        b.dab(mix, "E243", "E3", eid, src, 2, seen)
        b.dab(nrj, "E220", "E3", eid, src, 2, seen)
        b.ensemble("E3", eid, src, seen)
    b.write(dict(code="SE", name="Sweden", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="national", fm_as_of="2026-12-28",
                 fm_basis="Teracom's tables of all Sveriges Radio transmitters with the PI codes of its RadioDNS file; RIX FM from its owner's RadioDNS file; Mix Megapol by code only",
                 am_level="none", dab_level="national", dab_as_of="2026-12-28", dab_basis="RadioDNS files of Sveriges Radio and Viaplay; Bauer's Mix Megapol and NRJ from name records",
                 notes="Regional commercial radio got new licences on 2026-08-01; its frequencies and the DAB ensembles of the new licences are not published in an open list. Local community radio is missing."))
    print("no coordinates:", sorted(missing))


if __name__ == "__main__":
    main()
