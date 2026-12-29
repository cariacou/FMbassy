"""Japan. Commercial FM and the FM relays of AM stations: the ministry's list (jp/fmlist.html). NHK AM / NHK FM main stations, commercial
AM and community FM: Wikipedia, held against a second source where there is one (a receiver maker's preset lists per prefecture,
jp/sony.html for AM and jp/sony542.html for FM; the ministry's leaflet for Hokkaido). NHK's own site forbids crawlers and was not read."""
import collections
import html
import re

import jp_musen
from apac_common import CACHE, Country, clean, coord, norm, num, os, read_text, source, wikitables
from apac_regions import load, town_region

SEEN = "2026-12-28"
PREF = {v[0][:-1] if v[0] != "北海道" else v[0]: c for c, v in load("JP").items()}
# Legal name in the ministry's list: name on air, Latin name, prefectures.
FM = {
    "エフエム北海道": ("AIR-G'", "", "01"), "エフエム・ノースウエーブ": ("FM NORTH WAVE", "", "01"),
    "エフエム青森": ("エフエム青森", "FM Aomori", "02"), "エフエム岩手": ("エフエム岩手", "FM Iwate", "03"), "エフエム仙台": ("Date fm", "", "04"),
    "エフエム秋田": ("エフエム秋田", "FM Akita", "05"), "エフエム山形": ("Rhythm Station", "", "06"), "エフエム福島": ("ふくしまFM", "Fukushima FM", "07"),
    "エフエム東京": ("TOKYO FM", "", "13"), "J-WAVE": ("J-WAVE", "", "13"), "InterFM897": ("interfm", "", "13 14"), "エフエム群馬": ("FM GUNMA", "", "10"),
    "エフエム栃木": ("RADIO BERRY", "", "09"), "エフエムナックファイブ": ("NACK5", "", "11"), "ベイエフエム": ("bayfm", "", "12"),
    "横浜エフエム放送": ("FMヨコハマ", "FM Yokohama", "14"), "エフエム富士": ("FM FUJI", "", "19"), "エフエムラジオ新潟": ("FM NIIGATA", "", "15"),
    "長野エフエム放送": ("FM長野", "FM Nagano", "20"), "富山エフエム放送": ("FMとやま", "FM Toyama", "16"), "エフエム石川": ("エフエム石川", "FM Ishikawa", "17"),
    "福井エフエム放送": ("FM福井", "FM Fukui", "18"), "静岡エフエム放送": ("K-MIX", "", "22"), "エフエム愛知": ("FM AICHI", "", "23"), "ZIP-FM": ("ZIP-FM", "", "23"),
    "エフエム岐阜": ("エフエム岐阜", "FM Gifu", "21"), "三重エフエム放送": ("レディオキューブ FM三重", "radio CUBE FM Mie", "24"), "エフエム滋賀": ("e-radio", "", "25"),
    "エフエム京都": ("α-STATION", "Alpha-Station", "26"), "エフエム大阪": ("FM大阪", "FM Osaka", "27"), "FM802": ("FM802", "", "27"), "FM COCOLO": ("FM COCOLO", "", "27"),
    "兵庫エフエム放送": ("Kiss FM KOBE", "", "28"), "エフエム山陰": ("エフエム山陰", "FM San-in", "31 32"), "岡山エフエム放送": ("FM岡山", "FM Okayama", "33"),
    "広島エフエム放送": ("広島FM", "Hiroshima FM", "34"), "エフエム山口": ("エフエム山口", "FM Yamaguchi", "35"), "エフエム徳島": ("エフエム徳島", "FM Tokushima", "36"),
    "エフエム香川": ("FM香川", "FM Kagawa", "37"), "エフエム愛媛": ("FM愛媛", "FM Ehime", "38"), "エフエム高知": ("FM高知", "FM Kochi", "39"),
    "エフエム福岡": ("fm fukuoka", "", "40"), "CROSS FM": ("CROSS FM", "", "40"), "LOVE FM": ("LOVE FM", "", "40"), "エフエム佐賀": ("エフエム佐賀", "FM Saga", "41"),
    "エフエム長崎": ("エフエム長崎", "FM Nagasaki", "42"), "エフエム熊本": ("FMK", "", "43"), "エフエム大分": ("エフエム大分", "FM Oita", "44"),
    "エフエム宮崎": ("JOY FM", "", "45"), "エフエム鹿児島": ("μFM", "Myu FM", "46"), "エフエム沖縄": ("エフエム沖縄", "FM Okinawa", "47")}
AM = {
    "北海道放送": ("HBCラジオ", "HBC Radio", "01"), "STVラジオ": ("STVラジオ", "STV Radio", "01"), "青森放送": ("RABラジオ", "RAB Radio", "02"), "アイビーシー岩手放送": ("IBCラジオ", "IBC Radio", "03"),
    "東北放送": ("TBCラジオ", "TBC Radio", "04"), "秋田放送": ("ABSラジオ", "ABS Radio", "05"), "山形放送": ("YBCラジオ", "YBC Radio", "06"),
    "ラジオ福島": ("ラジオ福島", "Radio Fukushima", "07"), "TBSラジオ": ("TBSラジオ", "TBS Radio", "08 09 10 11 12 13 14"),
    "文化放送": ("文化放送", "Nippon Cultural Broadcasting", "08 09 10 11 12 13 14"), "ニッポン放送": ("ニッポン放送", "Nippon Broadcasting System", "08 09 10 11 12 13 14"),
    "LuckyFM茨城放送": ("LuckyFM", "", "08"), "栃木放送": ("CRT栃木放送", "CRT Tochigi Broadcasting", "09"), "アール・エフ・ラジオ日本": ("ラジオ日本", "Radio Nippon", "13 14"),
    "山梨放送": ("YBSラジオ", "YBS Radio", "19"), "新潟放送": ("BSNラジオ", "BSN Radio", "15"), "信越放送": ("SBCラジオ", "SBC Radio", "20"),
    "北日本放送": ("KNBラジオ", "KNB Radio", "16"), "北陸放送": ("MROラジオ", "MRO Radio", "17"), "福井放送": ("FBCラジオ", "FBC Radio", "18"), "静岡放送": ("SBSラジオ", "SBS Radio", "22"),
    "CBCラジオ": ("CBCラジオ", "CBC Radio", "21 23 24"), "東海ラジオ": ("東海ラジオ", "Tokai Radio", "21 23 24"), "岐阜放送": ("ぎふチャン ラジオ", "Gifu Chan Radio", "21"),
    "京都放送": ("KBS京都ラジオ", "KBS Kyoto Radio", "25 26"), "MBSラジオ": ("MBSラジオ", "MBS Radio", "26 27 28 29"), "朝日放送ラジオ": ("ABCラジオ", "ABC Radio", "26 27 28 29"),
    "大阪放送": ("ラジオ大阪", "Radio Osaka", "26 27 28 29"), "ラジオ関西": ("ラジオ関西", "Radio Kansai", "28"), "和歌山放送": ("wbs和歌山放送", "WBS Wakayama Broadcasting", "30"),
    "山陰放送": ("BSSラジオ", "BSS Radio", "31 32"), "山陽放送": ("RSKラジオ", "RSK Radio", "33"), "中国放送": ("RCCラジオ", "RCC Radio", "34"), "山口放送": ("KRYラジオ", "KRY Radio", "35"),
    "四国放送": ("JRTラジオ", "JRT Radio", "36"), "西日本放送": ("RNCラジオ", "RNC Radio", "37"), "南海放送": ("RNBラジオ", "RNB Radio", "38"), "高知放送": ("RKCラジオ", "RKC Radio", "39"),
    "RKB毎日放送": ("RKBラジオ", "RKB Radio", "40"), "九州朝日放送": ("KBCラジオ", "KBC Radio", "40"), "長崎放送": ("NBCラジオ", "NBC Radio", "42 41"),
    "熊本放送": ("RKKラジオ", "RKK Radio", "43"), "大分放送": ("OBSラジオ", "OBS Radio", "44"), "宮崎放送": ("MRTラジオ", "MRT Radio", "45"), "南日本放送": ("MBCラジオ", "MBC Radio", "46"),
    "琉球放送": ("RBCiラジオ", "RBC iRadio", "47"), "ラジオ沖縄": ("ラジオ沖縄", "Radio Okinawa", "47")}
AM_PAGE = {"アイビーシー岩手放送": "IBC岩手放送", "東海ラジオ": "東海ラジオ放送", "山陽放送": "RSK山陽放送"}
PRESET = {norm(a): norm(b) for a, b in (("IBS茨城放送", "LuckyFM"), ("AM岐阜ラジオ", "岐阜放送"), ("KBS京都", "京都放送"), ("WBS和歌山放送", "和歌山放送"),
                                        ("JRT四国放送", "四国放送"), ("RNC西日本放送", "西日本放送"), ("ROK ラジオ沖縄", "ラジオ沖縄"), ("STVラジオ", "STVラジオ"))}
NHK_PREF = dict(zip("札幌 函館 旭川 帯広 釧路 北見 室蘭 仙台 秋田 山形 盛岡 福島 青森 東京 長野 新潟 甲府 横浜 前橋 水戸 千葉 宇都宮 さいたま 名古屋 金沢 静岡 福井 富山 津 岐阜 大阪 京都 神戸 "
                    "和歌山 奈良 大津 広島 岡山 松江 鳥取 山口 松山 高知 徳島 高松 福岡 北九州 熊本 長崎 鹿児島 宮崎 大分 佐賀 沖縄 浜松 豊橋 彦根".split(),
                    "01 01 01 01 01 01 01 04 05 06 03 07 02 13 20 15 19 14 10 08 12 09 11 23 17 22 18 16 24 21 27 26 28 30 29 25 34 33 32 31 35 38 39 36 37 40 40 43 42 46 45 44 41 47 22 23 25".split()))


def tokens(path, enc="utf-8"):
    t = open(os.path.join(CACHE, "jp", path), "rb").read().decode(enc, "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "|", t))
    return [x.strip() for x in t.replace("\r", "").replace("\n", "|").split("|") if x.strip()]


def presets():
    """{(prefecture code, kHz)} of the receiver maker's lists."""
    out = {}
    for path, mul in (("sony.html", 1), ("sony542.html", 1000)):
        pref = None
        for t in tokens(path):
            p = re.sub(r"（.*", "", t)
            if p in PREF:
                pref = PREF[p]
            m = re.fullmatch(r"(.+?)\s*[:：]?\s*(\d{2,4}(?:\.\d)?)", t)
            if m and pref:
                out.setdefault(round(float(m.group(2)) * mul), set()).add((pref[3:], m.group(1)))
    return out


def romaji(kana):
    """Hepburn for text that is only kana, Latin letters and digits; else ""."""
    if re.search(r"[一-鿿々]", kana):
        return ""
    import pykakasi
    t = "".join(x["hepburn"] for x in pykakasi.kakasi().convert(kana))
    return re.sub(r"\s+", " ", t).strip()


def ministry():
    """[(section "FM"/"AM", legal name, place, kHz)]"""
    out, section, name = [], "", ""
    toks = tokens("fmlist.html", "cp932")
    for t in toks:
        if t.startswith("FM補完放送局"):
            section = "AM"
        elif t.startswith("FM放送局"):
            section = "FM"
        else:
            found = re.findall(r"[（(]([^）)]+(?:\([^)]*\))?)[）)]\s*(\d{2}\.\d)\s*MHz", t)
            if found and section and name:
                out += [(section, name, p, round(float(f) * 1000)) for p, f in found]
            elif not found and len(t) < 30 and "エリア" not in t:
                name = re.sub(r"[/／].*", "", t).strip()
    return out


def am_transmitters(legal):
    """{kHz: (place, call, W)} from the tables and lists of the broadcaster's article; no line that speaks of the past."""
    text = read_text("wp", "ja_" + re.sub(r"\W+", "_", AM_PAGE.get(legal, legal)) + ".txt")
    out = {}
    for heads, rows in wikitables(text):
        if re.search(r"沿革|歴史|過去|廃止|テレビ", heads):
            continue
        for r in rows:
            cells = [clean(c) for c in r]
            if any(re.search(r"廃止|廃局|休止|停波", c) for c in cells) or len(cells) > 12:
                continue
            for i, c in enumerate(cells):
                m = re.fullmatch(r"(?:AM)?\s*(\d{3,4})\s*kHz", c)
                if m and 531 <= int(m.group(1)) <= 1602 and int(m.group(1)) % 9 == 0:
                    call = next((re.sub(r"\W", "", x) for x in cells if re.fullmatch(r"JO[A-Z0-9]{2,3}", x)), "")
                    out.setdefault(int(m.group(1)), call)
    for line in text.split("\n"):
        m = re.fullmatch(r"\*+\s*[^\d]{1,14}?\s*[:：（ ]\s*(?:JO[A-Z]{2})?\s*(\d{3,4})\s*kHz.{0,30}", clean(line) if not line.startswith("*") else "*" + clean(line[1:]))
        if m and "年" not in line and int(m.group(1)) % 9 == 0 and "廃" not in line:
            out.setdefault(int(m.group(1)), "")
    return out


def bureau_tables(name):
    t = open(os.path.join(CACHE, "jp", "b", name + ".html"), "rb").read().decode("cp932", "replace")
    cell = lambda c: re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", c))).strip()
    return [[[cell(c) for c in re.findall(r"(?s)<t[dh].*?</t[dh]>", r)] for r in re.findall(r"(?s)<tr.*?</tr>", x)] for x in re.findall(r"(?s)<table.*?</table>", t)]


def bureaus():
    """Community stations of the ministry's regional bureaus: (prefectures it can be in, place, kHz, company, nickname, call sign)."""
    out = []

    def add(prefs, place, mhz, legal, nick, call=""):
        m = re.search(r"\d{2}\.\d", mhz)
        if m:
            out.append((prefs.split(), place, round(float(m.group()) * 1000), legal.replace("(株)", "株式会社").strip(), nick.strip(), re.sub(r"-FM$", "", call)))

    for r in bureau_tables("tokai")[0][1:]:
        if len(r) >= 5:
            add("21 22 23 24", r[1], r[4], r[0], r[3], r[2])
    for k, pref in ((0, "15"), (1, "20")):
        for r in bureau_tables("shinetsu")[k][1:]:
            if len(r) >= 5:
                legal, _, nick = r[0].partition("【")
                add(pref, r[4], r[1], legal, nick.partition("】")[2], r[2])
    for r in bureau_tables("kinki")[0][1:]:
        if len(r) >= 5:
            add("25 26 27 28 29 30", r[2], r[3], r[1], "")
    for r in bureau_tables("hokkaido")[0][1:]:
        if len(r) >= 5:
            add("01", r[3], r[4], r[1], r[2])
    for r in bureau_tables("chugoku")[0][1:]:
        if len(r) >= 4:
            add("31 32 33 34 35", r[2], r[3], r[0], r[1])
    for pref, table in zip("08 09 10 11 12 13 14 19".split(), bureau_tables("kanto")[3:11]):
        for r in table[1:]:
            if len(r) >= 4:
                m = re.match(r"(.*?)（(.*)）$", r[1])
                add(pref, r[2], r[3], m.group(1) if m else r[1], m.group(2) if m else "")
    return out


def main():
    towns = {}
    for name, la, lo, region, pop, other in town_region("JP"):
        for n in [name] + other:
            for k in {n, re.sub(r"[市町村区]$", "", n)}:
                towns.setdefault((region, k), (la, lo))
    second = presets()
    c = Country("jp", "jp-soumu-fm", SEEN, "3")

    def spot(regions, place):
        for r in regions:
            if (r, place) in towns:
                la, lo = towns[r, place]
                return r, dict(site=place, site_kind="town", lat=coord(la), lon=coord(lo))
        return None, dict(site=place)

    ids, unknown = {}, set()
    for section, legal, place, khz in ministry():
        table = FM if section == "FM" else AM
        if legal not in table:
            unknown.add(legal)
            continue
        name, latin, prefs = table[legal]
        regions = ["JP-" + p for p in prefs.split()]
        s = c.station(legal, name, "ja" if latin else "en", latin, owner=legal, languages="ja", aka=legal if norm(legal) != norm(name) else "")
        ids[legal] = s
        r, where = spot(regions, re.sub(r"\(.*", "", place))
        if legal == "長崎放送":
            r = r or ("JP-41" if place in ("佐賀", "鳥栖") else "JP-42")
        c.add("fm", s, freq_khz=str(khz), region=r or " ".join(regions), **where)
    print("not placed:", unknown, "no rows:", (set(FM) | set(AM)) - set(ids))
    # Commercial AM: the maker's names, compared whole
    used = set()
    for legal, (name, latin, prefs) in AM.items():
        s = ids.get(legal) or c.station(legal, name, "ja", latin, owner=legal, languages="ja", aka=legal, src="jp-wikipedia", conf="2")
        regions = ["JP-" + p for p in prefs.split()]
        found = am_transmitters(legal)
        presets_here = {f for f, v in second.items() for p, n in v if f < 2000 and p in prefs.split() and PRESET.get(norm(n), norm(n)) in (norm(name), norm(legal))}
        used.update((n, f) for f, v in second.items() for p, n in v if f in presets_here)
        for f in sorted(set(found) | presets_here):
            both = f in found and f in presets_here
            c.add("am", s, freq_khz=str(f), callsign=found.get(f, ""), region=" ".join(regions), conf="2" if both else "1",
                  src="jp-wikipedia" if f in found else "jp-presets")
    print("presets without a station:", sorted({(n, f) for f, v in second.items() for p, n in v if f < 2000 and not n.startswith(("NHK", "AFN"))} - used))
    # NHK
    nhk = {"AM": c.station("nhkam", "NHK AM", "ja", "", src="jp-wikipedia", conf="2", genre="varied", languages="ja", owner="日本放送協会", aka="NHKラジオ第1 | NHK Radio 1", since="2026-03-30",
                           website="https://www.nhk.or.jp/radio/"),
           "FM": c.station("nhkfm", "NHK FM", "ja", "", src="jp-wikipedia", conf="2", genre="classical", languages="ja", owner="日本放送協会", website="https://www.nhk.or.jp/radio/")}
    for band, page in (("AM", "ja_NHK_AM.txt"), ("FM", "ja_NHK_FM.txt")):
        for heads, rows in wikitables(read_text("wp", page)):
            if len(rows[0]) < 5 or "放送局" not in clean(rows[0][1]):
                continue
            for r in rows[1:]:
                place = clean(r[1]).strip("|")
                town = re.sub(r"（(.+)送信所）|（.*）", lambda k: k.group(1) or "", place)
                town = town if town in NHK_PREF else re.sub(r"（.*", "", place)
                site = (re.search(r"（(.+?)送信所）", place) or [0, town])[1]
                place = town
                m = re.search(r"\d{2,4}(?:\.\d)?", clean(r[3]))
                if not m or place not in NHK_PREF:
                    print("NHK?", band, place, clean(r[3]))
                    continue
                khz = int(m.group()) if band == "AM" else round(float(m.group()) * 1000)
                pref = NHK_PREF[place]
                ok = any(p == pref and n.startswith("NHK") for p, n in second.get(khz, ()))
                _, where = spot(["JP-" + pref], site)
                w = clean(r[4]).lower().replace(",", "")
                kw = float(w[:-1]) if re.fullmatch(r"[\d.]+k", w) else float(w) / 1000 if re.fullmatch(r"[\d.]+", w) else 0
                row = dict(freq_khz=str(khz), callsign=re.sub(r"-FM$|\W", "", clean(r[2]))[:12], region="JP-" + pref, conf="2" if ok else "1", src="jp-wikipedia", **where)
                if band == "AM":
                    c.add("am", nhk["AM"], kw_day=num(kw), kw_night=num(kw), **row)
                else:
                    c.add("fm", nhk["FM"], erp_kw="", **row)
    # Community FM: one source (Wikipedia), a second where Radio-Browser or Wikidata has the frequency too
    import json
    known = {}
    for r in json.loads(read_text("wd", "JP.json")):
        m = re.fullmatch(r"\+?([\d.]+) megahertz", r.get("f", ""))
        if m:
            for n in (r["iLabel"], r.get("en", "")):
                known.setdefault(norm(n), set()).add(round(float(m.group(1)) * 1000))
    for r in json.loads(read_text("rb", "JP.json")):
        for f in re.findall(r"\b([789]\d\.\d)\b", r["name"]):
            known.setdefault(norm(re.sub(r"\b[789]\d\.\d.*", "", r["name"])), set()).add(round(float(f) * 1000))
    seen2 = 0
    for heads, rows in wikitables(read_text("wp", "ja_コミュニティ放送局一覧.txt")):
        h = [clean(x) for x in rows[0]]
        if "コールサイン" not in h:
            continue
        for r in rows[1:]:
            v = dict(zip(h, map(clean, r)))
            m = re.search(r"(\d{2}\.\d)\s*MHz", v.get("周波数", ""))
            if not m or "放送中" not in v.get("現状", ""):
                continue
            khz = round(float(m.group(1)) * 1000)
            pref = next((code for p, code in PREF.items() if v["所在地"].startswith(p)), "JP-01" if "北海道" in heads else "")
            if not pref:
                print("no prefecture", v["所在地"])
                continue
            name = re.sub(r"\s*[（(].*", "", v["愛称"] or v["放送局名"])
            two = any(khz in known.get(norm(n), ()) for n in (name, v["放送局名"]))
            seen2 += two
            conf = "2" if two else "1"
            town = re.sub(r"^(北海道|東京都|京都府|大阪府|.{2,3}県)", "", v["所在地"])
            _, where = spot([pref], re.sub(r"^(.+?市).*", r"\1", town))
            s = c.station(v["コールサイン"], name, "ja", romaji(name), first=f"fm{khz}", owner=v["放送局名"], languages="ja", src="jp-wikipedia", conf=conf)
            m = re.match(r"([\d.]+)\s*W", v["出力"])
            c.add("fm", s, freq_khz=str(khz), callsign=re.sub(r"-FM$", "", v["コールサイン"])[:12], region=pref, src="jp-wikipedia", conf=conf, **where)
    print("community stations a second source confirms:", seen2)
    # The regional bureaus' own lists: they confirm a station or add it
    by_id, count, official, found = {s["id"]: s for s in c.rows["stations"]}, collections.Counter(), {"JP-" + x for x in "08 09 10 11 12 13 14 19 21 22 23 24 15 20 25 26 27 28 29 30 01 31 32 33 34 35".split()}, set()
    community = [r for r in c.rows["fm"] if r["src"] == "jp-wikipedia" and r["station"] != nhk["FM"]]
    for prefs, place, khz, legal, nick, call in bureaus():
        place = re.sub(r"^(北海道|東京都|京都府|大阪府|.{2,3}県)", lambda m: "" if m.group() == "北海道" or m.group()[:-1] in PREF else m.group(), place)
        town = re.match(r"(.+?市|.+?[町村区])", place.replace("四日市市", "四日市"))
        town = town.group(1) if town else place
        town = "四日市市" if town.startswith("四日市") else town
        prefs = ["JP-" + p for p in prefs]
        mine = [r for r in community if call and r.get("callsign") == call] or [r for r in community if r["region"] in prefs and int(r["freq_khz"]) == khz]
        if len(mine) > 1:
            mine = [r for r in mine if r.get("site") and (r["site"] in place or place in r["site"])]
        if len(mine) == 1:
            r, s = mine[0], by_id[mine[0]["station"]]
            if int(r["freq_khz"]) != khz:
                print("other frequency at the bureau:", s["name"], r["freq_khz"], khz)
                r["freq_khz"] = str(khz)
            r.update(conf="3", src="jp-soumu-bureau")
            s.update(**(dict(conf="3", src="jp-soumu-bureau") if nick else dict(conf="2")))      # Kinki's list has no names on air
            found.add(id(r))
            count["confirmed"] += 1
            continue
        pref, where = spot(prefs, town)
        pref = pref or (prefs[0] if len(prefs) == 1 else None)
        if not pref:
            print("place not found:", place, legal)
            count["place not found"] += 1
            continue
        s = c.station(legal + str(khz), re.sub(r"\s*[（(].*", "", nick) or re.sub("株式会社", "", legal), "ja", romaji(nick or legal), first=f"fm{khz}", owner=legal, languages="ja", src="jp-soumu-bureau")
        c.add("fm", s, freq_khz=str(khz), callsign=call, region=pref, src="jp-soumu-bureau", **where)
        count["new"] += 1
    print("bureaus:", dict(count), "in their regions but not in their lists:", sorted(by_id[r["station"]]["name"] + r["freq_khz"] for r in community if r["region"] in official and id(r) not in found))
    # NHK's relays in Kanto (FM) and Kinki (AM), and Kinki's commercial AM relays
    have = {(b, r["freq_khz"], r["region"]) for b in ("fm", "am") for r in c.rows[b] if r["station"] in nhk.values()}
    parent, more = None, collections.Counter()
    for r in bureau_tables("kanto")[2][1:]:
        if len(r) == 5 and r[0] != "1":
            break
        for x in r:
            m = re.fullmatch(r"(\d{2}\.\d) ?（(.+)）", x)
            if not m:
                continue
            place = re.split("[・、]", m.group(2))[0]
            if x == (r[2] if len(r) == 5 else r[0]) and len(r) >= 3:
                parent = "JP-" + NHK_PREF[place]
            khz = str(round(float(m.group(1)) * 1000))
            mine = [q for q in c.rows["fm"] if q["station"] == nhk["FM"] and q["freq_khz"] == khz and q["region"] == parent]
            if mine:
                mine[0].update(conf="3", src="jp-soumu-bureau")
                continue
            c.add("fm", nhk["FM"], freq_khz=khz, region=parent, src="jp-soumu-bureau", **spot([parent], place)[1])
            more["fm"] += 1
    company = None
    names = {"朝日放送": "朝日放送ラジオ", "MBS": "MBSラジオ", "ラジオ大阪": "大阪放送", "ラジオ関西": "ラジオ関西", "京都放送": "京都放送", "和歌山放送": "和歌山放送"}
    for r in bureau_tables("kinki_am")[0][1:]:
        if len(r) == 5:
            company, r = r[0], r[1:]
        m, w = re.match(r"(\d+) kHz", r[2]), re.match(r"([\d.]+) (k?)W", r[3])
        if not m or not w or "休止" in r[0]:
            continue
        s = nhk["AM"] if "NHK" in company else next((ids.get(k) or c.keys.get(k) for k in [next((v for n, v in names.items() if company.startswith(n)), "")] + [a for a in AM if any(company.startswith(n) and n[:3] in a for n in names)] if k and (ids.get(k) or c.keys.get(k))), None)
        if not s:
            print("Kinki AM?", company)
            continue
        pref = next(v for k, v in PREF.items() if r[1].startswith(k))
        town = re.sub(r"^(京都府|大阪府|.{2,3}県)", "", r[1])
        kw = num(float(w.group(1)) / (1 if w.group(2) else 1000))
        mine = [q for q in c.rows["am"] if q["station"] == s and q["freq_khz"] == m.group(1)]
        if mine and not ("NHK" in company and mine[0]["region"] != pref):
            if mine[0]["src"] == "jp-soumu-bureau" and float(mine[0].get("kw_day") or 0) > float(kw):
                kw = mine[0]["kw_day"]
            mine[0].update(conf="3", src="jp-soumu-bureau", kw_day=kw, kw_night=kw)
            continue
        c.add("am", s, freq_khz=m.group(1), region=pref, src="jp-soumu-bureau", kw_day=kw, kw_night=kw, **spot([pref], re.sub(r"(市).+区$", r"\1", town))[1])
        more["am"] += 1
    print("relays added:", dict(more))
    jp_musen.apply(c, dict(ids, **{k: v for k, v in c.keys.items() if k in AM}), nhk, PREF, romaji)
    source("jp-soumu-fm", title="全国民放FM局・ワイドFM局一覧", publisher="総務省 (Ministry of Internal Affairs and Communications)",
           url="https://www.soumu.go.jp/menu_seisaku/ictseisaku/housou_suishin/fm-list.html", kind="regulator", licence="LicenseRef-PDL-1.0",
           attribution="出典：総務省ホームページ（全国民放FM局・ワイドFM局一覧）を加工して作成", terms="Public Data License 1.0 (公共データ利用規約 第1.0版): reuse free with the source named and changes stated; compatible with CC BY 4.0.", fetched=SEEN)
    source("jp-soumu-bureau", title="コミュニティ放送局, ラジオ放送事業者一覧, 中波放送 (lists of the regional bureaus Hokkaido, Kanto, Shin'etsu, Tokai, Kinki, Chugoku)", publisher="総務省 総合通信局 (regional bureaus of the Ministry of Internal Affairs and Communications)",
           url="https://www.soumu.go.jp/soutsu/tokai/housou/zigyousya/community.html", kind="regulator", licence="LicenseRef-PDL-1.0", attribution="出典：総務省 各総合通信局ホームページを加工して作成",
           terms="Public Data License 1.0: reuse free with the source named and changes stated; compatible with CC BY 4.0. Readings in Latin letters are made by a program.", fetched=SEEN)
    source("jp-wikipedia", title="NHK AM, NHK FM, コミュニティ放送局一覧 and the articles on the AM broadcasters", publisher="Wikipedia contributors",
           url="https://ja.wikipedia.org/wiki/日本のラジオ放送局", kind="open-data", licence="CC-BY-SA-4.0", attribution="Frequencies compared with Wikipedia.",
           terms="Text CC BY-SA 4.0; only single facts (name, call sign, frequency, town). conf 2 where a second source has the same frequency.", fetched=SEEN)
    source("jp-presets", title="Radio preset lists per prefecture in a recorder's manual (ICZ-R250TV)", publisher="Sony", url="https://helpguide.sony.net/icd/iczr250/v1/ja/contents/TP0000555543.html",
           kind="observation", licence="none-stated", terms="Only used to confirm single frequencies; 2016.", fetched=SEEN)
    c.save(code="JP", name="Japan", rds="no", fm_low_khz=76000, fm_high_khz=95000, fm_step_khz=100, am_step_khz=9,
           fm_level="complete", fm_as_of=jp_musen.SEEN, fm_basis="Every licence in the ministry's register on 2026-12-27, relays included; left out are one temporary station and the frequencies of village and valley relays whose station the register does not name",
           am_level="complete", am_as_of=jp_musen.SEEN, am_basis="Every licence in the ministry's register on 2026-12-27, relays included",
           dab_level="n/a",
           notes="No RDS: Japan's FM data system was DARC. NHK Radio 1 and 2 were merged into NHK AM on 2026-03-30. Commercial AM stations test switching their AM transmitters off; check before relying on a small AM relay. A licence does not say that the transmitter is on. Coordinates are the town's.")


if __name__ == "__main__":
    main()
