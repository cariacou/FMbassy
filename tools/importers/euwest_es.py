"""Spain: the ministry's lists of regional public FM transmitters (.xls/.xlsx), for the regions that have one radio programme."""
import csv
import re

import openpyxl
import xlrd

from euwest_lib import cached, cached_date, source

URL = "https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/espectro-radioelectrico/servicio-radiodifusion-sonora-tv"
# file: station name, PI in our list or "", region
FILES = {
    "emisorasfmautonomicasdearagon.xls": ("Aragón Radio", "", "ES-AR"),
    "emisorasfmautonomicasdeasturias.xlsx": ("RPA", "EA86", "ES-AS"),
    "emisorasfmautonomicasdebalears.xlsx": ("IB3 Ràdio", "E2A0", "ES-IB"),
    "emisorasfmautonomicasdecanarias1.xlsx": ("Canarias Radio", "E7E0", "ES-CN"),
    "emisorasfmautonomicasdecastillalamancha.xls": ("Castilla-La Mancha Media Radio", "E396", "ES-CM"),
    "emisorasfmautonomicasdeextremadura.xlsx": ("Canal Extremadura", "E30A", "ES-EX"),
    "emisorasfmautonomicasdemadrid.xlsx": ("Onda Madrid", "", "ES-MD"),
    "emisorasfmautonomicasdemurcia.xlsx": ("Onda Regional de Murcia", "E201", "ES-MC"),
    "emisorasfmautonomicasvalencianas.xlsx": ("À Punt FM", "", "ES-VC"),
}


def rows(path):
    if path.endswith("x"):
        w = openpyxl.load_workbook(path, data_only=True)
        return [list(r) for r in w[w.sheetnames[0]].iter_rows(values_only=True)]
    s = xlrd.open_workbook(path).sheet_by_index(0)
    return [s.row_values(i) for i in range(s.nrows)]


def number(v):
    m = re.search(r"\d+(?:[.,]\d+)?", str(v))
    return float(m[0].replace(",", ".")) if m else 0


def ministry(b):
    for f, (name, pi, region) in FILES.items():
        path = cached("dl", "es", f)
        seen = cached_date(path)
        src = source("es-mtdfp-fm-autonomicas", "Emisoras autonómicas en frecuencia modulada", "Ministerio para la Transformación Digital y de la Función Pública", URL, "regulator", seen)
        table, sites = [r for r in rows(path) if len(r) > 4 and "MHz" in str(r[2])], {}
        for r in table:
            sites.setdefault((r[0], str(r[1]).strip()), set()).add(number(r[2]))
        conf = max([int(v["conf"]) for k, v in b._fm.items() if k[1] == pi and pi] or [3])
        key = b.station(name, src, 3, seen)
        for r in table:
            khz = round(number(r[2]) * 1000)
            if len(sites[(r[0], str(r[1]).strip())]) > 1 and pi and not any(k[1] == pi and k[2] == khz for k in b._fm):
                continue  # a second programme on the same site
            b._fm.pop((key, pi, khz, ""), None)
            erp = max(number(r[3]), number(r[4]))
            b.fm(key, pi, khz, src, conf, seen, region=region, site=str(r[1]).strip()[:80], erp_kw=f"{erp:g}" if erp else "")


GROUPS = {"UNIPREX": ("E2EE", "E2ED", "E2DA"), "SOCIEDAD ESPAÑOLA DE RADIODIFUSI": ("E235", "E237", "E239", "E238", "E230")}


def regions(b):
    """Andalusia's and Castile and León's registers (CC BY 4.0) name town, frequency and licence holder: where only one network
    of that holder has a name record for the frequency, the row gets its town."""
    a, c = cached("dl", "lead", "and_com.xls"), cached("dl", "lead", "cyl.csv")
    lists = [("es-andalucia-fm", "Emisoras comerciales de FM en Andalucía", "Junta de Andalucía", "https://www.juntadeandalucia.es/datosabiertos/portal/dataset/db069ed9-7d73-4cdc-8981-1badc6d5911c", "ES-AN", a, rows(a)),
             ("es-castillayleon-fm", "Emisoras de FM de titularidad privada", "Junta de Castilla y León", "https://datosabiertos.jcyl.es/web/jcyl/risp/es/ciencia-tecnologia/emisoras-fm-titularidad-privada/1284843864772.csv",
              "ES-CL", c, list(csv.reader(open(c, encoding="iso-8859-15"), delimiter=";")))]
    for sid, title, pub, url, region, path, table in lists:
        seen, src, n = cached_date(path), None, 0
        for r in table:
            khz = round(number(r[2]) * 1000) if len(r) > 3 else 0
            holder = str(r[3]).upper() if khz else ""
            pis = next((g for h, g in GROUPS.items() if h in holder), ())
            hit = [k for k in b._fm if k[1] in pis and k[2] == khz]
            if not 87500 <= khz <= 108000 or len({k[1] for k in hit}) != 1 and "RADIO MARÍA" not in holder:
                continue
            src = src or source(sid, title, pub, url, "regulator", seen, licence="CC-BY-4.0", terms="CC BY 4.0")
            site = " ".join(w if w in ("de", "del", "la", "las", "los", "el", "y") and i else w.capitalize() for i, w in enumerate(str(r[1]).strip().lower().split()))
            if hit:
                key, pi, conf = hit[0][0], hit[0][1], 2
                b._fm.pop((key, pi, khz, ""), None)
            else:
                key, pi, conf = b.station("Radio María", src, 3, seen), "", 3
            b.fm(key, pi, khz, src, conf, seen, region=region, site=site)
            n += 1
        print("es", sid, n, "of", len(table))
