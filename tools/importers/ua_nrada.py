"""Ukraine: the media council's register of media (radio on frequencies: callsign, town, region, frequency, licensee)."""
import os
import re
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, county, day, khz, latin, norm, source, title, town  # noqa: E402

FILE = "dodatok_perelik-subyektiv-u-sferi-media-stanom-na-01.12.2026.xlsx"
SUSPILNE = "Суспільне мовлення України"
# (pattern on the callsign, name, Latin name when it is not the plain romanisation, genre): the networks and callsigns with a slogan.
NAMES = [("^УКРАЇНСЬКЕ РАДІО$", "Українське радіо", "Ukrainian Radio", "news"), ("^Радіо Промінь$", "Радіо Промінь", "Radio Promin", "pop"), ("^Радіо Культура$", "Радіо Культура", "Radio Kultura", "culture"),
         ("^ХІТ ФМ$", "Хіт FM", "Hit FM", "top-40"), ("П'ЯТНИЦЯ", "Радіо П'ятниця", "Radio Piatnytsia", "pop"), ("^РАДІО НВ$", "Радіо НВ", "Radio NV", "talk"), ("^Мелодія FM$", "Мелодія FM", "Melodia FM", "oldies"),
         ("^Радіо БАЙРАКТАР$", "Радіо Байрактар", "Radio Bayraktar", "pop"), ("^Наше Радіо$", "Наше радіо", "Nashe Radio", ""), ("^Люкс ФМ$", "Люкс FM", "Lux FM", "top-40"), ("ПЕРЕЦЬ F", "Перець FM", "Perets FM", ""),
         ("РОКС", "Radio ROKS", "Radio ROKS", "rock"), ("КРАЇНА ФМ", "Країна FM", "Kraina FM", ""), ("РЕЛАКС$", "Радіо Relax", "Radio Relax", "easy"), ("^ШЛЯГЕР$", "Шлягер FM", "Shlyager FM", ""), ("KISS FM", "Kiss FM", "", "other-music"),
         ("^МАКСИМУМ", "Радіо Максимум", "Radio Maximum", "top-40"), ("^FM Галичина$", "FM Галичина", "FM Halychyna", ""), ("Львівська хвиля", "Львівська хвиля", "Lvivska Khvylia", ""), ("^АВТО РАДІО$", "Авторадіо", "Avtoradio", ""),
         ("^NovaLine$", "NovaLine", "", ""), ("Сяйво", "Радіо Сяйво", "Radio Siaivo", ""), ("^POWER FM$", "Power FM", "", "other-music"), ("Місто над Бугом", "Радіо Місто над Бугом", "Radio Misto nad Buhom", ""),
         ("RADIO HIT", "Radio Hit", "", ""), ("ПУЛЬС \"PULZUS", "Радіо Пульс", "Pulzus Rádió", ""), ("УМАНЬ - це", "Радіо Умань", "", ""), ("Стрий FM –", "Радіо Стрий FM", "", ""), ("NewDayFM", "NewDay FM", "", ""),
         ("ТРИЗУБ", "Тризуб FM", "Trident FM", ""), ("^Класик радіо$", "Класик Радіо", "Classic Radio", "classical"), ("Конотопське", "Перше Конотопське", "", ""), ("^Радіо Марія$", "Радіо Марія", "Radio Maria", "religion"),
         ("Голос надії", "Радіо Голос надії", "Radio Holos Nadii", "religion"), ("Еммануїл", "Радіо Еммануїл", "Radio Emmanuil", "religion"), ("^АВЕРС$", "Аверс", "", ""), ("Ностальжі|NOSTALGIE", "Радіо Ностальжі", "Radio Nostalgie", "oldies"),
         ("^Radio Jazz$", "Radio Jazz", "", "jazz"), ("^DJ FM$", "DJ FM", "", "other-music"), ("^Європа Плюс$", "Європа Плюс", "Europa Plus", "top-40"), ("ДЗВОНИ", "Радіо Дзвони", "", "religion"), ("Май, завжди", "Радіо Май", "", ""),
         ("Крим. Реалії", "Радіо Крим.Реалії", "Radio Krym.Realii", "news"), ("РЕКОРД ФМ", "Радіо Рекорд FM", "", ""), ("^Сокаль з тобою", "Сокаль FM", "", ""), ("^Броди FM", "Броди FM", "", ""), ("Миргород", "Радіо Миргород", "", ""), ("^Нова хвиля 101", "Нова хвиля", "", "")]
# Callsigns that are a piece of music or a sentence, not a name.
NO_NAME = re.compile(r"фрагмент|уривок|музичний твір|послідовне|мелодія І\. Білозіра|на музику|^Говор|^В ефірі|^в ефірі|^В етері|В ефірі|^\d+[,. ]|^СЬОГОДНІ|Гармонія", re.I)


def programme(call):
    call = re.sub(r"\s+", " ", call).strip().replace("’", "'")
    for pattern, name, roman, genre in NAMES:
        if re.search(pattern, call, re.I):
            return name, roman or latin(name, "uk"), genre
    if NO_NAME.search(call) and "106 і 1" not in call:
        return None
    call = re.sub(r"\((fm|комбіноване)\)", "", call).strip()
    call = call.rstrip('"').strip() if call.count('"') % 2 else call
    call = re.sub(r'^(радіо|Радіо|РАДІО) "([^"]+)"$', r"\1 \2", call).strip("«» ").replace('"', "")
    call = title(call, ("НВ", "TV7+", "СТВ", "ПТРК", "ТРК", "ТКС", "ФМ+", "ТВА", "ТІС", "ІРТА", "ТІМ", "MID", "РАІ", "M", "М"))
    call = call[:1].upper() + call[1:]
    return re.sub(r"\bФМ\b", "FM", call), "", ""


def main():
    b, missing, unnamed, crimea, old_band, dab = Build("ua", "uk"), set(), 0, 0, 0, []
    src, seen = "ua-nrada", day("ua", "per.xlsx")
    source(src, "Перелік суб'єктів у сфері медіа станом на 01.12.2026", "Національна рада України з питань телебачення і радіомовлення", "https://nrada.gov.ua/wp-content/uploads/2026/12/" + FILE, "regulator", seen,
           terms="Public register of the council, offered as a file; callsign, town, region, frequency and licensee taken as facts")
    table = []
    for r in openpyxl.load_workbook(cached("ua", "per.xlsx"), read_only=True)["Ліцензіати_Реєстранти"].iter_rows(values_only=True):
        if r[4] != "Радіомовлення з використанням радіочастотного спектра" or not r[12] or "призупинена" in str(r[15]):
            continue
        if "T-DAB" in str(r[10]) or "D" in str(r[12]):
            dab.append((r[7], r[8], r[12]))
            continue
        if r[9] == "АР Крим":
            crimea += 1
            continue
        got = programme(str(r[7]))
        if not got:
            unnamed += 1
            continue
        table.append((got, r))
    count = {}
    for (name, _, _), _ in table:
        count[norm(name)] = count.get(norm(name), 0) + 1
    for (name, roman, genre), r in table:
        owner = str(r[0])
        owner = SUSPILNE if "СУСПІЛЬНА ТЕЛЕРАДІОКОМПАНІЯ" in owner else ""
        roman = roman or latin(name, "uk")
        kw = dict(lang="uk" if latin(name, "uk") else "en", name_latin=roman if latin(name, "uk") else "", genre=genre, owner=owner, languages="uk")
        many = count[norm(name)] >= 3
        # Two small stations of one name in different regions are two stations.
        key = b.network(name, src, 3, seen, key=norm(name), **kw) if many else b.station(name, src, 3, seen, key=norm(name) + "|" + str(r[9]), **kw)
        place = re.sub(r"^(м|смт|с|с-ще|с-щe|селище|місто|сел)(\.\s*|\s+)", "", str(r[8]).strip()).replace("’", "'")
        region = county("ua", str(r[9] or "").replace("обл.", "область").replace("м. Київ", "Київ"))
        at = town("ua", place, region) if region else town("ua", place)
        if not at:
            missing.add((place, r[9]))
        freq = re.sub(r"^9,(\d)(\d\d)$", r"9\1,\2", str(r[12]).strip())
        value = float(freq.replace(",", "."))
        if value < 2:  # Medium wave in MHz. Those of the east stopped with the occupation.
            if r[9] not in ("Донецька обл.", "Луганська обл."):
                b.am(key, round(value * 1000), src, 3, seen, site=place, **at)
            continue
        if not 87.5 <= value <= 108:
            old_band += 1
            continue
        b.fm(key, "", khz(value), src, 3, seen, site=place, **at)
    b.write(dict(code="UA", name="Ukraine", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="most", fm_as_of="2026-12-01",
                 fm_basis="The media council's register of all radio licences with frequency and town; no PI codes", am_level="most", am_as_of="2026-12-01", am_basis="The same register", dab_level="none",
                 notes=f"No PI code is known. {crimea} licences for places in Crimea and {unnamed} rows whose callsign is a tune or a sentence are left out, also {old_band} on the old band 66-74 MHz; stations in occupied areas may be off the air. Sites are town centres (GeoNames)."))
    print("DAB rows:", dab)
    print("no coordinates:", len(missing), sorted(missing, key=str)[:60])


if __name__ == "__main__":
    main()
