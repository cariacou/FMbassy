"""United States, Canada, Mexico: the names listeners know, beside the call signs of the licences -> data/<cc>/facts.csv

    python tools/importers/na_names.py <infoboxes.json of wikipedia.py> <Radio-Browser daily file .json.gz> [<sites.json of station_sites.py>]
    python tools/importers/na_names.py --sites-wanted <out.txt> <the same first two>        the home pages worth asking, biggest places first

A Wikipedia article belongs to a station when the FCC facility id and the call sign agree (US), or the call sign and a frequency.
A Radio-Browser entry belongs to it when its name or stream address carries the call sign and its name the frequency, or its state
is the station's: never by name alone.

Confidence, per field: 3 the station's own page says so (its title, site name or description) and Wikipedia or Radio-Browser agrees;
2 Wikipedia and Radio-Browser agree; 1 one of them alone (not in the default pack)."""
import collections
import gzip
import json
import re
import sys
import unicodedata

from common import clean, db

AMERICAS = ("us", "ca", "mx")
BASE = re.compile(r"-(FM|AM|LP|TV|CD|LD|HD\d|FM\d*|TDT)+$")
CALLS = re.compile(r"(?<![A-Z0-9])(?:[KW][A-Z]{2,3}|C[BFHIJKZ][A-Z]{1,2}[A-Z0-9]?|X[EH][A-ZÑ0-9]{1,5}|V[OCFY][A-Z0-9]{2})(?![A-Z0-9])")
STREAM = re.compile(r"(?:redirect/|mount=|/|=)((?:[KW][A-Z]{2,3}|C[BFHIJKZ][A-Z]{2}|X[EH][A-Z]{2,5}))_?-?(?:FM|AM)?_?(?:HD1)?_?(?:AAC|MP3|S01|S02|\.mp3|\.aac|IR|SC|$|\?|_)", re.I)
WORDS = {"KISS", "WAVE", "WILD", "WOLF", "WEST", "WIND", "WORD", "KIDS", "KING", "KEEP", "WITH", "WHAT", "WAY", "WEB", "WOW", "WIN", "KEY", "KIX", "WMA", "CHAT",
         "CITY", "CIEL", "CHIC", "KNOW", "WARM", "WORK", "WALL", "WEEK", "WORLD", "KICK"}  # call signs that are words in a name

# The first that fits. RBDS programme types (North America) where they have one.
GENRES = (("spanish-talk", r"(?=.*(spanish|en español))(?=.*(talk|news|sports))|noticias|hablada"), ("sport", r"sport|deportes|\bgambling\b"),
          ("news", r"\ball.?news\b|news/talk|news.?talk|talk/news|\bnews\b.*talk"), ("talk", r"conservative|\btalk\b(?!.*(christian|catholic|religious))|hot talk"),
          ("religious-talk", r"(christian|catholic|religious|gospel).*(talk|teaching|preaching)|bible"),
          ("religious-music", r"christian (contemporary|rock|hit|ac|worship|music|chr|hip|country)|contemporary christian|contemporary worship|gospel|worship"),
          ("religion", r"christian|catholic|religious|religi|cristian|católic|eternal word"),
          ("classic-rock", r"classic rock"), ("country", r"country|americana|bluegrass"), ("jazz", r"jazz"), ("classical", r"classical(?! hits)|clásica"),
          ("hip-hop", r"hip.?hop|\brap\b|rhythmic|urban contemporary(?!.*adult)|mainstream urban"), ("rnb", r"urban adult|urban ac|r ?& ?b|rhythm and blues|urban oldies|soul"),
          ("spanish-music", r"regional mexican|tejano|norte[ñn]|banda|tropical|salsa|bachata|ranchera|grupera|spanish|latin|mexican|cumbia|reggaeton|en español"),
          ("top-40", r"contemporary hit|top.?40|\bchr\b|hit radio"), ("college", r"college|campus|student"), ("adult-hits", r"adult hits|variety hits|\bjack\b|\bbob\b"),
          ("oldies", r"oldies|classic hits|greatest hits|60s|70s|80s"), ("nostalgia", r"nostalgia|standards|big band|easy listening|beautiful music|middle of the road"),
          ("soft-rock", r"soft (rock|adult|ac|hits)|adult contemporary|\bac\b|hot ac|adult top"),
          ("rock", r"rock|alternative|metal|adult album|\baaa\b|triple a|indie"), ("public", r"public|npr\b|pública|cultural|full.?service|freeform|eclectic"),
          ("news", r"\bnews\b|information"), ("weather", r"weather"), ("pop", r"\bpop\b|dance|electronic"), ("children", r"children|kids"),
          ("varied", r"variety|varied|community|comunitaria|diverse|multicultural|indigenous|ethnic"))
LANGUAGES = {"english": "en", "spanish": "es", "french": "fr", "vietnamese": "vi", "korean": "ko", "chinese": "zh", "mandarin": "zh", "cantonese": "yue", "russian": "ru",
             "portuguese": "pt", "polish": "pl", "hindi": "hi", "punjabi": "pa", "tagalog": "tl", "filipino": "tl", "haitian creole": "ht", "creole": "ht", "armenian": "hy",
             "farsi": "fa", "persian": "fa", "arabic": "ar", "italian": "it", "japanese": "ja", "german": "de", "greek": "el", "hmong": "hmn", "navajo": "nv", "hebrew": "he",
             "yiddish": "yi", "tamil": "ta", "urdu": "ur", "ukrainian": "uk", "inuktitut": "iu", "cree": "cr", "ojibwe": "oj", "nahuatl": "nah", "maya": "myn", "hawaiian": "haw",
             "somali": "so", "amharic": "am", "gujarati": "gu"}
NOISE = {"fm", "am", "lp", "radio", "the", "hd", "hd1", "and", "station", "la", "el", "los", "las", "le", "les", "y", "of", "in", "mhz", "khz", "live", "online", "official",
         "listen", "home", "website", "to", "your", "a", "for", "on", "at", "stream", "fmaac", "de", "del"}


STATES = {r["name"].lower() for cc in AMERICAS for r in db.read(cc, "regions")}


# Pages about stations that are not theirs: directories, archives, sellers of domains. They confirm nothing and are no station's website.
NOT_THEIRS = {"iheart.com", "emisoras.com.mx", "radiostationusa.fm", "visitfourcorners.com", "expireddomains.com", "web.archive.org", "facebook.com", "tunein.com",
              "streema.com", "onlineradiobox.com", "mytuner-radio.com", "radio.net", "radio.garden", "radio-locator.com", "en.wikipedia.org", "instagram.com",
              "twitter.com", "x.com", "youtube.com"} | {r["host"] for r in db.table("lost_hosts")}


def tokens(text, freqs):
    """The words that tell a brand apart: no frequency, no filler, no accents. "Q104.3" keeps its number: q1043."""
    t = unicodedata.normalize("NFKD", text.lower().replace("'", "").replace("’", ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"(?<=\d)[ .,\-:·](?=\d\b)", "", t)
    out = []
    for w in re.findall(r"[a-z0-9]+", t):
        w = re.sub(r"(?<=\d)(fm|am)$", "", w)
        if w not in NOISE and w not in freqs:
            out.append(w)
    return out


def frequency_words(khz):
    """How a frequency is written once the point is gone: 102700 -> 1027, 102; 640 -> 640"""
    out = set()
    for f in khz:
        out |= {str(f // 100), str(round(f / 1000)), str(f // 1000)} if f > 30_000 else {str(f)}
    return out


def same_brand(a, b, freqs):
    """True when one names the other's brand; both must have a word of their own."""
    x, y = tokens(a, freqs), tokens(b, freqs)
    if not x or not y:
        return False
    if set(x) <= set(y) or set(y) <= set(x) and len("".join(y)) >= 3:
        return True
    p, q = "".join(x), "".join(y)
    return len(p) >= 4 and p in q or len(q) >= 4 and q in p


def confirms(name, site, r):
    """How the station's own page says the brand though its title does not: "address" (979thebeat.com, eagle1023.com), "text" (all its words with the frequency in the
    page's names or description), or "". A name without a word of its own, or only the call sign, is no brand; a page that names another frequency and not this one confirms nothing."""
    freqs = frequency_words(r["khz"])
    call = base(r["call"]).lower()
    words = [w for w in tokens(name, set()) if w != call and w not in freqs]
    own = [w for w in words if re.search("[a-z]", w) and w not in GENERIC and w not in r["places"]]
    if not own or re.search(r"\.(com|org|net|fm)$", name, re.I):
        return ""
    page = " | ".join(site.get(k) or "" for k in ("site_name", "title", "app", "og_title", "description"))
    on = {f for f in khz_in(page) if f > 87_500}
    if on and not on & r["khz"]:
        return ""
    at = re.sub(r"[^a-z0-9]", "", host(site.get("url")).rsplit(".", 1)[0])
    plain = re.sub(r"[^a-z0-9]", "", "".join(tokens(name, set())))
    bare = "".join(own)
    core = re.sub(r"^(fm|am|the|my|listento|radio)|(fm|am|radio|online)$", "", at)
    if core != call and (len(plain) >= 5 and plain in at or len(plain) >= 3 and re.search(r"\d", plain) and at.startswith(plain) or len(bare) >= 3 and bare in at and any(f in at for f in freqs) or len(bare) >= 7 and bare in at or len(core) >= 6 and re.search("[a-z]{3}", core) and core in plain):
        return "address"
    said = set(tokens(page, set()))
    joined = re.sub(r"[^a-z0-9]", "", "".join(tokens(page, set())))
    if len(bare) >= 4 and (set(words) <= said and on & r["khz"] or len(plain) >= 6 and plain in joined and on & r["khz"]):
        return "text"
    return ""


def brand(text, call):
    """The infobox's branding as one name; "" when there is none fit to show."""
    parts = [p for p in re.split(r" \| |; ", clean(text)) if p and not re.search(r"\bHD ?[2-8]\b|^\(.*\)$|formerly", p, re.I)]
    if not parts:
        return ""
    t = re.sub(r"\s*\((?:[^()]*)\)\s*$", "", parts[0]).strip(" \"“”'‘’*;,-–")
    t = re.sub(r"\s*\([^()]*$", "", re.sub(r"\s*[\"“”]\s*", " ", t)).strip()
    return t if not db.slogan(t) and 2 <= len(t) <= 60 and "{" not in t and "[" not in t and not re.search(r"https?:|www\.", t) else ""


def short_of(name, freqs):
    """The brand without its frequency when it does not fit 16 characters."""
    if len(name) <= 16:
        return ""
    # The frequency goes only where it is written as one: "Rock 102 WAQY 102.1" keeps its 102.
    t = re.sub(r"\b\d{2,3}[.,]\d ?(?:FM\b|MHz)?|\b(?:FM|AM) ?\d{2,4}\b|\b\d{3,4} ?AM\b",
               lambda m: "" if set(re.findall(r"\d+", re.sub(r"[.,]", "", m.group(0)))) <= freqs else m.group(0), name)
    t = re.sub(r"\s+", " ", t).strip(" -–,&/|")
    t = re.sub(r"^(FM|AM) | (FM|AM)$", "", t)
    return t if 3 <= len(t) <= 16 and tokens(t, freqs) and not re.search(r"\d|-\s*-|(^| )(and|y|&|/)$", t.replace("40", "")) else ""


GENERIC = {"news", "talk", "newstalk", "sports", "sport", "public", "community", "network", "christian", "classic", "hits", "country", "rock", "oldies", "digital", "university",
           "college", "music", "gospel", "jazz", "alternative", "noticias", "deportes", "publica", "universidad", "stereo", "estereo"}


def trim(name, r, cities):
    """"CHWV-FM 97.3 The Wave Saint John, NB" -> "97.3 The Wave": without the place and, where a brand is left, the call sign."""
    m = re.search(r", ?(?:[A-Z]{2}|[A-Z][a-zé]+(?: [A-Z][a-zé]+)?)$", name)
    if m:
        words = name[:m.start()].split(" ")
        for n in (4, 3, 2, 1):
            if len(words) > n and " ".join(words[-n:]).lower() in cities:
                name = " ".join(words[:-n]).rstrip(" -–,")
                break
    call, freqs = base(r["call"]), frequency_words(r["khz"])
    m = re.match(rf"{call}(?:-(?:FM|AM|LP))?[ ,:-]+(?=\S)", name, re.I)
    if m and any(w not in GENERIC and re.search(r"[a-z]{2}", w) and w != call.lower() and w not in r["places"] for w in tokens(name[m.end():], freqs)):
        name = name[m.end():]
    return name


def segments(site):
    """The names a page gives itself, piece by piece."""
    out = []
    for k in ("site_name", "app", "title", "og_title"):
        for part in re.split(r"\s+[-–—|•·:]\s+|\s*\|\s*", (site or {}).get(k) or ""):
            part = re.sub(r"\s*\([^()]*\)$", "", re.sub(r"\s*[.:]{3,}\s*", " ", part).strip(" \"“”:.​")).replace("​", "")
            if 2 <= len(part) <= 36 and part not in out and not db.slogan(part) and not re.search(r"\bhome\b|iheart|welcome|listen|\.(com|org|net)\b|^www", part, re.I):
                out.append(part)
    return out


def genre(text):
    t = text.lower()
    t = re.sub(r"\((?:[^()]*)\)", " ", t)
    first = re.split(r" \| |;", t)[0]
    for part in (first, t):
        for g, pattern in GENRES:
            if re.search(pattern, part):
                return g
    return ""


def languages(text):
    out = []
    for w in re.findall(r"[a-zà-ÿ ]+", text.lower()):
        for name, tag in LANGUAGES.items():
            if re.search(rf"\b{name}\b", w) and tag not in out:
                out.append(tag)
    return " ".join(out[:4])


def owner(text):
    t = re.sub(r"\s*\((?:[^()]*)\)\s*", " ", clean(text.split(" | ")[0])).strip(" ,;")
    return t if 2 < len(t) <= 100 and "{" not in t and "@" not in t and db.is_body(t) else ""


def base(call):
    return BASE.sub("", call.upper().strip())


class Stations:
    """The licensed stations of one country, by call sign and by facility id."""

    def __init__(self, cc):
        self.cc, self.rows = cc, {}
        self.by_call, self.by_facility = collections.defaultdict(list), {}
        for s in db.read(cc, "stations"):
            if not s["until"] and s["kind"] == "station":
                self.rows[s["id"]] = {"id": s["id"], "call": s["name"], "khz": set(), "own": set(), "states": set(), "service": set(), "places": set()}
                self.by_call[base(s["name"])].append(s["id"])
        state = {r["code"]: set(tokens(r["name_latin"] or r["name"], set())) | {r["code"][3:].lower()} for r in db.read(cc, "regions")}
        for system in ("fm", "am"):
            for b in db.read(cc, system):
                r = self.rows.get(b["station"])
                if not r or b["until"]:
                    continue
                r["khz"].add(int(b["freq_khz"]))
                r["states"] |= set(b["region"].split())
                r["places"] |= set(tokens(b["site"], set())).union(*(state.get(x, ()) for x in b["region"].split()))
                if base(b["callsign"] or r["call"]) == base(r["call"]):
                    r["own"].add(int(b["freq_khz"]))
                    r["service"].add(system)
                    if b["facility"]:
                        self.by_facility[b["facility"]] = r["id"]

    def of_call(self, call):
        """All with this call sign, the exact spelling first (KFI, KFI-FM)."""
        ids = self.by_call.get(base(call), [])
        return sorted(ids, key=lambda i: self.rows[i]["call"] != call.upper())


def khz_in(text):
    """Every frequency a text names, in kHz."""
    out = set()
    for a, b in re.findall(r"(?<![\d.])(\d{2,3})[.,](\d)(?!\d)", text):
        f = int(a) * 1000 + int(b) * 100
        if 87_500 <= f <= 108_000:
            out.add(f)
    for a in re.findall(r"(?<![\d.,])(\d,?\d{3}|\d{3})(?![\d.,]\d|\d)", text):
        f = int(a.replace(",", ""))
        if 530 <= f <= 1700:
            out.add(f)
    return out


def match_articles(boxes, countries):
    """station id -> infobox"""
    out, dropped = {}, collections.Counter()
    for x in boxes:
        calls = [c for t in (x.get("callsign", ""), x.get("call_letters", ""), x.get("name", ""), x["title"]) for c in CALLS.findall(t.upper())]
        found = None
        for s in countries.values():
            i = s.by_facility.get(re.sub(r"\D", "", x.get("facility_id", ""))) if s.cc == "us" else None
            if i and base(s.rows[i]["call"]) in {base(c) for c in calls}:
                found = i
                break
        if not found:
            on = khz_in(x.get("frequency", ""))
            for c in calls:
                fit = [i for s in countries.values() for i in s.of_call(c) if s.rows[i]["own"] & on]
                if fit:
                    found = fit[0]
                    break
        if not found:
            dropped["no station with that call sign and facility id or frequency"] += 1
        elif found in out and out[found].get("branding"):
            dropped["a second article for a station"] += 1
        else:
            out[found] = x
    print("articles:", len(out), "of", len(boxes), dict(dropped))
    return out


def match_streams(entries, countries):
    """station id -> [entries]"""
    out = collections.defaultdict(list)
    for e in entries:
        s = countries.get((e["iso_3166_1"] or "").lower())
        if not s or not e["name"]:
            continue
        name = clean(e["name"]).upper()
        calls = [c for c in CALLS.findall(name) if c not in WORDS]
        calls += [m.upper() for m in STREAM.findall(e["url_stream"] or "")]
        on = khz_in(name)
        hits = set()
        for c in calls:
            for i in s.of_call(c):
                r = s.rows[i]
                if on & r["khz"] or not on and (e["iso_3166_2"] or "-") in r["states"]:
                    hits.add(i)
        if re.search(r"\bHD ?-?[2-8]\b", name) or re.search(r"HD[2-8]", e["url_stream"] or ""):
            continue
        if len(hits) == 2 and on:  # KXXX and KXXX-FM: the one whose own frequency it names
            hits = {i for i in hits if s.rows[i]["own"] & on} or hits
        if len(hits) == 1:
            out[hits.pop()].append(e)
    print("Radio-Browser:", sum(map(len, out.values())), "entries for", len(out), "stations")
    return out


def stream_brand(name, r):
    """What is left of "La Tricolor 96.5 - 96.5 FM - KXPK - Denver" as a brand: its first part with a word of its own."""
    for part in re.split(r" [-–|•] |\s*\|\s*", clean(name)):
        t = re.sub(r"\s*\([^()]*\)?|[\"“”]", "", part).strip(" -–,")
        t = re.sub(r"\s+", " ", t)
        if 2 <= len(t) <= 40 and tokens(t, frequency_words(r["khz"])):
            return t
    return ""


LOST = re.compile(r"casino|togel|\btoto\b|totomenang|slots?[ -]?(?:online|gacor|qris|\d)|online slot|\bsitus\b|sportsbook|betting (?:sites|platforms)|nh. c.i|popular online games|"
                  r"fafawin|apuestas|domainmarket|expireddomains|domain (?:owner|is for)|account suspended|suspendedpage|namebright|bluehost[.]com|index of /|welcome to nginx|under construction|"
                  r"配资|DESA88|KOITOTO|\bcuan\b|prediksi|judi online|(?:^|\| )coming soon(?: page)?(?=$| \|)", re.I)


def lost(site):
    """Has the address passed to somebody else, or is nothing there? A domain a station gave up is often bought by a casino or stands for sale, with the old name still in it."""
    page = " | ".join(site.get(k) or "" for k in ("title", "site_name", "og_title", "url"))
    return bool(LOST.search(page) or re.search("buy this domain", site.get("description") or "", re.I))


def facts_of(i, r, box, streams, site, cities, calls):
    """-> {conf: row}. [cities]: names of places, lower case; [calls]: every licensed call sign."""
    freqs = frequency_words(r["khz"])
    call = base(r["call"])
    gone = {host(site.get("asked")), host(site.get("url"))} if site and lost(site) else set()
    if site and (gone or host(site.get("url")) in NOT_THEIRS or db.closed(site.get("url"))):  # a closed site is no source; the article may still give its address
        site = None
    says = {"1": {}, "2": {}, "3": {}}
    b = brand(box.get("branding", ""), call) if box else ""
    page = " | ".join(site.get(k) or "" for k in ("site_name", "title", "app", "og_title")) if site else ""
    about = page + " | " + (site.get("description") or "" if site else "")
    streamed = [stream_brand(e["name"], r) for e in streams]
    name, conf = "", ""
    if b:
        by_stream = any(same_brand(b, e["name"], freqs) for e in streams)
        by_site = same_brand(b, page, freqs) or same_brand(b, about, freqs) and len(tokens(b, freqs)) > 1
        name, conf = b, "3" if by_site else "2" if by_stream else "1"
    else:
        for e, t in zip(streams, streamed):
            # An entry tied to the station by call sign and state alone may be another of that name: the page must name the frequency.
            if t and page and same_brand(t, page, freqs) and (khz_in(clean(e["name"])) & r["khz"] or khz_in(about) & r["khz"]):
                said = set(tokens(t, freqs)) - r["places"]
                own = []
                for x in segments(site):
                    words = set(tokens(x, freqs))
                    # A piece that is only the town, or only the call sign while the entry says more, is no name.
                    if words - r["places"] and words <= said | r["places"] and (words - r["places"] != {call.lower()} or said == {call.lower()}):
                        own.append(x)
                own.sort(key=lambda x: -len(set(tokens(x, freqs)) & said))
                name, conf = own[0] if own else t, "3"
                break
            name, conf = name or t, "1"
        name = trim(name, r, cities)
    other = {c for c in CALLS.findall(name.upper()) if c not in WORDS and c != call}
    on = {f for f in khz_in(name) if f > 87_500 or re.search(rf"\b(AM {f}|{f} ?AM)\b", name)}
    if conf > "1" and (on and not on & r["khz"] or other & calls):
        conf = "1"  # it names another station's call sign or only a frequency that is not its own
    # In capitals and as a word: KEYS is not "Kingdom Keys".
    called = bool(re.search(rf"(?<![A-Za-z]){call}(?![A-Za-z])", about))
    titled = {f for f in khz_in(page) if f > 87_500}  # "X1039" is no 1039 kHz
    if not b and titled and not titled & r["khz"]:
        conf = "1"  # the page is another frequency's; Radio-Browser alone does not make up for that
    if box and conf == "2" and tokens(name, freqs) == tokens(owner(box.get("owner", "")), freqs):
        conf = "1"  # the company, not the station
    if conf == "3" and set(tokens(name, freqs)) == {call.lower()} and not called and not khz_in(about) & r["own"]:
        conf = "1"
    town = re.fullmatch(r"([^,]+), ?([^,]+)", name)
    if town and town.group(2).lower() in STATES or not set(tokens(name, freqs)) - r["places"] and not re.search(r"\d", name):
        name = ""  # only a place
    if name and tokens(name, set()) and not (set(tokens(name, freqs)) - {call.lower()} == set() and not re.search(r"\d", name) and len(name) <= len(r["call"])):
        says[conf].update(name=name, short=short_of(name, freqs))
    website = site.get("url") if site else ""
    # Its own page: it names the station's brand, call sign or frequency.
    if website and (called or conf > "1" and same_brand(name, about, freqs) and set(tokens(name, freqs)) != {call.lower()} or khz_in(about) & r["own"]):
        says["3"]["website"] = website
    elif box and re.match(r"https?://[^\s/]+\.[a-z]{2,}", box.get("website", ""), re.I) and host(box["website"]) not in NOT_THEIRS | gone:
        same = {host(box["website"])} & {host(e["url_homepage"]) for e in streams if e["url_homepage"]}
        says["2" if same else "1"]["website"] = box["website"]
    if box:
        g = genre(box.get("format", ""))
        if g:
            tags = " ".join((e["tags"] or "") for e in streams).replace(",", " | ")
            says["3" if says["3"] and any(genre(p) == g for p in re.split(r" \| |[.,;]", about)) else
                 "2" if any(genre(t) == g for t in tags.split(" | ") if t) else "1"]["genre"] = g
        lang = languages(box.get("language", ""))
        if lang:
            spoken = {e["iso_639"] for e in streams if e["iso_639"]} | {(site or {}).get("lang", "")[:2]}
            says["2" if set(lang.split()) <= spoken else "1"]["languages"] = lang
        o = owner(box.get("owner", ""))
        if o:
            says["1"]["owner"] = o
        if box.get("item"):
            says["1"]["wikidata"] = box["item"]
    out = {}
    for conf, row in says.items():
        row = {k: v for k, v in row.items() if v}
        if not row:
            continue
        row.update(station=i, conf=conf)
        row["src"] = "station-websites" if conf == "3" else "en-wikipedia" if box else "radio-browser"
        row["src2"] = {"3": "en-wikipedia" if box else "radio-browser", "2": "radio-browser", "1": ""}[conf]
        out[conf] = row
    return out


def host(url):
    m = re.match(r"https?://(?:www\.)?([^/:?#]+)", url or "", re.I)
    return m.group(1).lower() if m else ""


def main(args):
    wanted = None
    if args[0] == "--sites-wanted":
        wanted, args = args[1], args[2:]
    with open(args[0], encoding="utf-8") as f:
        boxes = json.load(f)
    entries = json.load(gzip.open(args[1]))
    sites = {}
    if len(args) > 2:
        with open(args[2], encoding="utf-8") as f:
            sites = json.load(f)
    countries = {cc: Stations(cc) for cc in AMERICAS}
    articles, streams = match_articles(boxes, countries), match_streams(entries, countries)
    if wanted:
        # Article order is the order the pages were read in; the caller read the biggest places first.
        with open(wanted, "w", encoding="utf-8", newline="\n") as f:
            for i in dict.fromkeys(list(articles) + list(streams)):
                urls = [articles.get(i, {}).get("website", "")] + [e["url_homepage"] for e in streams.get(i, ())]
                url = next((u for u in urls if re.match(r"https?://[^\s/]+\.[a-z]{2,}", u or "", re.I)), "")
                if url:
                    f.write(f"{i} {url}\n")
        return
    seen = db.sources()["en-wikipedia"]["fetched"]
    cities = {b["site"].lower() for cc in AMERICAS for k in ("fm", "am") for b in db.read(cc, k) if b["site"]}
    calls = {c for s in countries.values() for c in s.by_call}
    for cc, s in countries.items():
        rows = [r for r in db.read(cc, "facts") if r["src"] not in ("en-wikipedia", "radio-browser", "station-websites")]
        kept = {(r["station"], r["conf"]) for r in rows}
        names = [r for r in db.read(cc, "names") if r["kind"] not in ("brand", "short") or r["src"] not in ("en-wikipedia", "radio-browser", "station-websites")]
        count = collections.Counter()
        for i, r in s.rows.items():
            if i in articles or i in streams:
                for conf, row in facts_of(i, r, articles.get(i), streams.get(i, []), sites.get(i), cities, calls).items():
                    said = {k: row.pop(k, "") for k in ("name", "short")}
                    # Without a brand in the article the name is the stream list's.
                    first = "en-wikipedia" if brand((articles.get(i) or {}).get("branding", ""), base(r["call"])) else "radio-browser"
                    src, src2 = {"3": ("station-websites", first), "2": (first, "radio-browser"), "1": (first, "")}[conf]
                    names += [dict(station=i, kind=kind, lang="en", name=said[k], conf=conf, src=src, src2=src2, seen=seen) for k, kind in (("name", "brand"), ("short", "short")) if said[k]]
                    count["name", conf] += bool(said["name"])
                    if (i, conf) not in kept and set(row) - {"station", "conf", "src", "src2"}:
                        rows.append(dict(row, seen=seen))
                        count.update((k, conf) for k in ("website", "genre", "languages", "owner") if row.get(k))
        region = {r["id"]: min(r["states"], default="") for r in s.rows.values()}
        db.write(cc, "names", names, lambda r: region.get(r["station"], "")[3:].lower() or "xx")
        db.write(cc, "facts", rows, lambda r: region.get(r["station"], "")[3:].lower() or "xx")
        print(cc, len(s.rows), "stations;", ", ".join(f"{k} conf{c}: {n}" for (k, c), n in sorted(count.items())))


if __name__ == "__main__":
    main(sys.argv[1:])
