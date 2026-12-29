"""China: the national regulator's list of broadcasters of city level and above with their licensed radio programmes (state 2026-11-30,
saved by hand). It has no frequencies: it confirms a station's name and gives the owner's name as licensed, nothing more. The second
list (counties) names institutions only: it gives the owner's present name."""
import collections
import glob
import os
import re

from apac_common import CACHE, source

FOLDER = os.path.join(os.path.dirname(CACHE), "byhand", "cn")
TAIL = re.compile("(广播|频率|电台|频道)+$")


PREFECTURE = {"阿坝", "甘孜", "大理", "楚雄", "临夏", "红河"}             # a prefecture and a county in it share the name


def core(channel):
    """音乐广播, 音乐频率, 音乐电台 -> 音乐"""
    c = re.sub(r"[（(].*?[）)]|FM|AM|[\d.\s·—-]", "", channel)
    return TAIL.sub("", c) or c


def programmes(short):
    """{(province, place): (name of the broadcaster, {programme})}; [short] cuts the place out of a broadcaster's name."""
    import xlrd
    sheet = xlrd.open_workbook(glob.glob(os.path.join(FOLDER, "*.xls"))[0]).sheets()[0]
    out, wrong = {}, []
    for i in range(1, sheet.nrows):
        province, _, org, _, text, radio = (str(x).strip() for x in sheet.row_values(i)[:6])
        m = re.search("广播节目[:：](.*)", text, re.S)
        part = m.group(1) if m else text if "电台" in org and "电视节目" not in text else ""
        names = [x.strip(" 　;；。") for x in re.split(r"\d+\s*[.．、]", re.split("电视节目[:：]", part)[0])]
        names = [x for x in names if x]
        if len(names) != (int(float(radio)) if radio else 0):
            wrong.append((org, radio, names))
        if names:
            out[province, short(org)] = (org, {core(x): x for x in names})
    print("NRTA:", len(out), "broadcasters,", sum(len(v[1]) for v in out.values()), "programmes; number unlike the list's own count:", wrong)
    return out


def counties():
    """{(province, name of the county): institution}"""
    import openpyxl
    sheet = openpyxl.load_workbook(glob.glob(os.path.join(FOLDER, "*.xlsx"))[0], read_only=True).worksheets[0]
    return [(r[0].strip(), re.sub(r"[（(].*", "", r[1]).strip()) for r in sheet.iter_rows(min_row=2, values_only=True) if r[0] and r[1]]


def apply(c, provinces, short):
    listed, county, count, hit = programmes(short), counties(), collections.Counter(), collections.defaultdict(set)
    name_of = {v: k for k, v in provinces.items()}
    region = {}
    for b in ("fm", "am"):
        for r in c.rows[b]:
            region.setdefault(r["station"], r["region"].split()[0])
    unlisted = []
    for s in c.rows["stations"]:
        org, code = s.get("owner", ""), region.get(s["id"])
        if not org or not code or org.startswith("中央"):
            continue
        province, place = name_of.get(code), short(org)
        found = listed.get((province, place)) or listed.get((province, re.sub("[市县区]$", "", place)))
        if found:
            count["broadcaster listed"] += 1
            channel = s["name"]
            for p in (place, re.sub("[市县区]$", "", place)):
                channel = channel[len(p):] if channel.startswith(p) else channel
            if core(channel) in found[1] or core(s["name"]) in found[1]:
                k = core(channel) if core(channel) in found[1] else core(s["name"])
                hit[province, short(found[0])].add(k)
                s["owner"] = found[0]
                count["name confirmed, was conf " + s["conf"]] += 1
                s["conf"] = max(s["conf"], "2")
            else:
                unlisted.append((s["name"], s["conf"]))
            continue
        there = [n for p, n in county if p == province and re.search("(^|[省市州盟区])" + re.escape(place) + "[市县区旗]?(融媒体|广播|新闻|传媒|文化)", n)]
        if len(there) == 1 and len(place) > 1 and place not in PREFECTURE:
            count["county institution named"] += 1
            s["owner"] = there[0]
    print("NRTA:", dict(count), "| programmes with no station here:", sum(len(set(v[1]) - hit[k]) for k, v in listed.items() if k[0] != "中央"))
    print("listed broadcaster, but no programme of this name:", len(unlisted), unlisted[:400])
    source("cn-nrta", obtained="hand", title="地级以上广播电视播出机构及频道频率名录; 县级广播电视播出机构名录 (state 2026-11-30)", publisher="国家广播电视总局 (National Radio and Television Administration)",
           url="https://www.nrta.gov.cn/col/col69/art/2026/art_4049c94fbf01469ba65f5350b2820ce2.html", kind="regulator", licence="none-stated",
           terms="No licence seen; facts only (names of broadcasters and programmes, no frequencies). Saved by hand.", fetched="2026-12-28")
