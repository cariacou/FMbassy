"""A station's own home page: its icons, and what it says about whose page it is."""
import html
import json
import re
import urllib.parse

import net
import store
import text

# Directories, stores and hosts of many stations: their icon is never a station's.
SHARED = re.compile(r"(^|\.)(facebook|instagram|twitter|x|youtube|tunein|radio|onlineradiobox|mytuner-radio|streema|zeno|linktr|google|apple|spotify|"
                    r"soundcloud|mixcloud|wikipedia|audacy|iheart|radio\.garden|live365|wordpress|blogspot|wixsite|weebly|squarespace|"
                    r"radioplayer|raddios|radio-browser|radioguide|t|vk|ok|telegram|github|godaddysites|jimdofree|webnode|site123|"
                    r"streamtheworld|securenetsystems|shoutcast|caster|torontocast|radioking|airtime|tiktok|liveonlineradio|"
                    r"radio-locator|playlistresearch|player\.listenlive|listenlive|canva|bit)\.(com|net|org|fm|co|me|ee|link|garden|site|page|ru|pro|am|ly|"
                    r"google\.com|wixsite\.com|be|tv)$", re.I)
PARKED = re.compile(r"domain (is |name |may be )?(for sale|parked|has expired)|buy this domain|hugedomains|sedoparking|afternic|dan\.com|"
                    r"godaddy\.com/forsale|this domain|account suspended|default web page|apache2 (ubuntu|debian)|welcome to nginx|index of /", re.I)
GENERIC = re.compile(r"/(wp-includes|wp-content/themes/twenty|_wixCssImages)|static\.parastorage|/s2/favicons|wordpress\.org|squarespace-cdn\.com/universal|"
                     r"/typo3conf|/__ovh/|joomla|drupal|default[-_]?(icon|favicon)", re.I)


def shared(host):
    return bool(SHARED.search(host))


def _attr(tag, name):
    m = re.search(r"\b" + name + r"""\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))""", tag, re.I)
    return html.unescape(next((g for g in m.groups()[1:] if g is not None), "")).strip() if m else ""


def facts(page, url):
    """{title, words, calls, mhz, icons: [[address, stated side]], logos: [addresses], manifest}"""
    head = page[:600_000]
    base = url
    m = re.search(r"<base\b[^>]*>", head, re.I)
    if m and _attr(m[0], "href"):
        base = urllib.parse.urljoin(url, _attr(m[0], "href"))

    def absolute(u):
        try:
            u = urllib.parse.urljoin(base, u)
            return u if u.startswith(("http://", "https://")) and len(u) < 1500 and not GENERIC.search(u) else None
        except ValueError:
            return None
    icons, logos, manifest = [], [], None
    for t in re.findall(r"<link\b[^>]*>", head, re.I):
        rel, href = _attr(t, "rel").lower(), _attr(t, "href")
        if not href or href.startswith("data:"):
            continue
        side = max([int(x) for x in re.findall(r"(\d+)x\d+", _attr(t, "sizes"))] or [0])
        svg = href.split("?")[0].lower().endswith(".svg") or "svg" in _attr(t, "type")
        if "mask-icon" in rel:
            continue
        if "apple-touch-icon" in rel:
            icons.append([absolute(href), 100000 if svg else side or 180])
        elif "icon" in rel.split() and (svg or side >= 180 or not side and "cropped" in href):
            icons.append([absolute(href), 100000 if svg else side])
        elif "manifest" in rel:
            manifest = absolute(href)
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", head, re.I | re.S)[:10]:
        try:
            todo = [json.loads(block.strip())]
        except (ValueError, RecursionError):
            continue
        n = 0
        while todo and n < 500:
            n += 1
            x = todo.pop()
            if isinstance(x, list):
                todo += x
            elif isinstance(x, dict):
                kind = str(x.get("@type", ""))
                logo = x.get("logo")
                if logo and re.search(r"Organization|RadioStation|LocalBusiness|BroadcastService|NewsMedia|WebSite", kind):
                    u = logo if isinstance(logo, str) else logo.get("url") or logo.get("contentUrl") if isinstance(logo, dict) else None
                    if isinstance(u, str) and absolute(u):
                        logos.append(absolute(u))
                todo += [v for v in x.values() if isinstance(v, (list, dict))]
    # The logo in the page's own header: an image that calls itself a logo, first in the page.
    for t in re.findall(r"<img\b[^>]*>", re.sub(r"<!--.*?-->", "", head, flags=re.S), re.I)[:25]:
        src = _attr(t, "src") or _attr(t, "data-src") or _attr(t, "data-lazy-src")
        says = " ".join([src.rsplit("/", 1)[-1], _attr(t, "class"), _attr(t, "id"), _attr(t, "alt")]).lower()
        if src and not src.startswith("data:") and re.search(r"logo", says) and not re.search(r"partner|sponsor|footer|app-?store|google-?play|client", says):
            u = absolute(src)
            if u and u not in logos:
                logos.append(u)
            if len(logos) >= 4:
                break
    title = re.search(r"<title[^>]*>(.*?)</title>", head, re.I | re.S)
    said = [html.unescape(title[1]).strip()[:200] if title else ""]
    for t in re.findall(r"<meta\b[^>]*>", head, re.I):
        k = (_attr(t, "property") or _attr(t, "name")).lower()
        if k in ("og:site_name", "og:title", "application-name", "apple-mobile-web-app-title", "description", "og:description"):
            said.append(_attr(t, "content")[:300])
    seen = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", page[:1_500_000], flags=re.I | re.S)))
    return dict(title=said[0], says=list(dict.fromkeys(filter(None, said[1:])))[:5], calls=sorted(set(text.CALL.findall(seen + " " + " ".join(said))))[:40],
                mhz=sorted(text.frequencies(seen + " " + " ".join(said)))[:60], icons=[i for i in icons if i[0]], logos=logos, manifest=manifest,
                parked=bool(PARKED.search((said[0] + " " + seen[:3000]))), length=len(seen))


reader = facts  # guess.py puts a pool of processes here: reading a large page takes a second of computing


def read(url):
    """The page's facts, kept: {} when there is none; `final` is where it really is."""
    r = store.one("SELECT status, final, facts, fetched FROM page WHERE url=?", url)
    if r and (r[0] or r[3] == store.today()):  # nobody answered: asked again another day
        return dict(json.loads(r[2]), final=r[1]) if r[0] == 200 else {}
    a = net.get(url, limit=4_000_000, timeout=15)
    if a.status in (0, -1) and url.startswith("http://") and a.why not in ("robots.txt", "private address", "no such host"):
        a = net.get("https://" + url[7:], limit=4_000_000, timeout=15)
    f = {}
    if a.status == 200 and b"<" in a.data[:2000]:
        enc = re.search(rb"charset=[\"']?([\w-]+)", a.data[:3000])
        try:
            page = a.data.decode((enc[1].decode() if enc else "utf-8"), "replace")
        except LookupError:
            page = a.data.decode("utf-8", "replace")
        try:
            f = reader(page, a.url)
        except (RecursionError, ValueError):
            f = {}
        if f.get("manifest"):
            m = net.get(f["manifest"], limit=500_000, timeout=10)
            try:
                for i in json.loads(m.data.decode("utf-8-sig", "replace")).get("icons", []) if m.status == 200 else []:
                    u = urllib.parse.urljoin(m.url, i.get("src", ""))
                    side = max([int(x) for x in re.findall(r"(\d+)x\d+", str(i.get("sizes", "")))] or [0])
                    if u.startswith("http") and (side >= 180 or u.lower().endswith(".svg")) and not GENERIC.search(u):
                        f["icons"].append([u, 100000 if u.lower().endswith(".svg") else side - 1 - 200 * ("maskable" in str(i.get("purpose", "")))])
            except (ValueError, AttributeError, TypeError):
                pass
        if not f.get("icons") and f:
            f["icons"] = [["https://%s/apple-touch-icon.png" % net.host_of(a.url), 1]]
    store.put("page", url, a.status if a.status != 200 or f else -2, a.url, json.dumps(f, ensure_ascii=False), store.today())
    return dict(f, final=a.url) if f else {}
