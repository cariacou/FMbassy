"""UAE, Saudi Arabia, Qatar, Kuwait, Egypt: no open register was found, so these rows are what broadcasters' own pages (and, with conf 1, one
guide, one newspaper and Radio-Browser) say, written down here by hand. Pages saved in the cache's gulf/ and eg/ folders."""
import sys

from apac_common import Country, source

SEEN = "2026-12-28"
BAND = dict(fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9)


def fill(c, rows, **common):
    """rows: name, language of the name, name in Latin letters, owner, [(MHz, region, site)], source, conf[, genre]"""
    for name, lang, latin, owner, places, src, conf, *genre in rows:
        i = c.station(name, name, lang, latin=latin, first="fm" + str(round(places[0][0] * 1000)) if places else "", owner=owner, src=src, conf=conf, genre=genre[0] if genre else "", **common)
        for mhz, region, site in places:
            c.add("fm", i, freq_khz=str(round(mhz * 1000)), region=region, site=site, src=src, conf=conf)


def page(i, title, publisher, url, terms="No licence stated. Names, places and frequencies as facts.", kind="broadcaster"):
    source(i, title=title, publisher=publisher, url=url, kind=kind, licence="none-stated", attribution=publisher, terms=terms, fetched=SEEN)


def uae():
    c = Country("ae", "ae-admn", SEEN, "3")

    def admn(name, genre="", **f):
        where = {"az": ("AE-AZ", "Abu Dhabi"), "ain": ("AE-AZ", "Al Ain"), "du": ("AE-DU", "Dubai"), "sh": ("AE-SH", "Sharjah")}
        return (name, "en", "", "Abu Dhabi Media", [(v, *where[k]) for k, v in f.items()], "ae-admn", "3", genre)

    def arn(name, mhz, genre=""):
        return (name, "en", "", "Arabian Radio Network", [(mhz, "AE-DU", "")], "ae-arn", "3", genre)
    fill(c, [admn("Quran Kareem Radio", "religion", az=98.1, ain=88.6, du=88.2), admn("Abu Dhabi FM", az=98.4), admn("Emarat FM", az=95.8, ain=94.9, du=97.1, sh=97.1), admn("Radio 1", az=100.5, du=104.1), admn("Radio 2", az=106.0, du=99.3),
             admn("Star FM", az=92.4, ain=100.1, du=99.9), admn("Abu Dhabi Classic FM", "classical", az=91.6, ain=105.2, du=87.9), admn("Kadak FM", az=97.3, ain=95.6, du=88.8),
             arn("Tag 91.1", 91.1), arn("Dubai 92", 92.0), arn("Radio Shoma 93.4", 93.4), arn("Hit 96.7", 96.7), arn("Al Arabiya 99", 99.0), arn("Al Khaleejiya 100.9", 100.9), arn("City 1016", 101.6), arn("Dubai Eye 103.8", 103.8, "news"), arn("Virgin Radio Dubai 104.4", 104.4, "pop"),
             ("Mirchi 102.4", "en", "", "", [(102.4, "AE-DU", "Dubai")], "ae-mirchi", "3"),
             ("LUV 107.1", "en", "", "", [(107.1, "AE-DU", "")], "radio-browser", "1"), ("Big FM 106.2", "en", "", "", [(106.2, "AE-DU", "")], "radio-browser", "1")])
    page("ae-admn", "Brand pages of the radio stations (frequencies per city)", "Abu Dhabi Media Network", "https://www.admn.ae/en/")
    page("ae-arn", "Our stations", "Arabian Radio Network", "https://www.arn.ae/")
    page("ae-mirchi", "Mirchi 102.4 FM Dubai", "Mirchi", "https://mirchi.ae/")
    c.save(code="AE", name="United Arab Emirates", rds="partial", **BAND, fm_level="national", fm_as_of=SEEN, fm_basis="Pages of Abu Dhabi Media (8 stations, frequencies per city) and Arabian Radio Network (9 stations); Sharjah's, Ajman's, Fujairah's and Ras Al Khaimah's own stations are missing",
           am_level="none", dab_level="none", notes="RDS is not settled: no source found says which stations send it or with which PI. WorldDAB (August 2023): no T-DAB+ on air, though new cars must receive it.")


def saudi():
    c = Country("sa", "sa-mixfm", SEEN, "3")
    mix = [("جدة", "02", 105.5), ("الرياض", "01", 98), ("الدمام", "04", 98), ("المدينة", "03", 98), ("مكة المكرمة", "02", 106), ("ينبع", "03", 106), ("أبها", "14", 106), ("الطائف", "02", 101.4), ("نجران", "10", 101), ("الهفوف", "04", 98.9), ("سكاكا", "12", 103),
           ("الخرج", "01", 103), ("تبوك", "07", 93), ("بريدة", "05", 105.5), ("حائل", "06", 98), ("جازان", "09", 98.4), ("جبيل", "04", 98.4), ("عرعر", "08", 106), ("المجمعة", "01", 106.2), ("الباحة", "11", 106.4)]
    fill(c, [("مكس إف إم", "ar", "Mix FM", "", [(f, "SA-" + r, s) for s, r, f in mix], "sa-mixfm", "3", "pop"), ("MBC LOUD FM", "en", "", "MBC Group", [(99.0, "SA-01", "Riyadh"), (94.3, "SA-02", "Jeddah"), (88.5, "SA-04", "Dammam")], "sa-mbc", "3", "pop")])
    page("sa-mixfm", "ترددات", "Mix FM KSA", "https://www.mixfm-sa.com/frequency")
    page("sa-mbc", "Turn it up! Announcing the launch of MBC LOUD FM (15 May 2023)", "MBC Group", "https://www.mbc.net/news/15")
    c.save(code="SA", name="Saudi Arabia", rds="partial", **BAND, fm_level="none", am_level="none", dab_level="none",
           notes="Only two networks could be filled from their own pages (Mix FM in 20 cities, MBC LOUD FM in 3); the state networks, MBC FM, Panorama, Rotana and UFM are missing. RDS is not settled. DAB+ (WorldDAB, March 2026): regular since 7 August 2023 in Riyadh, Dammam and Jeddah, then NEOM, Hail, Medina, Al Ahsa, Qassim, in 2026 Mecca, Abha, Al Baha, Tabuk, Arar, Sakaka, Najran, Duba, Al Ula; no source names blocks, ids or services.")


def qatar():
    c = Country("qa", "radio-browser", SEEN)
    fill(c, [("Radio Olive", "en", "", "", [(106.3, "", "")], "radio-browser", "1"), ("Qabayan Radio", "en", "", "", [(94.3, "", "")], "radio-browser", "1")])
    c.save(code="QA", name="Qatar", rds="partial", **BAND, fm_level="none", am_level="none", dab_level="none",
           notes="Two stations only, whose listing in Radio-Browser carries the frequency; the one list that was found is under all rights reserved and was taken out. RDS is not settled. WorldDAB (September 2023): one regular DAB+ multiplex with 10 services, all simulcast on FM, 100% of the population; no source names block, ids or services.")


def kuwait():
    c = Country("kw", "kw-worlddab", SEEN)
    fill(c, [("إذاعة الذكر الحكيم", "ar", "Al-Thikr Al-Hakim", "Ministry of Information", [(94.9, "", "")], "kw-alrai", "1", "religion"), ("Easy 92.5", "en", "", "Ministry of Information", [(92.5, "", "")], "kw-worlddab", "1")]
         + [(n, "en", "", "Ministry of Information", [], "kw-worlddab", "1") for n in ("Holy Quran", "International", "Main Program", "Second Program", "Super Station", "Sha'abia", "Arabic Classic", "Kuwait F.M.", "OFM")])
    page("kw-alrai", "«الإعلام» تطلق إذاعة الذكر الحكيم (January 2023)", "Al-Rai", "https://www.alraimedia.com/article/1623152/", kind="observation")
    page("kw-worlddab", "Kuwait: multiplexes", "WorldDAB", "https://www.worlddab.org/why-dab-plus/countries/kuwait/multiplexes", kind="observation")
    c.save(code="KW", name="Kuwait", rds="partial", **BAND, fm_level="none", am_level="none", dab_level="none",
           notes="Two FM frequencies only: the ministry's site shows none and every list found is barred or unclear. RDS is not settled. DAB+ is regular: one national multiplex, KUWAIT DAB, block 11B (WorldDAB); its services are in stations.csv, but no source gives ensemble or service ids.")


def egypt():
    c = Country("eg", "eg-telegraph", SEEN)
    quran = """القاهرة الكبرى|C|92.9;سفاجا|BA|96.7;حلايب|BA|99.6;محافظات الدلتا||101.1;شرم الشيخ|JS|92.0;دهب|JS|90.3;إسنا|LX|97.5;المنيا|MN|95.3;أسوان|ASN|91.7;الغردقة|BA|96.3;المناجم البحرية|GZ|90.1;الإسكندرية|ALX|89.7;سوهاج|SHG|103.1;الأقصر|LX|89.1;السلوم|MT|88.4;واحة الخارجة|WAD|87.8;نجع حمادي|KN|95.3;أسيوط|AST|87.6;سانت كاترين|JS|103.9;رفح|SIN|94.0;رأس غارب|BA|93.5;شلاتين|BA|101.7;إدفو|ASN|101.7;قنا|KN|99.1;مرسى مطروح|MT|87.6;الواحات البحرية|GZ|88.0;الداخلة|WAD|93.8;دمياط|DT|101.2;سيدي براني|MT|87.6;القصير|BA|92.8;كوم امبو|ASN|94.4;السويس|SUZ|89.8;الفيوم|FYM|90.6;واحة سيوة|MT|90.6;أبو سمبل|ASN|98.2;الفرافرة|WAD|88.4"""
    rows = [(float(f), "EG-" + r if r else "", s) for s, r, f in (x.split("|") for x in quran.split(";"))]
    fill(c, [("إذاعة القرآن الكريم", "ar", "Holy Quran Radio", "National Media Authority", rows, "eg-telegraph", "1", "religion"), ("نجوم إف إم", "ar", "Nogoum FM", "", [(100.6, "", "")], "eg-nogoum", "3", "pop"),
             ("Al Aghani Radio", "en", "", "National Media Authority", [(105.8, "", "")], "eg-wikidata", "1"), ("ON Sport FM", "en", "", "", [(93.7, "", "")], "eg-wikidata", "1", "sport"),
             ("Mix FM", "en", "", "", [(87.8, "EG-C", "")], "radio-browser", "1"), ("Radio 9090", "en", "", "", [(90.9, "EG-C", "")], "radio-browser", "1"), ("Radio Hits", "en", "", "", [(88.2, "EG-C", "")], "radio-browser", "1")])
    page("eg-telegraph", "تردد إذاعة القرآن الكريم بجميع محافظات مصر (1 March 2025)", "Telegraph Misr", "https://www.egypttelegraph.com/article/124138/", kind="observation")
    page("eg-nogoum", "نجوم إف إم", "Nogoum FM", "https://www.nogoumfm.net/")
    source("eg-wikidata", title="Wikidata, radio stations in Egypt", publisher="Wikidata", url="https://www.wikidata.org/", kind="open-data", licence="CC0-1.0", attribution="Wikidata", fetched=SEEN)
    c.save(code="EG", name="Egypt", rds="partial", **BAND, fm_level="none", am_level="none", dab_level="none",
           notes="The Quran network by town (one newspaper, March 2025) and six private stations; the General Programme, Middle East Radio, Radio Masr, Nile FM, Mega FM and Shaabi FM are missing, because the usable lists cite a frequency club. RDS: a few stations are reported to send it, no source gives a PI.")


if __name__ == "__main__":
    for f in sys.argv[1:] or ["uae", "saudi", "qatar", "kuwait", "egypt"]:
        globals()[f]()
