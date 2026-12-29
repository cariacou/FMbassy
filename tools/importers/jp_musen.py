"""Japan: the ministry's licence register (2,271 broadcasting licences, saved by hand from the licence search, state 2026-12-27).
Called by jp_soumu.py at its end: the register holds every transmitter, so its rows stand in for all earlier ones of a station it knows.
The licence holder is the owner, never the name on air. A station the register does not know is closed (until = the date of
the register), a frequency it does not know is left out; both are printed."""
import collections
import csv
import glob
import os
import re
import unicodedata

from apac_common import CACHE, coord, norm, num, source

SEEN = "2026-12-27"
FOLDER = os.path.join(os.path.dirname(CACHE), "byhand", "jp", "musen-2026-12-27")
ADDRESSES = os.path.join(os.path.dirname(CACHE), "core", "jp", "addresses.csv")
# Source and edited notice (content terms 1.1), then the sentence of article 3 of the Web API terms, word for word
CREDIT = ("出典：総務省電波利用ポータル（https://www.tele.soumu.go.jp/）。「無線局等情報検索」（総務省電波利用ポータル）（https://www.tele.soumu.go.jp/j/musen/webapi/）を加工して FMbassy が作成。"
          "このサービスは、総務省 電波利用ポータルのWeb-API 機能を利用して取得した情報をもとに作成しているが、サービスの内容は総務省によって保証されたものではない")
LINE, TAB = chr(92) + "n", chr(92) + "t"                                # the files write line breaks and tabs as two characters
# Licence holder without its legal form -> the name jp_soumu.py uses, where the two differ
SAME = {"RSK山陽放送": "山陽放送", "東海ラジオ放送": "東海ラジオ", "ラジオ大阪": "大阪放送", "ラブエフエム国際放送": "LOVE FM", "FM NORTH WAVE": "エフエム・ノースウエーブ"}
# These licences name the studio first and the transmitter second
MAST = {"JOOR": "大阪府高石市", "JOUF": "大阪府堺市東区", "JOEO": "広島県福山市", "JOER": "広島県江田島市"}
KW = {"kW": 1, "W": 1e-3, "mW": 1e-6}
FORM = re.compile("株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益財団法人|特定非営利活動法人|NPO法人|\\(株\\)|\\(特非\\)")


def bare(owner):
    return re.sub(r"\s+", " ", FORM.sub("", unicodedata.normalize("NFKC", owner))).strip()


def same(owner):
    """The letters of a company's name that two writers agree on."""
    return re.sub("[ーｰ・]", "", norm(bare(owner)))


def municipalities():
    """{prefecture + town as the register writes it: the middle of its quarters}; a city with wards also as a whole."""
    points = collections.defaultdict(list)
    with open(ADDRESSES, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["緯度"]:
                name = unicodedata.normalize("NFKC", r["都道府県名"] + r["市区町村名"])
                for n in {name, re.sub("(?<=市).+区$", "", name)}:
                    points[n].append((float(r["緯度"]), float(r["経度"])))
    return {n: tuple(sorted(x)[len(x) // 2] for x in zip(*v)) for n, v in points.items()}


def records():
    out = []
    for path in sorted(glob.glob(os.path.join(FOLDER, "*.csv"))):
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = [[c.replace(LINE, chr(10)).replace(TAB, " ") for c in r] for r in csv.reader(f) if r]
        if int(rows[0][1]) != len(rows) - 1:
            raise SystemExit(f"{path}: {len(rows) - 1} records, {rows[0][1]} announced")
        for r in rows[1:]:
            call = re.search(r"JO[A-Z0-9]{2,}", r[20])
            call = call.group() if call else ""
            call = call[:5] + call[5:].replace("0", "O") if call.startswith("JOZZ") else call      # one zero typed for the letter O
            text = unicodedata.normalize("NFKC", r[23])
            freqs = sorted({round(float(v) * (1000 if u == "MHz" else 1)) for v, u in re.findall(r"([\d.]+) (kHz|MHz)", text)})
            erp = [float(v) * KW[u] for v, u in re.findall(r"実効輻射電力\s*([\d.]+)\s*(kW|mW|W)", text)]
            power = [float(v) * KW[u] for v, u in re.findall(r"(?<!力)\s([\d.]+)\s+(kW|mW|W)\b", text)]
            out.append(dict(kind=os.path.basename(path)[:-4].split("_")[-1], owner=unicodedata.normalize("NFKC", r[1].split(" 法人番号")[0]).strip(), call=call,
                            place=(MAST.get(call) or r[21].split(chr(10))[0].strip() or r[2]).replace("八丈島八丈町", "八丈町"), freqs=freqs, erp=max(erp, default=0), power=power,
                            text=unicodedata.normalize("NFKC", re.sub(r"\s", "", r[16]))))
    return out


def apply(c, commercial, nhk, pref_codes, romaji):
    """[commercial]: {legal name: station id}, [nhk]: {"AM": id, "FM": id}."""
    recs, count, stations = records(), collections.Counter(), {s["id"]: s for s in c.rows["stations"]}
    towns = municipalities()
    print("register:", dict(collections.Counter(r["kind"] for r in recs)))
    old = {b: collections.defaultdict(list) for b in ("fm", "am")}
    for b in old:
        for r in c.rows[b]:
            old[b][r["station"]].append(r)
    by_name = {same(k): v for k, v in commercial.items()}
    by_name.update({same(a): by_name[same(b)] for a, b in SAME.items()})
    community = {i for i in stations if i not in set(commercial.values()) | set(nhk.values())}
    by_call = {r["callsign"]: i for i in community for r in old["fm"][i] if r.get("callsign")}
    by_owner = collections.defaultdict(list)
    for i in sorted(community):
        by_owner[same(stations[i].get("owner", ""))].append(i)
    new_rows, rows_of, unplaced = {"fm": [], "am": []}, collections.defaultdict(list), collections.Counter()
    unknown = collections.Counter()

    def where(place):
        pref = next(p for p in sorted(pref_codes, key=len, reverse=True) if place.startswith(p))
        town = re.sub(r"^(都|府|県)", "", place[len(pref):])
        code = pref_codes[pref]
        site = re.sub(r"^.{1,5}?郡(?=.+[町村]$)", "", town)
        at = towns.get(place) or towns.get(re.sub("(?<=市).+区$", "", place))
        if not at:
            unplaced[place] += 1
            return code, dict(site=site)
        return code, dict(site=site, site_kind="town", lat=coord(at[0]), lon=coord(at[1]))

    def put(band, i, r, khz, **more):
        code, w = where(r["place"])
        row = dict(freq_khz=str(khz), src="jp-musen", conf="3", seen=SEEN, callsign=r["call"], **w)
        region = {code}
        # A strong transmitter may stand outside the prefecture it is meant for: keep what was known under the same call sign
        if r["call"] and (band == "fm" or max(r["power"], default=0) >= 5):
            for q in old[band][i]:
                if q.get("callsign") == r["call"]:
                    region |= set(q["region"].split())
        row["region"] = " ".join(sorted(region))
        if band == "am":
            row["kw_day"] = num(max(r["power"]))
            row["kw_night"] = row["kw_day"] if len(set(r["power"])) == 1 else ""
        else:
            row["erp_kw"] = num(r["erp"])
        row.update(more)
        new_rows[band].append((i, row))
        rows_of[band, khz, code].append(i)
        count[r["kind"]] += 1

    # Community stations: the licences with a call sign are the main transmitters, all others of the same holder are relays
    main, fresh = {}, []
    local = [r for r in recs if r["kind"] == "communityFM"]
    for r in local:
        if not r["call"]:
            continue
        code, _ = where(r["place"])
        khz = r["freqs"][0]
        i = by_call.get(r["call"]) or (by_owner[same(r["owner"])] if len(by_owner[same(r["owner"])]) == 1 else [None])[0]
        if not i:
            near = [x for x in community if any(q["region"] == code and int(q["freq_khz"]) == khz and (q.get("site") or "?")[:2] in r["place"] for q in old["fm"][x])]
            i = near[0] if len(near) == 1 else None
        if i and i in main.values():
            i = None
        if i:
            s = stations[i]
            if same(s.get("owner", "")) != same(r["owner"]):
                print("other holder:", s["name"], s.get("owner"), "->", r["owner"])
            s.update(owner=r["owner"], conf=max(s["conf"], "2"))
            count["community stations known"] += 1
        else:
            name = bare(r["owner"])
            i = c.station(r["call"], name, "ja", romaji(name), first=f"fm{khz}", owner=r["owner"], languages="ja", src="jp-musen", conf="1", seen=SEEN)
            stations[i] = next(s for s in c.rows["stations"] if s["id"] == i)
            fresh.append(name)
        main[same(r["owner"]), khz] = i
    holders = collections.defaultdict(set)
    for (o, _), i in main.items():
        holders[o].add(i)
    for r in local:
        o, khz = same(r["owner"]), r["freqs"][0]
        i = main.get((o, khz)) or (next(iter(holders[o])) if len(holders[o]) == 1 else None)
        if i:
            put("fm", i, r, khz)
        else:
            print("community relay without a main station:", r["owner"], r["place"], khz)

    # NHK and the commercial stations
    for r in recs:
        if r["kind"] not in ("AM", "FM", "FMforeignlanguage"):
            continue
        band = "am" if r["kind"] == "AM" else "fm"
        o = same(r["owner"])
        if r["owner"] == "日本放送協会":
            i = nhk[r["kind"]]
        elif r["kind"] == "FMforeignlanguage" and o == same("FM802"):
            i = commercial["FM COCOLO"]
        else:
            i = by_name.get(o)
        if not i:
            print("holder unknown:", r["owner"], r["place"])
            continue
        stations[i].update(owner=r["owner"])
        put(band, i, r, r["freqs"][0])

    # Relays run by a town or an underground mall: the text names the station, or the frequency tells it
    for r in recs:
        if r["kind"] != "FMrelay":
            continue
        code, _ = where(r["place"])
        m = re.search(r"\((.+?)\)の放送番組|行っている(.+?エフエム)の放送番組", r["text"])
        o = same(next(g for g in m.groups() if g)) if m else ""
        for khz in r["freqs"]:
            if len(holders.get(o, ())) == 1:
                put("fm", next(iter(holders[o])), r, khz)
                continue
            there = {i for i, q in new_rows["fm"] if q["freq_khz"] == str(khz) and code in q["region"].split()}
            if len(there) > 1 or "コミュニティ" in r["text"]:
                town = re.sub(".*?(都|府|県)", "", r["place"])
                there = {i for i in there if any(q["freq_khz"] == str(khz) and q["site"] == town for j, q in new_rows["fm"] if j == i)}
            if len(there) == 1:
                put("fm", there.pop(), r, khz, conf="2")
            else:
                unknown[r["owner"], khz] += 1
    print("relays that name no station, left out:", dict(unknown))
    count["temporary station left out"] = sum(r["kind"] == "FMtemporary" for r in recs)

    # One transmitter before, one now, in another prefecture: the mast stands across the border, the station is meant for both
    for b in ("fm", "am"):
        times = collections.Counter((i, q["freq_khz"]) for i, q in new_rows[b])
        for i, q in new_rows[b]:
            was = [x for x in old[b][i] if x["freq_khz"] == q["freq_khz"]]
            if len(was) == 1 == times[i, q["freq_khz"]] and not set(was[0]["region"].split()) & set(q["region"].split()):
                q["region"] = " ".join(sorted({q["region"], *was[0]["region"].split()}))

    # The register's rows stand in for the earlier ones
    new = {b: {(i, q["freq_khz"]) for i, q in new_rows[b]} for b in new_rows}
    licensed = {i for b in new_rows for i, _ in new_rows[b]}
    for b in ("fm", "am"):
        gone = [r for r in c.rows[b] if (r["station"], r["freq_khz"]) not in new[b]]
        print(b, "no licence:", len(gone), sorted((stations[r["station"]]["name"], r["freq_khz"], r["region"], r["conf"], r["src"]) for r in gone))
        c.rows[b] = []
        for i, q in sorted(new_rows[b], key=lambda x: (x[0], x[1]["freq_khz"], -float(x[1].get("erp_kw") or x[1].get("kw_day") or 0))):
            c.add(b, i, **q)
    print("stations without a licence:", sorted((s["name"], s.get("owner", ""), s["conf"], s["src"]) for s in stations.values() if s["id"] not in licensed))
    for s in stations.values():
        if s["id"] not in licensed:
            s["until"] = SEEN                                           # no licence on that day; the row stays, ids are not given twice
    print("new community stations:", len(fresh), fresh)
    print("towns without a position:", len(unplaced), dict(unplaced))
    print(dict(count))
    source("jp-musen", obtained="hand", title="無線局等情報検索 (licence search, broadcasting stations)", publisher="総務省 電波利用ポータル (Radio Use Portal of the Ministry of Internal Affairs and Communications)",
           url="https://www.tele.soumu.go.jp/j/musen/webapi/", kind="regulator", licence="LicenseRef-PDL-1.0", attribution=CREDIT,
           terms="Public Data License 1.0, compatible with CC BY 4.0 (1.7), commercial use allowed. Show the whole credit: the source, that FMbassy edited the data, and the sentence article 3 of the Web API terms asks of every service built on it. Never present it as the ministry's unedited data. Saved by hand: the host refuses programs.",
           fetched="2026-12-28")
    source("jp-geolonia", title="Geolonia 住所データ (Japanese addresses)", publisher="Geolonia", url="https://geolonia.github.io/japanese-addresses/", kind="open-data", licence="CC-BY-4.0",
           attribution="Geolonia 住所データ (CC BY 4.0), from 国土交通省位置参照情報 and 日本郵便 postal codes", terms="CC BY 4.0. Only used for the position of each municipality (the middle of its quarters).", fetched="2026-12-28")
