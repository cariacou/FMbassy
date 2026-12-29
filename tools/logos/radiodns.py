"""The broadcasters' own RadioDNS service information: found by a station's code in DNS, so the code itself is the match."""
import concurrent.futures as futures
import re
import xml.etree.ElementTree as ET

import net
import store
import text

# Broadcasters' hosts seen before; the look-ups by code add to them.
HOSTS = ("debr.radiodns.ard.de dewdr.radiodns.ard.de deswr.radiodns.ard.de dendr.radiodns.ard.de dehr.radiodns.ard.de demdr.radiodns.ard.de "
         "derbb.radiodns.ard.de derb.radiodns.ard.de desr.radiodns.ard.de antenne.de ffh.de planetradio.de nrjfrance.nrjaudio.fm "
         "radiovis.radio-screen.com eurodabitalia.it fluidstream.org npo.radiodns.metadata.radio "
         "talpa_network_radio.radiodns.metadata.radio qmusic.radiodns.metadata.radio "
         "business_nieuws_holding_b_v.radiodns.metadata.radio playsr.com rdns.khz.se rr.pt").split()


def fm_names(s):
    for pi, ecc, khz in s["fm"]:
        if pi and ecc and khz and khz >= 87500:
            yield "%05d.%s.%s%s.fm.radiodns.org" % (khz // 10, pi.lower(), pi[0].lower(), ecc.lower())


def dab_names(s):
    for sid, ecc, eid in s["dab"]:
        if sid and ecc and eid:
            yield "0.%s.%s.%s%s.dab.radiodns.org" % (sid.lower(), eid.lower(), sid[0].lower(), ecc.lower())


def hosts_of(cc, stations):
    """station id -> the hosts DNS names for its codes (at most six of its frequencies are asked)."""
    asked = [(s["id"], n) for s in stations for n in (list(fm_names(s))[:6] + list(dab_names(s))[:4])]

    def ask(x):
        a = store.one("SELECT hosts FROM dns WHERE name=?", x[1])
        if a:
            return x[0], a[0].split()
        got = net.dns(x[1], net.CNAME)
        if got is not None:
            store.put("dns", x[1], " ".join(got), store.today())
        return x[0], got or []
    out = {}
    with futures.ThreadPoolExecutor(10) as pool:
        for ident, got in pool.map(ask, asked):
            for h in got:
                if h not in out.setdefault(ident, []):
                    out[ident].append(h)
    return {k: v for k, v in out.items() if v}


def parse(data):
    """The services of an SI file: names, bearers, logos (url, width, height), home pages."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return []
    tag = lambda e: e.tag.split("}")[-1] if isinstance(e.tag, str) else ""
    out = []
    for e in root.iter():
        if tag(e) != "service":
            continue
        s = dict(names=[], bearers=[], logos=[], links=[])
        for c in e:
            t = tag(c)
            if t in ("shortName", "mediumName", "longName") and (c.text or "").strip():
                s["names"].append(c.text.strip())
            elif t == "bearer" and c.get("id"):
                s["bearers"].append(c.get("id").lower())
            elif t == "link" and (c.get("uri") or c.get("url") or "").startswith("http"):
                s["links"].append(c.get("uri") or c.get("url"))
            elif t in ("mediaDescription", "multimedia"):
                for m in c.iter():
                    if tag(m) == "multimedia" and (m.get("url") or "").startswith("http") and "logo" in (m.get("type") or "logo"):
                        w, h = (int(m.get(k)) if (m.get(k) or "").isdigit() else 0 for k in ("width", "height"))
                        if "colour_square" in (m.get("type") or ""):
                            w = h = 32
                        if "colour_rectangle" in (m.get("type") or ""):
                            w, h = 112, 32
                        s["logos"].append([m.get("url"), w, h])
        if s["bearers"] or s["names"]:
            out.append(s)
    terms = root.get("terms")
    for s in out:
        s["terms"] = terms
    return out


def services(host):
    """The services [host] publishes (None: it publishes none)."""
    def ask():
        for name in ("_radiospi._tcp.", "_radioepg._tcp."):
            for _pr, port, target in (net.dns(name + host, net.SRV) or [])[:2]:
                base = "%s://%s/radiodns/" % (("https" if port == 443 else "http"), target if port in (80, 443) else "%s:%d" % (target, port))
                for p in ("spi/3.1/SI.xml", "epg/XSI.xml"):
                    a = net.get(base + p, limit=60_000_000, timeout=60)
                    if a.status == 200:
                        got = parse(a.data)
                        if got:
                            return dict(url=base + p, services=got)
        return dict(url=None, services=[])
    return store.listed("si/" + re.sub(r"[^\w.-]", "_", host), ask)


def best_logos(service):
    """The largest logos first, square before wide."""
    seen, out = set(), []
    for u, w, h in sorted(service["logos"], key=lambda x: (-min(x[1], x[2], 600), -x[1])):
        if u not in seen and (not w or max(w, h) >= 128):
            seen.add(u)
            out.append(u)
    return out[:3]


class Index:
    """Every service of every host, by bearer."""

    def __init__(self, hosts):
        self.by, self.files = {}, {}
        hosts = sorted(set(hosts))
        with futures.ThreadPoolExecutor(16) as pool:
            for h, got in zip(hosts, pool.map(self._safe, hosts)):
                self.files[h] = got["url"]
                for s in got["services"]:
                    s["host"], s["file"] = h, got["url"]
                    keys = set(s["bearers"])
                    for b in s["bearers"]:  # and without frequency or ensemble, for a station that lists none
                        p = re.split(r"[:.]", b)
                        if len(p) >= 4 and p[0] in ("fm", "dab"):
                            keys.add("any-%s:%s.%s" % (p[0], p[1], p[2] if p[0] == "fm" else p[3]))
                    for b in keys:
                        self.by.setdefault(b, []).append(s)

    @staticmethod
    def _safe(h):
        try:
            return services(h)
        except Exception as e:
            print("  si", h, type(e).__name__, e, flush=True)
            return dict(url=None, services=[])

    def of(self, station, hosts):
        """The services that carry one of the station's codes in a file of [hosts] (DNS), or in a known broadcaster's file
        when the names agree too."""
        out = []
        keys = []
        for pi, ecc, khz in station["fm"]:
            if pi and ecc:
                g = (pi[0] + ecc + "." + pi).lower()
                keys += ["fm:%s.%05d" % (g, khz // 10)] if khz else []
                keys += ["fm:%s.*" % g, "any-fm:" + g]
        for sid, ecc, eid in station["dab"]:
            if sid and ecc:
                keys += ["dab:%s%s.%s.%s.0" % (sid[0].lower(), ecc.lower(), eid.lower(), sid.lower()), "any-dab:%s%s.%s" % (sid[0].lower(), ecc.lower(), sid.lower())]
        import stations
        for k in keys:
            for s in self.by.get(k, []):
                if s in out:
                    continue
                named = any(text.agree(a, b) for a in s["names"] for b in stations.spoken(station))
                calls = {c for n in s["names"] for c in text.CALL.findall(n.upper())}
                if station["calls"]:
                    if calls and not calls & set(station["calls"]) and station["country"] != "MX":
                        continue
                    named = named or s["host"] in hosts and k.startswith("fm:")
                if named:
                    out.append(s)
        return out
