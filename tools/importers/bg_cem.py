"""Bulgaria: the media council's public register of terrestrial broadcasting (programme, town, frequency, licensee, website)."""
import os
import re
import sys

from lxml import html

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, day, khz, latin, norm, source, title, town, wiki_source, wiki_tables  # noqa: E402

# Register name -> how the station writes itself. Others: capitals to normal writing.
NAMES = {"РАДИО БЪЛГАРИЯ ОН ЕР/ BULGARIA ON AIR": "Bulgaria ON AIR", "ЕНДЖОЙ/ N-JOY": "N-JOY", "РАДИО ЕНЕРДЖИ": "Радио Energy", "РАДИО ФРЕШ/ RADIO FRESH": "Radio Fresh", "VIVA ROCK": "Viva Rock",
         "NOVA NEWS": "Nova News", "РАДИО ФМ + / RADIO FM +": "Радио FM+", "РАДИО ФМ +/ RADIO FM +": "Радио FM+", "РАДИО THE VOICE": "The Voice", "бТВ РАДИО/ bTV RADIO": "bTV Radio", "БГ РАДИО": "БГ Радио",
         "РАДИО 1 РОК": "Радио 1 Рок", "РАДИО МЕДЖИК ФМ": "Magic FM", "ЗИ-РОК/ Z-ROCK": "Z-Rock", "ПАУЪР ФМ/ POWER FM": "Power FM", "РАДИО MIXX": "Радио Mixx", "РАДИО МЕЛОДИ/ RADIO MELODY": "Radio Melody",
         "KATRA FM/ КАТРА ФМ": "Katra FM", "АЛМА МАТЕР/ ALMA MATER": "Алма Матер", "БНР - РАДИО КЪРДЖАЛИ": "Радио Кърджали", "БУМЕРАНГ FM/ BUMERANG FM": "Бумеранг FM", "ДАРИК РАДИО БЪЛГАРИЯ": "Дарик Радио",
         "ДЖАЗ ФМ/ JAZZ FM": "Jazz FM", "НОВА-НОВА ЗАГОРА": "Радио Нова – Нова Загора", "ОБЩИНСКО РАДИО ВЕЛИКО ТЪРНОВО": "Общинско радио Велико Търново", "РАДИО ЕВРОНЮЗ БЪЛГАРИЯ": "Радио Euronews България",
         "РАДИО ХОТ ФМ - ВРАЦА": "Радио Хот ФМ – Враца", "ГЛАСЪТ НА БУРГАС": "Гласът на Бургас", "ХОРИЗОНТ": "БНР Хоризонт", "ХРИСТО БОТЕВ": "БНР Христо Ботев", "РАДИО БЪЛГАРИЯ": "Радио България",
         "РАДИО РИТЪМ +": "Радио Ритъм+", "РАДИО К 2": "Радио К2", "РАДИО В 99": "Радио В 99", "РАДИО ВИТОША": "Радио Витоша"}
LATIN = {"Радио Сити": "Radio City", "Радио Вега Плюс": "Radio Vega Plus", "Астра Плюс": "Astra Plus", "Радио Фокус": "Radio Focus", "Радио 1 Рок": "Radio 1 Rock", "Радио Силвър": "Radio Silver"}
GENRE = [("религиоз", "religion"), ("рок музик", "rock"), ("джаз", "jazz"), ("класическ", "classical"), ("фолклор", "folk"), ("CHR", "top-40"), ("новин", "news"), ("Информацион", "news"), ("спорт", "sport")]


def register():
    pages = ["reg.html"] + [f"reg_{i}.html" for i in range(1, 29)]
    for p in pages:
        for box in html.fromstring(open(cached("bg", p), encoding="utf-8").read()).xpath('//span[@class="boxActs"]'):
            text = lambda e: re.sub(r"\s+", " ", e.text_content()).strip()
            row, label = {"name": text(box.xpath('.//span[@class="boxCompanyHeading"]')[0])}, None
            for s in box.xpath(".//span"):
                kind = s.get("class") or ""
                if "boxCompanyLegend" in kind:
                    label = text(s)
                elif "boxCompanyData" in kind and label:
                    row[label] = text(s)
            if row.get("Вид дейност") == "Радио":
                yield row


def main():
    b, missing, odd = Build("bg", "bg"), set(), []
    b.register_sites = True
    src, seen = "bg-cem", day("bg", "reg.html")
    source(src, "Публичен регистър – линейни услуги, наземно радиоразпръскване", "Съвет за електронни медии", "https://www.cem.bg/linear_reg.php?cat=2&lang=bg", "regulator", seen,
           terms="Public register of the media council; programme, town, frequency, licensee and website taken as facts")
    rows, count = list(register()), {}
    for r in rows:
        count[norm(NAMES.get(r["name"], r["name"]))] = count.get(norm(NAMES.get(r["name"], r["name"])), 0) + 1
    for r in rows:
        name = NAMES.get(r["name"]) or title(r["name"])
        cyrillic = LATIN.get(name) or latin(name, "bg")
        web = r.get("Уеб сайт", "").split(" ")[0]
        owner = re.sub(r"\s*»$", "", r.get("Лице", ""))
        public = owner.startswith("БЪЛГАРСКО НАЦИОНАЛНО") or "Обществен" in r["Вид на доставчика"]
        kw = dict(lang="bg" if cyrillic else "en", name_latin=cyrillic, key=norm(name), website=web if web.startswith("http") else "", owner="Българско национално радио" if "НАЦИОНАЛНО РАДИО" in owner.upper() else owner,
                  languages="bg", genre=next((g for t, g in GENRE if t in r["Профил"]), ""))
        if name.startswith("БНР ") or count.get(norm(name), 0) >= 3 or r["Вид обхват"].startswith("Национален"):
            key = b.network(name, src, 3, seen, **kw)
        else:
            key = b.station(name, src, 3, seen, **kw)
        hit = re.search(r"(?:гр\.|с\.|град|общ\.)?\s*([^\d]+?)\s*(\d{2,3}[.,]\d+)", re.sub(r"^\S+\s+", "", r["Вид обхват"]))
        if not hit:
            odd.append((r["name"], r["Вид обхват"][:80]))
            continue
        place = re.sub(r"^(гр\.|с\.|град)\s*", "", hit[1]).replace("честота", "").strip(" ,")
        place = re.sub(r"^гр\.\s*", "", place)
        at = town("bg", place)
        if not at:
            missing.add(place)
        b.fm(key, "", khz(hit[2]), src, 3, seen, site=place, **at)
    for name, page in (("ХОРИЗОНТ", "Horizont (radio station)"), ("ХРИСТО БОТЕВ", "Hristo Botev Radio")):
        src = wiki_source("bg-wikipedia-" + page.split(" ")[0].lower(), page, "en", page, "2026-12-28")
        key = norm(NAMES.get(name, name))
        if key not in b.st:
            key = b.network("Христо Ботев", src, 1, "2026-12-28", name_latin="Hristo Botev", key=key, owner="Българско национално радио", languages="bg", genre="culture")
        for _, table in wiki_tables(cached("wp", f"en_{page}.txt")):
            for r in table:
                c = [x[0].strip() for x in r]
                if len(c) > 1 and re.fullmatch(r"\d{2,3}\.\d{1,2}", c[1]) and 87 < float(c[1]) < 108.1:
                    b.fm(key, "", khz(c[1]), src, 1, "2026-12-28", site=c[0], **town("bg", c[0]))
    print("without a frequency:", odd)
    print("no coordinates:", sorted(missing))
    return b


if __name__ == "__main__":
    main().write(dict(code="BG", name="Bulgaria", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="most", fm_as_of="2026-12-28",
                      fm_basis="The media council's register of all terrestrial radio licences; the public and national networks' transmitters are not in it", am_level="none", dab_level="none",
                      notes="PI codes are not known. Sites are town centres (GeoNames)."))
