"""Luxembourg: the ILR's two transmitter lists, analogue of 4 November 2026 and digital of 1 October 2026.

Written down from the tables of the two PDFs (a cell spans the rows it holds for). ILR's name -> ours where they differ: NAMES."""
import io
import zipfile

from euwest_lib import cached, source

SEEN = "2026-12-28"
PAGE = "https://www.ilr.lu/publications/liste-des-emetteurs-de-programmes-de-radio/"
DAB_PAGE = "https://www.ilr.lu/publications/liste-des-emetteurs-terrestres-de-programmes-de-radio-numerique/"
TERMS = ("« En l’absence d’indication contraire, la reproduction des informations contenues sur ce site est autorisée à des fins non commerciales à condition que la source soit "
         "expressément mentionnée. » (https://www.ilr.lu/informations-legales/mentions-legales/)")
NAMES = {"L'Essentiel Radio": "L'essentiel Radio", "Radio Gudd Laun": "Radio Gutt Laun", "Radio Socioculturelle": "Radio 100,7", "ROM - Lokalradio vu Miedernach": "Radio R.O.M.",
         "RTL Radio": "RTL Deutschlands Hit-Radio", "RTL Deutschlands Hitradio": "RTL Deutschlands Hit-Radio"}
LANG = {"RTL Today Radio": "en", "AfricaLux Radio": "fr", "Crooner Radio": "fr", "Radio Positiva": "pt"}
FM = """AfricaLux Radio: 90.3 Luxembourg 0.1
Country Radio Gilsdorf: 103.9 Broderbour 0.1
Eldoradio: 95.0 Echternach 0.05, 95.0 Junglinster 0.1, 95.0 Roost 2, 105.0 Luxembourg 0.5, 105.0 Marnach 0.1, 107.2 Belvaux 0.1, 107.2 Ettelbruck 0.1, 107.2 Potaschberg 0.1
L'Essentiel Radio: 95.6 Jardin Napoléon 0.1, 97.5 Belvaux 1.5, 103.4 Blaschette 1, 104.2 Ettelbruck 0.1, 104.2 Junglinster 0.1, 107.7 Luxembourg 3
LRB: 103.9 Bettembourg 0.1
Péiteng on Air: 102.2 Rodange 0.1
Radio Aktiv: 106.5 Echternach 0.1
Radio ARA: 87.8 Esch-sur-Alzette 1, 102.9 Luxembourg 1, 105.2 Echternach 0.1, 105.2 Merscheid 0.1
Radio Belle Vallée: 107.0 Foetz 0.1
Radio Diddeleng: 103.6 Dudelange 0.1
Radio Gudd Laun: 96.6 Esch-sur-Alzette 0.1
Radio Latina: 91.7 Junglinster 0.1, 91.7 Roost 2, 101.2 Leudelange 1, 101.2 Troisvierges 0.1, 103.1 Echternach 0.05, 103.1 Ettelbruck 0.1, 103.1 Manternach Großsteen 0.1
Radio LNW: 102.2 Wiltz 0.1
Radio Lora: 102.2 Diekirch 0.1
Radio Positiva: 106.0 Esch-sur-Alzette 0.1
Radio Socioculturelle: 95.9 Neidhausen 3, 100.7 Dudelange 100
ROM - Lokalradio vu Miedernach: 101.5 Medernach 0.1
RTL Radio: 97.0 Hosingen 100
RTL Radio Lëtzebuerg: 88.9 Dudelange 100, 92.5 Hosingen 50
RTL Today Radio: 93.3 Dudelange 100"""
DAB = ["Crooner Radio", "Eldoradio", "L'Essentiel Radio", "LOR'FM", "Opus 100,7", "Radio 100,7", "Radio ARA", "Radio Latina", "RTL Deutschlands Hitradio", "RTL Radio Lëtzebuerg", "RTL Today Radio"]
SITES = (("Dudelange", "10"), ("Hosingen", "5"), ("Jardin Napoléon", "2"))
EID = "7201"  # the ensemble of Radio 100,7 and Opus in their RadioDNS file; the list has one national multiplex, with both


def _source(id, title, page):
    return source(id, title, "Institut Luxembourgeois de Régulation (ILR)", page, "regulator", SEEN, licence="non-commercial", terms=TERMS, attribution="Source : Institut Luxembourgeois de Régulation (ILR), www.ilr.lu")


def places():
    """Name -> centre of the place (GeoNames, CC BY 4.0)."""
    out = {}
    with zipfile.ZipFile(cached("geo", "LU.zip")) as z, io.TextIOWrapper(z.open("LU.txt"), encoding="utf-8") as f:
        for c in (line.split("	") for line in f):
            if c[6] == "P":
                for n in {c[1], c[2], *c[3].split(",")}:
                    if n and int(c[14] or 0) >= out.get(n, (-1,))[0]:
                        out[n] = (int(c[14] or 0), {"site_kind": "town", "lat": f"{float(c[4]):.2f}", "lon": f"{float(c[5]):.2f}"})
    return {n: at for n, (_, at) in out.items()}


def build(b):
    at = places()
    src = _source("lu-ilr", "Liste des émetteurs terrestres de programmes de radio au Luxembourg (4 November 2026)", PAGE)
    dig = _source("lu-ilr-dab", "Liste des émetteurs terrestres de programmes de radio numérique au Luxembourg (1 October 2026)", DAB_PAGE)
    ours = {s["name"]: k for k, s in b.st.items()}
    for line in FM.split("\n"):
        name, rows = line.split(": ", 1)
        name = NAMES.get(name, name)
        key = ours.get(name) or b.station(name, src, 3, SEEN, lang=LANG.get(name, b.lang))
        for r in rows.split(", "):
            f, rest = r.split(" ", 1)
            site, kw = rest.rsplit(" ", 1)
            khz = round(float(f) * 1000)
            old = [k for k in b._fm if k[0] == key and k[2] == khz and not k[1] and k[3] in ("", site) and b._fm[k]["conf"] == "1"]
            for k in old:
                b._fm.pop(k)  # a weaker source of the same transmitter. The stations' own rows stay: a pack without this source needs them
            b.fm(key, "", khz, src, 3, SEEN, site=site, erp_kw=kw, **at.get(site.split(" Groß")[0], {}))
    print("no place:", sorted({r["site"] if "site" in r else k[3] for k, r in b._fm.items() if r["src"] == src and not r.get("lat")}))
    german = ours["RTL Deutschlands Hit-Radio"]
    for k in [k for k in b._fm if k[0] == german and k[2] == 93300]:
        b._fm.pop(k)  # RTL Today Radio's now
    for k in [k for k in b._fm if k[0] == ours["Eldoradio"] and k[2] == 107300]:
        b._fm.pop(k)  # 107.2 in the regulator's list
    for name in DAB:
        name = NAMES.get(name, name)
        if name not in ours and name not in FM and name != "Opus 100,7":
            b.st[b.station(name, dig, 3, SEEN, lang=LANG.get(name, b.lang))]["area"] = "DAB: Luxembourg (national)"
    b.ensemble("E1", EID, dig, SEEN, blocks=["7D"], area="Luxembourg")
    return [{"ecc": "E1", "eid": EID, "block": "7D", "site": s, **at.get(s, {}), "erp_kw": kw, "conf": "3", "src": dig, "seen": SEEN} for s, kw in SITES]
