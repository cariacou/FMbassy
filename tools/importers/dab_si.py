"""DAB services from broadcasters' open RadioDNS files that no other importer reads: Australia's commercial radio, ABC and SBS, and some European stations.

    python tools/importers/dab_si.py [cc ...]        after the country's other importers and before dab_lists.py

<cache>/dab/si/<host>.xml is the file as fetched, <host>.url its address. A file that states the RadioDNS metadata terms is refused (data/_tables/blocked.csv).
HOSTS says for each host whose file it is, what our station is called where that differs (None: left out), and which ensembles count."""
import collections
import os
import re
import sys

import dab_services as dab
from common import CACHE
from euwest_lib import SI_TERMS, cached_date, plain, si

SI = os.path.join(os.path.dirname(CACHE), "dab", "si")
AU = {  # name in the file -> our station: its id, or the name of a new one; None: left out
    "1029 Hot Tomato": "au-36vtz", "107.1 SAFM": "au-yn5yn", "1116 SEN": "au-hj2k8", "2CA Canberra": "au-a21b0", "2CC": "au-7xzar", "2DayFM 104.1": "au-45y82", "2GB Sydney": "au-z6g1v",
    "2UE Classic Hits": "au-hbf3d", "3AW Melbourne": "au-1aafc", "4BC Brisbane": "au-p03s6", "6PR Perth": "au-sm6aw", "7HOFM": "au-h0fbb", "90.9 Sea FM": "au-90qhk", "917 The Wave": "au-e6dws",
    "92.9 Triple M": "au-6e3wn", "GOLD 96FM": "au-xa32w", "97.3 Coast FM": "au-qvtek", "ABC Classic": "au-kgwg2", "ABC News Radio": "au-g841f", "ABC Brisbane": "au-xk2w3",
    "ABC Melbourne": "au-6ytbk", "ABC RN": "au-945bm", "ABC Sydney": "au-g7csw", "B105": "au-rp8bd", "CADA": "au-spgsx", "Classic Hits 4BH": "au-yejst", "GOLD1323": "au-qnxhf", "3MP": "au-xsp6r",
    "FIVEAA": "au-6dqc3", "GOLD 101.7": "au-pv3wb", "GOLD 104.3": "au-abnbq", "Hit 104.7": "au-dqjd5", "Hot100": "au-6dbmc", "KIIS 1011": "au-n4wz1", "KIIS 1065": "au-wx8a5", "KIIS 973": "au-jb4z1",
    "Magic 1278": "au-6swqd", "KIIS 1023": "au-vb8j4", "Mix 104.9": "au-bje6w", "Mix 106.3": "au-wkngp", "Mix 94.5": "au-3ehps", "Nova 100": "au-5kc4q", "Nova 106.9": "au-9s7g3", "Nova 919": "au-6m5b5",
    "Nova 93.7": "au-v81fs", "Nova 96.9": "au-cayx4", "RSN927": "au-7nft6", "RSN xtra": "RSN Xtra", "RadioTAB": "au-g1d0b", "SEN Track": "au-6z2b6", "Sky Sports Radio": "au-v7nc1",
    "Smooth FM 91.5": "au-5yf38", "Smooth FM 95.3": "au-ztfdj", "The Fox 101.9": "au-rg982", "Triple M 104.5": "au-63dpc", "Triple M 104.7": "au-7cvv5", "Triple M 104.9": "au-26q7r",
    "Triple M 105.1": "au-cnqw5", "triple j": "au-v0sxs", "7HO Classic Hits": "7HO Classic Hits", "CW Remix": "Chemist Warehouse Remix", "MMM Classic Rock": "Triple M Classic Rock", "SBS 1": "SBS Radio 1",
    "SBS 2": "SBS Radio 2", "Unearthed": "triple j Unearthed", "ABC Kids listen": "ABC Kids listen", "Oldskool 80s": "Oldskool 80s Hits", "Oldskool 90s": "Oldskool 90s Hits",
    "60s Goulburn": "60s Music", "60s Perth": "60s Music", "70s Perth": "70s Music", "60s Canberra": None, "70s Goulburn": None, "GOLD 80s Perth": "GOLD 80s", "iHeart Countdown": "iHeartRadio Countdown",
    "ABC AFL": None, "ABC AFL Extra": None, "The Rock": "The Rock"}
# Ids of the file that Wikipedia's table and the order on the air give to another programme: 126B is KIIS 90s, 125B Nova Throwbacks.
WRONG = {"126B", "125B", "125C"}
# host: country, whose file, our names, ensembles: None = as the file says; "" = the ids only, the file has ensembles of an earlier network; confidence
HOSTS = {
    "radiodns.radioapi.io": ("au", "All In Media for Commercial Radio & Audio, ABC and SBS", AU, None, 3),
    "evropa2.rdns.actve.net": ("cz", "Active Radio (Evropa 2)", {"Rádio EVROPA 2": "Evropa 2"}, None, 3),
    "frekvence1.rdns.actve.net": ("cz", "Active Radio (Frekvence 1)", {"FREKVENCE 1": "Frekvence 1"}, None, 3),
    "bonton.rdns.actve.net": ("cz", "Active Radio (Radio Bonton)", {"Rádio BONTON": "Radio Bonton"}, None, 3),
    "freshradio.cz": ("cz", "Fresh radio", {"Fresh radio Ostrava": "Fresh radio"}, "", 3),
    "heyradio.cz": ("cz", "Hey Radio", {"Hey Rádio": "Hey Radio"}, "", 3),
    "radiocolor.cz": ("cz", "COLOR Music Radio", {"COLOR Music Radio": "Radio Color"}, "", 3),
    "radiodns.radiounited.cz": ("cz", "Radio United Broadcasting", {"Radio Kiss": "KISS", "Signál Radio": "Signál Rádio"}, "", 3),
    "rdns.rmf24.pl": ("pl", "RMF24", {}, None, 3),
    "rdns.strefa.fm": ("pl", "Radio Strefa FM", {"Radio STREFA FM": "Radio Strefa FM"}, None, 3),
    "metadata-rpo-7c-zuid.broadcastpartners.nl": ("nl", "Broadcast Partners, for the stations of the regional multiplex 7C Zuid", {"RadioJND": "Radio JND"}, None, 3),
    "radiodns.frequence3.com": ("fr", "Fréquence 3", {"Frequence 3": "Fréquence 3"}, None, 3),
    # Received in the ensemble 5046 with another second digit (5970, 598A, 5973): the file has one code for all, so 1, and not for that ensemble.
    "belllaemonella.it": ("it", "Radio Bellla & Monella", {"Radio BeM": "Radio Bellla & Monella"}, "5022 5028 503D 5067 506F", 1),
    "marilu.it": ("it", "Radio Marilù", {"Radio Marilu": "Radio Marilù"}, "5021 503D", 1),
    "piterpan.it": ("it", "Radio Piterpan", {}, "500C 5022 503D 505A 5067 506F 5082 50A0", 1),
    "vibrafm.it": ("it", "Vibra FM", {"Radio Vibra Fm": "Vibra FM"}, "503D", 1),
    "rdns.radiotaormina.it": ("it", "Radio Taormina", {}, "", 3),  # its ensemble id is a placeholder
    "rdns.aiir.net": ("it", "Aiir, for 3NGINE Radio", {"3NGINE Radio": "3NGINE Radio"}, None, 3),  # its other services: Britain's are in Ofcom's table
    "rdns.mediaonegroup.ch": ("ch", "MediaOne Group", {"Lac": "Radio Lac"}, None, 3),
    "upradio.be": ("be", "UP Radio", {"UP RADIO": "UP Radio", "PASSION FM": "Passion FM", "VITAMINE": "Radio VITAMINE"}, None, 3),
    "rockantenne.hamburg": ("de", "ROCK ANTENNE Hamburg", {"ROCK ANTENNE HH": "ROCK ANTENNE Hamburg"}, None, 3),
    "radioin102.it": ("it", "Radio In", {"Radio In Sicilia": "Radio In"}, None, 3),
}
LANG = {"au": "en", "cz": "cs", "pl": "pl", "nl": "nl", "fr": "fr", "it": "it", "ch": "fr", "be": "fr", "de": "de"}
ECC = {"au": "F0", "cz": "E2", "pl": "E2", "nl": "E3", "fr": "E1", "it": "E0", "ch": "E1", "be": "E0", "de": "E0"}
YAML = {"au": dict(dab_level="major", dab_basis="The commercial services, ABC and SBS of the mainland capitals, Canberra, Darwin, Hobart, Gold Coast and Mandurah in the broadcasters' own service file; community radio is missing",
                   notes="RDS is used by many stations, but nobody allocates or registers the PI codes, some stations send FFFF or change them, and no open list exists: pi is empty, use frequency and site. DAB+: ensembles.csv and "
                         "dabtx.csv hold ACMA's 23 multiplexes and 63 transmitters (July 2026) by licence number, with the ensemble id where scans show which it is. Names: conf 2 where Wikipedia's list and ACMA agree on "
                         "call sign or place and frequency; elsewhere the call sign stands as the name; relays with a licence number as name are narrowcast services ACMA lists without a call sign.")}


def programmes(host, heard):
    cc, _, names, only, conf = HOSTS[host]
    path = os.path.join(SI, host + ".xml")
    src = f"{cc}-{plain(host)}-radiodns"
    found, claims = {}, collections.defaultdict(set)
    for s in si(path):
        name = names.get(s["medium"], s["medium"]) if s["medium"] in names else s["medium"]
        if s["dab"] and name:
            for gcc, eid, sid in s["dab"]:
                if host == "rdns.aiir.net" and name not in names:
                    continue
                assert gcc[1:] == ECC[cc], (host, gcc)
                claims[sid.upper()].add(name)
                found.setdefault(name, []).append((sid.upper(), eid.upper(), s["medium"]))
    out = []
    for name, rows in found.items():
        p = dict(name=name, like=name if re.match(r"[a-z]{2}-[0-9a-z]{5}$", name) else "", lang=LANG[cc], rows=[])
        for sid, eid, medium in sorted(set(rows)):
            if len(claims[sid]) > 1:  # two programmes with one id: one is a slip of the file
                print(host, sid, "left out:", " / ".join(sorted(claims[sid])))
                continue
            if cc == "au" and sid in WRONG or only and eid not in only.split():
                continue
            label = next((x for x in sorted(heard) if plain(x) == plain(medium)), "")
            p["rows"].append(dict(sid=sid, eid="" if only == "" else eid, conf=conf, src=src, label=label, label_src=dab.SCANS))
        if p["rows"]:
            out.append(p)
    return out


def main(only):
    by = collections.defaultdict(list)
    for host, h in HOSTS.items():
        by[h[0]].append(host)
    for cc, hosts in by.items():
        if only and cc not in only:
            continue
        heard = set().union(set(), *(x[3] for x in dab.scans(cc)))
        all_, own, date = [], set(), ""
        for host in hosts:
            path = os.path.join(SI, host + ".xml")
            data = open(path, "rb").read()
            assert b"radiodns.org/terms" not in data, host
            url, date = open(path[:-4] + ".url", encoding="utf-8").read().strip(), cached_date(path)
            own.add(dab.source(f"{cc}-{plain(host)}-radiodns", f"RadioDNS service information of {HOSTS[host][1]}", HOSTS[host][1], url, "broadcaster", date, terms=SI_TERMS))
            all_ += programmes(host, heard)
        known = {e["eid"] for e in dab.db.read(cc, "ensembles") if e["src"] not in own}
        ens = {r["eid"]: dict(eid=r["eid"], src=r["src"]) for p in all_ for r in p["rows"] if r["eid"] and r["eid"] not in known}
        dab.write(cc, ECC[cc], own, all_, list(ens.values()), yaml=dict(YAML[cc], dab_as_of=date) if cc in YAML else None)


if __name__ == "__main__":
    main(sys.argv[1:])
