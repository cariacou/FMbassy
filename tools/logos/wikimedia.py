"""Wikidata's radio stations, the lead pictures of their articles, and the files behind them.

Sources: Wikimedia's published dumps (one file per wiki and release), pictures from upload.wikimedia.org and file pages under
/wiki/. Not used: the query service and the /w/ and /api/ paths, which robots.txt closes to programs.
The list of stations (<cache>/work/wikidata.json.gz) was read through the query service on 2026-12-28, before that rule was
applied here; the next one has to come from a Wikidata dump. See README.md.
"""
import gzip
import hashlib
import html
import os
import re
import urllib.parse

import net
import store

LANGS = {"US": "en", "CA": "en fr", "MX": "es en", "GB": "en", "DE": "de", "AT": "de", "CH": "de fr it", "FR": "fr", "IT": "it", "ES": "es ca",
         "NL": "nl", "BE": "nl fr", "PT": "pt", "BR": "pt", "PL": "pl", "CZ": "cs", "SK": "sk", "HU": "hu", "SE": "sv", "NO": "no",
         "DK": "da", "FI": "fi", "IS": "is", "EE": "et", "LV": "lv", "LT": "lt", "GR": "el", "CY": "el", "RO": "ro", "MD": "ro ru",
         "BG": "bg", "RS": "sr", "HR": "hr", "SI": "sl", "BA": "bs sr", "MK": "mk", "AL": "sq", "TR": "tr", "RU": "ru",
         "UA": "uk", "BY": "be ru", "JP": "ja", "CN": "zh", "TW": "zh", "HK": "zh", "KR": "ko", "TH": "th", "VN": "vi", "ID": "id",
         "MY": "ms", "IL": "he", "AR": "es", "CL": "es", "CO": "es", "PE": "es", "UY": "es", "VE": "es", "EC": "es", "BO": "es",
         "PY": "es", "CR": "es", "LU": "lb de fr", "GE": "ka", "AM": "hy", "KZ": "kk ru", "IN": "en hi ml ta"}
OLD = re.compile(r"\b(old|former(ly)?|previous|historic(al)?|alte[sr]?|ancien|antigu[oa]|vecchio|until|bis|prior|defunct|launch)\b|"
                 r"(19|20)\d\d\s*[-–—_]\s*(19|20)?\d\d|\b(19[4-9]\d|200[0-4])\b(?!\.\d)|\bpre-?(19|20)\d\d", re.I)
NOT_LOGO = re.compile(r"\.(ogg|oga|mp3|wav|webm|ogv|pdf|djvu|tiff?|stl)$|\b(photo|map|karte|building|geb\u00e4ude|studios?|tower|sendemast|mast|"
                      r"flag|coat of arms|wappen|portrait|headquarters|funkhaus|locator|coverage|icon-?gn|transmitter|antenna|skyline)\b", re.I)


def items():
    """Every station's item: q, countries, names, logo, site, calls, facility, mhz, wiki (its articles by wiki)."""
    f = store.path("work", "wikidata.json.gz")
    if not os.path.exists(f):
        raise SystemExit("no %s: it has to be made from a Wikidata dump" % f)
    return store.listed("wikidata", None)


def articles(it, cc):
    """The articles that may show the item's logo: in the country's languages, then in English."""
    for lang in dict.fromkeys((LANGS.get(cc, "en") + " en").split()):
        if it["wiki"].get(lang + "wiki"):
            yield lang


# ---- the lead picture of each article, from the wikis' page_props dumps ----

PROP = re.compile(rb"\((\d+),'(page_image|page_image_free|wikibase_item)','((?:[^'\\]|\\.)*)'")


def props(stream, wanted):
    """item -> [its article's lead picture, its free one] out of a page_props dump, for the items in [wanted]."""
    out, page, now, rest = {}, None, {}, b""

    def close():
        q = now.get("wikibase_item")
        if q in wanted and ("page_image" in now or "page_image_free" in now):
            out[q] = [now.get("page_image", ""), now.get("page_image_free", "")]
    while True:
        chunk = stream.read(8 << 20)
        data = rest + chunk
        cut = len(data) if not chunk else max(data.rfind(b"),("), data.rfind(b"),\n("), 0)
        for m in PROP.finditer(data, 0, cut):
            if m[1] != page:
                close()
                page, now = m[1], {}
            now[m[2].decode()] = re.sub(rb"\\(.)", rb"\1", m[3]).decode("utf-8", "replace").replace("_", " ")
        rest = data[cut:]
        if not chunk:
            close()
            return out


def read_leads(lang, wanted):
    url = "https://dumps.wikimedia.org/%swiki/latest/%swiki-latest-page_props.sql.gz" % (lang, lang)
    f = store.path("work", "dumps", lang + ".sql.gz")
    net.download(url, f)
    try:
        with gzip.open(f, "rb") as g:
            got = props(g, wanted)
    finally:
        os.remove(f)
    print("  lead pictures: %s, %d of %d articles" % (lang, len(got), len(wanted)), flush=True)
    return got


_leads = {}


def leads(lang):
    """item -> [lead picture, free one] of the [lang] Wikipedia."""
    if lang not in _leads:
        try:
            _leads[lang] = store.listed("leads/" + lang, lambda: read_leads(lang, {it["q"] for it in items() if it["wiki"].get(lang + "wiki")}))
        except RuntimeError as e:  # no contact address is set in this run: go on without this list
            print("  " + str(e)[:120], flush=True)
            _leads[lang] = {}
    return _leads[lang]


def is_logo(f):
    """A lead picture may also show a building or a person: a photograph counts only when it is called a logo."""
    if not f or OLD.search(f) or NOT_LOGO.search(f):
        return False
    return bool(re.search(r"logo|\u30ed\u30b4|\u043b\u043e\u0433\u043e", f, re.I) or not re.search(r"\.jpe?g$", f, re.I))


# ---- files ----

def address(f, where, width):
    """The picture of the file at [width], where upload.wikimedia.org keeps it: by the MD5 of its name. Only the usual widths
    (w.wiki/GHai) are asked for, as the host wants it; never the original."""
    n = f.strip().replace(" ", "_")
    n = n[:1].upper() + n[1:]
    h = hashlib.md5(n.encode("utf-8")).hexdigest()
    q = urllib.parse.quote(n, safe="()!,;:@$*~'")
    return "https://upload.wikimedia.org/wikipedia/%s/thumb/%s/%s/%s/%dpx-%s%s" % (where, h[0], h[:2], q, width, q, ".png" if n.lower().endswith(".svg") else "")


def candidates(it, cc):
    """(address, where, file) of the item's current logo: its articles' lead picture, then Wikidata's logo image."""
    files = []
    for lang in articles(it, cc):
        f, free = leads(lang).get(it["q"]) or ("", "")
        for x, wheres in ((f, ("commons", lang) if f == free else (lang, "commons")), (free, ("commons", lang))):
            if is_logo(x) and x not in [y for y, _ in files]:
                files.append((x, wheres))
    own = [f for f in it["logo"] if not OLD.search(f)]
    if len(own) > 1:  # several and none preferred: the one with the latest year in its name
        dated = [(max(re.findall(r"(?:19|20)\d\d", f)), f) for f in own if re.search(r"(?:19|20)\d\d", f)]
        own = [max(dated)[1]] if dated else []
    files += [(f, ("commons",)) for f in own if f not in [y for y, _ in files]]
    out = []
    for f, wheres in files[:4]:
        for w in wheres:
            # A drawing has every size; a picture only those below its own.
            for width in (960,) if f.lower().endswith(".svg") else (500, 250):
                out.append((address(f, w, width), w, f))
    return out


def page_of(where, f):
    return "https://%s.org/wiki/File:%s" % ("commons.wikimedia" if where == "commons" else where + ".wikipedia", urllib.parse.quote(f.replace(" ", "_")))


def short(page):
    """(licence, author) as a file page states them for programs."""
    page = page.replace("&#95;", "_")
    m = re.search(r'class="licensetpl_short"[^>]*>([^<]{1,60})<', page)
    by = re.search(r'id="fileinfotpl_aut".*?</td>\s*<td[^>]*>(.*?)</td>', page, re.S)
    by = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<(style|script)\b.*?</\1>|<[^>]+>", " ", by[1]))).strip()[:150] if by else ""
    return m[1].strip() if m else "", by


def author(where, f):
    r = store.one("SELECT facts FROM page WHERE url=?", page_of(where, f))
    return r[0].partition("\t")[2] if r else ""


def licence(where, f):
    """(basis, licence) from the file's page."""
    url = page_of(where, f)
    r = store.one("SELECT facts FROM page WHERE url=?", url)
    if r:
        said = r[0]
    else:
        a = net.get(url, limit=3_000_000)
        said, by = short(a.data.decode("utf-8", "replace")) if a.status == 200 else ("", "")
        if a.status == 200 and not said and where != "commons" and re.search(rb"non-?free|fair use", a.data, re.I):
            said = "non-free"
        if a.status:
            store.put("page", url, a.status, a.url, said + ("\t" + by if by else ""), store.today())
    said = said.split("\t")[0]
    if re.search(r"public domain|^pd", said, re.I):
        return "pd-text", "Public domain"
    if re.search(r"\bcc|gfdl|attribution|\bmit\b|ogl|copyrighted free|apache|gpl", said, re.I):
        return "free", said
    return "commons", said or ("non-free" if where != "commons" else "")
