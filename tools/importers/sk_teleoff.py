"""Slovakia: the regulator's lists of FM transmitters and of DAB transmitters with their ensemble ids (XLSX). They hold no PI codes."""
import re

import openpyxl

from nordeast_lib import Build, cached, day, khz, source, webs

BASE = "https://www.teleoff.gov.sk/urad/odbory-oddelenia/odbor-spravy-frekvencneho-spektra/sprava-frekvencii-regulacia/"
RTVS = "Slovenská televízia a rozhlas"
# Programme service in the register -> name, genre, owner, website to verify
NAMES = {
    "Aetter": ("Rádio Aetter", "pop", "EJ, s.r.o."), "BB FM Rádio": ("BB FM rádio", "pop", "BB FM s.r.o."),
    "DETSKÉ RÁDIO": ("Detské rádio", "children", ""), "Dobré rádio": ("Dobré rádio", "pop", "Dr. FM, s.r.o."),
    "EXPRES": ("Rádio Expres", "pop", "Bauer Media Group"), "Europa 2": ("Europa 2", "pop", "Bauer Media Group"), "FUN RADIO": ("Fun rádio", "pop", "Radio Group"),
    "JAZZ": ("Rádio Jazz", "jazz", "Music Gallery Group, s.r.o."), "MIRJAM RÁDIO": ("Mirjam rádió", "religion", "MIRJAM s.r.o."),
    "Melody": ("Rádio Melody", "easy", "Bauer Media Group"), "RADIO VIVA": ("Rádio Viva", "pop", "Zoznam Radio VIVA s.r.o."),
    "ROCK": ("Rádio Rock", "rock", "Bauer Media Group"), "Rádio 7": ("Rádio 7", "religion", "T.W.Rádio s.r.o."),
    "Rádio Best FM": ("Rádio Best FM", "oldies", "Best FM Media spol. s r.o."), "Rádio Beta": ("Rádio Beta", "pop", "Rádio Bojnice s.r.o."),
    "Rádio Devín": ("Rádio Devín", "culture", RTVS), "Rádio Frontinus": ("Rádio Frontinus", "pop", "FRONTINUS s.r.o."),
    "Rádio Košice": ("Rádio Košice", "pop", ""), "Rádio Lumen": ("Rádio Lumen", "religion", "Rádio LUMEN, spol. s r.o."),
    "Rádio Mária": ("Rádio Mária Slovensko", "religion", "Rádio Mária Slovensko s.r.o."), "Rádio SiTy": ("Rádio SiTy", "pop", "SITY MEDIA s.r.o."),
    "Rádio Slovensko": ("Rádio Slovensko", "varied", RTVS), "Rádio THE END": ("Rádio The End", "", "Radio ON s.r.o."),
    "Rádio Topoľčany": ("Rádio Topoľčany", "pop", "Mediálna a kultúrna spoločnosť Topoľčany, s.r.o."), "Rádio Vlna": ("Rádio Vlna", "oldies", "Radio Group"),
    "Rádio v Nitre": ("Rádio v Nitre", "pop", "Nitrianske rádio s.r.o."), "Rádio Šírava": ("Rádio Šírava", "pop", "POWER DEVELOPMENT s.r.o."),
    "Rádio_FM": ("Rádio_FM", "pop", RTVS), "SKY Rádio": ("SKY Rádio", "pop", "DELTA ONLINE spol. s r.o."), "SUB FM": ("SUB FM", "", "SUB FM s.r.o."),
    "Tiché rádio": ("Tiché rádio", "", "Trnavská produkčná s.r.o."), "Trnavské rádio": ("Trnavské rádio", "pop", "Trnavská produkčná s.r.o."),
    "Záhorácke rádio": ("Záhorácke rádio", "pop", "GROUND 4, s.r.o."), "autokino": ("Autokino", "", "BUGGY MB s.r.o."),
    "Rádio Regina Banská Bystrica": ("Rádio Regina Stred", "folk", RTVS), "Rádio Regina Bratislava": ("Rádio Regina Západ", "folk", RTVS),
    "Rádio Regina Košice": ("Rádio Regina Východ", "folk", RTVS),
}
REGINA = {"Stred": "Banská Bystrica", "Západ": "Bratislava", "Východ": "Košice"}


def dms(text):
    d, m, s = re.findall(r"\d+", str(text))[:3]
    return f"{int(d) + int(m) / 60 + int(s) / 3600:.2f}"


def main():
    b = Build("sk", "sk")
    seen = day("sk", "fm.xlsx")
    owner = "Úrad pre reguláciu elektronických komunikácií a poštových služieb"
    fm = source("sk-teleoff-fm", "Zoznam FM vysielačov", owner, BASE + "rozhlasove-analogove-pozemske-vysielanie/zoznam-fm-vysielacov/", "regulator", seen,
                terms="List of transmitters published by the regulator; site, frequency, power and programme taken as facts")
    web = webs()

    def station(name, genre, who, **kw):
        return b.station(name, fm, 3, seen, genre=genre, owner=who, website=web.get(("sk", name), ""), **kw)

    regina = b.network("Rádio Regina", fm, 3, seen, genre="folk", owner=RTVS, website=web.get(("sk", "Rádio Regina"), ""))
    n = 0
    for r in openpyxl.load_workbook(cached("sk", "fm.xlsx"), data_only=True).active.iter_rows(min_row=1, values_only=True):
        if not isinstance(r[0], int) or r[9] is None:
            continue
        n += 1
        where = dict(site=f"{r[1].strip().title()} – {re.sub(r'[^S ]*,.*', '', str(r[10])).strip()}"[:80].strip(" –"), site_kind="tx", lon=dms(r[11]), lat=dms(r[12]),
                     erp_kw=f"{round(float(r[7]), 4):g}")
        programme = r[9].strip()
        # Rádio Patria shares its transmitters: both programmes really use the frequency.
        shared = [p.strip() for p in programme.split("/")]
        for p in shared:
            if p == "Rádio Patria":
                key = station("Rádio Patria", "varied", RTVS, languages="hu")
            elif p == "Rádio Slovakia International":
                key = station("Rádio Slovakia International", "varied", RTVS, languages="sk en de fr es ru")
            else:
                name, genre, who = NAMES[p]
                key = station(name, genre, who, **({"network": regina, "aka": "Rádio Regina " + REGINA[name.split()[-1]]} if "Regina" in name else {}),
                              **({"languages": "hu"} if p == "MIRJAM RÁDIO" else {}))
            b.fm(key, "", khz(r[6]), fm, 3, seen, **where, **({"shared": "1"} if len(shared) > 1 else {}))
    assert n > 400, n
    dab = source("sk-teleoff-dab", "Zoznam T-DAB vysielačov", owner, BASE + "pozemske-digitalne-rozhlasove-vysielanie/zoznam-t-dab-vysielacov/", "regulator",
                 day("sk", "dab.xlsx"), terms="List of transmitters published by the regulator; site, block and ensemble id taken as facts")
    area = {}
    rows = [r for r in openpyxl.load_workbook(cached("sk", "dab.xlsx"), data_only=True).active.iter_rows(min_row=1, values_only=True) if isinstance(r[0], int)]
    for r in rows:
        eid = next(str(c)[2:].upper() for c in r if str(c).startswith("0x"))
        block = next(c for c in r[1:] if re.fullmatch(r"\d{1,2}[A-N]", str(c)))
        if eid[0] != "5":
            continue  # Czech ensembles whose transmitter stands on the border
        town = str(r[1]).strip().title()
        area.setdefault(eid, []).append(town)
        b.ensemble("E2", eid, dab, day("sk", "dab.xlsx"), blocks=[block])
    for eid, towns in area.items():
        b._ens[("E2", eid)]["area"] = ", ".join(dict.fromkeys(towns))[:120]
    b.write(dict(code="SK", name="Slovakia", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                 fm_level="complete", fm_as_of="2026-12-15", fm_basis="The regulator's list of FM transmitters with sites and power; it has no PI codes, those are known for few stations only",
                 am_level="none", dab_level="none", notes="Ensembles with their ids are listed, their services are not: no public source gives the service ids."))


if __name__ == "__main__":
    main()
