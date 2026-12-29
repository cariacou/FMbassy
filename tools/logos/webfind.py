#!/usr/bin/env python3
"""Logos from pages found by a web search, or by hand, for the stations of wanted.py.

  python -I webfind.py look FILE        FILE: lines "station page" (tabs or spaces); fetches each page, its icons and the pictures on it that
                                        carry the station's name, and draws them: <cache>/sheets/web/<name of FILE>/, numbered
  python -I webfind.py take FILE N,N…   the numbers a person found right -> <cache>/searched.csv, which collect.py reads
  python -I webfind.py refusals         the sites the logos in use come from that refuse, by robots.txt or in their terms, with the number of logos:
                                        <cache>/work/refusals.csv. Removes nothing
  python -I webfind.py wrong FILE N,N…  the numbers of another station -> noted there as "looked at, wrong"

A page whose terms (or the terms it links to) forbid the use of its pictures gives none.
"""
import csv
import html
import json
import os
import re
import sys
import urllib.parse
from concurrent import futures

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402
import net  # noqa: E402
import sheet  # noqa: E402
import stations  # noqa: E402
import store  # noqa: E402
import text  # noqa: E402
import websites  # noqa: E402

FIELDS = "station website image page date note".split()
EACH = 4
TERMS = re.compile(r"(?i)terms|legal|impressum|imprint|copyright|mentions|aviso|note-legali|condizioni|condiciones|regulamin|kullanim|uvjeti|uslovi|pogoji|tingimused|"
                   r"noteikumi|taisykl|правила|умови|условия|όροι|oroi|利用規約|版权|著作権|サイトポリシー")
PICTURE = (r"logo|image|picture|photo|graphic|trade ?mark|bild|grafik|foto|imagen|imágen|marca|immagin|march[io]|obraz|grafi|görsel|resim|marka|изображ|"
           r"зображ|логотип|εικόν|λογότυπ|slik|画像|写真|ロゴ|图片|标识|商标")
NO = (r"prohibit|forbidden|may not|must not|not (be )?(allowed|permitted|used|copied)|without (the |our )?(prior|express|written)|verboten|untersagt|nicht (gestattet|"
      r"erlaubt)|bedarf|interdit|prohib|no se (permite|puede)|viet[ai]t|zabroni|yasak|izinsiz|zabranj|prepoved|keelatud|aizlieg|draudžiam|interzis|запрещ|"
      r"заборон|забран|απαγορε|禁止|禁じ|不得|未经")
FORBIDS = re.compile(r"(?is)(%s)[^.!?。]{0,220}(%s)|(%s)[^.!?。]{0,220}(%s)" % (PICTURE, NO, NO, PICTURE))
USE = re.compile(r"(?i)\b(us(e|ed|ing|age)|copy|copied|copying|reproduc\w*|republish\w*|display\w*|distribut\w*|download\w*|exploit\w*)\b|verwend|nutzung|genutzt|"
                 r"vervielf|kopier|utiliz|utilis|copia|copie|usar|riprodu|reprodu|difus|diffus|kopiow|wykorzyst|kullan|kopyala|çoğalt|koristi|kopira|kasuta|"
                 r"izmanto|naudo|folosi|использ|копир|використ|копію|відтвор|χρήση|χρησιμοπ|αναπαραγ|αντιγρ|転載|複製|使用|利用|转载|复制")
# What visitors may not send in is another matter, unless copying is named too.
VISITORS = re.compile(r"(?i)submit|upload|user.generated|comments|you (may|must) not (use the platform|post)|defamat|inserire|immettere|dati sensibili|obscene|"
                      r"suicid|infring|friends|children|minors|minderjähr")
COPYING = re.compile(r"(?i)reproduc|republish|\bcop(y|ied|ying)\b|modify|riprodu|vervielf")


# Read one by one, 2026-12-28: these are about others' marks, contests, forums (Townsquare's rule) or a licence not given, and forbid nothing about the site's own logo.
OTHERS = re.compile(r"(?i)not owned by|no son propiedad|post, distribute,? or reproduce in any way any copyrighted|contest|likeness|public forums?|"
                    r"construed as (granting|conferring)|proprietary information of Townsquare|user ?name|creative commons|third.party trademarks, logos")


# The long form of American terms: what the site holds, its logos or graphics among it, is named first, and then none of it may be copied.
LISTED = re.compile(r"(?i)(logos?|trade ?marks?|graphics|images)\b.{0,900}?\b((you )?(may|must|shall|will|agree) not( to)?|(is|are) (strictly |expressly )?prohibited from|"
                    r"none of .{0,40} may be)\b.{0,250}?\b(reproduc|cop(y|ied)|republish|distribut)\w*.{0,400}?(content|materials?|property|site|service)")


def refusal(said):
    """The words that forbid the use of a site's pictures, or ""."""
    for m in FORBIDS.finditer(said):
        whole = said[max(0, m.start() - 80):m.end() + 100]
        if OTHERS.search(whole):
            continue
        if USE.search(whole) and (not VISITORS.search(whole) or COPYING.search(whole)):
            return m[0][:200]
    m = next((m for m in LISTED.finditer(said) if not VISITORS.search(m[0]) and not OTHERS.search(m[0])), None)
    return "listed: " + m[0][:60] + " ... " + m[0][-120:] if m else ""


FILE = re.compile(r"""(?:https?:)?\\?/\\?/[^"'\s<>()]{4,400}?\.(?:svg|png|webp|jpe?g|avif)(?:\?[^"'\s<>()]{0,200})?|(?<=["'(])/?[\w%./~-]{3,300}?\.(?:svg|png|webp|jpe?g|avif)(?:\?[^"'\s<>()]{0,200})?(?=["')])""", re.I)


def body(a):
    enc = re.search(rb"charset=[\"']?([\w-]+)", a.data[:3000])
    try:
        return a.data.decode(enc[1].decode() if enc else "utf-8", "replace")
    except LookupError:
        return a.data.decode("utf-8", "replace")


def words(page):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page))))


_terms = {}


def forbidden(page, url):
    """The sentence of the page, or of a page of terms it links to, that forbids the use of its pictures."""
    host = net.host_of(url)
    if host not in _terms:
        found = refusal(words(page))
        links = []
        for m in re.finditer(r"(?is)<a\b([^>]*)>(.*?)</a>", page):
            href = websites._attr("<a " + m[1] + ">", "href")
            if TERMS.search(href + " " + words(m[2])[:80]) and not href.startswith(("#", "mailto", "javascript")):
                u = urllib.parse.urljoin(url, href).split("#")[0]
                if u not in links and u.startswith("http"):
                    links.append(u)
        for u in links[:2]:
            if found:
                break
            a = net.get(u, limit=2_000_000, timeout=15)
            if a.status == 200:
                found = refusal(words(body(a)))
        _terms[host] = found
    return _terms[host]


def names_of(s):
    out = []
    for n in stations.spoken(s):
        k = text.same(n)
        if len(k) >= 3:
            out.append(k)
        k = "".join(text.telling(n))
        if len(k) >= 4 or len(k) == 3 and k.isalnum():
            out.append(text.same(k))
    return list(dict.fromkeys(filter(None, out)))


def pictures_of(s, page, url):
    """The pictures on a page whose file, text or class says the station's name, logos first."""
    names, out = names_of(s), {}

    def add(u, says, extra=0):
        u = html.unescape(u.replace("\\/", "/")).strip()
        try:
            u = urllib.parse.urljoin(url, u)
        except ValueError:
            return
        if not u.startswith("http") or websites.GENERIC.search(u):
            return
        file = urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit("/", 1)[-1])
        k = text.same(file.rsplit(".", 1)[0] + " " + says)
        hit = [n for n in names if n in k]
        if hit:
            out[u] = max(out.get(u, 0), extra + len(max(hit, key=len)) + 6 * ("logo" in (u + says).lower()) + 4 * file.lower().endswith(".svg"))
    for t in re.findall(r"(?is)<(?:img|source|image)\b[^>]*>", page):
        says = " ".join(websites._attr(t, a) for a in ("alt", "title", "class", "id"))
        for a in ("data-src", "data-lazy-src", "data-original", "src", "href"):
            u = websites._attr(t, a)
            if u and not u.startswith("data:"):
                add(u, says, 2)
                break
        many = [x.strip().split() for x in (websites._attr(t, "srcset") or websites._attr(t, "data-srcset")).split(", ") if x.strip()]
        many = [(float(x[1][:-1]) if len(x) == 2 and re.fullmatch(r"\d+(\.\d+)?[wx]", x[1]) else 0, x[0]) for x in many if x]
        if many:
            add(max(many)[1], says, 3)
    for m in FILE.finditer(page):
        add(m[0], "")
    return sorted(out, key=lambda u: -out[u])


def look(s, url):
    a = net.get(url, limit=5_000_000, timeout=20)
    if a.status != 200:
        return [], "%s %s" % (a.status, a.why)
    page = body(a)
    no = forbidden(page, a.url)
    if no:
        return [], "terms: " + no
    f = websites.facts(page, a.url)
    f["final"] = a.url
    said = " ".join([f["title"]] + f["says"])
    host = text.same(net.host_of(a.url))
    mine = not websites.shared(net.host_of(a.url)) and any(n in host or n in text.same(said) for n in names_of(s))
    todo = pictures_of(s, page, a.url)[:EACH]
    icons = [u for u, side in sorted(f["icons"], key=lambda x: -x[1])] if mine else []
    logos = [u for u in f["logos"] if u not in todo] if mine else []
    share = [websites._attr(t, "content") for t in re.findall(r"(?i)<meta\b[^>]*og:image[^>]*>", page)][:1] if mine else []
    todo = list(dict.fromkeys((todo[:2] + logos[:1] + icons[:1] + [urllib.parse.urljoin(a.url, u) for u in share if u] + todo[2:] + icons[1:])))
    out, seen = [], set()
    for u in todo:
        if collect.verdict(u) is None:
            collect.fetch((u, None))
        h, side, fault = collect.verdict(u) or (None, 0, "")
        if h and h not in seen and not fault:
            seen.add(h)
            out.append((u, h, side))
        if len(out) == EACH:
            break
    return out, "" if out else "no picture (%d tried%s)" % (len(todo), "" if mine else ", page of others")


def refusals():
    """work/refusals.csv: the sites the logos in use come from that refuse: by robots.txt or the shared list, or in their terms."""
    pages, files = {}, {}
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["rank"] != "1":
                continue
            files.setdefault(net.host_of(r["origin_url"]), []).append((r["station"], r["origin_url"]))
            if r["basis"] not in ("pack", "commons", "pd-text", "free"):
                u = r["page_url"] or r["origin_url"]
                pages.setdefault(net.host_of(u), []).append((r["station"], u))

    def robots(v):
        try:
            return net.refusal(v[0][1])
        except Exception:
            return ""

    def words_of(v):
        u = v[0][1]
        if FILE.search(u) or u.endswith(".xml"):
            u = "https://%s/" % net.host_of(u)
        try:
            a = net.get(u, limit=2_000_000, timeout=15)
            return forbidden(body(a), a.url) if a.status == 200 else ""
        except Exception:
            return ""
    rows = {}
    with futures.ThreadPoolExecutor(64) as pool:
        for v in (pages, files):
            for h, why in zip(v, pool.map(robots, v.values())):
                if why and why != "no such host":
                    rows.setdefault((h, "robots.txt" if why == "robots.txt" else why), []).extend(v[h])
        for h, said in zip(pages, pool.map(words_of, pages.values())):
            if said:
                rows.setdefault((h, "terms: " + said), []).extend(pages[h])
    count = {k: sorted({i for i, _ in v}) for k, v in rows.items()}
    with open(store.path("work", "refusals.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("site logos why stations".split())
        w.writerows((h, len(v), why, " ".join(v)) for (h, why), v in sorted(count.items(), key=lambda x: -len(x[1])))
    for part in ("terms", ""):
        these = {k: v for k, v in count.items() if k[1].startswith("terms") == bool(part)}
        print("%s: %d sites, %d logos" % (part or "robots.txt or the shared list", len({h for h, _ in these}), len({i for v in these.values() for i in v})))


def save(rows):
    f = store.path("searched.csv")
    old = list(csv.DictReader(open(f, encoding="utf-8", newline=""))) if os.path.exists(f) else []
    now = {r["station"] for r in rows}
    with open(f, "w", encoding="utf-8", newline="") as a:
        w = csv.DictWriter(a, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted([r for r in old if r["station"] not in now] + rows, key=lambda r: r["station"]))


def main():
    if sys.argv[1] == "refusals":
        return refusals()
    what, file = sys.argv[1], sys.argv[2]
    out = store.path("sheets", "web", os.path.splitext(os.path.basename(file))[0])
    kept = os.path.join(out, "found.json")
    if what == "look":
        every = {s["id"]: s for v in stations.load().values() for s in v}
        with open(file, encoding="utf-8") as f:
            asked = [line.split()[:2] for line in f if len(line.split()) >= 2 and not line.startswith("#")]
        lost = [i for i, _ in asked if i not in every]
        if lost:
            print("no such station:", " ".join(lost))
        asked = [(i, u) for i, u in asked if i in every]

        def one(x):
            try:
                return look(every[x[0]], x[1])
            except Exception as e:
                return [], type(e).__name__ + " " + str(e)[:80]
        with futures.ThreadPoolExecutor(32) as pool:
            got = list(pool.map(one, asked))
        items, found = [], []
        for (i, u), (pics, why) in zip(asked, got):
            s = every[i]
            if not pics:
                print("-", i, s["name"], u, why)
            for p, h, side in pics:
                f = next((text.mhz(k) for _, _, k in s["fm"] if k), "")
                items.append(([s["name"], "%s %s %s" % (s["country"], f, s["city"]), net.host_of(u), "%s %d" % (p.rsplit("/", 1)[-1][:40], side)], h, ""))
                found.append(dict(station=i, name=s["name"], image=p, page=u, hash=h))
        os.makedirs(out, exist_ok=True)
        with open(kept, "w", encoding="utf-8") as f:
            json.dump(found, f, ensure_ascii=False, indent=0)
        sheet.sheets(items, out)
        print("%d of %d with a picture, %d pictures: %s" % (len({f["station"] for f in found}), len({i for i, _ in asked}), len(found), out))
    else:
        with open(kept, encoding="utf-8") as f:
            found = json.load(f)
        rows = {}
        for n in sys.argv[3].split(","):
            r = found[int(n) - 1]
            rows[r["station"]] = dict(station=r["station"], website="", image=r["image"] if what == "take" else "", page=r["page"], date=store.today(),
                                      note="" if what == "take" else "looked at, wrong")
        save(list(rows.values()))
        print(len(rows), what)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
