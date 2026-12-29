"""Austria, DAB+: every service with its id from KommAustria's decisions on the programme bouquet of each multiplex, the transmitters from RTR's frequency book.

    python tools/importers/at_dab.py        after europe.py at

The service ids are written down below, multiplex by multiplex, from the newest decision with a table (page of data/_sources/at-kommaustria-dab.yaml);
the ensemble ids from the technical annexes of the licences. RTR's page of each multiplex II shows the same tables.
The frequency book (<cache>/at.csv) names today's programmes of each multiplex: a programme it no longer names is not here."""
import csv
import io
import os
import re

import dab_services as dab
import regions
from common import CACHE, clean, coord, dms, kw, number, plain, text_of, title

LAW, BOOK = "at-kommaustria-dab", "at-rtr-dab"
BASE = "https://www.rtr.at/files/staging/m_ent/"
# multiplex in the frequency book -> (ensemble id, label as sent, area, decision with the newest table)
MUX = {"MUX I": ("A101", "DAB+ Austria", "Austria", "6E3A4C94C83221E8C1258AD30053BCB9_KOA_4.520-23-003.pdf"),
       "MUX III": ("", "DAB+ MUX 3", "Austria", "F16ACC1361E2DAACC1258C1A003473FA_KOA_4.522-24-017.pdf"),
       "MUX II - Wien": ("", "CityMUX Wien II", "Wien", "EEF77CAEA4D97114C1258E0D002A0BF6_2026-0.259.513-6-A.pdf"),
       "MUX II - Niederösterreich und Nordburgenland": ("A302", "DAB+ MUX 2-NOE", "Niederösterreich, Nordburgenland", "61C8558B03270766C1258D94002B0969_2025-1.022.513-3-A.pdf"),
       "MUX II - Salzburg und Oberösterreich": ("A303", "DAB+ MUX 2-OS", "Salzburg, Oberösterreich", "A9EABFA028590375C1258DE200244526_2026-0.171.496-2-A.pdf"),
       "MUX II - Kärnten, Steiermark und Südburgenland": ("A304", "MUX II Kärnten, Steiermark", "Kärnten, Steiermark, Südburgenland", "002CCA6B75070D07C1258D80004A823B_2025-1.022.494-2-A.pdf"),
       "MUX II - Tirol": ("A305", "MUX II Tirol", "Tirol", "DD914C238342280DC1258D81002F6EC7_2025-1.022.421-2-A.pdf"),
       "MUX II - Vorarlberg": ("A306", "MUX II Vorarlberg", "Vorarlberg", "61305D5C13998B6AC1258D81002DD37A_2025-1.022.388-2-A.pdf")}
# Multiplex III has an ensemble of its own in each region (annexes of KOA 4.522/24-001): transmitter -> ensemble id.
THREE = {"A201": ("Wien, Niederösterreich, Nordburgenland", "WIEN 1|WIEN 8|WIEN 9|S POELTEN|SEMMERING"),
         "A202": ("Steiermark, Kärnten, Südburgenland", "GRAZ 1|BRUCK MUR 1|SCHLADMING 1|RECHNITZ|KLAGENFURT 1|WOLFSBERG 1"),
         "A203": ("Salzburg, Oberösterreich", "LINZ 1|SALZBURG"), "A204": ("Tirol", "INNSBRUCK 1"), "A205": ("Vorarlberg", "BREGENZ 1")}
# programme | our station, when it has another name | multiplex: service ids, ... | label as received
# The five ids of a programme on multiplex III belong to its five regional ensembles; which to which the decision does not say.
TABLE = """
Radio Maria Österreich||MUX I: A3DD|Radio Maria
Radio ONE||MUX I: AD2A?|#Radio ONE
ENERGY||MUX I: AC51|ENERGY
Klassik Radio||MUX I: AD53|KLASSIK RADIO
arabella MAGIC||MUX I: AD54?|arabella MAGIC
ROCK ANTENNE Österreich||MUX I: AD27|ROCK ANTENNE
ERF Süd||MUX I: AD24?|ERF Süd
jö.live||MUX I: AD56?|jö.live
88.6 - So rockt das Leben||MUX I: AC47|* 88.6 *
MEIN KINDERRADIO||MUX I: AD55|Mein Kinderradio
Radio Klassik Stephansdom||MUX I: AC52|*STEPHANSDOM*
WELLE 1||MUX I: AD58|'WELLE 1
Antenne Österreich||MUX I: AD57|Antenne Österrei
arabella HOT||MUX I: AD59|arabella HOT
Radio Flamingo||MUX I: AD5A|Radio Flamingo
oe24||MUX I: A3E0??|OE24
Radio Arabella||MUX III: ADC0 ADC1 ADC2 ADC3 ADC4|ARABELLA
Antenne HIT||MUX III: ADC5 ADC6 ADC7 ADC8 ADC9|Antenne HIT
Nostalgie||MUX III: AD63|NOSTALGIE
Beats Radio||MUX III: AD64|Beats Radio
Radio Rot Weiss Rot||MUX III: ADCA ADCB ADCC ADCD ADCE|# Rot Weiss Rot
Radio Super 80s||MUX III: ADCF ADD0 ADD1 ADD2 ADD3|# Super 80s
Flash90s||MUX III: ADD4 ADD5 ADD6 ADD7 ADD8|# Flash90s
LoungeFM||MUX III: AC60|LoungeFM
INFORADIO||MUX III: AD68?|! inforadio
Radio SOL||MUX III: AD69|*RadioSOL*
Superfly||MUX III: AC61|SUPERFLY
XXXLutz - Das Radio||MUX III: ADD9 ADDA ADDB ADDC ADDD|! XXXL DasRadio
Radio VM1||MUX III: AC41|'VM1
Radio GÖD||MUX III: AD6B|*Musiksender*GÖD
Radio Bollerwagen||MUX III: AD65|BOLLERWAGEN
City Jazz Radio||MUX II - Wien: AD22|#City Jazz
CITY23||MUX II - Wien: AD23|CITY23
YU Radio||MUX II - Wien: AD25|YU Radio
NOW Radio||MUX II - Wien: AD26|NOW Radio
Sout Al Khaleej||MUX II - Wien: AD28|Sout Al Khaleej
ARBÖ-Verkehrsradio||MUX II - Wien: AD2B|ARBÖ-Radio
RADIO FANTASYmix||MUX II - Wien: AD2C|FANTASY WIEN
Radio Radieschen||MUX II - Wien: AD2E|
Austrian International Radio||MUX II - Wien: AD3F|AIR
Radio WEANARISCH||MUX II - Wien: AD3D|'RadioWEANARISCH
TÜRK Radyo||MUX II - Wien: AD3B|TÜRK RADYO
Metal Radio||MUX II - Wien: AD3C|#METAL Radio
Antenne Wien||MUX II - Wien: AD76|Antenne Wien
Eurodance X-Press||MUX II - Niederösterreich und Nordburgenland: AD72|# Eurodance
Pirate Radio||MUX II - Niederösterreich und Nordburgenland: AD73|# Pirate
OÖNow||MUX II - Niederösterreich und Nordburgenland: AD74, MUX II - Salzburg und Oberösterreich: AD82|! OÖNow
Radio MediaMarkt||MUX II - Niederösterreich und Nordburgenland: AD77, MUX II - Salzburg und Oberösterreich: AD83, MUX II - Tirol: ADA2, MUX II - Vorarlberg: ADB4|Radio MediaMarkt
Antenne Niederösterreich||MUX II - Niederösterreich und Nordburgenland: AD75|Antenne NOE
Antenne Schlager||MUX II - Niederösterreich und Nordburgenland: AD78, MUX II - Salzburg und Oberösterreich: AD84|Schlager Antenne
Ö3||MUX II - Niederösterreich und Nordburgenland: A203, MUX II - Salzburg und Oberösterreich: A203, MUX II - Kärnten, Steiermark und Südburgenland: A203, MUX II - Tirol: A203, MUX II - Vorarlberg: A203|! HITRADIO OE3
Life Radio (Oberösterreich)||MUX II - Salzburg und Oberösterreich: A746|! * Life Radio *
Radio U1 Tirol||MUX II - Salzburg und Oberösterreich: AA54, MUX II - Tirol: AA54|Radio U1 Tirol
Antenne Salzburg||MUX II - Salzburg und Oberösterreich: A840|Antenne Salzburg
Antenne Kärnten||MUX II - Kärnten, Steiermark und Südburgenland: A540|
Antenne Steiermark||MUX II - Kärnten, Steiermark und Südburgenland: A943|
Rock FM||MUX II - Kärnten, Steiermark und Südburgenland: AD92|
Soundportal||MUX II - Kärnten, Steiermark und Südburgenland: A952|
Life Radio (Tirol)||MUX II - Tirol: AA40|
Antenne Vorarlberg||MUX II - Vorarlberg: AB40|
Antenne Partymix||MUX II - Vorarlberg: ADB2|
80er90er Megamix||MUX II - Vorarlberg: ADB3|
"""
# "?": the table still has a former name; this is the programme of today with the same company behind it, or the only one left without an id. "??": its former network on FM
# has another name and the same code now, so the id may have moved with it.
LANG = {"YU Radio": "sr", "TÜRK Radyo": "tr", "Sout Al Khaleej": "ar", "Austrian International Radio": "en"}


def main():
    path = os.path.join(CACHE, "at.csv")
    book = [r for r in csv.DictReader(io.StringIO(text_of(path))) if r["programm_typ"] == "Digitaler Hörfunk"]
    day = dab.datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()
    dab.source(LAW, "Decisions on the programme bouquets of the DAB+ multiplexes, with the service id of each programme", "Kommunikationsbehörde Austria (KommAustria)",
               "https://www.rtr.at/medien/service/verzeichnisse/mux/MUX.de.html", "regulator", dab.TODAY,
               terms="Official decisions of the authority, published on its page; ids read as facts. No terms against reuse found (robots.txt allows; 24 documents read, 2026-12-29)")
    dab.source(BOOK, "Frequenzbuch Radio und Fernsehen (MedienFrequenzbuch): the DAB+ transmitters", "Kommunikationsbehörde Austria (KommAustria), Rundfunk und Telekom Regulierungs-GmbH",
               "https://data.rtr.at/api/v1/tables/MedienFrequenzbuch.csv", "regulator", day, licence="CC-BY-4.0", attribution="Data: RTR-GmbH - data.rtr.at, CC BY 4.0, processed.",
               terms="CC BY 4.0 for exactly this file, stated by KommAustria in its entry at data.gv.at (https://www.data.gv.at/katalog/datasets/9cf8d45e-7963-4836-ae6d-424ad012d575), read 2026-12-28.")
    heard = set().union(*(x[3] for x in dab.scans("at")))
    programmes = []
    for line in TABLE.strip().splitlines():
        name, like, where, label = line.split("|")
        rows = []
        for part in re.split(r", (?=MUX)", where):
            mux, sids = part.rsplit(": ", 1)
            eid, _, _, paper = MUX[mux]
            for sid in sids.split():
                rows.append(dict(sid=sid.strip("?"), eid=eid, conf=3 - sid.count("?"), src=LAW, label=label if label in heard else "", label_src=dab.SCANS,
                                 origin={"sid": [(LAW, 3 - sid.count("?"), dab.TODAY, BASE + paper)]}))
        assert not label or label in heard, label
        programmes.append(dict(name=name, like=like, rows=rows, lang=LANG.get(name, "de")))
    code = {plain(v[0]): c for c, v in regions.names("AT").items()}
    tx, blocks = [], {}
    for r in book:
        mux = r["gebiet_name"]
        eid = MUX[mux][0] or next((e for e, (_, sites) in THREE.items() if mux == "MUX III" and r["funkst_name"] in sites.split("|")), "")
        key = dict(eid=eid, mux="" if eid else r["gebiet_code"])
        assert eid or mux == "MUX II - Wien", r
        blocks.setdefault((eid, key["mux"], mux), set()).add(r["funkst_channel"])
        tx.append(dict(key, block=r["funkst_channel"], region=code[plain(r["funkst_bundesland"])], site=title(clean(r["funkst_name"])), site_kind="tx", lat=coord(dms(r["funkst_nord"])),
                       lon=coord(dms(r["funkst_ost"])), erp_kw=kw(number(r["funkst_leistung_kw"])), conf="3", src=BOOK))
    ens = [dict(eid=e, mux=m, label=MUX[name][1], block=" ".join(sorted(b)), area=THREE[e][0] if e in THREE else MUX[name][2], src=BOOK) for (e, m, name), b in blocks.items()]
    dab.write("at", "E0", {LAW, BOOK}, programmes, ens, tx, yaml=dict(
        dab_level="most", dab_as_of=day, dab_basis="KommAustria's decisions on every multiplex, against the programmes its frequency book names today",
        notes="RTR writes a PI whose area digit varies as A4v3FF; both codes (A4FF and A3FF) are listed, as the broadcasters register them at RadioDNS. DAB: missing are Servus Radio, Radio Grün Weiß and "
              "Radio MediaMarkt in Styria, on air since the last published table, and the ensemble id of Vienna's multiplex (mux 4530). Radio ONE, jö.live, arabella MAGIC, ERF Süd and INFORADIO: the table has their former names (confidence 2); oe24's id may have changed (1). "
              "On multiplex III a programme with five service ids has one for each region."))


if __name__ == "__main__":
    main()
