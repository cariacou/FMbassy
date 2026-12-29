"""ISO 3166-2 regions of countries redrawn after Natural Earth's shapes: GeoNames admin1 code -> (code, name)."""


def _t(text):
    out = {}
    for item in text.replace("\n", "|").split("|"):
        if item.strip():
            a, b, name = item.strip().split(" ", 2)
            out[a] = (b, name)
    return out


REGIONS = {
    "gh": _t("""01 AA Greater Accra|02 AH Ashanti|04 CP Central|05 EP Eastern|06 NP Northern|08 TV Volta|09 WP Western|10 UE Upper East|11 UW Upper West|12 AF Ahafo
13 BO Bono|14 BE Bono East|15 NE North East|16 OT Oti|17 SV Savannah|18 WN Western North"""),
    "np": _t("1 P1 Koshi|2 P2 Madhesh|3 P3 Bagmati|4 P4 Gandaki|5 P5 Lumbini|6 P6 Karnali|7 P7 Sudurpashchim"),
    "ke": _t("""10 01 Baringo|11 02 Bomet|12 03 Bungoma|13 04 Busia|14 05 Elgeyo/Marakwet|15 06 Embu|16 07 Garissa|17 08 Homa Bay|18 09 Isiolo|19 10 Kajiado|20 11 Kakamega|21 12 Kericho|22 13 Kiambu
23 14 Kilifi|24 15 Kirinyaga|25 16 Kisii|26 17 Kisumu|27 18 Kitui|28 19 Kwale|29 20 Laikipia|30 21 Lamu|31 22 Machakos|32 23 Makueni|33 24 Mandera|34 25 Marsabit|35 26 Meru|36 27 Migori
37 28 Mombasa|38 29 Murang'a|05 30 Nairobi City|39 31 Nakuru|40 32 Nandi|41 33 Narok|42 34 Nyamira|43 35 Nyandarua|44 36 Nyeri|45 37 Samburu|46 38 Siaya|47 39 Taita/Taveta|48 40 Tana River
49 41 Tharaka-Nithi|50 42 Trans Nzoia|51 43 Turkana|52 44 Uasin Gishu|53 45 Vihiga|54 46 Wajir|55 47 West Pokot"""),
    "cd": _t("""06 KN Kinshasa|08 BC Kongo Central|19 KG Kwango|20 KL Kwilu|24 MN Mai-Ndombe|18 KS Kasaï|23 KC Kasaï-Central|04 KE Kasaï-Oriental|21 LO Lomami|27 SA Sankuru|10 MA Maniema|12 SK Sud-Kivu
11 NK Nord-Kivu|17 IT Ituri|16 HU Haut-Uélé|30 TO Tshopo|13 BU Bas-Uélé|26 NU Nord-Ubangi|25 MO Mongala|28 SU Sud-Ubangi|02 EQ Équateur|31 TU Tshuapa|29 TA Tanganyika|15 HL Haut-Lomami|22 LU Lualaba|14 HK Haut-Katanga"""),
    "ci": _t("""93 AB Abidjan|76 BS Bas-Sassandra|94 CM Comoé|77 DN Denguélé|95 GD Gôh-Djiboua|81 LC Lacs|82 LG Lagunes|78 MG Montagnes|96 SM Sassandra-Marahoué|87 SV Savanes|90 VB Vallée du Bandama|97 WR Woroba|98 YM Yamoussoukro|92 ZZ Zanzan"""),
    "kz": _t("""12510143 10 Abai|03 11 Aqmola|04 15 Aqtöbe|01 19 Almaty Region|06 23 Atyraū|07 27 West Kazakhstan|17 31 Zhambyl|12510144 33 Zhetisu|12 35 Qaraghandy|13 39 Qostanay|14 43 Qyzylorda|09 47 Mangghystaū
11 55 Pavlodar|16 59 North Kazakhstan|10 61 Turkistan|12510145 62 Ulytau|15 63 East Kazakhstan|05 71 Astana|02 75 Almaty|1537272 79 Shymkent"""),
}
