"""Germany: the state media authorities' public-value audio list (PI, frequencies, SId, ensemble per area; an .xlsx) and the
broadcasters' RadioDNS files where these are open. Needs openpyxl.  python tools/importers/de_medienanstalten.py; de_dns.py; and once more"""
import collections
import json
import os
import re

import openpyxl

from euwest_lib import Build, SI_TERMS, cached, cached_date, plain, si, si_url, source

LANDS = {"Baden-Württemberg": "DE-BW", "Bayern": "DE-BY", "Berlin": "DE-BE", "Brandenburg": "DE-BB", "Bremen": "DE-HB", "Hamburg": "DE-HH",
         "Hessen": "DE-HE", "Mecklenburg-Vorpommern": "DE-MV", "Niedersachsen": "DE-NI", "Nordrhein-Westfalen": "DE-NW", "Rheinland-Pfalz": "DE-RP",
         "Saarland": "DE-SL", "Sachsen": "DE-SN", "Sachsen-Anhalt": "DE-ST", "Schleswig-Holstein": "DE-SH", "Thüringen": "DE-TH"}

# code: name as the broadcaster writes it | network. Codes not here take the list's own name.
NAMES = """
D311 Bayern 1 | Bayern 1
D411 Bayern 1 Oberbayern | Bayern 1
D711 Bayern 1 Mainfranken | Bayern 1
D811 Bayern 1 Niederbayern/Oberpfalz | Bayern 1
D911 Bayern 1 Schwaben | Bayern 1
D312 Bayern 2
D313 Bayern 3
D314 BR-Klassik
D316 BR Schlager
D321 rbb 88.8
D331 Antenne Brandenburg | Antenne Brandenburg
D431 Antenne Brandenburg Potsdam | Antenne Brandenburg
D531 Antenne Brandenburg Cottbus | Antenne Brandenburg
D631 Antenne Brandenburg Frankfurt (Oder) | Antenne Brandenburg
D731 Antenne Brandenburg Prenzlau | Antenne Brandenburg
D831 Antenne Brandenburg Perleberg | Antenne Brandenburg
D332 radioeins | radioeins
D532 radioeins Cottbus | radioeins
D632 radioeins Frankfurt (Oder) | radioeins
D324 COSMO | COSMO
D343 COSMO | COSMO
D496 COSMO | COSMO
D361 hr1 | hr1
D461 hr1 Südhessen | hr1
D561 hr1 Nordhessen | hr1
D661 hr1 Osthessen | hr1
D761 hr1 Mittelhessen | hr1
D861 hr1 Rhein-Main | hr1
D362 hr2-kultur
D363 hr3 | hr3
D463 hr3 Südhessen | hr3
D563 hr3 Nordhessen | hr3
D663 hr3 Osthessen | hr3
D763 hr3 Mittelhessen | hr3
D863 hr3 Rhein-Main | hr3
D364 hr4 | hr4
D464 hr4 Südhessen | hr4
D564 hr4 Nordhessen | hr4
D664 hr4 Osthessen | hr4
D764 hr4 Mittelhessen | hr4
D864 hr4 Rhein-Main | hr4
D366 YOU FM
D367 hr-iNFO
D3A5 DASDING | DASDING
D3B5 UNSERDING
D368 HIT RADIO FFH | HIT RADIO FFH
D468 HIT RADIO FFH | HIT RADIO FFH
D568 HIT RADIO FFH | HIT RADIO FFH
D668 HIT RADIO FFH | HIT RADIO FFH
D768 HIT RADIO FFH | HIT RADIO FFH
D868 HIT RADIO FFH | HIT RADIO FFH
D968 HIT RADIO FFH | HIT RADIO FFH
1364 80er-Radio harmony
D371 NDR 1 Radio MV | NDR 1 Radio MV
D471 NDR 1 Radio MV Schwerin | NDR 1 Radio MV
D571 NDR 1 Radio MV Rostock | NDR 1 Radio MV
D671 NDR 1 Radio MV Greifswald | NDR 1 Radio MV
D771 NDR 1 Radio MV Neubrandenburg | NDR 1 Radio MV
D381 NDR 1 Niedersachsen | NDR 1 Niedersachsen
D481 NDR 1 Niedersachsen Hannover | NDR 1 Niedersachsen
D581 NDR 1 Niedersachsen Lüneburg | NDR 1 Niedersachsen
D681 NDR 1 Niedersachsen Oldenburg | NDR 1 Niedersachsen
D781 NDR 1 Niedersachsen Osnabrück | NDR 1 Niedersachsen
D881 NDR 1 Niedersachsen Braunschweig | NDR 1 Niedersachsen
D3E1 NDR 1 Welle Nord | NDR 1 Welle Nord
D4E1 NDR 1 Welle Nord Kiel | NDR 1 Welle Nord
D5E1 NDR 1 Welle Nord Flensburg | NDR 1 Welle Nord
D6E1 NDR 1 Welle Nord Heide | NDR 1 Welle Nord
D7E1 NDR 1 Welle Nord Lübeck | NDR 1 Welle Nord
D8E1 NDR 1 Welle Nord Norderstedt | NDR 1 Welle Nord
D382 NDR 2 | NDR 2
D582 NDR 2 Hamburg | NDR 2
D782 NDR 2 Mecklenburg-Vorpommern | NDR 2
D882 NDR 2 Niedersachsen | NDR 2
DE82 NDR 2 Schleswig-Holstein | NDR 2
D384 NDR Info | NDR Info
D584 NDR Info | NDR Info
D784 NDR Info | NDR Info
D884 NDR Info | NDR Info
DE84 NDR Info | NDR Info
DF84 NDR Info Spezial
D392 WDR 2 | WDR 2
D492 WDR 2 Aachen | WDR 2
D592 WDR 2 Ostwestfalen-Lippe | WDR 2
D692 WDR 2 Ruhrgebiet | WDR 2
D792 WDR 2 Rhein-Ruhr | WDR 2
D992 WDR 2 Rheinland | WDR 2
DA92 WDR 2 Münsterland | WDR 2
DB92 WDR 2 Südwestfalen | WDR 2
DC92 WDR 2 Bergisches Land | WDR 2
D394 WDR 4 | WDR 4
D494 WDR 4 Aachen | WDR 4
D594 WDR 4 Ostwestfalen-Lippe | WDR 4
D694 WDR 4 Ruhrgebiet | WDR 4
D794 WDR 4 Rhein-Ruhr | WDR 4
D994 WDR 4 Rheinland | WDR 4
DA94 WDR 4 Münsterland | WDR 4
DB94 WDR 4 Südwestfalen | WDR 4
DF91 1LIVE DIGGI
DF95 WDR Maus
DF96 WDR Event
D301 SWR1 Baden-Württemberg | SWR1
D3A1 SWR1 Rheinland-Pfalz | SWR1
D3A6 SWR Aktuell
D704 SWR4 Tübingen | SWR4
D804 SWR4 Karlsruhe | SWR4
D904 SWR4 Stuttgart | SWR4
DA04 SWR4 Friedrichshafen | SWR4
DB04 SWR4 Freiburg | SWR4
DC04 SWR4 Mannheim | SWR4
DD04 SWR4 Heilbronn | SWR4
DE04 SWR4 Ulm | SWR4
D6A4 SWR4 | SWR4
D7A4 SWR4 | SWR4
DAA4 SWR4 | SWR4
D3B3 SR 3 Saarlandwelle
D3C2 MDR JUMP
D3C3 MDR KULTUR
D3D3 MDR TWEENS
D3D4 MDR SPUTNIK
D3D5 MDR AKTUELL
D3D6 MDR KLASSIK
D4C1 MDR SACHSEN Dresden | MDR SACHSEN
D5C1 MDR SACHSEN Chemnitz | MDR SACHSEN
D8C1 MDR SACHSEN Chemnitz | MDR SACHSEN
D6C1 MDR SACHSEN Leipzig | MDR SACHSEN
D7C1 MDR SACHSEN Bautzen | MDR SACHSEN
D7C4 MDR SACHSEN Sorbisches Programm | MDR SACHSEN
D4D1 MDR SACHSEN-ANHALT | MDR SACHSEN-ANHALT
D5D1 MDR SACHSEN-ANHALT | MDR SACHSEN-ANHALT
D6D1 MDR SACHSEN-ANHALT | MDR SACHSEN-ANHALT
D7D1 MDR SACHSEN-ANHALT | MDR SACHSEN-ANHALT
D4F1 MDR THÜRINGEN | MDR THÜRINGEN
D5F1 MDR THÜRINGEN | MDR THÜRINGEN
D6F1 MDR THÜRINGEN | MDR THÜRINGEN
D7F1 MDR THÜRINGEN | MDR THÜRINGEN
D4D7 MDR SCHLAGERWELT Thüringen | MDR SCHLAGERWELT
D5D7 MDR SCHLAGERWELT Sachsen-Anhalt | MDR SCHLAGERWELT
D6D7 MDR SCHLAGERWELT Sachsen | MDR SCHLAGERWELT
D210 Deutschlandfunk
D220 Deutschlandfunk Kultur
D230 Deutschlandfunk Nova
D240 Dokumente und Debatten
D3C8 RADIO PSR | RADIO PSR
D4C8 RADIO PSR | RADIO PSR
D5C8 RADIO PSR | RADIO PSR
D6C8 RADIO PSR | RADIO PSR
D3C9 HITRADIO RTL Sachsen | HITRADIO RTL Sachsen
D4C9 HITRADIO RTL Sachsen | HITRADIO RTL Sachsen
D5C9 HITRADIO RTL Sachsen | HITRADIO RTL Sachsen
D6C9 HITRADIO RTL Sachsen | HITRADIO RTL Sachsen
D7C9 HITRADIO RTL Sachsen | HITRADIO RTL Sachsen
D8C9 HITRADIO RTL Sachsen | HITRADIO RTL Sachsen
D3CE ENERGY Sachsen | ENERGY
D4CE ENERGY Sachsen | ENERGY
D5CE ENERGY Sachsen | ENERGY
D6CE ENERGY Sachsen | ENERGY
D7CE ENERGY Sachsen | ENERGY
101A ENERGY München | ENERGY
DE19 ENERGY Nürnberg | ENERGY
1309 ENERGY Stuttgart | ENERGY
132F ENERGY Berlin | ENERGY
1342 ENERGY Bremen | ENERGY
1442 ENERGY Bremen | ENERGY
1B16 ENERGY Hamburg | ENERGY
1B98 ENERGY NRW | ENERGY
D3A9 bigFM | bigFM
100F bigFM | bigFM
145A bigFM Hamburg/Niedersachsen | bigFM
146A bigFM Hessen | bigFM
1EBC bigFM Saarland | bigFM
D3E8 R.SH
D7E8 R.SH
D3E9 delta radio
D3EA RADIO BOB! Schleswig-Holstein | RADIO BOB!
D7EA RADIO BOB! Schleswig-Holstein | RADIO BOB!
D46A RADIO BOB! | RADIO BOB!
15DD RADIO BOB! | RADIO BOB!
D319 ROCK ANTENNE Bayern | ROCK ANTENNE
121B ROCK ANTENNE | ROCK ANTENNE
D308 Radio Regenbogen
D30A HITRADIO ANTENNE 1
D30B Radio 7
D30C die neue welle
D40C die neue welle
D50C die neue welle
D60C die neue welle
D80C die neue welle
D70D Radio Ton
DA0D Radio Ton
DB0D Radio Ton
DC0D Radio Ton
DD0D Radio Ton
130B ANTENNA BW
100D Schwarzwaldradio
D32B 94,3 rs2
D32C Berliner Rundfunk 91.4
D42A 104.6 RTL
D52F 105'5 Spreeradio
D0DB 89.0 RTL
D369 planet radio
D409 sunshine live
15DC sunshine live
1057 80s80s
D378 80s80s
12E9 90s90s
14C4 90s90s Sachsen
101B 95.5 Charivari
D01D Radio LORA München
1072 98.6 charivari
1024 98.8 KISS FM
102B METROPOL FM
1024 98.8 KISS FM
10B2 JAM FM
1023 STAR FM
1B85 STAR FM Nordrhein-Westfalen
1219 Absolut Bella
121D OLDIE ANTENNE
1458 OLDIE ANTENNE
1469 OLDIE ANTENNE
1AC8 OLDIE ANTENNE
1229 RTL RADIO
1298 TOGGO Radio
105E ByteFM
1459 ByteFM
1B2E Radio TEDDY
14E6 Ostseewelle HIT-RADIO Mecklenburg-Vorpommern
1888 Radio Nordseewelle
1082 Radio Okerwelle
1CA4 Antenne Bad Kreuznach / Antenne Idar-Oberstein
1CA5 Antenne Pirmasens / Antenne Zweibrücken
14AB Antenne Mainz
14C3 VOGTLAND RADIO
D3B8 RADIO SALÜ
1EBA RADIO SALÜ
D3B9 CLASSIC ROCK RADIO
1EBB CLASSIC ROCK RADIO
DFBA CityRadio
1EBE CityRadio Saarbrücken
D71B Radio IN
DC1B Radio Charivari Rosenheim
D0E1 Radio Lübeck
10E2 Radio Lübeck
D49E Radio Euskirchen
145D barba radio Hamburg
D51E Radio 8
15DB 1A Deutsche Hits
1019 Münchner Kirchenradio
D3D9 radio SAW
D3DA Rockland Sachsen-Anhalt
"""
REGIONAL = {"Bayern 1", "Antenne Brandenburg", "radioeins", "hr1", "hr3", "hr4", "NDR 1 Radio MV", "NDR 1 Niedersachsen", "NDR 1 Welle Nord", "NDR 2",
            "NDR Info", "WDR 2", "WDR 4", "SWR4", "MDR SACHSEN", "MDR SACHSEN-ANHALT", "MDR THÜRINGEN", "HIT RADIO FFH", "RADIO PSR", "HITRADIO RTL Sachsen", "ENERGY Sachsen"}
# Pairs of the list that contradict the station's own data or the other areas of the list: not taken.
NOT = {("1057", "Radio Gong 96.3"), ("1057", "BR Schlager"), ("101B", "LORA München"), ("D01D", "Radio Feierwerk"), ("1219", "Radio TOP FM"), ("1219", "BR24"),
       ("D312", "BR Klassik"), ("D312", "BR24"), ("D359", "Radio Neandertal"), ("D381", "NDR 2 MV"), ("D381", "NDR 1 Welle Nord HEI"), ("D384", "NDR Info Spezial"),
       ("132F", "ENERGY Hamburg"), ("D71B", "Radio Galaxy Ingolstadt"), ("D511", ""), ("D7C1", "MDR SACHSEN Sorbisch")}
WRONG_AREA = {("D711", n) for n in ("Bayern 1 Mittel- und Oberfranken", "Bayern 1 Niederbayern/Oberpfalz", "Bayern 1 Oberbayern")}
# The second station of a code: kept under its own name.
ALSO = {("D359", "ROCK ANTENNE Hamburg"): "ROCK ANTENNE Hamburg | ROCK ANTENNE"}
PUBLIC = (("BR", r"Bayern \d|BR[- ]|BR24|PULS", "Bayerischer Rundfunk"), ("hr", r"hr\d|hr-|YOU FM", "Hessischer Rundfunk"), ("mdr", r"MDR ", "Mitteldeutscher Rundfunk"),
          ("ndr", r"NDR |N-JOY", "Norddeutscher Rundfunk"), ("rb", r"Bremen (Eins|Zwei|Vier|NEXT)", "Radio Bremen"),
          ("rbb", r"rbb|radio3|radioeins|Fritz|Antenne Brandenburg", "Rundfunk Berlin-Brandenburg"), ("sr", r"SR |AntenneSaar|UNSERDING", "Saarländischer Rundfunk"),
          ("swr", r"SWR|DASDING$", "Südwestrundfunk"), ("wdr", r"1LIVE|WDR|COSMO", "Westdeutscher Rundfunk"), ("dlr", r"Deutschlandfunk|Dokumente und", "Deutschlandradio"))
# Public broadcasters' files at *.radiodns.ard.de and Radio Okerwelle's are closed to programs (robots.txt), and ARD's sites reserve
# automated collection: never read. Their addresses, which DNS gives, are links; what DNS says of a code is in dns.json (de_dns.py).
CLOSED = re.compile(r"\.ard\.de$|okerwelle\.de$")
ADDRESS = {"okerwelle.de": "live.okerwelle.de"}
FILES = [("de-dlr-radiodns", "dlf.rdns.deutschlandradio.de", "Deutschlandradio"),
         ("de-ffh-radiodns", "ffh.de", "Radio/Tele FFH"), ("de-harmony-radiodns", "harmonyfm.de", "Radio/Tele FFH"), ("de-planet-radiodns", "planetradio.de", "Radio/Tele FFH"),
         ("de-dienewelle-radiodns", "die-neue-welle.org", "die neue welle"), ("de-ohr-radiodns", "funkhaus_ortenau64228.radiodns.metadata.radio", "Funkhaus Ortenau"),
         ("de-radioton-radiodns", "radioton.de", "Radio Ton"), ("de-antenne-radiodns", "antenne.de", "ANTENNE BAYERN"), ("de-rockantenne-radiodns", "rockantenne.de", "ROCK ANTENNE")]
# What the broadcasters' own files call the same station differently from the list; for codes only they know.
HEX = re.compile(r"\b[0-9A-Fa-f]{4}\b")


def registered(b, blocks, unnamed):
    """What DNS says of the codes of broadcasters whose files are closed: ensembles and base codes the list lacks (conf 2: the list has
    the programme or its regional codes, the broadcaster registered the code), and the file's address as a link."""
    answers = {}
    for name in ("dns_cache.json", "dns_de.json"):
        if os.path.exists(cached(name)):
            with open(cached(name), encoding="utf-8") as f:
                answers.update((q, a if isinstance(a, list) else [a]) for q, a in json.load(f).items() if a and ".de0." in q)
    src = source("de-radiodns-names", "DNS answers below radiodns.org for codes of German broadcasters", "RadioDNS and the broadcasters", "https://radiodns.org/", "observation", "2026-12-28",
                 terms="Answers of the public DNS to single questions; the files at the addresses are not read")
    of_code = collections.defaultdict(set)
    for (k, pi, _, _) in b._fm:
        of_code[pi].add(k)
    for (k, s, _, _) in b._dab:
        of_code[s].add(k)
    listed = {(s, e) for (_, s, _, e) in b._dab}
    seen_eids = {e for _, e in listed}
    for q, hosts in sorted(answers.items()):
        host = next((h for h in hosts if CLOSED.search(h)), "")
        p = q.split(".")
        code = p[1].upper()
        if not host:
            continue
        if p[3] == "fm" and code not in of_code and code[1] == "3":
            # The base code of a regional network, on a frequency the list gives for it.
            nets = {b.st[k].get("network") or k for (k, pi, f, _) in b._fm if pi and f == int(p[0]) * 10 and pi[0] + pi[2:] == code[0] + code[2:]}
            if len(nets) == 1 and b.st[min(nets)].get("regional"):
                b.fm(min(nets), code, 0, src, 2, "2026-12-28")
        elif p[4:5] == ["dab"] and len(of_code[code]) == 1 and (code, p[2].upper()) not in listed:
            eid = p[2].upper()
            b.dab(min(of_code[code]), code, "E0", eid, src, 2, "2026-12-28")
            if eid not in seen_eids and len(unnamed[code]) == 1:
                blocks[eid][min(unnamed[code])] += 1
        for k in of_code.get(code, ()):
            b.link(k, "radiodns_si", f"https://{ADDRESS.get(host, host)}/radiodns/spi/3.1/SI.xml", src, "2026-12-28", format="application/xml", note="address only, closed to programs")


def main():
    b = Build("de", "de")
    names = {}
    for line in NAMES.strip().splitlines():
        code, _, rest = line.partition(" ")
        name, _, net = rest.partition("|")
        names[code] = (name.strip(), net.strip())
    path = cached("dl", "pva3.xlsx")
    seen = cached_date(path)
    lst = source("de-medienanstalten-pv", "Public-Value-Audio, Gesamtdokument V3 (2026-11-27): programmes, PI codes, frequencies, DAB service ids per area",
                 "die medienanstalten", "https://www.die-medienanstalten.de/public-value", "regulator", seen,
                 terms="Official recommendation under Medienstaatsvertrag 84(5), published for makers of receivers and user interfaces to build in; codes and frequencies read as facts")
    book = openpyxl.load_workbook(path, data_only=True)
    land = {r[1]: LANDS[r[0]] for r in book["Übersicht PV-Gebiete"].iter_rows(values_only=True) if r[0] in LANDS}
    rows = []
    for sheet in book:
        rs = list(sheet.iter_rows(values_only=True))
        if rs and rs[0][0] == "Gebiet":
            rows += [["" if c is None else str(c).strip() for c in list(r)[:12]] + [land.get(sheet.title.strip()) or land[str(r[0]).strip()]] for r in rs[1:] if r[3]]
    votes = collections.defaultdict(collections.Counter)
    for r in rows:
        for code in HEX.findall(r[6]) + HEX.findall(r[8]):
            if (code.upper(), r[3]) not in NOT:
                votes[code.upper()][re.sub(r"\s+", " ", r[3])] += 1

    def owner(name):
        return next((o for _, p, o in PUBLIC if re.match(p, name)), "")

    def of(code, listed, src, conf, day):
        """The station of a code: our name table, else the list's most used name."""
        if (code, listed) in ALSO:
            name, _, net = ALSO[(code, listed)].partition("|")
        elif code in names:
            name, net = names[code]
        else:
            name, net = (votes[code].most_common(1)[0][0] if votes[code] else listed), ""
        name, net = name.strip(), net.strip()
        parent = b.network(net, src, conf, day, regional=net in REGIONAL, owner=owner(net), languages="de") if net else ""
        return b.station(name, src, conf, day, owner=owner(name), languages="tr" if name == "METROPOL FM" else "de", network=parent if plain(net) != plain(name) else "")

    for sid, dom, publisher in FILES:
        p = cached("si", dom + ".xml")
        day = cached_date(p)
        services = [d for d in si(p) if d["fm"] or d["dab"]]
        src = source(sid, f"RadioDNS service information of {publisher}", publisher, si_url(p), "broadcaster", day, terms=SI_TERMS)
        for d in services:
            for g, pi, f in d["fm"]:
                if g[1:] == "E0" and pi[0] in "D1":
                    k = of(pi, d["long"] or d["medium"], src, 3, day)
                    b.fm(k, pi, f if 87500 <= f <= 108000 else 0, src, 3, day)
                    b.link(k, "radiodns_si", si_url(p), src, day, format="application/xml")
            for g, eid, s in d["dab"]:
                if g[1:] == "E0" and s[0] in "D1":
                    k = of(s, d["long"] or d["medium"], src, 3, day)
                    b.dab(k, s, "E0", eid, src, 3, day)
                    b.link(k, "radiodns_si", si_url(p), src, day, format="application/xml")
    odd = []
    blocks, unnamed = collections.defaultdict(collections.Counter), collections.defaultdict(set)
    for r in rows:
        name = re.sub(r"\s+", " ", r[3])
        pis = [c.upper() for c in HEX.findall(r[6])]
        sids = [c.upper() for c in HEX.findall(r[8])]
        freqs = [round(float(f.replace(",", ".")) * 10) * 100 for f in re.findall(r"(?<!\d)\d{2,3}(?:[.,]\d)?(?!\d)", r[7])]
        eids = [e.upper() for e in re.findall(r"\b1[0-9A-Fa-f]{3}\b", r[10])]
        blk = re.findall(r"\b\d{1,2}[A-D]\b", r[11])
        for i, e in enumerate(eids):
            for x in (blk if len(eids) == 1 else blk[i:i + 1] if len(blk) == len(eids) else []):
                blocks[e][x] += 1
        for pi in pis[:1]:
            if (pi, name) in NOT or pi[0] not in "D1":
                odd.append((pi, name))
                continue
            known = plain(names[pi][0]) if pi in names else plain(votes[pi].most_common(1)[0][0])
            k = of(pi, name, lst, 3, seen)
            for f in freqs:
                if 87500 <= f <= 108000:
                    b.fm(k, pi, f, lst, 3, seen, region=r[12])
            if not freqs:
                b.fm(k, pi, 0, lst, 3, seen)
        for pi in pis[1:]:  # the same area's other codes: the regional one beside the network's
            if (pi, name) not in NOT and pi[0] in "D1":
                b.fm(of(pi, name, lst, 3, seen), pi, 0, lst, 3, seen)
        for s in sids:
            if (s, name) in NOT or (s, name) in WRONG_AREA or s[0] not in "D1":
                odd.append((s, name))
                continue
            k = of(s, name, lst, 3, seen)
            for e in eids:
                b.dab(k, s, "E0", e, lst, 3, seen)
            if not eids:
                b.dab(k, s, "E0", "", lst, 3, seen)
                unnamed[s] |= set(blk)
    registered(b, blocks, unnamed)
    for (k, s, ecc, e) in list(b._dab):
        if e:
            c = blocks.get(e, {})
            b.ensemble(ecc, e, lst if c else b._dab[(k, s, ecc, e)]["src"], seen, blocks=[x for x, n in c.items() if n > 1 or len(c) == 1])
    # Not on the list: Klassik Radio, national on FM and in the first national ensemble.
    wd = source("de-wikidata", "Wikidata, broadcast radio bearer URIs (P7576)", "Wikidata", "https://www.wikidata.org/wiki/Property:P7576", "open-data", "2026-12-28", "CC0-1.0", "CC0")
    k = b.station("Klassik Radio", wd, 2, "2026-12-28", website="https://www.klassikradio.de/", genre="classical", languages="de", owner="Klassik Radio AG")
    b.fm(k, "D75B", 0, wd, 2, "2026-12-28")
    b.dab(k, "D75B", "E0", "10BC", wd, 2, "2026-12-28")
    print("not taken:", sorted(set(odd)))
    b.write({"code": "DE", "name": "Germany", "rds": "yes", "fm_low_khz": "87500", "fm_high_khz": "108000", "fm_step_khz": "100",
             "fm_level": "major", "fm_as_of": seen,
             "fm_basis": "The state media authorities' public-value list of 2026-11-27 (every public programme and the private ones with that status, with PI and frequencies per area) and the private broadcasters' open RadioDNS files",
             "am_level": "none", "dab_level": "major", "dab_as_of": seen, "dab_basis": "The same list and files: service and ensemble ids of both national ensembles, the public ones and the listed private programmes",
             "notes": "ARD's own files and pages are closed to programs, so SWR4 in Rhineland-Palatinate, MDR SACHSEN-ANHALT and MDR THÜRINGEN are one station each, not one per studio. Missing: private stations without public-value status and most campus and citizen radios. Frequencies are those named for an area, not every relay. No PS or DAB label: the sources do not give them as sent. The large medium and long wave transmitters are closed; small ones are not listed."})


if __name__ == "__main__":
    main()
