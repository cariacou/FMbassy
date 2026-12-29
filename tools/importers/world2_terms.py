"""What the sites say about reuse. data/_tables/world2_terms.csv: host,status,sentence,address,pages,checked.
status: open (nothing found, or only a general notice), forbidden (a sentence against copying or one that asks for consent), unread (no answer).
ok(url) is the gate of world2_build: only an "open" host is used; an unknown one is refused and noted for `python tools/importers/world2_terms.py`."""
import csv
import html
import os
import re
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TABLE = os.path.join(ROOT, "data", "_tables", "world2_terms.csv")
COLS = ["host", "status", "sentence", "address", "pages", "checked"]
LINK = re.compile(r"terms|condition|legal|copyright|disclaimer|privacy|imprint|impressum|mentions|l[eé]gal|aviso|t[eé]rmin|condicion|uso|polic|politi|cgu|"
                  r"услов|правил|соглаш|правов|авторск|умов|điều khoản|bản quyền|şərt|шарт|kusht|syarat|الشروط|حقوق|about", re.I)
FIRST = re.compile(r"terms|condition|legal|copyright|mentions|aviso|t[eé]rmin|condicion|услов|соглаш|правов|điều khoản|şərt|kusht|الشروط|disclaimer", re.I)
NO = re.compile(
    r"(may|must|shall|can) ?not (be )?(copy|copied|reproduc|republish|re-?use|distribut|download|modif|extract|publish|use any)|not permitted to|prohibited from|without (the |our |its |any |express |prior |written )*(written|prior|express|permission|consent|authori[sz]ation)|"
    r"(strictly )?prohibited|no part of|(scrap|crawl|data.?min|automated (means|quer|access))|"
    r"(prohib|proibid|vedad)\w*[^.]{0,120}(reprodu|copi|uso|utiliza|distribu|conteni|conte[uú])|(reprodu|copi|distribu|utiliza)\w*[^.]{0,160}(prohib|proibid|sin (la |el |previ|autoriz|consent|permiso)|sem (a |o |pr[eé]v|autoriz))|"
    r"(interdit|sans (l'|l’|une? |la |le |son |notre )*(autoris|accord|consent|permission))|autorisation (pr[eé]alable|[eé]crite)|"
    r"(запрещ|забарон|только с (письменн|разреш|соглас)|без (письменн|предвар|разреш|соглас|активн|ссылк)|с (письменного )?(согласия|разрешения)|обязательн\w+ (ссылк|гиперссылк)|гиперссылк|активн\w+ ссылк|толькі|дазвол|рұқсат|сілтеме)|"
    r"(icazə|istinad)|(nghiêm cấm|không được|ghi rõ nguồn|đồng ý bằng văn bản)|(pa lejen|ndalohet|zabranjeno)|(يمنع|يحظر|دون إذن|إذن مسبق)|(იკრძალება|თანხმობ|ნებართვ)|(արգելվում|հղում)", re.I)


def host(url):
    h = urllib.parse.urlsplit(url if "://" in url else "https://" + url).netloc.lower().split(":")[0]
    return re.sub(r"^www\d?\.", "", h)


def read():
    if not os.path.exists(TABLE):
        return {}
    with open(TABLE, encoding="utf-8", newline="") as h:
        return {r["host"]: r for r in csv.DictReader(h)}


DIRECTORY = re.compile(r"raddios|^radios?-(?:online|bolivia|peru|panama|trinidad)|^radios?del|emisorascostarica|emisorasparaguay|onlineradio|rosradio-online|^the-radio\.ru|^chel\.fm|modernghana|chillrussia|streema|tunein|mytuner|radio\.garden|estacionesfm|streampanel|radio-?box|allradio")
# lists of many stations: not the station's own word

_known, _asked = None, set()


def ok(url):
    global _known
    if _known is None:
        _known = read()
    h = host(url)
    if DIRECTORY.search(h):
        return False
    if h not in _known and h not in _asked:
        _asked.add(h)
        from world2_lib import CACHE
        with open(os.path.join(CACHE, "terms_todo.txt"), "a", encoding="utf-8") as f:
            f.write(h + "\t" + url + "\n")
    return _known.get(h, {}).get("status") == "open"


def look(url):
    """(status, sentence, address, number of pages read) by the home page, the page used and up to three pages about terms"""
    import lxml.html
    from world2_lib import web
    p = urllib.parse.urlsplit(url if "://" in url else "https://" + url)
    todo, done, links = [url, f"{p.scheme}://{p.netloc}/"], [], []
    todo = list(dict.fromkeys(u if "://" in u else "https://" + u for u in todo))
    n = 0
    while todo:
        u = todo.pop(0)
        done.append(u)
        try:
            data = web(u, limit=3_000_000)
        except Exception:
            data = b""
        if not data or data[:4] == b"%PDF" and len(done) < 3:
            continue
        try:
            if data[:4] == b"%PDF":
                import io
                import pypdf
                t = lxml.html.fromstring("<p>" + html.escape(" ".join(x.extract_text() or "" for x in pypdf.PdfReader(io.BytesIO(data)).pages[:15])) + "</p>")
            else:
                t = lxml.html.fromstring(data.decode("utf-8", "replace"))
        except Exception:
            continue
        n += 1
        for x in t.xpath("//script|//style"):
            x.drop_tree()
        text = re.sub(r"\s+", " ", " ".join(s for s in t.itertext()))
        legal = u not in (done[0], f"{p.scheme}://{p.netloc}/")
        for s in re.split(r"(?<=[.!?;])\s+", text):
            if NO.search(s) and (legal or re.search(r"copyright|©|reprodu|content|contenu|contenid|материал|матэрыял|copi|сайт|kopj|material|məlumat|информац|bản quyền|حقوق|მასალ", s, re.I)):
                yield n, u, s.strip()[:600]
        if len(done) <= 2:
            for a in t.iter("a"):
                href = a.get("href") or ""
                s = " ".join(a.itertext()) + " " + href
                try:
                    v = urllib.parse.urljoin(u, href).split("#")[0]
                except ValueError:
                    continue
                if v.startswith("http") and (host(v) == host(url) or len(" ".join(a.itertext())) < 50 and FIRST.search(" ".join(a.itertext()))) and v not in done and len(s) < 260 and LINK.search(s):
                    links.append((0 if FIRST.search(s) else 1, len(links), v))
        if not todo and len(done) < 6:
            left = [v for r, _, v in sorted(links) if v not in done]
            todo = left[:1]
    yield n, "", ""


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, os.path.join(ROOT, "tools", "importers"))
    from concurrent.futures import ThreadPoolExecutor
    from world2_lib import CACHE
    out = os.path.join(CACHE, "terms_found.tsv")
    seen = set()
    if os.path.exists(out):
        seen = {x.split("\t")[0] for x in open(out, encoding="utf-8")}
    todo = {}
    for line in open(os.path.join(CACHE, "terms_todo.txt"), encoding="utf-8"):
        h, u = line.rstrip("\n").split("\t")
        if h not in seen and h not in read():
            todo.setdefault(h, u)

    def one(x):
        try:
            return x[0], x[1], list(look(x[1]))
        except Exception as e:
            return x[0], x[1], [(0, "", "")]
    with ThreadPoolExecutor(6) as pool, open(out, "a", encoding="utf-8") as f:      # different hosts side by side, one host never twice at once
        for h, u, found in pool.map(one, todo.items()):
            n = found[-1][0]
            for _, a, s in [x for x in found if x[2]][:6] or [(0, u, "")]:
                f.write("\t".join((h, str(n), a, s.replace("\t", " "))) + "\n")
            f.flush()
    print(len(todo), "hosts read")
