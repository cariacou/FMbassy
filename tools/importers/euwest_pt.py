"""Portugal: the frequency pages of RTP, Rádio Comercial, M80, Smooth FM and RFM (district or site, frequencies)."""
import html
import re

from euwest_lib import cached, cached_date, source

PAGES = [("Antena 1", "antena1", "https://antena1.rtp.pt/frequencias/"), ("Antena 2", "antena2", "https://antena2.rtp.pt/frequencias/"),
         ("Antena 3", "antena3", "https://antena3.rtp.pt/frequencias/"), ("Rádio Comercial", "radiocomercial", "https://radiocomercial.pt/frequencias"),
         ("M80", "m80", "https://m80.pt/frequencias"), ("Smooth FM", "smooth", "https://smoothfm.pt/frequencias"), ("RFM", "rfm", "https://rfm.pt/frequencias")]
F = r"(?:8[789]|9\d|10[0-7])[.,]\d"


def groups(path):
    """(place names, frequencies) as they follow each other on the page."""
    t = open(path, encoding="utf-8", errors="replace").read()
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    lines = [re.sub(r"\s+", " ", x).strip() for x in html.unescape(re.sub(r"<[^>]*>", "\n", t)).split("\n")]
    names, freqs = [], []
    for x in [x for x in lines if x]:
        found = re.findall(rf"(?<![\d.]){F}(?!\d)", x)
        rest = re.sub(rf"{F}|FM|MHz|[/|\s,-]", "", x)
        if found:
            if rest and not freqs or rest and freqs:
                if freqs:
                    yield names, freqs
                names, freqs = [re.sub(rf"\s*{F}.*", "", x)], []
            freqs += found
        elif rest:
            if freqs:
                yield names, freqs
                names, freqs = [], []
            names.append(x)
    if freqs:
        yield names, freqs


def pages(b):
    for name, f, url in PAGES:
        path = cached("dl", f"pt_{f}.html")
        seen = cached_date(path)
        src = source(f"pt-{f}-frequencias", f"Frequências {name}", "RTP" if f.startswith("antena") else name, url, "broadcaster", seen)
        key = b.station(name, src, 3, seen)
        n = 0
        for names, freqs in groups(path):
            sites = names[-len(freqs):] if f.startswith("antena") and len(names) > len(freqs) else [names[-1] if names and not f.startswith("antena") else ""] * len(freqs)
            for s, q in zip(sites, freqs):
                khz = round(float(q.replace(",", ".")) * 1000)
                if khz >= 87500 and len(s) < 60:
                    b.fm(key, "", khz, src, 3, seen, site=s)
                    n += 1
        b.link(key, "frequencies", url, src, seen)
        print("pt", name, n)


# Local licences that carry a network's programme: the network's station gets the frequency.
BRANDS = [("M80", "M80"), ("Smooth FM", "Smooth FM"), ("Mega Hits", "Mega Hits"), ("Cidade FM", "Cidade FM"), ("Rádio Amália", "Rádio Amália"), ("Vodafone FM", "Vodafone FM"), ("Record", "Record FM"), ("TSF", "TSF")]
SAME = {"RTP Antena 1": "Antena 1", "RTP Antena 2": "Antena 2", "RTP Antena 3": "Antena 3", "Radar": "Rádio Radar"}
DISTRICTS = dict(zip("Aveiro,Beja,Braga,Bragança,Castelo Branco,Coimbra,Évora,Faro,Guarda,Leiria,Lisboa,Portalegre,Porto,Santarém,Setúbal,Viana do Castelo,Vila Real,Viseu".split(","), (f"PT-{i:02d}" for i in range(1, 19))))
GENRES = {"Generalista": "varied", "Temático - Informativo": "news", "Temático - Cultural": "culture", "Temático - Desportivo Informativo": "sport"}


def erc(b):
    """The media regulator's list of radio operators: service, frequency, licence municipality, PS, operator. The cached copy
    has those columns only; addresses and the names of persons are left out."""
    import csv
    path = cached("dl", "erc", "or_clean.csv")
    seen, n = cached_date(path), 0
    src = source("pt-erc-operadores", "Listagem de Operadores Radiofónicos e respetivos Serviços de Programas", "Entidade Reguladora para a Comunicação Social", "https://www.erc.pt/pt/registo-de-ocs/listagem-de-registos-",
                 "regulator", seen, terms="Public register, linked from the regulator's page; only service, operator, frequency, municipality and PS read, no addresses or persons")
    for _, owner, name, _, freq, kind, _, district, town, ps in list(csv.reader(open(path, encoding="utf-8")))[1:]:
        m = re.match(r"(\d+(?:[.,]\d+)?)\s*(\w*)", freq)
        name = re.sub(r"\s+", " ", SAME.get(name, name))
        brand = next((v for k, v in BRANDS if re.match(re.escape(k) + r"\b", name)), None)
        key = b.station(brand or name, src, 3, seen, genre="" if brand else GENRES.get(kind, ""), owner="" if brand else owner)
        if not m:
            continue
        khz = round(float(m[1].replace(",", ".")) * (1 if m[2].lower() == "khz" else 1000))
        if khz < 2000:
            b.am(key, khz, src, 3, seen, site=town)
            continue
        if not 87500 <= khz <= 108000:
            print("pt frequency not read:", name, freq)
            continue
        region = DISTRICTS.get(district) or ("PT-30" if district in ("Ilha da Madeira", "Ilha de Porto Santo") else "PT-20" if district.startswith("Ilha") else "")
        for k in [k for k in b._fm if k[0] == key and k[2] == khz and not k[1]]:
            b._fm.pop(k)  # the broadcaster's page has the same frequency by district only
        have = next((k for k in b._fm if k[0] == key and k[2] == khz and k[1]), None)
        pi, conf = (have[1], int(b._fm.pop(have)["conf"])) if have and not have[3] else ("", 3)
        b.fm(key, pi, khz, src, conf, seen, site=town, region=region, ps=ps if len(ps) <= 8 else "")
        n += 1
    print("pt ERC rows", n)
