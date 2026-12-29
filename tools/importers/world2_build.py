"""One country of world2: collects transmitters of several sources, the surest first, lets others confirm them, and writes the folder.

Confidence: 3 a regulator's or operator's list, or the station's own page names the frequency; 2 a second independent source has the same name
on the same frequency; 1 one other source (not in the default pack)."""
import collections
import json
import os
import re
import unicodedata

from world2_iso import REGIONS
from world2_terms import ok
from world2_lib import BASE, PLACES, CACHE, SEEN, Country, coord, db, distance_km, district, towns_of, freqs, norm, rb_all, region_at, similar, source, town, towns, words

FIRM = re.compile(r"\b(ltd|limited|ltda|llc|inc|corp|corporation|company|co|s\.?\s?a|s\.?r\.?l|s\.?a\.?c|e\.?i\.?r\.?l|sarl|universit\w*|universidad|université|college|foundation|fundaci[oó]n|"
                  r"fondation|association|asociaci[oó]n|church|iglesia|diocese|di[oó]cesis|diocèse|archdiocese|network|broadcasting|media|services|trust|group|grupo|groupe|ministry|ministerio|"
                  r"ministère|government|gobierno|council|commune|mairie|municipalidad|cooperative|cooperativa|coopérative|organi[sz]ation|organizaci[oó]n|agency|institute|instituto|school|"
                  r"enterprises?|communications?|comunicaciones|radiodifusi[oó]n|radio|union|society|soci[ée]t[ée]|sociedad|ong|ngo|(pvt|pty|private|public))\b", re.I)
KEEP = {"FM", "AM", "BBC", "RFI", "VOA", "TV", "II", "III", "IV", "RTI", "RTB", "UN", "USA", "KBS", "GBC", "SLBC", "BBS", "CBS", "ABC"}
SMALL = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "al", "para", "the", "of", "and", "for", "du", "des", "le", "les", "et", "da", "do"}


# Short words that are words, not initials.
SHORT = set("""a an as at be big box by day do eye fan far fly for fox fun gem get gig go got he her hey his hit hot how ice in is it its jam jet joy key kid lit man may me mix my new no nov now oh old on one our out own pan pop pro
ray red run sea she shy six sky son spa sun tap ten top two up us vip war way we win yes you zoo bar bay cab cap city dan sam ben max leo eva ana san sol mar luz paz voz rey fe tu te si yo es ya oro mas más del por con sin gol gran rio río
uno dos eco oye ojo ley luna alo tic ola duo dúo mia mía bon roi vie cap feu mer ile île sur aux ma mon ta la le un une oti all mi una lo end que com ada lo lil big pop rap mak ibo ife ado uyo jos wa bo ho eko oda""".split())


RENAMED = {"adio Hereti FM": "Radio Hereti FM", "Expresiun FM": "Expresión FM", "Nueva Fabuestéreo y Quetzaltenango": "Nueva Fabuestéreo", "Restauracion / - Mision Cristiana Elim": "Radio Restauración",
           "radio favorita": "Radio Favorita", "Público dub RADIO CORAZÓN DE PAINE": "Radio Corazón de Paine"}


def tidy(name):
    """A list's way of writing a station -> the station's name: no quotes, licence words, relay marks or half brackets."""
    n = re.sub(r"[\"“”„«»]", "", name)
    a, _, z = n.partition(" / ")                      # a name in two scripts: the Latin half, as the list's other names
    if z and re.search("[A-Za-z]{3}", a) and not re.search("[A-Za-z]{2}", z):
        n = a
    n = re.sub(r"^(.{6,}?) \1$", r"\1", n.strip())       # written twice
    n = RENAMED.get(n.strip(), n)
    n = re.sub(r"(?i)\s*[(\[-]?\s*\b(repeater|relay|relais|repetidora|limited|ltd)\b\.?\s*[)\]]?\s*$", "", n)
    n = re.sub(r"(?i)\s*\(?\b(formerly|formally|ex)\b.*", "", n) if re.search(r"(?i)\w.{2,}\(?\b(formerly|formally)\b", n) else n
    if n.count("(") != n.count(")"):
        n = re.sub(r"\s*\([^()]*$", "", n).replace(")", "") if "(" in n else n.replace(")", "")
    return re.sub(r"\s+", " ", n).strip(" .,-–|:;*/'’")


def firm(owner):
    """An organisation's name, "" for what may be a person's."""
    o = re.sub(r"\s+", " ", owner or "").strip(" .,-")
    return o[:120] if o and FIRM.search(o) and not re.search(r"@|\btel|\bph\b|\d{5}", o, re.I) and not db.is_person(o) else ""


def case(name):
    """"RADIO SANTA FE FM" -> "Radio Santa Fe FM"; a word without vowels or of KEEP stays as it is."""
    name = re.sub(r"\s+", " ", name).strip(" .,-–\"“”'")
    if not name.isupper():
        return name
    out = []
    for i, w in enumerate(name.split(" ")):
        b = re.sub(r"\W", "", w)
        if b in KEEP or 1 < len(b) <= 3 and b.lower() not in SHORT | SMALL or b and len(b) <= 5 and not re.search(r"[AEIOUYÁÉÍÓÚÀÈÊÔ]", b) or re.fullmatch(r"(\w\.)+\w?", w):
            out.append(w)
        elif i and b.lower() in SMALL:
            out.append(w.lower())
        else:
            out.append(re.sub(r"[^\W\d_]+(?:['’][^\W\d_]+)?", lambda m: m.group().capitalize(), w))
    return " ".join(out)


#: Russian networks: the names of the English list and of the stations' own pages -> one name and its Latin form
RU = {}
for _n in """Европа Плюс|Europa Plus;Авторадио|Avtoradio;Радио Вера|Radio Vera;Радио Гордость|Radio Gordost;Детское радио|Detskoye Radio|Detsckoe Radio
Юмор FM|Yumor FM|Humor FM;Радио Джаз|Radio Jazz;Коммерсантъ FM|Kommersant FM|комерсант (Kommersant FM) Moscow|комерсант;Татар радиосы|Tatar radiosi;Радио Родных Дорог|Radio Rodnykh Dorog
Радио Континенталь|Radio Continental|Radio Kontinental;Радио Сибирь|Radio Sibir;Русское Радио|Russkoye Radio|Russian Radio;Дорожное радио|Dorozhnoye Radio|Dorognoye Radio
Первое радио Кубани|Pervoye radio Kubani|First radio of Kuban;Радио Маяк|Radio Mayak|Маяк;Радио России|Radio Rossii|Radio Rossia;Вести FM|Vesti FM;Радио Дача|Radio Dacha
Радио Шансон|Radio Shanson;Наше радио|Nashe Radio;Радио Орфей|Radio Orfey|Radio Orpheus;Комсомольская правда|Radio Komsomolskaya Pravda
Радио Звезда|Radio Zvezda;Серебряный дождь|Serebryany Dozhd|Silver Rain Radio;Ретро FM|Retro FM;Калина Красная|Kalina Krasnaya;Восток FM|Vostok FM
Радио Спутник|Radio Sputnik|Спутник;Радио Ваня|Radio Vanya;Питер FM|Piter FM;Радио Эрмитаж|Radio Hermitage|Radio Ermitazh;Говорит Москва|Govorit Moskva
Милицейская волна|Militseyskaya Volna;Москва FM|Moskva FM;Радио Романтика|Radio Romantika;Радио Шоколад|Radio Shokolad|Radio Chocolate;Новое радио|Novoye Radio|Novoe radio;Business FM|Business FM|Бизнес FM""".replace("\n", ";").split(";"):
    _n = _n.split("|")
    RU.update({re.sub(r"[^\w]", "", x.lower()): (_n[0], _n[1]) for x in _n})


class Build:
    def __init__(self, cc, name, lang, languages="", step=100, am_step=9, rds="partial"):
        self.cc, self.name, self.lang, self.languages = cc, name, lang, languages or lang
        self.base = dict(code=cc.upper(), name=name, rds=rds, fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=step, am_step_khz=am_step)
        self.step, self.st, self.tx, self.count, self.srcs = step, {}, [], collections.Counter(), {}
        self.regions = {}
        self.towns_missing = collections.Counter()
        self.mine = (cc + "-wikipedia", "rfi-africa-fm", "radio-browser")
        PLACES.clear()
        PLACES.update(w for t in towns(cc) if t[4] >= 20000 for w in re.findall("[a-z]{3,}", unicodedata.normalize("NFKD", t[0]).lower()))
        PLACES.update(re.findall("[a-z]{4,}", name.lower()))
        self.national = False     # True when the national broadcaster's own list was read
        self.plan = []            # a register's transmitters without a station's name
        self._regions()

    # ---- places ----

    def _regions(self):
        """regions.csv: Natural Earth's shapes, or for countries redrawn since, the table of world2_iso with GeoNames' towns."""
        t = REGIONS.get(self.cc)
        if t is None:
            from world2_lib import write_regions
            self.regions = {c: "" for c in write_regions(self.cc)} if self._shapes() else {}
            if self.regions:
                self.regions = {r["code"]: r["name"] for r in db.read(self.cc, "regions")}
                if not all(self.regions.values()):         # an island the shapes do not divide
                    os.remove(os.path.join(db.ROOT, "data", self.cc, "regions.csv"))
                    self.regions, self.at = {}, lambda la, lo: ""
                    return
            self.at = lambda la, lo: region_at(self.cc, la, lo)
            return
        points = []
        with open(os.path.join(BASE, "apac", "geo", "cities5000.txt"), encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if c[8] == self.cc.upper() and c[10] in t:
                    points.append((float(c[4]), float(c[5]), int(c[14] or 0), self.cc.upper() + "-" + t[c[10]][0]))
        by = collections.defaultdict(list)
        for la, lo, pop, code in sorted(points, key=lambda p: -p[2]):
            by[code].append((la, lo))
        rows = []
        for code, name in {(self.cc.upper() + "-" + v[0], v[1]) for v in t.values()}:
            pick = []
            for p in by[code]:
                if len(pick) < 8 and all(distance_km(*p, *q) > 25 for q in pick):
                    pick.append(p)
            near = {o for o, ps in by.items() if o != code and any(distance_km(*p, *q) < 60 for p in by[code] for q in ps)}
            rows.append(dict(code=code, name=name, neighbours=" ".join(sorted(near)), anchors=" ".join(f"{a:.2f},{b:.2f}" for a, b in pick)))
        both = {r["code"]: set(r["neighbours"].split()) for r in rows}
        for r in rows:
            r["neighbours"] = " ".join(sorted(both[r["code"]] | {o for o in both if r["code"] in both[o]}))
        db.write(self.cc, "regions", rows)
        self.regions = {r["code"]: r["name"] for r in rows}
        self.at = lambda la, lo: min(((distance_km(la, lo, a, b), c) for a, b, _, c in points), default=(0, ""))[1]

    def _shapes(self):
        import areas
        return bool(areas._of(self.cc.upper()))

    def region_named(self, name):
        n = norm(re.sub(r"(?i)\b(region|province|district|county|department|departamento|provincia|governorate)\b( (de|del|of))?", "", name))
        if not self.regions or not n:
            return ""
        for r in db.read(self.cc, "regions"):
            if n in (norm(r["name"]), norm(r["name_latin"])):
                return r["code"]
        return ""

    def place(self, name, region=""):
        """dict(site, site_kind, lat, lon, region) as far as known. The first name of a list ("Kumasi / Jamasi") that is a town counts."""
        name = re.sub(r"\s+", " ", name or "").strip(" .,-/")
        out = {"region": region} if region else {}
        for part in dict.fromkeys([name] + re.split(r"\s*[/,(;)]\s*|\s+[-–]\s+|\s+(?:y|and|et)\s+", name)):
            part = part.strip(" .)-")
            t = part and (town(self.cc, part) if not region else None)
            if part and region:
                t = next(((x[0], x[2], x[3]) for x in towns(self.cc) if (norm(part) == norm(x[0]) or norm(part) in {norm(y) for y in x[1]}) and self.at(x[2], x[3]) == region), None)
            if t:
                return dict(site=case(re.sub(r"\s*\([^()]*$", "", part))[:80], site_kind="town", lat=f"{t[1]:.2f}", lon=f"{t[2]:.2f}", region=region or self.at(t[1], t[2]))
        if name and not region:                       # a district's name gives at least the region
            code = next((c for c in (district(self.cc, x) for x in re.split(r"\s*[/,(;)]\s*|\s+[-–]\s+", name)[::-1] if x) if c), "")
            seen = collections.Counter(self.at(*x) for x in towns_of(self.cc, code)) if code else {}
            if seen and seen.most_common(1)[0][0]:
                out["region"] = seen.most_common(1)[0][0]
        if name and not out.get("region"):
            self.towns_missing[name] += 1
        if name:
            out["site"] = case(re.sub(r"\s*\([^()]*$", "", name))[:80]
        return out

    # ---- transmitters ----

    def add(self, src, conf, name, band, khz, place="", region="", key="", owner="", genre="", lang="", latin="", website="", callsign="", kw="", lat="", lon="", languages="", aka=""):
        """One transmitter. Rows of a surer source come first; a later one with a similar name on the same frequency confirms it."""
        name = re.sub(r"\s*\([^()]*$", "", tidy(name)) or name               # a bracket that nobody closed
        m = re.match(r"([^A-Za-z]+(?: FM)?) \(([A-Za-z0-9 .'-]+)\)$", name)     # "local script (Latin)"
        if m:
            name, latin = m.group(1).strip(), latin or m.group(2)
        if re.search(r"\b[WK][A-Z]{3}\b(-FM)?$", name) and self.cc in ("ge", "lr", "jm", "va", "am", "gu"):    # a United States call sign: the wrong Georgia
            self.count["dropped"] += 1
            return None
        if self.cc == "ru":
            if re.search(r"(?i)крым|симферопол|севастопол|донецк|луганск|мариупол|ялта", name) or norm(place) in ("donetsk", "донецк"):
                self.count["dropped"] += 1                   # Ukraine's; "Donetsk" in a list is that one, not the small town near Rostov
                return None
            alias = RU.get(re.sub(r"[^\w]", "", name.lower()))
            if alias:
                name, latin, key, owner = alias[0], alias[1], "", ""
        low, high = (87500, 108000) if band == "fm" else (148, 30000)
        if not name or norm(name) in ("radio", "fm", "am", "radiofm", "na", "tba") or not low <= khz <= high or band == "fm" and (khz - low) % self.step or len(name) > 80:
            self.count["dropped"] += 1
            return None
        where = dict(site=case(place)[:80], site_kind="tx", lat=coord(lat), lon=coord(lon), region=region or self.at(float(lat), float(lon))) if lat not in ("", None) else self.place(place, region)
        for t in self.tx:
            if t["band"] == band and t["khz"] == khz and similar(self.st[t["key"]]["name"], name) and self._near(t, where):
                if t["src"] != src and conf <= t["conf"] == 1:
                    t["conf"], t["src2"] = 2, src
                if t["src"] != src or self._near(t, where) == 2 or not any(where.get(k) for k in ("region", "site")) or not any(t.get(k) for k in ("region", "site")):          # the same transmitter again
                    s = self.st[t["key"]]
                    for k, v in dict(owner=firm(owner), genre=genre, website=website).items():
                        if v and not s.get(k):
                            s[k] = v
                    if where.get("lat") and not t.get("lat"):
                        t.update({k: v for k, v in where.items() if v})
                    elif where.get("region") and not t.get("region") and not t.get("site"):
                        t["region"] = where["region"]
                    return t
        if conf < 3 and self.plan and not where.get("lat"):         # "AAN FM Radio Khanewal": the name tells the town
            for t in towns(self.cc):
                if t[4] >= 50000 and len(t[0]) > 4 and re.search(r"(?i)(?<!\w)" + re.escape(t[0]) + r"(?!\w)", name):
                    where = self.place(t[0])
                    break
        if conf < 3:
            found = [t for t in self.plan if t["band"] == band and t["khz"] == khz and self._near(t, where)]
            if where.get("region") or where.get("lat") or len(self.plan) and len(found) == 1 and len({t["region"] for t in self.plan if t["band"] == band and t["khz"] == khz}) == 1:
                sure = [t for t in found if where.get("region") == t.get("region") or not where.get("region") or not t.get("region") and not t.get("site")]
                if sure:                                # licensed there on this frequency, and another source names it
                    conf, src2 = 2, sure[0]["src"]
                    self.count["name fits the register " + src2] += 1
                    t = sure[0]
                    if not where.get("lat"):
                        one = len({x.get("site") for x in sure}) == 1 and len({x.get("site") for x in self.plan if x["band"] == band and x["khz"] == khz}) == 1
                        where = {k: t[k] for k in (("site", "site_kind", "lat", "lon", "region") if one else ("region",)) if t.get(k)}    # several towns have it: only the region is known
                    kw, owner, callsign = kw or t.get("kw", ""), owner or t.get("owner", ""), callsign or t.get("callsign", "")
        key = key or norm(name) + ("|" + norm(owner) if owner else "")
        s = self.st.setdefault(key, dict(name=name, lang=lang or self.lang, name_latin=latin, owner=firm(owner), genre=genre, website=website, languages=languages or self.languages, aka=aka, src=src, conf=conf))
        s["conf"] = max(s["conf"], conf)
        t = dict(key=key, band=band, khz=khz, src=src, conf=conf, callsign=callsign, kw=kw, **where)
        self.tx.append(t)
        self.count[f"{band} {src}"] += 1
        return t

    def licensed(self, src, band, khz, place="", region="", owner="", kw="", callsign=""):
        """A register's row that does not name the station."""
        self.plan.append(dict(band=band, khz=khz, src=src, owner=firm(owner), kw=kw, callsign=callsign, **{"region": "", **self.place(place, region)}))

    @staticmethod
    def _near(t, where):
        """0 another place, 1 maybe the same (one is unknown), 2 the same"""
        if t.get("lat") and where.get("lat"):
            d = distance_km(*(float(x) for x in (t["lat"], t["lon"], where["lat"], where["lon"])))
            return 2 if d < 5 else 1 if d < 40 else 0
        if t.get("region") and where.get("region"):
            return 1 if set(t["region"].split()) & set(where["region"].split()) else 0
        return 2 if t.get("site") and norm(t["site"]) == norm(where.get("site", "")) else 1

    # ---- other sources ----

    def confirm(self, new=True):
        """Radio-Browser (names by its visitors) and the stations' own pages (tools/importers/world2_sites.py). [new]: also stations no list has,
        when their own page names the frequency that Radio-Browser's name holds."""
        path = os.path.join(CACHE, "sites", self.cc + ".json")
        pages = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        own = self.cc + "-station-pages"
        for r in rb_all()[self.cc]:
            page = pages.get(r["home"]) or {}
            said = {(b, k) for b, k, _ in page.get("freqs", [])}
            titles = " ".join(page.get(k, "") for k in ("title", "site_name", "og_title", "app"))
            named = freqs(r["name"])
            host = norm(re.sub(r"^https?://(www\.)?|/.*", "", r["home"]))
            its = bool(words(r["name"])) and (any(w in host for w in words(r["name"]) if len(w) > 2) or len(words(r["name"]) & words(titles)) * 2 >= len(words(r["name"])))
            hit = False
            its_place = self._where(r, page)
            for t in self.tx:
                s = self.st[t["key"]]
                if not similar(s["name"], r["name"]) or t["src"] != own and its_place.get("place") and self._near(t, its_place | self.place(its_place["place"], its_place.get("region", ""))) == 0:
                    continue                                    # the same name in another town confirms nothing
                k = (t["band"], t["khz"])
                if k in named or k in said and its and ok(r["home"]):
                    hit = True
                    if t["conf"] == 1:
                        t["conf"], t["src2"] = 2, "radio-browser"
                        self.count["confirmed by radio-browser"] += k in named
                    if k in said and its and ok(r["home"]):
                        if t["conf"] < 3:
                            t.update(conf=3, src=own)
                            self.count["confirmed by own page"] += 1
                        s["conf"] = 3 if s["conf"] < 3 else s["conf"]
                        s.setdefault("page", r["home"])
            if hit or not new:
                continue
            place = self._where(r, page)
            for band, khz in named:
                own_page = (band, khz) in said and its and len(named) <= 2 and ok(r["home"])      # ok: its terms were read and do not forbid it
                fits = not own_page and len(named) == 1 and self.plan and self._fits(band, khz, place)
                if own_page or fits:
                    name = re.sub(r"(?i)\s*[-–|,(]*\s*\b(8[7-9]|9\d|10[0-8])[.,]\d+\s*(mhz|fm)?\b\)?|\b\d{3,4}\s*(khz|am)\b", " ", r["name"])
                    name = re.sub(r"\s+", " ", re.sub(r"\(\s*\)|\s+[-–|_]\s*$|^\s*[-–|_]\s+", " ", name)).strip(" -–|_,.()")
                    if len(words(name)) == 0 or len(name) < 3 or re.search(r"https?:|[<>{}\\]|\d{6}", name):
                        continue
                    t = self.add(own, 3, name, band, khz, **place) if own_page else self.add("radio-browser", 1, name, band, khz, **place)
                    if t and own_page:
                        self.st[t["key"]].setdefault("page", r["home"])
                        self.count["only from own page"] += 1

    def _fits(self, band, khz, place):
        rows = [t for t in self.plan if t["band"] == band and t["khz"] == khz]
        return any(t["region"] == place["region"] for t in rows) if place.get("region") else len({t["region"] for t in rows}) == 1

    def _where(self, r, page):
        if r["lat"] is not None and r["lon"] is not None:
            near = min(((distance_km(r["lat"], r["lon"], t[2], t[3]), t) for t in towns(self.cc)), default=(999, None), key=lambda x: x[0])
            if near[0] < 40:
                return {"place": near[1][0], "region": self.at(near[1][2], near[1][3])}
        text = r["name"] + " " + " ".join(page.get(k, "") for k in ("title", "og_title", "description"))
        for t in towns(self.cc)[:120]:
            if len(t[0]) > 3 and re.search(r"(?<!\w)" + re.escape(t[0]) + r"(?!\w)", text):
                return {"place": t[0], "region": self.at(t[2], t[3])}
        return {"region": r["region"]} if r["region"] in self.regions else {}

    # ---- writing ----

    def save(self, notes, basis, level="major", am_basis="", am_level="", as_of=SEEN, dab_level="none"):
        own = self.cc + "-station-pages"
        used = {t["key"] for t in self.tx}
        c = Country(self.cc, own, SEEN, own=self.mine)
        first = {}
        for t in sorted(self.tx, key=lambda t: t["khz"]):
            first.setdefault(t["key"], f"{t['band']}{t['khz']}")
        best = collections.defaultdict(list)
        for t in self.tx:
            best[t["key"]].append((t["conf"], t["src"]))
        facts, ids = [], {}
        for key, s in sorted(self.st.items()):
            if key not in used:
                continue
            conf = max(b[0] for b in best[key])
            src = s["src"] if s["conf"] == conf or s["conf"] == 3 and s["src"] != own else max(best[key])[1]
            ids[key] = c.station(key, s["name"], s["lang"], latin=s["name_latin"], first=first[key], owner=s["owner"], genre=s["genre"], website=s["website"], languages=s["languages"], aka=s["aka"], conf=str(conf), src=src)
            if s.get("page") and not s["website"]:
                facts.append(dict(station=ids[key], website=s["page"], conf="3", src=own, seen=SEEN))
        for t in self.tx:
            kw = {"kw_day" if t["band"] == "am" else "erp_kw": t["kw"]}
            c.add(t["band"], ids[t["key"]], freq_khz=str(t["khz"]), region=t.get("region", ""), site=t.get("site", ""), site_kind=t.get("site_kind", ""), lat=t.get("lat", ""), lon=t.get("lon", ""),
                  callsign=t["callsign"], conf=str(t["conf"]), src=t["src"], **kw)
        for band in ("fm", "am"):                    # the unique columns of the schema, the surer row stays
            seen = {}
            for r in sorted(c.rows[band], key=lambda r: -int(r["conf"])):
                seen.setdefault((r["station"], r["freq_khz"], r.get("callsign", ""), r.get("region", ""), r.get("site", ""), r.get("lat", ""), r.get("lon", "")), r)
            c.rows[band] = list(seen.values())
        good = {b: sum(t["conf"] > 1 for t in self.tx if t["band"] == b) for b in ("fm", "am")}
        country = dict(self.base, notes=notes, dab_level=dab_level)
        for b, lv, ba in (("fm", level, basis), ("am", am_level or level, am_basis or basis)):
            total = sum(t["band"] == b for t in self.tx)
            if lv != "complete" and good[b] * 2 < total:           # most rows are one encyclopedia's word: no conclusion from an absence
                lv = "national" if self.national else "none"
            lv = {"partial": "national" if self.national else "none"}.get(lv, lv) if good[b] else "none"
            country[b + "_level"] = lv
            if lv != "none":
                country[b + "_as_of"], country[b + "_basis"] = as_of, ba
        c.save(forget=bool(os.environ.get("FORGET")), **country)          # FORGET=1: a source of last time may not be used any more
        real = {}                                       # the ids are only known now: by name and transmitters
        rows = {b: collections.defaultdict(set) for b in ("fm", "am")}
        for b in rows:
            for r in db.read(self.cc, b):
                rows[b][r["station"]].add(r["freq_khz"])
        for r in db.read(self.cc, "stations"):
            for b in rows:
                for k in rows[b][r["id"]]:
                    real[r["name"], b, k] = r["id"]
        name_of = {i: self.st[k]["name"] for k, i in ids.items()}
        air = collections.defaultdict(list)
        for t in self.tx:
            air[ids[t["key"]]].append((t["band"], str(t["khz"])))
        for f in facts:
            i = f["station"]
            f["station"] = next((real[k] for k in ((unicodedata.normalize("NFC", name_of[i].strip()), *a) for a in air[i]) if k in real), "")
        others = [r for r in db.read(self.cc, "facts") if r["src"] != own]
        db.write(self.cc, "facts", others + [f for f in facts if f["station"]])
        if own in {t["src"] for t in self.tx} | {f["src"] for f in facts}:
            source(own, title="Frequencies on the stations' own sites", publisher="The stations themselves (address in facts.csv)", url="https://backups.radio-browser.info/", kind="broadcaster",
                   licence="none-stated", attribution="The stations themselves (address in facts.csv)", terms="Single facts: the frequency that the station's own page names. The addresses are Radio-Browser's (public domain). Each site's terms were read (data/_tables/world2_terms.csv), one that forbids reuse is not used", fetched=SEEN, obtained="program")
        print("  ", dict(self.count), "in the pack:", good, "| places unknown:", [f"{k} {v}" for k, v in self.towns_missing.most_common(14)])


def page(i, title, publisher, url, kind="regulator", licence="none-stated", terms="No licence stated. Names, places and frequencies as facts; no persons, addresses or telephone numbers taken.", fetched=SEEN):
    source(i, title=title, publisher=publisher, url=url, kind=kind, licence=licence, attribution=publisher, terms=terms, fetched=fetched, obtained="program")


def wikipedia(i, title, url):
    source(i, title=title, publisher="Wikipedia contributors", url=url, kind="open-data", licence="CC-BY-SA-4.0", attribution="Wikipedia contributors",
           terms="Text CC BY-SA 4.0; only single facts. conf 2 or 3 where another source has the same name with the same frequency.", fetched=SEEN, obtained="program")
