"""Taiwan. The regulator's open data "spectrum in use" (tw/spectrum.csv, data.gov.tw 29232: licensee, frequency, every district served).
It names licensees only; the names on air come from the Chinese Wikipedia's list (same frequency and county, most like the licensee)."""
import collections
import csv
import difflib
import io
import os
import re

from apac_common import CACHE, Country, clean, coord, norm, read_text, source, wikitables
from apac_regions import load

SEEN = "2026-12-28"
NET = {"中國廣播股份有限公司": "中廣", "內政部警政署警察廣播電臺": "警廣", "國立教育廣播電臺": "國立教育廣播電臺", "漢聲廣播電臺": "漢聲", "國防部": "漢聲"}
LATIN = {"Alian 原住民族廣播電臺": "Alian Indigenous Radio", "講客廣播電臺": "Hakka Radio", "國立教育廣播電臺": "National Education Radio", "台北國際社區廣播電台": "ICRT", "飛碟電台": "UFO Network", "警察廣播電臺": "Police Radio Station", "漢聲廣播電臺": "Voice of Han", "漁業廣播電臺": "Fisheries Radio Station"}


BRANDS = {"Alian": "Alian 原住民族廣播電臺", "講客": "講客廣播電臺", "華岡實習": "華岡廣播電台"}


def base(owner):
    t = re.sub(r"(股份有限公司|有限公司|財團法人|私立|國立|事業)", "", owner)
    return re.sub(r"(廣播電[台臺]|廣播|電[台臺])+$", "", t)


def sites():
    """(band, kHz) -> transmitters of the regulator's FM and AM files: station, county, address, lat, lon."""
    out = collections.defaultdict(list)
    for band, name in (("fm", "fm.csv"), ("am", "am.csv")):
        with open(os.path.join(CACHE, "tw", name), encoding="utf-8-sig") as f:
            for r in csv.reader(f):
                if len(r) >= 5 and re.fullmatch(r"[\d.]+", r[1].strip()):
                    khz = round(float(r[1]) * (1000 if band == "fm" else 1))
                    lon, lat = (float(re.sub(r"[^\d.]", "", x) or 0) for x in r[2 + 1:5])
                    out[band, khz].append(("".join(r[0].split()).strip(), r[2].strip(), lat, lon))
    return out


def place(address):
    m = re.search(r"[（(]([^）)]*(?:站|臺|台|山))[）)]", address)
    return m.group(1) if m else (re.match(r"[^市縣]+[市縣][^區鄉鎮市]{1,3}[區鄉鎮市]", address) or re.match(".{0,9}", address)).group()


def main():
    from pypinyin import lazy_pinyin
    code = {v[0]: k for k, v in load("TW").items()}
    code.update({k.replace("臺", "台"): v for k, v in list(code.items())})
    raw = open(os.path.join(CACHE, "tw", "spectrum.csv"), "rb").read().decode("utf-8-sig")
    use = collections.defaultdict(set)
    for r in csv.DictReader(io.StringIO(raw)):
        m = re.match(r"([\d.]+)\s*(MHz|kHz)", r["使用頻率"])
        khz = round(float(m.group(1)) * (1000 if m.group(2) == "MHz" else 1))
        reg = next((v for k, v in code.items() if r["區域"].startswith(k)), None)
        use[r["業者名稱"], "fm" if m.group(2) == "MHz" else "am", khz] |= {reg} if reg else set()
    names = collections.defaultdict(list)
    for heads, rows in wikitables(read_text("wp", "zh_臺灣廣播電台列表.txt")):
        regs = {code[x] for x in re.split("[、 ]", heads.split(" / ")[-1]) if x in code}
        for r in rows[1:]:
            v = [clean(x).replace("\n", " ") for x in r]
            if len(v) > 1 and re.fullmatch(r"\d+(\.\d+)?", v[0]):
                khz = round(float(v[0]) * (1000 if float(v[0]) < 200 else 1))
                names[khz].append((re.sub(r"\s*[（(].*?[）)]", "", v[1]).strip(), regs))
    where, used, named = sites(), set(), {}
    c, count, unnamed = Country("tw", "tw-ncc-spectrum", SEEN, "3"), collections.Counter(), []
    for (owner, band, khz), regs in sorted(use.items()):
        near = [n for n, r in names.get(khz, []) if r & regs] or [n for n, r in names.get(khz, [])]
        near.sort(key=lambda n: -difflib.SequenceMatcher(None, base(owner).replace("臺", "台"), n.replace("臺", "台")).ratio())
        b = base(owner).replace("臺", "台")
        best = near[0] if near else ""
        like = best and (len(set(b[:4]) & set(best)) >= 2 or any(k in best.replace("臺", "台") for k in ("中國廣播公司", "警察", "教育", "漢聲", "警廣")) and owner in NET)
        name = best if like else re.sub(r"(股份有限公司|有限公司|財團法人)", "", owner)
        if not like:
            unnamed.append((owner, khz, best))
        name = {"人人廣播": "好事989電台", "竹科廣播": "IC之音", "中國文化大學": "華岡廣播電台", "國防大學": "復興崗廣播電台", "財團法人中國無線電協進會電聲廣播電台": "電聲廣播電台", "天主教台灣省基隆市益世堂益世廣播電台": "益世廣播電台"}.get(name, name)
        name = re.sub(r"\s+", " ", name).replace("中國廣播公司", "中廣 ").strip()
        name = re.sub(r"\s+", " ", name)
        i = c.station(owner + name.replace("臺", "台") if owner in NET else owner, name, "zh-Hant", next((v for k, v in LATIN.items() if k in name), "".join(lazy_pinyin(re.sub("(廣播)?電[台臺]$", "", name))).capitalize()[:78]),
                      owner=owner, languages="hak" if "客家" in owner + name else "", src="tw-wikipedia" if like else "tw-ncc-spectrum", conf="2" if like else "3")
        named[i] = (owner + name).replace("臺", "台")
        rows = where.get((band, khz), [])
        mine = [x for x in rows if set(b[:4]) <= set(x[0].replace("臺", "台")) or len({n for n, *_ in rows}) == 1 or name[:3].replace("臺", "台") in x[0].replace("臺", "台")]
        for station, address, lat, lon in dict.fromkeys(mine):
            used.add((band, khz, station, address))
            home = next((v for k, v in code.items() if address.replace("台", "臺").startswith(k) or address.startswith(k)), "")
            ok = 21.5 < lat < 26.5 and 118 < lon < 122.2
            c.add(band, i, freq_khz=str(khz), region=" ".join(dict.fromkeys(([home] if home else []) + (sorted(regs) if len(mine) == 1 else []))) or " ".join(sorted(regs)), site=place(address), site_kind="tx" if ok else "",
                  lat=coord(lat) if ok else "", lon=coord(lon) if ok else "", src="tw-ncc-sites")
            count[band] += 1
        if not mine:
            c.add(band, i, freq_khz=str(khz), region=" ".join(sorted(regs)))
            count[band] += 1
            count["no site"] += 1
    more = collections.Counter()
    for (band, khz), rows in sorted(where.items()):      # transmitters whose licensee is spelt otherwise, and stations missing in the first file
        for station, address, lat, lon in rows:
            if (band, khz, station, address) in used or "中央廣播電臺" in station or band == "am" and khz > 1710:
                continue
            brand = next((v for k, v in BRANDS.items() if k in station), None)
            name = brand or re.sub("(調頻|廣播)*電臺.*$", "廣播電臺", station)
            old = next((i for i, x in named.items() if (brand or name[:3]).replace("臺", "台") in x), None)
            i = old or c.station(name, name, "zh-Hant", LATIN.get(name) or "".join(lazy_pinyin(re.sub("(廣播)?電[台臺]$", "", name))).capitalize()[:78], languages="hak" if "客" in name else "", src="tw-ncc-sites")
            named.setdefault(i, name.replace("臺", "台"))
            home = next((v for k, v in code.items() if address.replace("台", "臺").startswith(k) or address.startswith(k)), "")
            ok = 21.5 < lat < 26.5 and 118 < lon < 122.2
            c.add(band, i, freq_khz=str(khz), region=home, site=place(address), site_kind="tx" if ok else "", lat=coord(lat) if ok else "", lon=coord(lon) if ok else "", src="tw-ncc-sites")
            more[name, bool(old)] += 1
    print("second pass:", dict(more))
    print(dict(count), "names from the licensee:", len(unnamed), unnamed[:14])
    source("tw-wikipedia", title="臺灣廣播電台列表 (names on air)", publisher="Wikipedia contributors", url="https://zh.wikipedia.org/wiki/臺灣廣播電台列表", kind="open-data", licence="CC-BY-SA-4.0", attribution="Station names from Wikipedia.",
           terms="Text CC BY-SA 4.0; only the names, matched to the regulator's frequency, county and licensee.", fetched=SEEN)
    source("tw-ncc-sites", title="調頻廣播電臺 / 調幅廣播電臺 (FM and AM stations with transmitter addresses and co-ordinates)", publisher="國家通訊傳播委員會 (National Communications Commission)", url="https://data.gov.tw/dataset/6445", kind="regulator",
           licence="OGDL-Taiwan-1.0", attribution="國家通訊傳播委員會，廣播電臺資料 (data.gov.tw 6445, 6446)，政府資料開放授權條款第1版", terms="Open Government Data License v1.0 (compatible with CC BY 4.0).", fetched=SEEN)
    source("tw-ncc-spectrum", title="頻譜使用現況 (spectrum in use)", publisher="國家通訊傳播委員會 (National Communications Commission)", url="https://data.gov.tw/dataset/29232", kind="regulator", licence="OGDL-Taiwan-1.0",
           attribution="國家通訊傳播委員會，頻譜使用現況，政府資料開放授權條款第1版", terms="Open Government Data License v1.0 (compatible with CC BY 4.0). Names on air compared with the Chinese Wikipedia's list.", fetched=SEEN)
    c.save(code="TW", name="Taiwan", rds="partial", fm_low_khz=88000, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="complete", fm_as_of=SEEN,
           fm_basis="Every frequency of the regulator's file of 2026-12-18, with the transmitter sites of its FM and AM station files", am_level="complete", am_as_of=SEEN, am_basis="The same file", dab_level="n/a",
           notes="RDS is not settled: no source found says which stations send it.")


if __name__ == "__main__":
    main()
