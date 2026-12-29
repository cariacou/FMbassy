"""Estonia: the regulator's FM document (one page per programme with its sites and frequencies) and the DAB+ site's technical page (labels, service ids, ensembles)."""
import os
import re
import sys

import pdfplumber

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, county, day, khz, norm, rows, source, title, town  # noqa: E402

ERR, DUO, SKY, TV3 = "Eesti Rahvusringhääling", "Duo Media Networks", "Taevaraadio", "All Media Eesti"
# Page heading of the PDF -> name, owner, genre, languages.
FM = {"Vikerraadio": ("", ERR, "varied", "et"), "Raadio 2": ("", ERR, "pop", "et"), "Klassikaraadio": ("", ERR, "classical", "et"), "Raadio Kuku": ("", DUO, "talk", "et"), "Raadio Elmar": ("", DUO, "", "et"),
      "Sky Plus": ("", SKY, "pop", "et"), "Star FM": ("", TV3, "adult-hits", "et"), "Retro FM": ("", SKY, "oldies", "et"), "Raadio MyHits": ("MyHits", DUO, "top-40", "et"), "Pereraadio": ("", "Tartu Pereraadio Ühing", "religion", "et"),
      "Rock FM": ("", SKY, "rock", "et"), "Relax FM": ("", "Northstar Media", "easy", "et"), "Raadio Duo": ("Duo", DUO, "", "et"), "Power Hit Radio": ("", TV3, "top-40", "et"), "Tre Raadio": ("", "Ring FM Media", "", "et"),
      "Äripäeva raadio": ("Äripäeva Raadio", "Äripäev", "finance", "et"), "Raadio 7": ("", "MTÜ Raadio 7 UCB Meedia", "religion", "et"), "Star FM EESTI": ("Star FM Eesti", TV3, "", "et"), "Kiss FM": ("", SKY, "pop", "et"),
      "Raadio Tallinn": ("", ERR, "other-music", "et en fr"), "Legendaarne Raadio": ("", "Lege Raadio", "", "et"), "Ring FM": ("", "Ring FM Media", "", "et"), "Tre Raadio plus": ("Tre Raadio Pluss", "Ring FM Media", "", "et"),
      "Raadio Kadi": ("", "Raadio Kadi", "", "et"), "Kaguraadio": ("", "MP Meedia", "", "et"), "Ruut FM": ("", "Ring FM Media", "", "et"), "Raadio 4": ("", ERR, "varied", "ru"), "Sky Radio": ("", SKY, "pop", "ru"),
      "drUzi": ("Radio drUzi", "Ukraina Meedia Druzi", "", "uk et ru"), "Super Radio": ("", SKY, "pop", "ru"), "RADIO MAXIMUM": ("Radio Maximum", "Baltic Media Network", "", "ru"), "Star FM+": ("", TV3, "", "ru"),
      "SSS-Radio": ("", "Eestisoomlaste Ühendus Sibelius", "", "fi en"), "Semeinoje Radio": ("Semeinoje Radio Eli", "Tartu Pereraadio Ühing", "religion", "ru")}
DAB = {"KUKU": "Raadio Kuku", "POWER HIT RADIO": "Power Hit Radio", "R2 ALTPOP": "R2 Altpop", "RAADIO TALLINN": "Raadio Tallinn", "BIGfm": "BIGfm", "RAADIO XFM": "Raadio XFM", "RAADIO4": "Raadio 4", "RADIO ECHO": "Radio Echo",
       "STAR FM": "Star FM", "STAR FM EESTI": "Star FM Eesti", "VIKERRAADIO": "Vikerraadio", "ÄRIPÄEVA RAADIO": "Äripäeva Raadio", "DUO": "Duo", "DUO COUNTRY": "Duo Country", "DUO GOLD": "Duo Gold", "DUO HiTMiX": "Duo HitMix",
       "DUO PARTY": "Duo Party", "DUO CHRISTMAS": "Duo Christmas", "ELMAR": "Raadio Elmar", "ELMARI KULD": "Elmari Kuld", "ELMARI TÕ": "Elmari tantsuõhtu", "KIDZONE": "KidZone", "MYHITS": "MyHits",
       "MYHITS DANCE": "MyHits Dance", "MYHITS ROCK": "MyHits Rock"}


def main():
    b, missing, plus = Build("ee", "et"), set(), 0
    src, seen = "ee-ttja-fm", day("ee", "fm.pdf")
    source(src, "FM raadioringhääling Eestis (04.07.2025)", "Tarbijakaitse ja Tehnilise Järelevalve Amet", "https://ttja.ee/sites/default/files/documents/2025-07/FMraadio_2025.07.04.pdf", "regulator", seen,
           terms="Public document of the regulator; programme, site and frequency taken as facts")
    for page in pdfplumber.open(cached("ee", "fm.pdf")).pages[3:]:
        lines = page.extract_text().split("\n")
        head = lines[0]
        if head == "Star FM":
            plus += 1
            head = "Star FM+" if plus == 2 else head  # The Russian programme's page has the same heading; the list of permits names it.
        name, owner, genre, languages = FM[head]
        found = [m for m in (re.match(r"(.+?) ((?:\S+ ja )?\S+ maakond) (\d{2,3},\d) [VHM]", x) for x in lines) if m]
        assert found, head
        key = (b.network if len(found) >= 5 else b.station)(name or head, src, 3, seen, owner=owner, genre=genre, languages=languages)
        for m in found:
            at = {}
            for part in [m[1], *m[1].split(" ")]:
                at = at or town("ee", part, county("ee", m[2].replace(" ja Põlva", "")))
            if not at:
                missing.add(m[1])
            b.fm(key, "", khz(m[3]), src, 3, seen, site=title(m[1]), **at)
    src, seen = "ee-dabplus", day("ee", "tech.html")
    source(src, "DAB+ Eesti – Tehniline info", "DAB+ Eesti (Levira)", "https://dabplus.ee/tehniline-info/", "broadcaster", seen, terms="Single facts (site, block, label, service id) read from the operators' page")
    blocks, eid = {}, ""
    for r in rows(cached("ee", "tech.html")):
        text = " ".join(r)
        mux = re.search(r"\((2D0\d)\)", text)
        block = re.search(r"\b(\d{1,2}[A-F])\b \d{3},\d{3}", text)
        if mux and block:
            blocks.setdefault(mux[1], set()).add(block[1])
        elif re.fullmatch(r"[0-9A-F]{4}", r[-1]):
            eid = mux[1] if mux else eid
            cells = r[1:] if mux else r
            key = b.station(DAB[cells[0]], src, 3, seen, owner=next((o for t, o in (("Duo", DUO), ("Elmar", DUO), ("MyHits", DUO), ("KidZone", DUO), ("R2", ERR)) if t in DAB[cells[0]]), ""))
            b.dab(key, r[-1], "E4", eid, src, 3, seen, label=cells[0][:16])
    for e, bl in blocks.items():
        b.ensemble("E4", e, src, seen, label="", blocks=bl, area="Estonia")
    b.write(dict(code="EE", name="Estonia", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="complete", fm_as_of="2025-07-04",
                 fm_basis="The regulator's document of all FM programmes with every frequency; no PI codes", am_level="none", dab_level="complete", dab_as_of=seen,
                 dab_basis="The DAB+ operators' own table of both ensembles with labels and service ids", notes="FM PI codes are not published. Raadio XFM took over frequencies of Tre Raadio in January 2026, after the FM document."))
    print("no coordinates:", sorted(missing))


if __name__ == "__main__":
    main()
