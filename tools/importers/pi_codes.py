"""RDS codes for rows that other programs wrote: only `pi`, `ecc` and `ps` of fm.csv are filled, each with its line in origins.csv; no station is made, no other cell changed.

    python tools/importers/pi_codes.py [--dry] [cc ...]        run it last, after any import of a country; a second run changes nothing

What it reads, from <cache>/picodes/:
  si/<host>.xml, .url  the broadcasters' own RadioDNS files, those without terms against it (confidence 3)
  dns.json, a_*.json   answers of the public name system: a broadcaster registered this code for this frequency (2); q_*.json: what was asked, and for which programme;
                       a_ctl.json: controls, codes at frequencies nobody has them on and the sisters of regional codes. Where these are answered too the rest proves little
  obs.jsonl            what open FM receivers had decoded off air: frequency, code, PS, alternative frequencies (2, or 1). Only when seen twice,
                       and at a transmitter of ours within reach whose name fits. Read passively, each receiver at most every 30 minutes; nothing its software matched is kept.
  au_nz_sheet.json     the listeners' open sheet for Australia and New Zealand (2)
  names.txt            <cc> <pi> <station id> [kHz]: whose code it is, where a person had to look because the PS is not the name
A code counts for a transmitter only when the frequency, the place and the name agree with a row we already have from the regulator or the broadcaster. A row's own code is never changed."""
import collections
import json
import math
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from euwest_lib import db, si, source  # noqa: E402

CACHE = os.environ.get("FMBASSY_CACHE", os.path.join(os.path.dirname(db.REPO), "fmbassy-cache"))
FOLDER = os.path.join(CACHE, "picodes")
HEARD = "world-fm-receivers"
SHEET = "au-nz-rds-sheet"
REACH = 150          # km from the receiver: farther than that a frequency and a name do not tell which transmitter it was
FILLER = re.compile(r"radio|rozglosnia|radijo|raadio|fm|[^a-z0-9]")


def plain(text):
    text = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("Ł", "L").replace("ø", "o").replace("Ø", "O").replace("ß", "ss")).lower()
    return "".join(c for c in text if c.isalnum())


def core(text):
    return FILLER.sub("", plain(text)) or plain(text)


def km(a, b):
    la, lo, lb, lp = map(math.radians, (*a, *b))
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def alike(sent, name, listed=False):
    """0 to 3: how well one PS is that name. 1 is an abbreviation only."""
    a, b, x, y = plain(sent), plain(name), core(sent), core(name)
    if len(a) < 2 or len(b) < 2:
        return 0
    if a == b or x == y and len(x) > 1:
        return 3
    if a.isdigit() or b.isdigit():
        return 0
    letters = [re.sub(r"\d", "", t) for t in (x, y)]     # "Hot106.7" and "Hot FM"
    if len(letters[0]) >= 3 and letters[0] == letters[1]:
        return 2
    if listed:                          # two written names, not a cut text: the longer one goes on where the shorter ends
        return 2 if min(len(x), len(y)) >= 3 and (x.startswith(y) or y.startswith(x)) else 0
    if len(y) >= 4 and y in a or len(x) >= 4 and not x.isdigit() and x in b or min(len(a), len(b)) >= 4 and (a in b or b in a):
        return 2
    if len(x) >= 5 and x[0] == y[:1] and not x.isdigit() and len(x) / len(y) >= .4:
        at = -1
        for c in x:
            at = y.find(c, at + 1)
            if at < 0:
                return 0
        return 1
    return 0


OPEN = []                       # codes the name system knows and no row of ours
TOLD = collections.Counter()   # how often a source agrees with a code we already have from another one


# Australia: the first digit is the state's (IEC 62106, table of countries); two states have stations of one brand on one frequency.
STATES = {"1": ("AU-ACT", "AU-NSW"), "2": ("AU-NSW", "AU-ACT"), "3": ("AU-VIC",), "4": ("AU-QLD",), "5": ("AU-SA",), "6": ("AU-WA",), "7": ("AU-TAS",), "8": ("AU-NT",)}


class Country:
    def __init__(self, cc):
        self.cc = cc
        self.fm = db.read(cc, "fm")
        self.stations = {r["id"]: r for r in db.read(cc, "stations")}
        self.names = collections.defaultdict(set)
        for i, r in self.stations.items():
            self.names[i] |= {r["name"], r["name_latin"]}
            if r["network"] in self.stations:
                self.names[i] |= {self.stations[r["network"]]["name"]}
        for r in db.read(cc, "names"):
            if not r["until"]:
                self.names[r["station"]].add(r["name"])
        for n in self.names.values():
            n.discard("")
        self.at = collections.defaultdict(list)
        for r in self.fm:
            if not r["until"] and r["freq_khz"] and not self.stations[r["station"]]["until"]:
                self.at[int(r["freq_khz"])].append(r)
        self.found = {}                 # id(row) -> (pi, conf, src, url, ps)
        self.clash = []
        self.torn = set()               # id(row) with two codes of the same worth: gets none

    def fits(self, station, texts, listed=False):
        """The best of the PS texts against the best of the names; texts that scroll also joined."""
        names = self.names[station]
        best = max((alike(t, n, listed) for t in texts for n in names), default=0)
        if best < 2 and len(texts) > 1 and not listed:
            joined = plain("".join(texts))
            if any(len(core(n)) >= 5 and core(n) in joined for n in names):
                best = 2
        return best

    def settle(self):
        """One licence at several masts has one code; two stations never get the same one on the same frequency."""
        licence, on = {}, collections.defaultdict(set)
        for r in self.fm:
            f = self.found.get(id(r))
            if f and f[0] and r["facility"]:
                licence.setdefault((r["station"], r["freq_khz"], r["facility"]), f)
        for r in self.fm:
            f = licence.get((r["station"], r["freq_khz"], r["facility"]))
            if f and not r["pi"] and not r["until"] and not self.found.get(id(r), ("",))[0]:
                self.found[id(r)] = f
        family = lambda i: self.stations[i]["network"] or i  # noqa: E731
        for r in self.fm:
            pi = r["pi"] or self.found.get(id(r), ("",))[0]
            if pi and not r["until"]:
                on[pi, r["freq_khz"]].add(family(r["station"]))
        for r in self.fm:
            f = self.found.get(id(r))
            if f and f[0] and len(on[f[0], r["freq_khz"]]) > 1:
                del self.found[id(r)]

    def give(self, row, pi, conf, src, url="", ps="", way="direct"):
        if row["pi"]:
            TOLD[src if src == HEARD else re.sub("^..-.*-", "", src), way, self.cc, "same" if row["pi"] == pi else "other"] += 1
            if row["pi"] != pi and src:
                self.clash.append((row["station"], self.stations[row["station"]]["name"], row["freq_khz"], row["site"], "has " + row["pi"], pi, src, ps))
            elif not row["ps"] and ps and row["pi"] == pi:
                self.found.setdefault(id(row), ("", conf, src, url, ps))
            return
        if self.cc == "au" and pi[0] != "9" and row["region"] and row["region"] not in STATES.get(pi[0], ()):
            return
        old = self.found.get(id(row))
        if old and old[0] and old[0] != pi and src == HEARD and conf == 2 and way == "direct":     # on the air wins for codes
            self.clash.append((row["station"], self.stations[row["station"]]["name"], row["freq_khz"], row["site"], "found " + old[0], "ON AIR " + pi, src, ps))
            self.torn.discard(id(row))
            self.found[id(row)] = (pi, conf, src, url, ps)
            return
        if old and old[0] and old[0] != pi and old[1] >= conf:
            if old[1] == conf or src == SHEET:       # what listeners received is not what the broadcaster's file says: none of the two
                self.torn.add(id(row))
            self.clash.append((row["station"], self.stations[row["station"]]["name"], row["freq_khz"], row["site"], "found " + old[0], pi, src, ps))
            return
        if not old or old[1] < conf or old[1] == conf and ps and not old[4]:
            self.found[id(row)] = (pi, conf, src, url, ps)


def place(r):
    return (float(r["lat"]), float(r["lon"])) if r["lat"] else None


def observations(path):
    """{(kHz, PI): {"at": {receiver: (lat, lon, country)}, "ps": [clean texts in order], "n": polls, "af": {kHz}, "ecc": …}}"""
    out = {}
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        pi = (o["pi"] or "").upper()
        if not re.fullmatch(r"[1-9A-F][0-9A-F]{3}", pi) or pi in ("FFFF", "1234", "1000") or o.get("rds") is False:
            continue
        g = out.setdefault((round(float(o["freq"]) * 1000), pi), {"at": {}, "ps": [], "n": 0, "af": collections.Counter(), "ecc": collections.Counter(), "one": collections.Counter()})
        try:
            g["at"][o["url"]] = (float(o["lat"]), float(o["lon"]), o["cc"])
        except (TypeError, ValueError):
            continue
        g["n"] += 1
        for f in set(o["af"] or ()):
            g["af"][f // 1000 if f > 1_000_000 else f] += 1
        if o.get("ecc"):
            g["ecc"][f"{o['ecc']:02X}"] += 1
        text = (o["ps"] or "")
        if text.strip() and set((o.get("ps_errors") or "0").split(",")) == {"0"} and "�" not in text and "―" not in text:
            g["one"][text] += 1
            if text not in g["ps"]:
                g["ps"].append(text)
    return out


def hands():
    out = collections.defaultdict(list)
    path = os.path.join(FOLDER, "names.txt")
    for line in open(path, encoding="utf-8") if os.path.exists(path) else ():
        p = line.split("#")[0].split()
        if len(p) >= 3:
            out[p[0].lower(), p[1].upper()].append((p[2], int(p[3]) if len(p) > 3 else 0))
    return out


def heard(countries, nibbles, today):
    """The receivers' codes. Returns those that fit no row, for a person to look at."""
    left, known, direct, af = [], hands(), collections.defaultdict(lambda: collections.defaultdict(set)), collections.defaultdict(set)
    for (khz, pi), g in sorted(observations(os.path.join(FOLDER, "obs.jsonl")).items()):
        steady = next(iter(g["one"])).strip() if len(g["one"]) == 1 and (sum(g["one"].values()) >= 3 or len(g["at"]) > 1) else ""
        spots, hits, near = list(g["at"].values()), [], []
        for c in countries.values():
            if not any(n == pi[0] and (not g["ecc"] or e in g["ecc"]) for n, e in nibbles.get(c.cc, ())):
                continue
            hand = [s for s, f in known.get((c.cc, pi), ()) if f in (0, khz)]
            for r in c.at.get(khz, ()):
                p = place(r)
                d = min((km(p, s[:2]) for s in spots), default=9e9) if p else 9e9        # a row without a place proves nothing
                if d > REACH:
                    continue
                m = 4 if r["station"] in hand else c.fits(r["station"], g["ps"])
                near.append((round(d), c.cc, c.stations[r["station"]]["name"], r["station"], m, r["pi"]))
                if m >= 2 or m == 1 and d < 100:
                    hits.append((-m, d, c, r))
        hits.sort(key=lambda h: h[:2])
        if g["n"] < 2 and len(spots) < 2:          # seen once may be a wrong decoding
            left.append((khz, pi, g, near, "once"))
        elif hits:
            m, d, c, r = hits[0]
            rivals = [h for h in hits[1:] if h[3]["station"] != r["station"] and h[0] == m and h[1] < 2 * d + 20]
            net = lambda x, c=c: c.stations[x["station"]]["network"] or x["station"]
            if rivals and any(h[2] is not c or net(h[3]) != net(r) for h in rivals):
                left.append((khz, pi, g, near, "several"))
                continue
            conf = 2 if m < -1 else 1
            c.give(r, pi, conf, HEARD, ps=steady)
            direct[c.cc, r["station"]][pi].add(khz)
            af[c.cc, r["station"], pi] |= {f for f, n in g["af"].items() if n > 1}
        else:
            left.append((khz, pi, g, near, "no name"))
    # The other transmitters the station itself names. Networks with regional codes list all of theirs, so only where three frequencies had one and the same code.
    for (cc, station, pi), fs in af.items():
        if len(direct[cc, station]) == 1 and len(direct[cc, station][pi]) >= 3:
            for f in fs:
                for x in countries[cc].at.get(f, ()):
                    if x["station"] == station and id(x) not in countries[cc].found:
                        countries[cc].give(x, pi, 2, HEARD, way="af")
    return left


def files(countries, nibbles, today):
    folder = os.path.join(FOLDER, "si")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        if not name.endswith(".xml"):
            continue
        path, host = os.path.join(folder, name), name[:-4]
        if any(host == h["host"] or host.endswith("." + h["host"]) for t in ("closed_hosts", "no_program") for h in db.table(t)):
            continue
        try:
            services = si(path)
        except Exception as e:  # noqa: BLE001  a file its owner broke
            print("cannot read", name, str(e)[:80])
            continue
        url = open(path[:-4] + ".url", encoding="utf-8").read().strip()
        seen = __import__("datetime").date.fromtimestamp(os.path.getmtime(path)).isoformat()
        for s in services:
            titles = [t for t in (s["short"], s["medium"], s["long"]) if t]
            for code, pi, khz in s["fm"]:
                for c in countries.values():
                    if (code[0], code[1:]) not in nibbles.get(c.cc, ()) or pi[0] != code[0]:
                        continue
                    hand = [i for i, f in hands().get((c.cc, pi), ()) if f in (0, khz)]
                    rows = c.at.get(khz, ()) if khz else [r for f in c.at.values() for r in f]
                    fit = collections.defaultdict(list)
                    for r in rows:
                        m = 4 if r["station"] in hand else c.fits(r["station"], titles, True)
                        if m >= 2:
                            fit[m, r["station"]].append(r)
                    if not fit:
                        continue
                    top = max(m for m, _ in fit)
                    best = [k for k in fit if k[0] == top]
                    if len(best) > 1 and len({c.stations[i]["network"] or i for _, i in best}) > 1:
                        continue
                    src = f"{c.cc}-{re.sub('[^a-z0-9]', '', host.replace('.radiodns.metadata.radio', ''))}-radiodns"
                    for k in best:
                        for r in fit[k]:
                            c.give(r, pi, 3, src, url)
                            c.sources = getattr(c, "sources", {}) | {src: (host, url, seen)}


def sheet(countries, nibbles):
    """au_nz_sheet.json: the open sheet in which listeners of Australia and New Zealand write the codes they receive. A line counts where the frequency, the state and
    the call sign (New Zealand has none: the island and the name) are those of our row from the regulator or the broadcaster."""
    path = os.path.join(FOLDER, "au_nz_sheet.json")
    lines = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    south = {"NZ-TAS", "NZ-NSN", "NZ-MBH", "NZ-WTC", "NZ-CAN", "NZ-OTA", "NZ-STL"}
    for cc, name in (("au", "AUS"), ("nz", "NZL")):
        c, at = countries[cc], collections.defaultdict(list)
        for x in lines:
            if x["country"] == name and x["checked"] >= "2023" and x["pi"][0] in {n for n, _ in nibbles[cc]} and x["pi"] != "1234" and not re.search(r"not be currently|No RDS|Unintended|not aware", x["notes"]):
                at[x["khz"]].append(x)
        for khz, some in at.items():
            for r in c.at.get(khz, ()):
                if cc == "au":
                    fit = {x["pi"] for x in some if "AU-" + x["state"] == r["region"] and plain(x["call"]) == plain(r["callsign"]) and len(x["call"]) > 3}
                else:
                    fit = {x["pi"] for x in some if r["region"] and ("South" in x["state"]) == (r["region"] in south) and c.fits(r["station"], [x["name"]], True) >= 2}
                if len(fit) == 1 and r["conf"] != "1":
                    c.give(r, fit.pop(), 2, SHEET)


def questions():
    """{(cc's nibble+ecc, kHz, PI): (host, what the asker took the code for)} of every answer that is a yes; and per code the frequencies that were asked in vain."""
    yes, no, wide, sisters = {}, collections.defaultdict(set), set(), set()
    for name in sorted(os.listdir(FOLDER)):
        if name == "dns.json" or re.fullmatch(r"a_\w+\.json", name):
            lead = os.path.join(FOLDER, "dns_names.json" if name == "dns.json" else "q" + name[1:])
            lead = json.load(open(lead, encoding="utf-8")) if os.path.exists(lead) else {}
            for q, host in json.load(open(os.path.join(FOLDER, name), encoding="utf-8")).items():
                p = q.split(".")
                if host is None or host == "ERR" or p[3:4] not in ([], ["fm"]):
                    continue
                key = p[2].upper(), int(p[0]) * 10, p[1].upper()
                if lead.get(q, "").startswith("#"):      # a control: a yes here takes the worth from the others
                    if host and lead[q] == "#freq":
                        wide.add((key[0], key[2]))
                    elif host:
                        sisters.add((key[0], key[1], key[2][0] + key[2][2:]))
                elif host and name != "a_ctl.json":
                    yes[key] = host, lead.get(q, "") or yes.get(key, ("", ""))[1]
                elif not host:
                    no[key[0], key[2]].add(key[1])
    family = collections.Counter((g, last) for g, _, last in sisters)     # three times is no chance: then the host knows the family, not the region
    yes = {k: v for k, v in yes.items() if not (k[2][1] in "456789ABCDEF" and (
        (k[0], k[1], k[2][0] + k[2][2:]) in sisters or family[k[0], k[2][0] + k[2][2:]] >= 3))}
    return yes, no, wide


def names_in_dns(countries, nibbles):
    """The answers of the public name system. Whose code it is: names.txt, or the name the asker had for it and our own name for the row; without either, the one
    station that has all the frequencies the code was registered for."""
    yes, no, wide = questions()
    known, codes, aired = hands(), collections.defaultdict(dict), collections.defaultdict(list)
    for (_, pi), g in observations(os.path.join(FOLDER, "obs.jsonl")).items():
        aired[pi] += g["ps"]
    for (gcc, khz, pi), (host, lead) in yes.items():
        for c in countries.values():
            if (gcc[0], gcc[1:]) in nibbles.get(c.cc, ()):
                codes[c.cc, pi][khz] = host, lead
    for (cc, pi), at in sorted(codes.items()):
        c, src = countries[cc], cc + "-radiodns-names"
        hand, plainly = known.get((cc, pi), ()), []
        anywhere = any((pi[0] + e, pi) in wide for n, e in nibbles[cc] if n == pi[0])      # its host says yes to every frequency: only the code is sure
        for khz, (host, lead) in at.items():
            fit = [r for r in c.at.get(khz, ()) if any(r["station"] == i and f in (0, khz) for i, f in hand) or lead and c.fits(r["station"], [lead], True) >= 2]
            if fit and len({c.stations[r["station"]]["network"] or r["station"] for r in fit}) == 1:
                for r in fit:
                    if not (anywhere and {x["pi"] or c.found.get(id(x), ("",))[0] for x in c.fm if x["station"] == r["station"] and not x["until"]} - {"", pi}):
                        c.give(r, pi, 2, src)
            elif not fit and not lead and not anywhere:
                plainly.append(khz)
        if len(plainly) >= 3:
            shares = collections.Counter(s for khz in at for s in {r["station"] for r in c.at.get(khz, ())})
            (top, n), (_, m) = (shares.most_common(2) + [("", 0), ("", 0)])[:2]
            own = len({f for f, rs in c.at.items() for r in rs if r["station"] == top}) or 1
            if n >= 4 and n >= 2 * m + 1 and n >= .5 * len(at) and n >= .5 * own and (not aired[pi] or c.fits(top, aired[pi])):
                print("  by its frequencies", cc, pi, c.stations[top]["name"], n, "of", own, "next", m)
                for khz in at:
                    for r in c.at.get(khz, ()):
                        if r["station"] == top:
                            c.give(r, pi, 2, src)
        OPEN.extend((cc, pi, k, at[k][0], at[k][1], sorted({c.stations[r["station"]]["name"] for r in c.at.get(k, ())})) for k in at
                    if not any(r["pi"] == pi or c.found.get(id(r), ("",))[0] == pi for r in c.at.get(k, ())))


def spread(c):
    """A station with one and the same code at all its known transmitters gets a row without a frequency, which fits every one."""
    rows = collections.defaultdict(list)
    for r in c.fm:
        if not r["until"]:
            rows[r["station"]].append(r)
    out, users = [], collections.defaultdict(set)
    for r in c.fm:
        users[r["pi"] or c.found.get(id(r), ("",))[0]].add(r["station"])
    for s, rs in rows.items():
        coded = [(r["pi"] or c.found.get(id(r), ("",))[0], r) for r in rs]
        have = [x for x in coded if x[0]]
        if len(have) == len(coded) or len({p for p, _ in have}) != 1 or len(users[have[0][0]]) > 1 or any(not r["freq_khz"] and p for p, r in coded):
            continue
        pi, sure = have[0][0], [r for p, r in have if r["pi"] or c.found[id(r)][1] >= 2]
        need = 3 if pi[1] in "123" else 5
        if len({r["freq_khz"] for r in sure}) >= need:
            told = [c.found[id(r)] for r in sure if id(r) in c.found and c.found[id(r)][0]]
            if told:
                best = max(told, key=lambda t: t[1])
                out.append((s, pi, best))
    return out


def north_america(dry, today):
    """US, CA: only what the call sign does not give, or what a broadcaster registered: a first digit 1 (traffic data), Canada's calls, CBC's networks."""
    sys.path.insert(0, os.path.join(db.REPO, "tools"))
    import lookup
    special = {r["pi"]: r["callsign"] for r in db.table("rbds_special")}
    yes, _, _ = questions()
    at = collections.defaultdict(dict)
    for (gcc, khz, pi), (host, lead) in yes.items():
        if gcc.endswith(("A0", "A1")):
            at[khz][pi] = host
    cbc = {"B202": ("cbcradioone", "cbcradio1"), "B203": ("cbcmusic",), "B204": ("iciradiocanadapremiere", "radiocanadapremiere"), "B205": ("icimusique",)}
    for cc in ("us", "ca"):
        c, n, told = Country(cc), collections.Counter(), db.told(cc, "fm")
        for r in c.fm:
            if r["until"] or r["pi"] or not r["freq_khz"] or not r["callsign"]:
                continue
            here, call = at.get(int(r["freq_khz"]), {}), r["callsign"]
            if cc == "us":
                own = lookup.callsign_to_pi(call, special)
                pi = "1" + own[1:] if own and own[0] != "1" and own not in here else ""
            elif call.startswith("CB"):
                names = {plain(x) for x in c.names[r["station"]]}
                pi = next((p for p, words in cbc.items() if any(x.startswith(w) for x in names for w in words)), "")
            else:
                pi = lookup.canadian_to_pi(call) or ""
            if pi in here:
                n["rows"] += 1
                before = told(r)
                r["pi"], r["ecc"], r["seen"] = pi, "A1" if cc == "ca" else "A0", today
                r["origin"] = {**before, "pi": [(cc + "-radiodns-names", 2, today, "")]}
        print(cc, "rows with a code from the name records:", n["rows"])
        if n["rows"] and not dry:
            source(cc + "-radiodns-names", f"RadioDNS name records of stations in {cc.upper()}", "RadioDNS", "https://radiodns.org/", "observation", today,
                   terms="Only the public answers of the name system: a code and frequency that exist, asked for the code the call sign gives")
            db.write(cc, "fm", c.fm, db.region_part(cc) if "fm" in db.split_kinds(cc) else None)


def main():
    dry, args = "--dry" in sys.argv, [a for a in sys.argv[1:] if not a.startswith("-")]
    today = __import__("datetime").date.today().isoformat()
    nibbles = collections.defaultdict(set)
    for r in db.table("rds_countries"):
        nibbles[r["country"].lower()].add((r["nibble"], r["ecc"]))
    every = [c for c in db.countries() if c in nibbles and c not in ("us", "ca", "mx") and db.files(c, "fm")]
    countries = {c: Country(c) for c in every}
    blind = {}
    if "--blind" in sys.argv:           # how good is this? forget the codes we have, find them again, compare
        for c in countries.values():
            for r in c.fm:
                blind[id(r)], r["pi"] = r["pi"], ""
    files(countries, nibbles, today)
    names_in_dns(countries, nibbles)
    sheet(countries, nibbles)
    left = heard(countries, nibbles, today)
    for c in countries.values():
        for i in c.torn:
            c.found.pop(i, None)
        c.settle()
    if blind:
        for c in countries.values():
            told = collections.Counter()
            for r in c.fm:
                f = c.found.get(id(r))
                if f and f[0] and blind[id(r)]:
                    told[f[2] if f[2] == HEARD else "names" if f[2].endswith("names") else "files", "right" if f[0] == blind[id(r)] else "area" if f[0][0] + f[0][2:] == blind[id(r)][0] + blind[id(r)][2:] else "WRONG"] += 1
                    if f[0][0] + f[0][2:] != blind[id(r)][0] + blind[id(r)][2:]:
                        print("  ", c.cc, r["station"], c.stations[r["station"]]["name"], r["freq_khz"], r["site"], "is", blind[id(r)], "found", *f)
            if told:
                print(c.cc, dict(told))
        return
    json.dump([(k, p, dict(n=g["n"], ps=g["ps"][:6], at=[s for s in g["at"].values()], af=[f for f, n in g["af"].items() if n > 1][:25]), sorted(near)[:8], why) for k, p, g, near, why in left],
              open(os.path.join(FOLDER, "left.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for way in sorted({k[:2] for k in TOLD}):
        print("agrees", *way, {cc: (TOLD[*way, cc, "same"], TOLD[*way, cc, "other"]) for cc in sorted({k[2] for k in TOLD if k[:2] == way})})
    json.dump(OPEN, open(os.path.join(FOLDER, "open.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("country stations-before stations-after rows-before rows-after")
    if not args or {"us", "ca"} & set(args):
        north_america(dry, today)
    for cc in [a for a in args if a in countries] or every:
        c = countries[cc]
        was = {r["station"] for r in c.fm if r["pi"] and not r["until"]}
        added = {r["station"] for r in c.fm if c.found.get(id(r), ("",))[0]}
        for x in c.clash:
            print("  differs", cc, *x)
        if not c.found:
            continue
        wide = spread(c)
        print(cc, len(was), len(was | added), sum(bool(r["pi"]) for r in c.fm), sum(bool(r["pi"] or c.found.get(id(r), ("",))[0]) for r in c.fm), "wide", len(wide), flush=True)
        if dry:
            continue
        ecc = next(e for n, e in sorted(nibbles[cc]))
        told = db.told(cc, "fm")
        for r in c.fm:
            pi, conf, src, url, ps = c.found.get(id(r), ("",) * 5)
            if not src:
                continue
            before, tell = told(r), {}
            if pi and conf >= 1:
                r["pi"], r["ecc"] = pi, next((e for n, e in nibbles[cc] if n == pi[0]), ecc)
                tell["pi"] = [(src, conf, today, url)]
            if ps and not r["ps"]:
                r["ps"] = ps[:8]
                tell["ps"] = [(src, conf, today, url)]
            if tell:
                r["origin"], r["seen"] = {**before, **tell}, today
        # Two transmitters of one licence are one row for origins.csv: what the one sends, the other does.
        licence = {(r["station"], db.origin_key("fm", r)): r["ps"] for r in c.fm if r["facility"] and r["ps"] and not r["until"]}
        for r in c.fm:
            if r["facility"] and not r["ps"] and not r["until"]:
                r["ps"] = licence.get((r["station"], db.origin_key("fm", r)), "")
        for s, pi, (_, conf, src, url, _) in wide:
            c.fm.append({k: "" for k in c.fm[0] if k != "origin"} | dict(station=s, pi=pi, ecc=next((e for n, e in nibbles[cc] if n == pi[0]), ecc), conf=str(min(conf, 2) if src == HEARD else conf), src=src, seen=today))
        used = {f[2] for f in c.found.values()}
        for src, (host, url, seen) in getattr(c, "sources", {}).items():
            if src in used:
                source(src, f"RadioDNS service information of {host}", host, url, "broadcaster", seen, terms="The broadcaster's own open file, without terms of its own. Codes and frequencies read as facts; names written by us, no logo or description taken")
        if cc + "-radiodns-names" in used:
            source(cc + "-radiodns-names", f"RadioDNS name records of stations in {cc.upper()}", "RadioDNS", "https://radiodns.org/", "observation", today,
                   terms="Only the public answers of the name system: a code and frequency that exist; the station's name is our own row's")
        if SHEET in used:
            source(SHEET, "The Australian & New Zealand RDS List", "Contributors of the Media Spy forum", "https://docs.google.com/spreadsheets/d/1-NH_TcxzZSdOxk-mLy_cszuE2c0x8LlTXdvGi5iCLcA/edit",
                   "observation", "2026-12-29", terms="An open sheet anybody may add to; it states no licence and no terms against reuse, and names no other list as its origin (read 2026-12-29). "
                   "Only the PI, only where frequency, state and call sign are those of our own row; no text taken")
        if HEARD in used:
            source(HEARD, "RDS of FM stations as open receivers decoded it", "Operators of open FM receivers", "https://servers.fmdx.org/", "observation", today, attribution="Open FM receivers",
                   terms="Frequency, PI, PS and alternative frequencies as received off air, read from the receivers' public status without tuning them; no licence stated. What the receiver software adds from a transmitter list is not read")
        db.write(cc, "fm", c.fm, db.region_part(cc) if "fm" in db.split_kinds(cc) else None)


if __name__ == "__main__":
    main()
