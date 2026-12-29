"""Spain: the networks' own frequency pages (town and frequency, 3). A row gets the PI when a RadioDNS name record has the same
station and frequency (2). Addresses, telephones and e-mails on those pages are skipped."""
import csv
import html
import re

from euwest_lib import cached, cached_date, plain, source

F = re.compile(r"(?<![\d.,])((?:8[7-9]|9\d|10[0-7])(?:[.,]\d{1,2})?)(?![\d.,]|º| ?%)")
REGIONS = {"andalucia": "AN", "aragon": "AR", "asturias": "AS", "principadodeasturias": "AS", "baleares": "IB", "islasbaleares": "IB", "illesbalears": "IB", "canarias": "CN", "islascanarias": "CN", "cantabria": "CB",
           "castillalamancha": "CM", "castillayleon": "CL", "catalunya": "CT", "cataluna": "CT", "comunidadvalenciana": "VC", "comunitatvalenciana": "VC", "valencia": "", "extremadura": "EX", "galicia": "GA",
           "larioja": "RI", "madrid": "", "comunidaddemadrid": "MD", "murcia": "", "regiondemurcia": "MC", "navarra": "NC", "paisvasco": "PV", "euskadi": "PV", "ceuta": "CE", "melilla": "ML", "ceutaymelilla": ""}
PROVINCES = {"AN": "almeria cadiz cordoba granada huelva jaen malaga sevilla", "AR": "huesca teruel zaragoza", "AS": "asturias", "IB": "baleares illesbalears", "CN": "laspalmas santacruzdetenerife tenerife",
             "CB": "cantabria", "CM": "albacete ciudadreal cuenca guadalajara toledo", "CL": "avila burgos leon palencia salamanca segovia soria valladolid zamora", "CT": "barcelona girona lleida tarragona gerona lerida",
             "VC": "alicante alicantealacant castellon castelloncastello valencia valenciavalencia", "EX": "badajoz caceres", "GA": "acoruna lugo ourense orense pontevedra", "RI": "larioja", "MD": "madrid", "MC": "murcia",
             "NC": "navarra", "PV": "araba arabaalava alava bizkaia vizcaya gipuzkoa guipuzcoa", "CE": "ceuta", "ML": "melilla"}
AREA = {p: r for r, ps in PROVINCES.items() for p in ps.split()}


def lines(name, charset="utf-8"):
    t = open(cached("dl", "es2", name), encoding=charset, errors="replace").read()
    t = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", t)
    t = html.unescape(re.sub(r"<[^>]*>", "\n", t)).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", x).strip(" :–—") for x in t.split("\n") if x.strip(" :–—\t\r")]


def freqs(s):
    return [round(float(m[1].replace(",", ".")) * 1000) for m in F.finditer(s)]


def pure(s):
    """A cell with frequencies and nothing else but FM or MHz."""
    return bool(F.search(s)) and not re.sub(r"(?i)\b(fm|mhz)\b|[\d.,/ –—-]", "", F.sub("", re.sub(r"(?i)(\d)(fm|mhz)", r"\1 \2", s)))


def nice(s):
    return " ".join(w if w.lower() in ("de", "del", "la", "las", "los", "el", "y") and i else w.capitalize() for i, w in enumerate(s.lower().split())) if s.isupper() else s


def after(rows, start=None):
    """Pages with the town first: (town, kHz, region)."""
    region, on = "", start is None
    for a, x in zip(rows, rows[1:] + [""]):
        on = on or plain(a) == start
        if on and plain(a) in REGIONS and not pure(x):
            region = REGIONS[plain(a)]
        elif on and pure(x) and not F.search(a) and len(a) < 50 and not re.search(r"\d{2}", a) and re.search("[A-Za-z]{2}", a):
            for f in freqs(x):
                yield a, f, region


def cope(rows, am):
    """COPE, Cadena 100, Rock FM, MegaStar: the frequency first; [am] collects its medium wave ones."""
    region = ""
    for a, x in zip(rows, rows[1:]):
        if plain(a) in REGIONS and (REGIONS[plain(a)] or not F.search(x)) and not re.search("FM", a):
            region = REGIONS[plain(a)] or region
        m = re.match(r"([\d.,]+) ?FM", a)
        if m and freqs(m[1]):
            yield x, freqs(m[1])[0], region
        for o in re.findall(r"(\d{3,4}) ?OM", a):
            am.append((x, int(o), region))


def channels(rows, names):
    """RNE and Canal Sur: a heading per channel, per province or both; the province gives the region."""
    chan, region = None, ""
    for a, x in zip(rows, rows[1:] + [""]):
        chan = names.get(a, chan)
        region = AREA.get(plain(a), region) if not pure(x) or a not in names else region
        if chan and pure(x) and not F.search(a) and a not in names:
            for f in freqs(x):
                yield chan, (a, f, AREA.get(plain(a), region) if a.isupper() else region)


def add(b, name, rows, src, seen, **kw):
    key = b.station(name, src, 3, seen, **kw)
    n = done = 0
    for town, khz, region in sorted(set(rows)):
        if not 87500 <= khz <= 108000 or khz % 100:
            continue
        pis = {k[1] for k in b._fm if k[0] == key and k[2] == khz and k[1]}
        pi = pis.pop() if len(pis) == 1 else ""
        old = b._fm.pop((key, pi, khz, ""), None) if pi else None
        b.fm(key, pi, khz, src, 2 if pi else 3, seen, site=nice(re.sub(r"\s*\((?:con|C/).*", "", town))[:80], region="ES-" + region if region else (old or {}).get("region", ""))
        n, done = n + 1, done + bool(pi)
    print("es", name, n, "rows,", done, "with a PI")
    return key


def page(b, sid, title, pub, file, charset="utf-8"):
    path = cached("dl", "es2", file)
    url = open(path + ".url").read().strip()
    seen = cached_date(path)
    return source(sid, title, pub, url, "broadcaster", seen), url, seen, lines(file, charset)


def build(b):
    def one(name, sid, file, rows, pub="", **kw):
        src, url, seen, L = page(b, sid, "Emisoras y frecuencias, " + name, pub or name, file)
        key = add(b, name, rows(L), src, seen, **kw)
        b.link(key, "frequencies", url, src, seen)
        return key, src, seen
    am = []
    key, src, seen = one("COPE", "es-cope-emisoras", "www.cope.es_emisoras", lambda L: cope(L, am), "Radio Popular S.A. - COPE")
    for town, khz, region in am:
        b.am(key, khz, src, 3, seen, site=town, region="ES-" + region if region else "")
    one("Cadena 100", "es-cadena100-emisoras", "www.cadena100.es_emisoras", lambda L: cope(L, []), "Radio Popular S.A. - COPE")
    one("Rock FM", "es-rockfm-emisoras", "www.rockfm.fm_emisoras", lambda L: cope(L, []), "Radio Popular S.A. - COPE")
    one("MegaStarFM", "es-megastar-emisoras", "www.megastar.fm_emisoras", lambda L: cope(L, []), "Radio Popular S.A. - COPE")
    one("Cadena Dial", "es-cadenadial-emisoras", "www.cadenadial.com_emisoras", after, "Prisa Radio")
    one("Radiolé", "es-radiole-emisoras", "www.radiole.com_emisoras", lambda L: ((re.sub("(?i)^radiol[eé] ", "", t), f, r) for t, f, r in after(L)), "Prisa Radio")
    one("Kiss FM", "es-kissfm-emisoras", "www.kissfm.es_emisoras", after, "Grupo KISS Media")
    one("Hit FM", "es-hitfm-emisoras", "www.hitfm.es_emisoras", hit, "Grupo KISS Media")
    one("RAC105", "es-rac105-frequencies", "www.rac105.cat_frequencies", lambda L: ((t, f, "CT") for t, f, _ in after(L) if t != "Andorra"), lang="ca")
    one("RAC1", "es-rac1-frequencies", "www.rac1.cat_frequencies.html", lambda L: ((t, f, "CT") for t, f, _ in after(L) if t != "Andorra"), lang="ca")
    one("Radio Teletaxi", "es-radioteletaxi-frecuencias", "radioteletaxi.com_cobertura_y_frecuencias_radio_teletaxi", lambda L: ((t, f, "CT") for t, f, _ in after(L) if t != "Andorra"))
    one("RadioVoz", "es-radiovoz-emisoras", "www.radiovoz.com_emisoras", lambda L: ((x, freqs(a)[0], "GA") for a, x in zip(L, L[1:]) if pure(a) and "FM" in a))
    one("Onda Regional de Murcia", "es-orm-frecuencias", "www.orm.es_donde_escucharnos", lambda L: ((t, f, "MC") for t, f, _ in after(L[:next(i for i, x in enumerate(L) if x == "OR Música")])))
    one("OR Música", "es-orm-frecuencias", "www.orm.es_donde_escucharnos", lambda L: ((t, f, "MC") for t, f, _ in after(L[next(i for i, x in enumerate(L) if x == "OR Música"):])))
    names = {"Canal Sur Radio": "Canal Sur Radio", "Canal Fiesta": "Canal Fiesta Radio", "RAI": "Radio Andalucía Información"}
    many(b, "es-canalsur-frecuencias", "Frecuencias Canal Sur Radio", "Radio y Televisión de Andalucía", "www.canalsur.es_radio_frecuencias_canal_sur_radio", "utf-8", names)
    many(b, "es-rne-frecuencias", "Mapa de frecuencias de RNE", "Corporación de Radio y Televisión Española", "www.rtve.es_radio_frecuencias_rne", "iso-8859-1",
         {n: n for n in ("Radio Nacional", "Radio Clásica", "Radio 3", "Radio 5")})

    one("À Punt FM", "es-apunt-sintonitza", "www.apuntmedia.es_sintonitza", lambda L: ((t, f, "VC") for f_, t in zip(L, L[1:]) if pure(f_) for f in freqs(f_)), "Corporació Audiovisual de la Comunitat Valenciana", lang="ca")
    one("Radio Popular de Bilbao", "es-radiopopular-frecuencias", "radiopopular.com_frecuencias", lambda L: ((t, f, "PV") for t, f, _ in after(L[L.index("Gran Bilbao y Enkarterri"):L.index("Onda media")])))
    b.am(plain("Radio Popular de Bilbao"), 900, "es-radiopopular-frecuencias", 3, seen, site="Bilbao", region="ES-PV")
    one("Radio Nervión", "es-radionervion-emisoras", "www.radionervion.com_emisoras", lambda L: [("Bilbao", 88000, "PV"), ("Merindades", 107900, "CL")] if "88.0" in L and "107.9" in L else [])
    one("Capital Radio", "es-capitalradio-escucharnos", "www.capitalradio.es_como_escucharnos", lambda L: ((t, f, r) for t, f, _ in after(L) for n, r in (("Madrid", "MD"), ("Sevilla", "AN"), ("Tenerife", "CN")) if t == n))
    catradio(b)


def catradio(b):
    """The transmitters of Catalunya Ràdio's four channels, with positions: open data of the Generalitat."""
    path = cached("dl", "es2", "analisi.transparenciacatalunya.cat_resource_pf4t_gv87.csv")
    seen = cached_date(path)
    src = source("es-gencat-catradio-centres", "Centres emissors de Catalunya Ràdio", "Generalitat de Catalunya", "https://analisi.transparenciacatalunya.cat/d/pf4t-gv87", "open-data", seen,
                 terms="On the open data portal of the Generalitat, licence field: see terms of use (that page is closed to automated readers); frequencies and positions read as facts")
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for col, name in (("cat_radio", "Catalunya Ràdio"), ("cat_info", "Catalunya Informació"), ("cat_m_sica", "Catalunya Música"), ("icat", "iCat")):
        key, n = b.station(name, src, 3, seen, lang="ca"), 0
        for r in rows:
            for khz in freqs(r[col] or ""):
                pis = {k[1] for k in b._fm if k[0] == key and k[2] == khz and k[1]}
                pi = pis.pop() if len(pis) == 1 else ""
                b._fm.pop((key, pi, khz, ""), None)
                b.fm(key, pi, khz, src, 2 if pi else 3, seen, site=nice(r["centre_emissor"]), site_kind="tx", lat=f"{float(r['latitud']):.2f}", lon=f"{float(r['longitud']):.2f}", region="ES-CT")
                n += 1
        print("es", name, n)


def many(b, sid, title, pub, file, charset, names):
    src, url, seen, L = page(b, sid, title, pub, file, charset)
    out = {}
    for c, r in channels(L, names):
        out.setdefault(c, []).append(r)
    for c, rows in out.items():
        b.link(add(b, c, rows, src, seen), "frequencies", url, src, seen)


def hit(L):
    """Hit FM writes one running text: town, frequency, dash, and regions in capitals with a full stop."""
    t = " ".join(L[L.index("COMUNIDAD DE MADRID."):])
    region = "MD"
    for m in re.finditer(r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ –-]{5,})\.|([^\d.]+?) (\d{2,3}\.\d)", t):
        if m[1]:
            region = REGIONS.get(plain(m[1]), "")
        elif len(m[2]) < 60:
            yield m[2].strip(" –.-"), freqs(m[3])[0], region


if __name__ == "__main__":
    print("run by euwest_codes.py es")
