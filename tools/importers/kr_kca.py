"""Korea. Transmitters: the Korean Wikipedia's list (call sign, transmitter site, frequency, power, address). Checked against the spectrum
agency's open data "radio channel frequencies per district" (kr/radio.csv, data.go.kr 15173356, no restriction on reuse): a row whose
frequency carries the same kind of station there is conf 3 and gets the provinces that file gives. The agency's AM rows include
closed stations, so AM needs a row in Wikipedia's list."""
import collections
import csv
import re

from apac_common import CACHE, Country, clean, num, os, read_text, source, wikitables

SEEN = "2026-12-28"
PROV = {"서울": "11", "부산": "26", "대구": "27", "인천": "28", "광주": "29", "대전": "30", "울산": "31", "경기": "41", "강원": "42", "충북": "43", "충청북": "43", "충남": "44", "충청남": "44",
        "전북": "45", "전라북": "45", "전남": "46", "전라남": "46", "경북": "47", "경상북": "47", "경남": "48", "경상남": "48", "제주": "49", "세종": "50"}
CODE = {"51": "42", "52": "45", "36": "50"}
HEAD = {"수도권": "11", "전남광주": "29", "목포": "46", "여수": "46", "청주": "43", "충주": "43", "대전": "30", "대구": "27", "포항": "47", "안동": "47", "부산": "26", "울산": "31", "경남": "48", "강원": "42", "전북": "45", "제주": "49"}
# (pattern of the listed name, national station or "" for a station of its own, Latin, genre, channel labels in the agency's file)
NET = [
    (r"^KBS.*(제1라디오)", "KBS 1라디오", "KBS Radio 1", "news", "KBS 제1표준FM|KBS 1라디오|KBSAM"),
    (r"^KBS.*(제2라디오)", "KBS 2라디오 해피FM", "KBS Radio 2 Happy FM", "varied", "KBS 제2표준FM|KBS 2라디오"),
    (r"^KBS.*(제3라디오)", "KBS 3라디오", "KBS Radio 3", "social", "KBS 3라디오"),
    (r"^KBS 제2FM", "KBS 쿨FM", "KBS Cool FM", "pop", "KBS 제2FM"),
    (r"^KBS.*FM", "KBS 클래식FM", "KBS Classic FM", "classical", "KBS 제1FM|KBS FM"),
    (r"^EBS FM", "EBS FM", "", "education", "EBS FM"),
    (r"^KFN", "KFN 라디오", "KFN Radio", "varied", "국군방송 FM"),
    (r"국악방송|^Gugak", "국악방송", "Gugak FM", "folk", "국악방송 FM"),
    (r"^AFN Korea#Eagle", "AFN The Eagle", "", "pop", ""),
    (r"^AFN Korea#Thunder", "AFN Thunder AM", "", "varied", ""),
    (r"^아리랑", "아리랑 라디오", "Arirang Radio", "pop", "아리랑FM"),
    (r"^(MBC FM4U|.*MBC.* FM4U|춘천문화방송 FM4U)", "", "", "", "MBC FM4U"),
    (r"(MBC|문화방송).*표준FM", "", "", "", "MBC 표준FM|MBC AM"),
    (r"CBS", "", "", "religion", "CBS FM|CBS 라디오|CBS AM"),
    (r"TBN|^TBS FM", "", "", "affairs", "교통방송 FM"),
    (r"^TBS eFM", "", "", "", "영어방송 FM|교통방송 FM"),
    (r"극동방송|^FEBC", "", "", "religion", "극동방송 FM|극동방송"),
    (r"평화방송|^[Cc]pbc", "", "", "religion", "평화방송 FM"),
    (r"불교방송|^BBS", "", "", "religion", "불교방송 FM"),
    (r"원음방송|^WBS", "", "", "religion", "원음방송 FM"),
    (r"^SBS 러브|^KNN 러브", "", "", "", "SBS 러브FM|SBS AM|KNN FM"), (r"^SBS 파워|^KNN 파워", "", "", "", "SBS 파워FM|KNN FM"),
    (r"^kbc", "", "", "", "KBC FM"), (r"^TBC", "", "", "", "TBC FM"), (r"^TJB", "", "", "", "TJB FM"), (r"^JTV", "", "", "", "JTV FM"), (r"^JIBS", "", "", "", "JIBSFM"),
    (r"^CJB", "", "", "", "CJB FM"), (r"^ubc", "", "", "", "UBC FM"), (r"^G1", "", "", "", "GTB FM"), (r"^YTN", "", "", "news", "YTN FM"), (r"^경인방송", "", "", "", "경인방송 FM"),
    (r"^광주영어", "", "", "", "광주영어 FM"), (r"^부산영어", "", "", "", "영어방송 FM"), (r"공동체|FM$|시민|마을", "", "", "", "소출력FM|분당소출력 FM")]
WORDS = [("한밭생활문화방송", "Hanbat Saenghwal Munhwa Broadcasting"), ("KBS", "KBS"),  ("MBC강원영동", "MBC Gangwon Yeongdong"), ("MBC충북", "MBC Chungbuk"), ("MBC경남", "MBC Gyeongnam"), ("가톨릭평화방송", " Catholic Peace Broadcasting"), ("불교방송", " Buddhist Broadcasting"),
         ("원음방송", " Won Buddhism Broadcasting"), ("극동방송", " Far East Broadcasting"), ("교통방송", " Traffic Broadcasting"), ("문화방송", " MBC"), ("국악방송", " Gugak Broadcasting"),
         ("영어방송", " English Broadcasting"), ("시민방송", " Citizens' Broadcasting"), ("표준FM", " Standard FM"), ("음악FM", " Music FM"), ("파워FM", " Power FM"), ("러브FM", " Love FM"),
         ("마을공동체라디오", " Community Radio"), ("공동체라디오", " Community Radio"), ("공동체", " Community "), ("라디오", " Radio"), ("경인방송", "Kyungin Broadcasting"),
         ("전남광주", "Jeonnam Gwangju"), ("전남동부", "Jeonnam Dongbu"), ("강원영동", "Gangwon Yeongdong")]


ORGS = [("KBS|EBS", "한국방송공사|KBS|EBS|교육"), ("MBC|문화방송", "문화방송|MBC|엠비씨"), ("극동방송|FEBC", "극동"), ("평화방송|[Cc]pbc", "평화"), ("불교방송|BBS", "불교"), ("원음방송|WBS", "원음"), ("TBN|교통방송", "교통"), ("CBS", "기독교|CBS"),
        ("국악|Gugak", "국악"), ("YTN", "와이티엔|YTN"), ("SBS", "에스비에스|SBS"), ("KNN", "케이엔엔|KNN"), ("kbc", "광주방송|kbc|KBC|케이비씨"), ("TBC", "티비씨|TBC|대구방송"), ("TJB", "대전방송|TJB|티제이비"), ("JTV", "전주방송|JTV"),
        ("JIBS", "제이아이비|JIBS|제주방송"), ("CJB", "청주방송|CJB|씨제이비"), ("ubc", "울산방송|UBC|유비씨"), ("G1", "지원|G1|강원민방|GTB"), ("경인방송", "경인"), ("OBS", "오비에스|OBS"), ("TBS", "교통방송|미디어재단|TBS|티비에스"),
        ("영어", "영어"), ("KFN", "국방|국군|KFN"), ("아리랑", "아리랑|국제방송"), ("공동체|시민|마을|FM", "공동체|시민|FM")]


def latin(name):
    if not re.search("[가-힣]", name):
        return ""
    from korean_romanizer.romanizer import Romanizer
    for a, b in WORDS:
        name = name.replace(a, " " + b + " ")
    name = re.sub("(MBC|CBS|FM$)", lambda m: " " + m.group() + " ", name)
    name = re.sub("[가-힣]+", lambda m: " " + Romanizer(m.group()).romanize().capitalize(), name)
    return re.sub(r"\s+", " ", name).strip()


def main():
    agency = collections.defaultdict(lambda: collections.defaultdict(set))
    with open(os.path.join(CACHE, "kr", "radio.csv"), encoding="cp949") as f:
        for r in csv.DictReader(f):
            p = r["방송구역코드"][:2]
            agency[int(r["방송주파수"]) // 1000][r["서비스채널"]].add("KR-" + CODE.get(p, p))
    c = Country("kr", "kr-wikipedia", SEEN, "1")
    lic = collections.defaultdict(list)       # the regulator's licences: frequency -> (licence name, W)
    with open(os.path.join(CACHE, "kr", "sites.csv"), encoding="cp949") as f:
        for r in csv.DictReader(f):
            v = list(r.values())
            m = re.match(r"[\d.]+", v[7])
            if m:
                khz = float(m.group())
                lic[round(khz * 1000) if khz < 200 else int(khz)].append([v[3], v[2], False])
    near_to = {k: r["neighbours"].split() for k, r in c.regions.items()}
    count = collections.Counter()
    for heads, rows in wikitables(read_text("wp", "ko_대한민국의_라디오_방송사_목록.txt")):
        for x in rows[1:]:
            v = [clean(y) for y in x]
            if len(v) < 6:
                continue
            m = re.search(r"([\d.]+)\s*(㎒|㎑|MHz|kHz)", v[3])
            if not m or re.search("폐국|폐지|종료|중단", " ".join(v)):
                count["no frequency or closed"] += 1
                continue
            band = "fm" if m.group(2) in ("㎒", "MHz") else "am"
            if band == "am" and float(m.group(1)) < 200:      # the unit is a slip there
                band = "fm"
            khz = round(float(m.group(1)) * (1000 if band == "fm" else 1))
            name = re.sub(r"\s*\(.*", "", v[0]).strip()
            name = {"Cpbc FM": "cpbc FM", "OBS경인FM": "OBS 라디오"}.get(name, name)
            hit = next((n for n in NET if re.search(n[0], name)), None)
            net, net_latin, genre, labels = hit[1:] if hit else ("", "", "", "")
            regions = set()
            for lab in labels.split("|"):
                regions |= agency[khz].get(lab, set())
            w = re.split(r"\s|특별|광역|도$", v[5])[0]
            site = PROV.get(w) or PROV.get(re.sub("도$", "", w)) or PROV.get(w[:2])
            head = next((k for h, k in HEAD.items() if h in heads.split(" / ")[1]), None) if " / " in heads else None
            first = "KR-" + (site or head)
            near = {first, *near_to[first]}                   # the frequency is used again elsewhere: only the site's own surroundings
            conf = "3" if regions & near else "1"
            place = re.sub(r"\s*(송신소|중계소|간이.*|FM.*)$", "", v[2])
            org = next((o for k, o in ORGS if re.search(k, name)), None)
            mine = [x for x in lic[khz] if org and re.search(org, x[0] + x[1]) and (len(lic[khz]) == 1 or place and place[:2] in x[0] or band == "am")]
            mine = mine or [x for x in lic[khz] if org and re.search(org, x[0] + x[1])][:1]
            src = "kr-kmcc" if mine else "kr-kca" if conf == "3" else "kr-wikipedia"
            conf = "3" if mine else conf
            for x in mine:
                x[2] = True
            area = [first] + sorted(regions & near - {first})
            show = net or name
            i = c.station(show, show, "ko" if re.search("[가-힣]", show) else "en", net_latin if net else latin(name), first=band + str(khz) if not net else "", genre=genre, languages="en" if "eFM" in show or "영어" in show or "AFN" in show else "ko",
                          src=src, conf=conf)
            kw = re.match(r"([\d.,]+)\s*(㎾|kW|W)", v[4])
            kw = num(float(kw.group(1).replace(",", "")) / (1 if kw.group(2) != "W" else 1000)) if kw else ""
            row = dict(freq_khz=str(khz), callsign=re.sub(r"-.*", "", v[1]) if re.match("HL", v[1]) else "", region=" ".join(area), conf=conf, src=src)
            if band == "am":
                c.add("am", i, kw_day=kw, kw_night=kw, **row)
            else:
                c.add("fm", i, site=re.sub(r"\s*(송신소|중계소|간이.*|FM.*)$", "", v[2]), **row)
            count[band + conf] += 1
    best = {r["station"] for k in ("fm", "am") for r in c.rows[k] if r["conf"] == "3"}
    for r in c.rows["stations"]:
        r["conf"], r["src"] = ("3", "kr-kmcc") if r["id"] in best else ("1", "kr-wikipedia")
    print(dict(count), "licences without a listed transmitter:", [(x[0], k) for k, y in lic.items() for x in y if not x[2]])
    source("kr-kmcc", title="지상파라디오 방송국 및 방송보조국 현황 (licensed radio stations and relays)", publisher="방송미디어통신위원회 (Broadcasting Media Communications Commission)", url="https://www.data.go.kr/data/15164116/fileData.do",
           kind="regulator", licence="LicenseRef-KOGL-0", attribution="방송미디어통신위원회, 공공데이터포털 (data.go.kr)", terms="이용허락범위 제한 없음 (no restriction on use), as stated on the dataset's page.", fetched=SEEN)
    source("kr-kca", title="라디오 방송채널 주파수 (radio channel frequencies per district)", publisher="한국방송통신전파진흥원 (Korea Communications Agency)", url="https://www.data.go.kr/data/15173356/fileData.do",
           kind="regulator", licence="LicenseRef-KOGL-0", attribution="한국방송통신전파진흥원, 공공데이터포털 (data.go.kr)", terms="이용허락범위 제한 없음 (no restriction on use), as stated on the dataset's page.", fetched=SEEN)
    source("kr-wikipedia", title="대한민국의 라디오 방송사 목록", publisher="Wikipedia contributors", url="https://ko.wikipedia.org/wiki/대한민국의_라디오_방송사_목록", kind="open-data", licence="CC-BY-SA-4.0",
           attribution="Frequencies compared with Wikipedia.", terms="Text CC BY-SA 4.0; only single facts (name, call sign, frequency, site). The call sign and site of rows with src kr-kmcc or kr-kca also come from here.", fetched=SEEN)
    c.save(code="KR", name="South Korea", rds="partial", fm_low_khz=88000, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9,
           fm_level="complete", fm_as_of=SEEN, fm_basis="The regulator's licence list of 2026-09-09 and the spectrum agency's file of 2026-10-19, with sites and call signs of the Korean Wikipedia's list",
           am_level="major", am_as_of=SEEN, am_basis="Listed AM transmitters; several commercial AM services closed in recent years",
           dab_level="none",
           notes="RDS: the Korean Wikipedia quotes the PS and RT that KBS sends (KBS1R_**); nothing found on other broadcasters or on PI codes. T-DMB is on air, but no open source gives its service ids.")


if __name__ == "__main__":
    main()
