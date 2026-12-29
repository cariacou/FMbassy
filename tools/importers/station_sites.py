"""What stations call themselves on their own home pages: title, site name, description, language. Facts only.

    python tools/importers/station_sites.py <list: "station-id url" a line> <sites.json>

One request a page, one a second for each registered domain, robots.txt respected (tools/logos/net.py). Goes on where it stopped;
hosts of streams, social networks and directories are no station's own page."""
import collections
import concurrent.futures
import html
import json
import os
import re
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logos"))
import net  # noqa: E402

NOT_OWN = re.compile(r"(^|\.)(facebook|instagram|twitter|x|youtube|linktr|tunein|radio-browser|live365|zeno|wikipedia|streamon|amperwave|streamguys\d?|maindigitalstream|"
                     r"surfernetwork|streamtheworld|cdnstream\d?|radio\.co|radiojar|voscast|securenetsystems|shoutca\.st|google|apple|fcc|archive|fastcast4u|"
                     r"streema|mytuner-radio|onlineradiobox|radio\.net|radio\.garden|radioking|caster|asurahosting|streamlicensing|rrsat|akamaized|cloudfront)\.")


def domain(url):
    host = net.host_of(url).split(".")
    n = 3 if len(host) > 2 and len(host[-1]) == 2 and host[-2] in ("com", "org", "gob", "edu", "net", "co", "on", "qc") else 2
    return ".".join(host[-n:])


def read(data, url):
    t = data.decode("utf-8", "replace") if re.search(rb"charset=[\"']?utf-?8", data[:4000], re.I) or b"charset" not in data[:4000] else data.decode("cp1252", "replace")
    t = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", t, flags=re.S | re.I)
    out = {"url": url}

    def text(v):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", v))).strip()[:300]
    m = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
    if m:
        out["title"] = text(m.group(1))
    m = re.search(r"<html[^>]*\blang=[\"']?([a-zA-Z-]{2,8})", t, re.I)
    if m:
        out["lang"] = m.group(1).lower()
    names = {"og:site_name": "site_name", "og:title": "og_title", "application-name": "app", "apple-mobile-web-app-title": "app", "description": "description",
             "og:description": "description"}
    for tag in re.findall(r"<meta\b[^>]*>", t, re.I):
        a = {k.lower(): v or w for k, v, w in re.findall(r"([\w:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag)}
        key = names.get((a.get("property") or a.get("name") or "").lower())
        if key and a.get("content") and key not in out:
            out[key] = text(a["content"])
    return out


def main(wanted, path):
    done = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            done = json.load(f)
    groups = collections.defaultdict(list)
    with open(wanted, encoding="utf-8") as f:
        for line in f:
            i, url = line.split(None, 1)
            url = url.strip()
            if done.get(i, {}).get("asked") != url and not NOT_OWN.search("." + net.host_of(url)):
                groups[domain(url)].append((i, url))
    lock, count = threading.Lock(), collections.Counter()

    def save():
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(done, f, ensure_ascii=False, indent=0, sort_keys=True)
        os.replace(path + ".new", path)

    def one(group):
        known = {}
        for i, url in group:
            if url not in known:
                a = net.get(url, limit=3_000_000, timeout=20)
                known[url] = (a.status, read(a.data, a.url or url) if a.status == 200 else {"why": a.why})
            status, facts = known[url]
            with lock:
                done[i] = dict(facts, asked=url, status=status)
                count[status] += 1
                if sum(count.values()) % 500 == 0:
                    print(sum(count.values()), dict(count), flush=True)
                    save()
    with concurrent.futures.ThreadPoolExecutor(24) as pool:
        list(pool.map(one, sorted(groups.values(), key=len, reverse=True)))
    save()
    print("done", dict(count))


if __name__ == "__main__":
    main(*sys.argv[1:])
