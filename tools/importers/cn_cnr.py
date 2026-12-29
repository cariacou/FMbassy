"""China. National networks: China National Radio's own city lists (cn/zgzs.html Voice of China 2021, cn/jjzs.html Business Radio, cn/e3.html
Music Radio 2009). Provincial and city stations: the Chinese Wikipedia's lists and the broadcasters' articles, conf 2 where a stream
listing (Radio-Browser) carries the same frequency under the same name. No regulator list with frequencies is open;
the national list of licensed programmes (cn_nrta.py) confirms names."""
import collections
import html
import os
import re

import cn_nrta
from apac_common import CACHE, Country, clean, coord, db, load_json, norm, read_text, source, wikitables
from apac_regions import load, town_region
from apac_wiki import freqs

SEEN = "2026-12-28"
PROV = {re.sub("(省|市|自治区|壮族|回族|维吾尔)+$", "", v[0]).replace("壮族", "").replace("回族", "").replace("维吾尔", ""): k for k, v in load("CN").items()}
ARTICLES = {"合肥市广播电视台": ("合肥", "安徽"), "吉林广播电视台": ("吉林", "吉林"), "哈尔滨广播电视台": ("哈尔滨", "黑龙江"), "大连广播电视台": ("大连", "辽宁"), "安徽广播电视台": ("安徽", "安徽"), "昆明广播电视台": ("昆明", "云南"),
            "武汉广播电视台": ("武汉", "湖北"), "海南广播电视总台": ("海南", "海南"), "海口广播电视台": ("海口", "海南"), "湖南广播电视台": ("湖南", "湖南"), "长春广播电视台": ("长春", "吉林"), "长沙市广播电视台": ("长沙", "湖南"), "青岛市广播电视台": ("青岛", "山东"),
            "兰州广播电视台": ("兰州", "甘肃")}
ORG = re.compile(r"(人民广播电台|广播电视总台|广播电视台|广播电视集团|广播影视集团|广播电影电视集团|广播电台|电视台|电台|融媒体中心|传媒中心|传媒集团|报业|文化|传媒|集团|（集团）|\(集团\))+.*$")
ENG = [("新闻综合", "News General"), ("新闻", "News"), ("交通", "Traffic"), ("音乐", "Music"), ("经济", "Economic"), ("财经", "Finance"), ("综合", "General"), ("文艺", "Arts"), ("生活", "Life"), ("都市", "City"), ("城市", "City"), ("故事", "Story"), ("体育", "Sports"),
       ("农村", "Rural"), ("乡村", "Rural"), ("旅游", "Travel"), ("健康", "Health"), ("戏曲", "Opera"), ("老年", "Seniors"), ("少儿", "Children"), ("教育", "Education"), ("文化", "Culture"), ("外语", "Foreign Language"), ("私家车", "Private Car"),
       ("之声", "Voice"), ("广播", "Radio"), ("电台", "Radio"), ("频率", "Channel")]
GENRE = [("新闻", "news"), ("交通", "travel"), ("音乐", "pop"), ("戏", "folk"), ("经济", "finance"), ("财经", "finance"), ("体育", "sport"), ("教育", "education"), ("少", "children"), ("老年", "social"), ("旅游", "leisure"), ("农", "social"), ("文艺", "culture"), ("故事", "drama"), ("综合", "varied")]


def latin(name):
    if not re.search(r"[一-鿿]", name):
        return ""
    from pypinyin import lazy_pinyin
    for a, b in ENG:
        name = name.replace(a, " " + b + " ")
    out = re.sub(r"[一-鿿]+", lambda m: "".join(lazy_pinyin(m.group())).capitalize(), name)
    return re.sub(r"\s+", " ", re.sub(r"[（）·—、“”《》()]+", " ", out)).strip()[:80]


def page(name):
    b = open(os.path.join(CACHE, "cn", name), "rb").read()
    try:
        t = b.decode("utf-8")
    except UnicodeDecodeError:
        t = b.decode("gb18030", "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    return [x.strip() for x in re.split(r"(?:\s*\|\s*)+", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "|", t)))) if x.strip()]


def main():
    towns = {}
    for name, la, lo, region, pop, other in sorted(town_region("CN"), key=lambda x: x[4]):
        for n in [name] + other:
            if re.search(r"[一-鿿]", n):
                towns[re.sub("[市县区]$", "", n)] = (la, lo, region)
    c = Country("cn", "cn-wikipedia", SEEN, "1")
    count, rb = collections.Counter(), collections.defaultdict(list)
    for r in load_json("rb", "CN.json"):
        for m in re.findall(r"(?<!\d)(\d{2,3}\.\d)(?!\d)", r["name"]):
            rb[round(float(m) * 1000)].append(r["name"])
    seen = set()

    def add(i, khz, region, town="", band="fm", **over):
        key = (i, khz, region, town if over.get("src") == "cn-js-bureau" else "")
        if key in seen or not region:
            return
        seen.add(key)
        row = dict(freq_khz=str(khz), region=region, **over)
        if band == "fm" and town:
            t = towns.get(re.sub("(市|县|区|地区|自治州)$", "", town))
            row.update(site=town, **(dict(site_kind="town", lat=coord(t[0]), lon=coord(t[1])) if t and t[2] == region else {}))
        c.add(band, i, **row)
        count[band] += 1

    # China National Radio. Its list for Voice of China may not be used without its permission (cn-cnr-voice in data/_tables/blocked.csv)
    allowed = "cn-cnr-voice" not in db.blocked()
    cnr = lambda name, lat, genre, **k: c.station("cnr" + name, name, "zh-Hans", lat, genre=genre, languages="cmn" if name in ("中国之声", "经济之声", "音乐之声", "中国交通广播") else "", owner="中央广播电视总台", **{"src": "cn-wikipedia", "conf": "1", **k})
    voice = cnr("中国之声", "Voice of China", "news", aka="CNR-1")
    region = town = None
    for t in page("zgzs.html") if allowed else ():
        p = re.sub("(省|市|壮族自治区|回族自治区|维吾尔自治区|自治区)$", "", t)
        if re.fullmatch(r"(FM|AM)\s*\d.*", t):
            for band, khz in freqs(t[2:], t[:2].lower()):
                add(voice, khz, region, town, band, src="cn-cnr-voice", conf="3")
        elif re.fullmatch(r"[一-鿿]{2,12}", t):
            if p in PROV and (t.endswith(("省", "区")) or p in ("北京", "上海", "天津", "重庆")):
                region = PROV[p]
            town = t
    biz = cnr("经济之声", "Business Radio", "finance", aka="CNR-2", src="cn-cnr", conf="3")
    for place, f in re.findall(r"([一-鿿]{2,8})\s*（\s*([\d.]+)兆赫", " ".join(page("jjzs.html"))):
        t = towns.get(place)
        if t:
            add(biz, round(float(f) * 1000), t[2], place, src="cn-cnr", conf="3")
    music = cnr("音乐之声", "Music Radio", "pop", aka="CNR-3 | Hit FM", src="cn-cnr", conf="3")
    cells = page("e3.html")
    for a, b in zip(cells, cells[1:]):
        if re.fullmatch(r"\d{2,3}(\.\d)?", a) and b in PROV and 87 <= float(a) <= 108:
            add(music, round(float(a) * 1000), PROV[b], src="cn-cnr", conf="1")
    road = cnr("中国交通广播", "China Traffic Radio", "travel")
    for line in read_text("wp", "zh_中央人民广播电台中国交通广播.txt").split("\n"):
        m = re.match(r"\*\s*\[?\[?([一-鿿]{2,8})\]?\]?[：:](.*)", line)
        if not m:
            continue
        p = re.sub("(省|市|壮族自治区|回族自治区|维吾尔自治区|自治区)$", "", clean(m.group(1)))
        for f, places in re.findall(r"FM\s*([\d.]+)\s*MHz\s*（([^）]*)", clean(m.group(2))):
            for place in re.split("、", places):
                if p in PROV:
                    add(road, round(float(f) * 1000), PROV[p], "" if "全" in place else place, src="cn-wikipedia", conf="1")
    for heads, rows in wikitables(read_text("wp", "zh_中央广播电视总台电视频道和广播频率列表.txt")):
        if "对内广播" not in heads:
            continue
        for r in rows[1:]:
            name = re.sub(r"\s*[（(].*", "", clean(r[0]).split("\n")[0])
            i = c.keys.get("cnr" + name) or cnr(name, latin(name), next((g for k, g in GENRE if k in name), "varied"))
            for places, rest in re.findall(r"([一-鿿、]+)：((?:(?![一-鿿、]+：).)*)", clean(r[1]).replace("\n", " ")):
                for band, f in re.findall(r"(AM|FM)\s*(\d+(?:\.\d)?)", rest):
                    khz = round(float(f) * (1000 if band == "FM" else 1))
                    first = next((x for x in places.split("、") if x in towns), "")
                    if first:
                        add(i, khz, towns[first][2], first, band.lower(), conf="1")

    # Provincial and city stations
    def local(org, channel, text, region, town):
        place = ORG.sub("", org).strip()
        channel = re.sub(r"\s+", " ", re.sub(r"[（(].*?[）)]", "", channel)).strip(" “”")
        channel = channel.split("/")[0].strip()
        if not channel or not re.search(r"\d", text) or re.search("停播|停止|关闭|撤销", text + channel):
            return
        short = re.sub("(省|市|县|区)$", "", place)
        name = channel if short and short in channel or re.search("FM|台$", channel) and len(channel) > 6 else short + channel
        bands = []
        for part in re.split(r"(?=FM|MW|AM|SW|调频|中波|短波)", text):
            if part.startswith(("SW", "短波")):
                continue
            bands += [(b, k) for b, k in freqs(part.replace("、", " "), "am" if part.startswith(("MW", "AM", "中波")) else "fm")]
        if not bands:
            return
        i = c.station(region + norm(name), name[:80], "zh-Hans", latin(name), genre=next((g for k, g in GENRE if k in channel), ""), owner=org)
        for band, khz in bands:
            if band == "fm" and not 87000 <= khz <= 108000:
                continue
            two = any(short and short in n or name in n for n in rb.get(khz, ())) if band == "fm" else False
            add(i, khz, region, town, band, conf="2" if two else "1")

    main_list = read_text("wp", "zh_中华人民共和国广播电台列表.txt")
    for text in (main_list, read_text("wp", "zh_广东省广播电台列表.txt")):
        for heads, rows in wikitables(text):
            if not rows or "国家级" in heads or "国际" in heads:
                continue
            h = [clean(x) for x in rows[0]]
            if h[:2] == ["行政区划", "电台名称"]:
                p = next((k for k in PROV if k in heads), "广东")
                for r in rows[1:]:
                    v = [clean(x) for x in r]
                    if len(v) >= 4:
                        town = v[0] if not re.sub("(省|市|壮族自治区|自治区)$", "", v[0]) in PROV or v[0] in ("北京市", "上海市", "天津市", "重庆市") else ""
                        local(v[1], v[2], v[3].replace("\n", " "), PROV[p], town)
            elif "收听频率（MHz）" in h:
                for r in rows[1:]:
                    v = dict(zip(h, map(clean, r)))
                    m = re.match(r"(.+?(?:广播电视台|融媒体中心|电视台|总台|广播影视集团|人民广播电台|电台))(.*)", v["电台呼号或频道名称"].replace("\n", " "))
                    if m and m.group(2) and "中央" not in m.group(1):
                        local(m.group(1), m.group(2), "FM " + v["收听频率（MHz）"], "CN-GD", re.sub(".* / ", "", heads).replace("韶關", "韶关"))
    for article, (short, prov) in ARTICLES.items():
        for heads, rows in wikitables(read_text("wp", f"zh_{article}.txt")):
            if not rows or not re.search("广播|頻道列表|频道列表|频率", heads) or "电视" in heads.split(" / ")[-1]:
                continue
            h = [clean(x) for x in rows[0]]
            ni = next((k for k, x in enumerate(h) if re.search("頻道名稱|頻率名稱|播出呼号|频率名称", x)), None)
            fi = [k for k, x in enumerate(h) if re.search("频道频率|收听频率|^频率$|调频|调幅", x)]
            if ni is None or not fi:
                continue
            for r in rows[1:]:
                v = [clean(x) for x in r]
                if len(v) == len(h):
                    text = " ".join(("AM " if "调幅" in h[k] else "FM " if "调频" in h[k] else "") + re.sub(r"[（(].*?[）)]", " ", v[k]) for k in fi)
                    if re.search("公交|地铁|停播", v[ni]):
                        continue
                    local(short + "广播电视台", v[ni].split("\n")[0], text, PROV[prov], short if short != prov else "")
    # Jiangsu: the province's own lists of frequencies on air stand in for everything taken from Wikipedia there
    was = {b: len([r for r in c.rows[b] if r["region"] == "CN-JS"]) for b in ("fm", "am")}
    for b in ("fm", "am"):
        c.rows[b] = [r for r in c.rows[b] if r["region"] != "CN-JS"]
    named = {s["name"]: s["id"] for s in c.rows["stations"]}
    for band, name in (("fm", "js.html"), ("am", "jsmw.html")):
        for tr in re.findall(r"(?s)<tr.*?</tr>", read_text("cn", name)):
            v = [re.sub(r"\s+", "", re.sub("<[^>]+>|&nbsp;", "", x)) for x in re.findall(r"(?s)<t[dh].*?</t[dh]>", tr)]
            if len(v) < 5 or not v[0].isdigit() or not re.fullmatch(r"[\d.]+", v[3]):
                continue
            khz = round(float(v[3]) * (1000 if band == "fm" else 1))
            if band == "fm" and not 87000 <= khz <= 108000 or band == "am" and not 526 <= khz <= 1610:
                print("Jiangsu?", v)
                continue
            m = re.match(r"(.+?(?:人民广播电台|广播电视台|广播电视总台|融媒体中心|电视台|总台|电台))(.*)", v[4])
            org, channel = m.groups() if m else ("", v[4])
            town = v[1] if v[2] == "市辖区" else v[2]
            if org.startswith("中央"):
                first = re.split("[、，]", channel)[0]
                i = cnr(first, latin(first), next((g for k, g in GENRE if k in first), "varied")) if "cnr" + first not in c.keys else c.keys["cnr" + first]
            else:
                short = re.sub(r"(省|市|县|区)$", "", ORG.sub("", org).strip())
                short = re.sub(r"^.{2,3}市(?=.{2,})", "", short)                     # 南京市浦口 -> 浦口
                full = channel if short and short in channel or not short else short + (channel or "人民广播电台")
                i = named.get(full) or c.station("CN-JS" + norm(full), full[:80], "zh-Hans", latin(full), genre=next((g for k, g in GENRE if k in channel), ""), owner=org)
                named[full] = i
                s = next(s for s in c.rows["stations"] if s["id"] == i)
                s.update(src="cn-js-bureau", conf="3", seen=SEEN)
            add(i, khz, "CN-JS", town, band, src="cn-js-bureau", conf="3")
    print("Jiangsu rows before", was, "after", {b: len([r for r in c.rows[b] if r["region"] == "CN-JS"]) for b in ("fm", "am")})
    best = collections.defaultdict(lambda: "1")
    for k in ("fm", "am"):
        for r in c.rows[k]:
            best[r["station"]] = max(best[r["station"]], r["conf"])
    for r in c.rows["stations"]:
        if r["src"] == "cn-wikipedia":
            r["conf"] = best[r["id"]]
    c.rows["stations"] = [r for r in c.rows["stations"] if r["id"] in best]
    cn_nrta.apply(c, PROV, lambda org: ORG.sub("", org).strip())
    print(dict(count), collections.Counter(r["conf"] for r in c.rows["fm"]), collections.Counter(r["region"] for r in c.rows["fm"]))
    source("cn-js-bureau", title="在播调频广播频率名录; 在播中波广播频率名录 (FM and medium wave frequencies on air)", publisher="江苏省广播电视局 (Jiangsu Provincial Radio and Television Administration)", url="http://jsgd.jiangsu.gov.cn/col/col90856/index.html", kind="regulator", licence="none-stated",
           terms="No licence seen; facts only.", fetched=SEEN)
    source("cn-cnr", title="经济之声 and 音乐之声 频率表", publisher="央广网 (China National Radio)", url="https://www.cnr.cn/jmb/erji/jjzs.html", kind="broadcaster", licence="none-stated",
           terms="No terms on the page of 经济之声; the page of 音乐之声 has only the notice \"版权所有(C)\". City and frequency; 2021 and older.", attribution="央广网 (China National Radio)", fetched=SEEN)
    source("cn-wikipedia", title="中华人民共和国广播电台列表, 广东省广播电台列表 and articles on broadcasters", publisher="Wikipedia contributors", url="https://zh.wikipedia.org/wiki/中华人民共和国广播电台列表", kind="open-data", licence="CC-BY-SA-4.0",
           attribution="Frequencies compared with Wikipedia.", terms="Text CC BY-SA 4.0; only single facts. conf 2 where a stream listing in Radio-Browser (public domain) has the same frequency and name.", fetched=SEEN)
    c.save(code="CN", name="China", rds="partial", fm_low_khz=87000, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="national", fm_as_of=SEEN,
           fm_basis="Business Radio in the cities of the broadcaster's own list; every frequency on air in Jiangsu (its bureau); provincial and city stations of 17 other provinces from Wikipedia without their relays, 338 of their names confirmed by the national list of licensed programmes", am_level="national", am_as_of=SEEN,
           am_basis="All of Jiangsu, and listed provincial stations", dab_level="none",
           notes="RDS is not settled: the standard was planned (Kopitz and Marks 1999) and used for paging, no source shows PI codes on air today. Voice of China alone has 1979 FM transmitters. DAB trials ended; CDR (China's own digital radio) is not DAB.")


if __name__ == "__main__":
    main()
