"""Radio-Browser's list from its published daily dump (backups.radio-browser.info): names, home pages and favicons of its streams."""
import collections
import glob
import gzip
import json
import os

import net
import text

DUMPS = os.path.join(os.path.dirname(net.CACHE), "core", "rb", "radiobrowser_stations_*.json.gz")  # shared by the workers; the newest counts
NOT_LOGOS = ("ui-avatars.com", "placehold", "dummyimage", "gstatic.com", "favicon.im", "google.com/s2", "duckduckgo.com", "encrypted-tbn",
             "bing.com", "bing.net", "facebook.com", "fbcdn", "fbsbx", "twimg", "ytimg", "ggpht", "googleusercontent", "wixstatic.com/media/default",
             "tunein.com", "tunein-", "radio.net", "radiotime.com", "mytuner", "onlineradiobox", "radio-assets", "streema", "radio.garden",
             "vtuner", "zeno.fm", "favicons.", "dt89je83l7epy.cloudfront.net", "pwaScreen", "logo.clearbit", "besticon", "unsplash", "pixabay", "pngwing", "pngegg", "pngtree", "freepik", "vecteezy", "flaticon", "cleanpng", "kindpng", "seeklogo", "alamy", "dreamstime", "shutterstock", "istock", "discogs", "last.fm", "/shoutcast")
_kept = {}


def country(cc):
    """The entries of a country: name, favicon, homepage, state, id."""
    if not _kept:
        files = sorted(glob.glob(DUMPS))
        if not files:
            raise SystemExit("no Radio-Browser dump at " + DUMPS)
        with gzip.open(files[-1], "rt", encoding="utf-8") as f:
            for s in json.load(f):
                icon, home = (s["url_favicon"] or "").strip(), (s["url_homepage"] or "").strip()
                if not icon.startswith("http") or any(x in icon.lower() for x in NOT_LOGOS):
                    icon = ""
                _kept.setdefault((s["iso_3166_1"] or "").upper(), []).append(dict(
                    name=(s["name"] or "").strip()[:150], favicon=icon, homepage=home if home.startswith("http") else "", state=s["iso_3166_2"] or "",
                    id=s["stationuuid"]))
    return _kept.get(cc, [])


def index(cc):
    """by plain name, by call sign, by frequency and core name"""
    names, calls, cores = (collections.defaultdict(list) for _ in range(3))
    for s in country(cc):
        names[text.plain(s["name"])].append(s)
        if cc in text.CALL_COUNTRIES:
            for c in set(text.CALL.findall(s["name"].upper())):
                calls[c].append(s)
        for f in text.frequencies(s["name"]):
            cores[f, text.core(s["name"])].append(s)
    names.pop("", None)
    return names, calls, cores
