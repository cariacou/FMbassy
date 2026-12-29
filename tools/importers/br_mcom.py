"""Brazil: the Ministry of Communications' open data (from Anatel's Mosaico): FM, AM, relays, boosters, and community stations.
Input: br/SCR_DADOS_RADIODIFUSAO_TV_GTVD_RTV_RTVD_FM_OM.csv, br/rep_srd_radcomsl.csv.

The files name the licensee and sometimes a trade name, rarely the brand of today. A station's name comes, in this order, from
Wikipedia's per-city lists or a Radio-Browser entry with the same frequency at the same place, else from a trade name that says
its own frequency or is the only licence of its holder; else kind=relay with the call sign as the name (the holder is in owner)."""
import collections
import csv
import glob
import re

from apac_common import CACHE, Country, clean, coord, db, distance_km, load_json, norm, num, os, read_text, source

SEEN = "2026-12-28"
UF = {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA", "22": "PI", "23": "CE", "24": "RN",
      "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR", "42": "SC",
      "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF"}
CORPORATE = re.compile(r"\b(funda[cç][aã]o|associa[cç][aã]o|prefeitura|ltda|s/?a|telecomunica\w+|comunica\w+|empresa|sistema|rede|tv|televis\w+|reitoria|"
                       r"universidade|c[aâ]mara|assembl[eé]ia|governo|instituto|grupo|radiodifus\w+|eireli|epp|me|municipal|sociedade|produ\w+|ebc)\b", re.I)
SMALL = {"De", "Da", "Do", "Das", "Dos", "E", "Em", "Na", "No"}
ON_AIR = {"C2", "C3", "C4", "C7", "C8"}         # licensed; or with a call sign and waiting for a paper


def title(s):
    out = []
    for i, w in enumerate(re.sub(r"\s+", " ", s).strip(" ,.-").split(" ")):
        t = w if any(c.isdigit() for c in w) else w.upper() if w.upper() in ("FM", "AM", "CBN", "BH", "RCC", "RCO", "JP") else w.capitalize()
        out.append(t.lower() if i and t in SMALL else t)
    t = " ".join(out)
    return re.sub(r"\bRadio\b", "Rádio", t)


def frequency(text):
    """The FM frequencies a name mentions, in kHz."""
    return {round(float(m.replace(",", ".")) * 1000) for m in re.findall(r"(?<!\d)(\d{2,3}[.,]\d)(?!\d)", text) if 76 <= float(m.replace(",", ".")) <= 108}


def city_lists():
    """[(town, band, kHz, name)] from the templates "Estações de rádio de <town>"."""
    out = []
    for path in glob.glob(os.path.join(CACHE, "wp", "pt_Predefini*Esta*.txt")):
        text = open(path, encoding="utf-8").read()
        m = re.search(r"\|\s*título\s*=\s*(.*)", text)
        town = re.search(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", m.group(1)) if m else None
        if not town:
            continue
        town = re.sub(r"\s*\(.*", "", town.group(1))
        for band in ("FM", "AM"):
            def field(k):
                f = re.search(r"\n\s*\|\s*" + k + "_" + band + r"\s*=(.*?)(?=\n\s*\|\s*\w+\s*=|\n\}\})", text, re.S)
                return f.group(1) if f else ""
            names = {}
            for t, n in re.findall(r"\[\[([^\]|]+)\|?([^\]]*)\]\]", field("nome")):
                names.setdefault(t.strip(), n.strip() or re.sub(r"\s*\(.*?\)", "", t).strip())
            items = [(names.get(t.strip()) or re.sub(r"\s*\(.*?\)", "", t).strip(), f) for t, f in re.findall(r"\[\[([^\]|]+)\|([\d.,]+)[^\]]*\]\]", field("frequencia"))]
            items += re.findall(r"\{\{\s*tooltip\s*\|\s*([^|{}\[\]]+?)\s*\|\s*([\d.,]+)[^{}]*\}\}", field("nome"))
            items += [(b, a) for a, b in re.findall(r"\{\{\s*tooltip\s*\|\s*([\d.,]+)\s*\|\s*([^|{}\[\]]+?)\s*\}\}", field("frequencia"))]
            for n, f in items:
                try:
                    v = float(f.replace(",", "."))
                except ValueError:
                    continue
                if 76 <= v <= 108 and band == "FM":
                    out.append((town, "fm", round(v * 1000), n))
                elif 520 <= v <= 1710 and band == "AM":
                    out.append((town, "am", int(v), n))
    return out


def radio_browser():
    """[(kHz, state, lat, lon, name, text, homepage)]"""
    out = []
    for r in load_json("rb", "BR.json"):
        for f in frequency(r["name"]):
            n = re.sub(r"\s*[-–|(]?\s*\b\d{2,3}[.,]\d\b\s*(MHz|FM)?\)?", "", r["name"], flags=re.I)
            n = re.split(r"\s+[-–|/]\s+|\s*\(", n)[0].strip(" -–|")
            if 2 < len(n) <= 40:
                out.append((f, norm(r["state"]), r.get("geo_lat"), r.get("geo_long"), n, norm(r["name"] + r["tags"] + r["state"]), r["homepage"]))
    return out


def main():
    csv.field_size_limit(10 ** 8)
    states = {r["code"][3:]: norm(r["name"]) for r in csv.DictReader(open(os.path.join(db.ROOT, "data", "br", "regions.csv"), encoding="utf-8"))}
    rows, seen = [], set()
    with open(os.path.join(CACHE, "br", "SCR_DADOS_RADIODIFUSAO_TV_GTVD_RTV_RTVD_FM_OM.csv"), encoding="cp1252", errors="replace", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            service, state = r["SiglaServico"], r["Status_state"]
            if service not in ("FM", "RTRFM", "ECRD", "OM") or state[:2] not in ("FM", "AM") or state[3:] not in ON_AIR:
                continue
            call = r["licenca_estacao_NomeIndicativo"].strip()
            if state[3:] not in ("C4", "C7") and not call:
                continue
            band = "am" if service == "OM" else "fm"
            v = float(r["frequency"].replace(",", "."))
            khz = int(v) if band == "am" else round(v * 1000)
            uf = UF.get((r["srd_planobasico_CodMunicipio"] or r["municipio_CodMunicipio"])[:2]) or r["srd_planobasico_SiglaUF"] or r["SiglaUF"]
            town = r["srd_planobasico_NomeMunicipio"] or r["NomeMunicipio"] or r["licenca_endereco_estacao_NomeMunicipio"]
            pos = [(r[a].replace(",", "."), r[b].replace(",", "."), k) for a, b, k in (
                ("licenca_loctx_coordinates_1", "licenca_loctx_coordinates_0", "tx"),
                ("srd_planobasico_MedLatitudeDecimal", "srd_planobasico_MedLongitudeDecimal", "tx"),
                ("municipio_MedLatitudeDecimal", "municipio_MedLongitudeDecimal", "town")) if r[a] and r[b]]
            pos = [(float(a), float(b), k) for a, b, k in pos if abs(float(a)) + abs(float(b)) > 1]
            # A sign lost, a digit lost: the first place that lies in the state, else the same with the sign turned.
            pos = [p for s in (1, -1) for a, b, k in pos for p in [(s * a, b, k)] if db.outside("BR-" + uf, s * a, b) < 0.3]
            la, lo, kind = pos[0] if pos else ("", "", "")
            key = (band, khz, r["licensee"], town, coord(la), coord(lo))
            if not uf or not town or key in seen or band == "am" and not 520 <= khz <= 30000:
                continue
            seen.add(key)
            rows.append(dict(band=band, khz=khz, call=call, owner=title(re.sub("^Ãss", "Ass", r["licensee"], flags=re.I)), cnpj=r["cnpj"], uf=uf, town=town, lat=la, lon=lo, kind=kind,
                             trade=r["licenca_entidade_NomeFantasia"], erp=r["erp"].replace(",", "."), fac=r["IdtPlanoBasico"] or r["srd_planobasico_IdtPlanoBasico"],
                             service=service))
    with open(os.path.join(CACHE, "br", "rep_srd_radcomsl.csv"), encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if not r["NumCanal"].isdigit() or r["IndStatusEstacao"] not in ("L", "") or not r["NomeIndicativoEstacao"]:
                continue
            m = [re.fullmatch(r"(\d+)([NSWEO])(\d\d)(\d\d)(\d*)", r[k]) for k in ("MedLatitude", "MedLongitude")]
            la, lo = ((-1 if x.group(2) in "SWO" else 1) * (int(x.group(1)) + int(x.group(3)) / 60 + int(x.group(4)) / 3600) if x else "" for x in m)
            uf = UF.get(r["CodMunicipioEst"][:2]) or r["SiglaUFEst"]
            if la != "" and db.outside("BR-" + uf, la, lo) >= 0.3:  # N for S now and then
                la, lo = (-la, lo) if db.outside("BR-" + uf, -la, lo) < 0.3 else ("", "")
            rows.append(dict(band="fm", khz=87900 + (int(r["NumCanal"]) - 200) * 200, call=r["NomeIndicativoEstacao"].strip(), owner=title(re.sub("^Ãss", "Ass", r["nomeentidade"], flags=re.I)), cnpj=r["numcnpjcpf"],
                             uf=uf, town=r["NomeMunicipioEst"], lat=la, lon=lo, kind="tx" if la != "" else "", trade=r["NomeFantasia"], erp="0.025", fac="rc" + r["idtestacao"], service="RADCOM"))
    licences = collections.Counter(r["cnpj"] for r in rows)
    towns = {norm(r["town"]) for r in rows}
    wiki = collections.defaultdict(list)
    for town, band, khz, n in city_lists():
        wiki[band, khz].append((norm(town), n))
    browser = collections.defaultdict(list)
    for x in radio_browser():
        browser[x[0]].append(x)
    where = {}
    for r in rows:
        if r["lat"] != "":
            where.setdefault(norm(r["town"]), (r["lat"], r["lon"]))
    c = Country("br", "br-mcom", SEEN, "3")
    def browse(r):
        """The one or more names Radio-Browser has on this frequency in or near the town"""
        hits = {}
        for f, st, la, lo, n, text, home in browser[r["khz"]]:
            close = la and r["lat"] != "" and distance_km(la, lo, r["lat"], r["lon"]) < 40
            if (norm(r["town"]) in text and len(norm(r["town"])) > 3 and (not st or st == states.get(r["uf"]) or norm(r["town"]) in st)) or close:
                hits.setdefault(norm(re.sub(r"\bfm\b|r[aá]dio", "", n, flags=re.I)), (n, home))
        return hits

    # Several licensees in reach of one name: nobody knows whose it is.
    sharing = collections.defaultdict(set)
    for r in rows:
        for name in browse(r) if r["band"] == "fm" else ():
            sharing[r["khz"], r["uf"], name].add(r["cnpj"])

    how = collections.Counter()
    for r in rows:
        name, src, conf, web = "", "br-mcom", "3", ""
        freqs = {r["khz"]}
        if r["service"] != "RADCOM":
            near = []
            for t, n in wiki[r["band"], r["khz"]]:
                d = 0 if t == norm(r["town"]) else distance_km(r["lat"], r["lon"], *where[t]) if t in where and r["lat"] != "" else 999
                if d < 60:
                    near.append((d, n))
            if near:
                name, src, conf = min(near)[1], "br-wikipedia", "2"
                how["wikipedia"] += 1
        if not name and r["band"] == "fm":
            hits = browse(r)
            if len(hits) == 1 and len(sharing[r["khz"], r["uf"], next(iter(hits))]) == 1:
                (name, web), src, conf = next(iter(hits.values())), "br-radio-browser", "2"
                name = name if norm(name) not in towns and not (norm(r["town"]) in norm(name) and len(name) > 25) else ""
                how["radio-browser"] += bool(name)
        if not name and r["trade"]:
            t = re.split(r",|/| - ", r["trade"])[0].strip()
            own = frequency(r["trade"])
            t = re.sub(r"\s*[-–]?\s*\b\d{2,3}[.,]\d\b\s*(MHZ|FM)?", " FM" if own and not re.search(r"\bFM\b", r["trade"].upper()) else "", t, flags=re.I).strip(" -")
            t = re.sub(r"\bFM( FM)+\b", "FM", t, flags=re.I)
            fits = own & freqs or not own and licences[r["cnpj"]] == 1
            if fits and len(t) > 2 and not re.fullmatch(r"[A-Z]{3,5}", t.upper().strip()) and not CORPORATE.search(t) and re.search(r"[A-Za-z]{2}", t) and norm(t) not in towns:
                name, src, conf, web = title(t), "br-mcom", "2", ""
                how["trade name"] += 1
        name = re.sub(r"\s+", " ", name)[:80].strip()
        rds = dict(owner=r["owner"][:120])
        key = r["call"] or f"{r['fac']}"
        first = r["band"] + str(r["khz"])
        if name:
            s = c.station(key, name, "pt", first=first, src=src, conf=conf, website=web if re.match(r"https?://\S+$", web or "") else "", languages="pt",
                          origin={"owner": [("br-mcom", "3", SEEN, "")]} if src != "br-mcom" else None, **rds)
        else:
            s = c.station(key, r["call"] or f"{r['service']} {r['fac']}", "zxx", first=first, kind="relay", **rds)
            how["no name"] += 1
        row = dict(freq_khz=str(r["khz"]), callsign=r["call"] if re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,11}", r["call"]) else "", facility=r["fac"], region="BR-" + r["uf"],
                   site=r["town"][:80], site_kind=r["kind"], lat=coord(r["lat"]), lon=coord(r["lon"]))
        try:
            power = num(float(r["erp"])) if r["erp"] else ""
        except ValueError:
            power = ""
        if r["band"] == "fm":
            c.add("fm", s, erp_kw=power, **row)
        else:
            c.add("am", s, **row)
    print(how)
    source("br-mcom", title="Dados de radiodifusão (SCR) and RADCOM stations, open data", publisher="Ministério das Comunicações (data of Anatel's Mosaico)",
           url="https://www.gov.br/mcom/pt-br/acesso-a-informacao/dados-abertos", kind="regulator", licence="LicenseRef-BR-public-domain",
           attribution="Source: Ministério das Comunicações / Anatel (Brazil), open data, processed.",
           terms="The dataset's metadata sheet (folha de metadados, field Licença) marks Domínio Público; open data under Decreto 8.777/2016, naming the source.", fetched=SEEN)
    source("br-wikipedia", title="Predefinição: Estações de rádio de <cidade>", publisher="Wikipedia contributors",
           url="https://pt.wikipedia.org/wiki/Categoria:!Predefinições_sobre_rádio_do_Brasil".replace("ç", "%C3%A7").replace("õ", "%C3%B5").replace("á", "%C3%A1"),
           kind="open-data", licence="CC-BY-SA-4.0", attribution="Station names compared with Wikipedia.",
           terms="Text CC BY-SA 4.0; only the name on a frequency is taken, each matched with a licence.", fetched=SEEN)
    source("br-radio-browser", title="Radio-Browser, stations of Brazil", publisher="Radio-Browser community", url="https://www.radio-browser.info/", kind="open-data",
           licence="CC0-1.0", attribution="Radio-Browser", terms="Station names, tags, links to homepages, language, country and state are public domain.", fetched=SEEN)
    c.save(part=lambda r: (r.get("region") or "BR-xx")[3:].split()[0].lower(), code="BR", name="Brazil", rds="partial", fm_low_khz=76100, fm_high_khz=107900, fm_step_khz=200, am_step_khz=10,
           fm_level="complete", fm_as_of=SEEN, fm_basis="The ministry's daily open data: every licensed FM station, relay and booster, and the licensed community stations",
           am_level="complete", am_as_of=SEEN, am_basis="The ministry's daily open data: every licensed medium wave station; short and tropical wave are not in it",
           dab_level="n/a",
           notes="Extended FM band 76.1 to 87.5MHz in use since 2021. No list of PI codes exists, pi is empty. A station whose brand no source gives has its call sign as name and kind=relay; owner is the licensee. Coordinates are the site of the frequency plan.")


if __name__ == "__main__":
    main()
