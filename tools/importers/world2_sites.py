"""What the stations' own home pages say (addresses from Radio-Browser's daily file): title, site name, language, and each FM or AM frequency
with the words around it. One request a page, one a second for each site, robots.txt respected. Goes on where it stopped.

    python tools/importers/world2_sites.py cc [cc ...]        -> cache world2/sites/<cc>.json"""
import collections
import concurrent.futures
import html
import json
import os
import re
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from station_sites import NOT_OWN, domain, read  # noqa: E402
from world2_lib import CACHE, db, rb_all  # noqa: E402

sys.path.insert(0, os.path.join(db.ROOT, "tools", "logos"))
import net  # noqa: E402

MORE = re.compile(r"(^|\.)(radios?online|emisoras?|escuchar|allradio|radio-?en-?vivo|blogspot|wordpress|wixsite|streamingraddios|liveonlineradio|radiovolna|raddio|radioguide|"
                  r"radio-?browser|surl|bit|goo|whatsapp|soundcloud|spotify|mixlr|ustream|twitch|vk|t|zeno|airtime|radioonline|radios-?online|guiaderadios)\.")
FM = re.compile(r"(?<![\d.,:/-])(8[789]|9\d|10[0-8])\s?[.,]\s?(\d{1,2})(?![\d%])")
AM = re.compile(r"(?<![\d.,:/-])(\d{3,4})\s?(?:khz|kcs|кгц|am\b(?!\s*[-–]?\s*\d))", re.I)


def plain(data):
    t = data.decode("utf-8", "replace") if re.search(rb"charset=[\"']?utf-?8", data[:4000], re.I) or b"charset" not in data[:4000] else data.decode("cp1252", "replace")
    t = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def facts(data, url):
    out = read(data, url)
    t = plain(data)
    found = []
    for rx, band in ((FM, "fm"), (AM, "am")):
        for m in rx.finditer(t):
            khz = round(float(m.group(1) + "." + m.group(2)) * 1000) if band == "fm" else int(m.group(1))
            if (87500 <= khz <= 108000 if band == "fm" else 526 <= khz <= 1710) and len(found) < 80:
                found.append([band, khz, t[max(0, m.start() - 60):m.end() + 60]])
    out["freqs"] = found
    return out


def main(cc):
    path = os.path.join(CACHE, "sites", cc + ".json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    done = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    groups = collections.defaultdict(list)
    for url in dict.fromkeys(r["home"] for r in rb_all()[cc]):
        host = "." + net.host_of(url)
        if url not in done and len(host) > 4 and not NOT_OWN.search(host) and not MORE.search(host):
            groups[domain(url)].append(url)
    lock, count = threading.Lock(), collections.Counter()

    def one(urls):
        for url in urls[:12]:
            try:
                a = net.get(url, limit=3_000_000, timeout=20)
                v = dict(facts(a.data, a.url or url) if a.status == 200 else {"why": a.why}, status=a.status)
            except Exception as e:  # a broken page is a normal answer here
                v = {"status": 0, "why": type(e).__name__}
            with lock:
                done[url] = v
                count[v["status"]] += 1
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        list(pool.map(one, groups.values()))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(done, f, ensure_ascii=False, indent=0)
    print(cc, dict(count), "with a frequency:", sum(bool(v.get("freqs")) for v in done.values()), flush=True)


if __name__ == "__main__":
    for c in sys.argv[1:]:
        main(c)
