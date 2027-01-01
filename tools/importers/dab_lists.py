"""DAB services from short published lists: a regulator's or a broadcaster's table of service ids, written down in dab_lists.txt, one line a service.

    python tools/importers/dab_lists.py [cc ...]        after the country's other importers

A line: country|source|confidence|service id|ensemble ids|our name|label as received (checked against the scans)|language|short label. A name we already have is that station.
A line that begins with ensemble: ensemble|country|source|ensemble id|label|blocks|area."""
import collections
import os
import re
import sys

import dab_services as dab

HERE = os.path.dirname(os.path.abspath(__file__))
ECC = {"cz": "E2", "it": "E0", "no": "E2", "dk": "E1", "se": "E3", "pl": "E2", "es": "E2", "au": "F0", "be": "E0", "nl": "E3", "ch": "E1", "de": "E0", "fr": "E1", "si": "E4", "hu": "E0"}
SOURCES = {
    "cz-ctu-dab": dict(title="Identifikátory služby zemského rozhlasového vysílání (service ids of DAB+ programmes), 8 June 2026", publisher="Český telekomunikační úřad (ČTÚ)",
                       url="https://ctu.gov.cz/sites/default/files/obsah/identifikatory_dab_08_06_2026.pdf", kind="regulator", fetched="2026-12-29",
                       terms="The regulator's published table, meant for the operators of the networks; ids read as facts. No terms against reuse found (1 page read, 2026-12-29)"),
    "cz-pi-is-sid": dict(title="Decree 155/2005 Sb. as changed by 103/2018 Sb.: the PI code is the service id of terrestrial digital radio", publisher="Czech Republic (Sbírka zákonů)",
                         url="https://www.epravo.cz/top/zakony/sbirka-zakonu/vyhlaska-ze-dne-31-kvetna-2018-kterou-se-meni-vyhlaska-c-1552005-sb-o-zpusobu-tvorby-volacich-znacek-identifikacnich-cisel-a-kodu-jejich-pouzivani-a-o-druzich-radiokomunikacnich-sluzeb-pro-ktere-jsou-vyzadovany-22141.html",
                         kind="regulator", fetched="2026-12-29", licence="LicenseRef-public-domain",
                         terms="Official text of a law, free of copyright. Used with CTU's FM table (cz-ctu), which has the PI codes, for programmes that scans (onair-channels) show on DAB+"),
    "cz-wikipedia-dab": dict(title="Articles of the Czech Wikipedia on the DAB+ multiplexes: programmes, labels, service and ensemble ids", publisher="Wikipedia contributors",
                             url="https://cs.wikipedia.org/wiki/Digital_Audio_Broadcasting", kind="contribution", licence="CC-BY-SA-4.0", fetched="2026-12-29",
                             terms="CC BY-SA 4.0. Ids and labels read from the tables of the article and of the articles on the single multiplexes; they cite no hobby list"),
    "au-wikipedia-dab": dict(title="Digital radio in Australia: service ids", publisher="Wikipedia contributors", url="https://en.wikipedia.org/wiki/Digital_radio_in_Australia", kind="contribution",
                             licence="CC-BY-SA-4.0", fetched="2026-12-29", terms="CC BY-SA 4.0. Names and service ids read from the tables of the article"),
    "fr-tdf-dab": dict(title="Factsheet for French DAB+ Broadcast Networks (September 2023): the national multiplexes M1 and M2", publisher="TDF, at WorldDAB",
                       url="https://www.worlddab.org/public_document/file/1617/France_DAB__Broadcast_Networks.pdf", kind="broadcaster", fetched="2026-12-29",
                       terms="Sheet the network operator publishes for makers of receivers; programmes, ensemble ids and the rule for the service id read as facts. No terms against reuse found (2 pages read, 2026-12-29)"),
    "it-dabitalia-factsheet": dict(title="Factsheet for the national commercial DAB network operated by DAB Italia (September 2024)", publisher="DAB Italia, at WorldDAB",
                                   url="https://www.worlddab.org/public_document/file/1655/Italy_DAB__Broadcast_Networks.pdf", kind="broadcaster", fetched="2026-12-29",
                                   terms="Sheet the network operator publishes for makers of receivers; programmes and ids read as facts. No terms against reuse found (2 pages read, 2026-12-29)"),
    "ch-worlddab-factsheet": dict(title="Factsheet for Swiss DAB+ broadcast networks, v9 (June 2022)", publisher="SRG SSR, SwissMediaCast, digris, at WorldDAB",
                                  url="https://www.worlddab.org/public_document/file/1507/Swiss_DAB__Broadcast_Networks_v9_.pdf", kind="broadcaster", fetched="2026-12-29",
                                  terms="Sheet the network operators publish for makers of receivers; names, channels and ids of the ensembles read as facts. No terms against reuse found (2 pages read, 2026-12-29)"),
    "pl-wikipedia-dab": dict(title="Digital Audio Broadcasting (Polish Wikipedia): service ids of Polskie Radio's programmes", publisher="Wikipedia contributors",
                             url="https://pl.wikipedia.org/wiki/Digital_Audio_Broadcasting", kind="contribution", licence="CC-BY-SA-4.0", fetched="2026-12-29",
                             terms="CC BY-SA 4.0. Names and service ids read from a table of the article"),
}
YAML = {
    "fr": dict(dab_level="national", dab_as_of="2026-12-29",
               dab_basis="18 of the 26 programmes of the national multiplexes M1 and M2, their service ids by the network operator's rule that they are the FM codes; local ones only from two public RadioDNS files"),
    "pl": dict(dab_level="some", dab_as_of="2026-12-29", dab_basis="RMF24 and Radio Strefa FM from their own files; Polskie Radio's programmes from Wikipedia, confirmed by car radios (confidence 2; Czwórka and Radio Poland 1)"),
    "cz": dict(dab_level="most", dab_as_of="2026-06-08", dab_basis="CTU's table of service ids: every programme with an id of its own for DAB+; the others by the rule that the PI code is the service id",
               notes="CTU states two PIs where the regional and the national variant are both in use; both are listed. DAB: CTU's table has the programmes with an id of their own for DAB+. Programmes on air "
                     "with their FM code have confidence 2; Country Radio, Kiss, Signál, Spin and Rock Zone only where the air agrees with Wikipedia (ensemble 2024), elsewhere 1."),
}


def rows():
    out, ensembles = collections.defaultdict(list), collections.defaultdict(list)
    with open(os.path.join(HERE, "dab_lists.txt"), encoding="utf-8") as f:
        text = f.readlines()
    for line in text:
        if line.startswith("ensemble|"):
            _, cc, src, eid, label, block, area = line.rstrip("\n").split("|")
            ensembles[cc].append(dict(src=src, eid=eid, label=label, block=block, area=area))
        elif line[0] != "#" and line.strip():
            cc, src, conf, sid, eids, name, label, lang, short = (x.strip() for x in (line.rstrip("\n") + "|").split("|")[:9])
            assert re.fullmatch(r"[0-9A-F]{4}", sid), line
            out[cc].append((src, conf, sid, eids.split() or [""], name, label, lang, short))
    return out, ensembles


def main(only):
    services, ensembles = rows()
    for cc in sorted(services.keys() | ensembles):
        if only and cc not in only:
            continue
        lines = services[cc]
        heard = set().union(set(), *(x[3] for x in dab.scans(cc)))
        programmes, own = {}, set()
        for src, conf, sid, eids, name, label, lang, short in lines:
            own.add(dab.source(src, **SOURCES[src]))
            own_label = "wikipedia" in src
            if label and label not in heard and not own_label:
                print("not in the scans:", cc, label)
                label = ""
            p = programmes.setdefault(name, dict(name=name, lang=lang, rows=[]))
            p["rows"] += [dict(sid=sid, eid=e, conf=conf, src=src, label=label, short_label=short, label_src="" if own_label else dab.SCANS) for e in eids]
        own |= {dab.source(e["src"], **SOURCES[e["src"]]) for e in ensembles[cc]}
        dab.write(cc, ECC[cc], own, list(programmes.values()), ensembles[cc], yaml=YAML.get(cc))


if __name__ == "__main__":
    main(sys.argv[1:])
