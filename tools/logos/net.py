"""The network for the logo tools: public addresses only, robots.txt, one request a second per site, size limits.

Everything downloaded is untrusted: nothing here runs, imports or unpacks it.
"""
import collections
import ipaddress
import os
import random
import socket
import struct
import sys
import threading
import time
import urllib.parse

import requests
import urllib3

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import polite  # noqa: E402
import stationdb as db  # noqa: E402

urllib3.disable_warnings()
AGENT = "FMbassy/0.1"
# Wikimedia's hosts ask for a contact in the name (wikitech.wikimedia.org, Robot policy). commons.py sets the project's own address, kept outside the
# repository; no other host is ever told it, and without it nothing asks Wikimedia.
CONTACT = ""
NEED_CONTACT = ("wikimedia.org", "wikipedia.org", "wikidata.org")
CACHE = os.environ.get("FMBASSY_LOGO_CACHE", os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "logos"))
REFUSED = os.path.join(CACHE, "refused_hosts.csv")  # host or address, status, date: a site that answered 401, 403 or 429 is not asked again, by any run
# Picture servers of site builders and hosters, shared by many separate sites. A 401 or 403 there speaks of one customer's file, so it closes that address
# only; a 429 is the server's own word and closes all of it, and so do refusals of more than 5% of its answers. Every other host closes at once.
SHARED = ("static.wixstatic.com", "images.squarespace-cdn.com", "img1.wsimg.com", "irp.cdn-website.com", "cdn.prod.website-files.com", "i.postimg.cc",
          "i.imgur.com", "media-cdn.socastsrm.com", "media.socastsrm.com", "mmo.aiircdn.com", "mm.aiircdn.com")
answers = None  # store.py: how many pictures a host gave
GAP = 1.05  # seconds between two requests to one site
# Hosts of one operator count as one site.
SAME_SITE = ("wikimedia.org", "wikipedia.org", "githubusercontent.com")


class Site:
    def __init__(self):
        self.lock, self.last, self.robots, self.fails, self.until, self.warned = threading.Lock(), 0.0, None, 0, 0.0, False


_sites = collections.defaultdict(Site)
_guard = threading.Lock()
_local = threading.local()


def host_of(url):
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def site_of(host):
    for s in SAME_SITE:
        if host == s or host.endswith("." + s):
            return s
    return host.removeprefix("www.")


_no, _no_read = {}, 0.0


def refused(url):
    """The status with which the site of [url] (or that one address of a shared server) turned this program away once, or None."""
    global _no, _no_read
    try:
        t = os.path.getmtime(REFUSED)
    except OSError:
        t = 0
    if t and t != _no_read:  # another process may have added one
        with open(REFUSED, encoding="utf-8") as f:
            _no = {p[0]: p[1] for p in (x.strip().rsplit(",", 2) for x in f) if len(p) == 3}
        _no_read = t
    return _no.get(site_of(host_of(url))) or _no.get(url) or ("no program" if polite.closed(url) else None)  # data/_tables/no_program.csv too


def turn_away(url, status):
    """No second try: the site, or the one address of a shared server, is closed from now on."""
    if refused(url):
        return
    host = site_of(host_of(url))
    one = host in SHARED and status != 429
    with _guard:
        for what in (url if one else host, host):
            _no[what] = str(status)
            os.makedirs(CACHE, exist_ok=True)
            with open(REFUSED, "a", encoding="utf-8", newline="") as f:
                f.write("%s,%d,%s\n" % (what, status, time.strftime("%Y-%m-%d")))
            no = sum(host_of(u) == host for u in _no if "/" in u)
            if not one or no <= 0.05 * (no + (answers(host) if answers else 0)):
                break


def wikimedia(host):
    return any(host == h or host.endswith("." + h) for h in NEED_CONTACT)


def no_contact(host):
    return not CONTACT and wikimedia(host)


def gap(host):
    return 2.1 if wikimedia(host) else GAP


def public(host):
    """True when every address of [host] is a public one (a list may name an address of this network)."""
    try:
        found = {a[4][0] for a in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        return None
    return bool(found) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found)


class Answer:
    """status: the HTTP status; 0 nobody answered; -1 refused by us (robots.txt, private address, too large)."""

    def __init__(self, status, data=b"", headers=None, url="", why=""):
        self.status, self.data, self.headers, self.url, self.why = status, data, headers or {}, url, why

    def __repr__(self):
        return "Answer(%s, %d bytes, %s %s)" % (self.status, len(self.data), self.url, self.why)


def _session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers.clear()
        _local.s.headers.update({"User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "gzip, deflate"})
    return _local.s


def _once(url, limit, timeout, headers, body=True):
    began = time.monotonic()
    _session().cookies.clear()
    if wikimedia(host_of(url)):
        headers = dict(headers or {}, **{"User-Agent": "%s (%s)" % (AGENT, CONTACT)})
    with _session().get(url, headers=headers, timeout=(8, timeout), stream=True, allow_redirects=False) as r:
        if 300 <= r.status_code < 400 and r.headers.get("Location"):
            return Answer(r.status_code, b"", dict(r.headers), urllib.parse.urljoin(url, r.headers["Location"]))
        if not body:
            return Answer(r.status_code, b"", {k.lower(): v for k, v in r.headers.items()}, url)
        body = bytearray()
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) > limit:
                return Answer(-1, url=url, why="too large")
            if time.monotonic() - began > timeout * 4:
                return Answer(0, url=url, why="too slow")
        return Answer(r.status_code, bytes(body), {k.lower(): v for k, v in r.headers.items()}, url)


def _robots(site, host, scheme):
    """robots.txt of the host, read once; asked under the site's lock."""
    if site.robots is None:
        site.robots = {}
    if host not in site.robots:
        p = "robots.txt gives no answer"
        try:
            url = "%s://%s/robots.txt" % (scheme, host)
            for _ in range(4):
                a = _once(url, 500_000, 10, None)
                if not 300 <= a.status < 400 or not public(host_of(a.url)):
                    break
                url = a.url
            if a.status == 429:
                turn_away(url, 429)
                p = "refused before"
            elif a.status == 200:
                p = polite.rules(a.data.decode("utf-8", "replace"))
            else:
                p = polite.rules("") if 400 <= a.status < 500 else "robots.txt answers %d" % a.status  # RFC 9309: a 4xx is no robots.txt
        except Exception:
            pass
        site.robots[host] = p
        time.sleep(gap(host))
    return site.robots[host]


def refusal(url):
    """Why this program may not read the address, "" when it may: the shared list, or the rules of robots.txt for its name and for "*"."""
    host = host_of(url)
    if polite.closed(url):
        return "no program"
    if no_contact(host):
        return "needs a contact"
    if refused(url):
        return "refused before"
    if not public(host):
        return "no such host"
    site = _sites[site_of(host)]
    with site.lock:
        return _refusal(site, host, url)


def _refusal(site, host, url):
    p = _robots(site, host, urllib.parse.urlsplit(url).scheme)
    return p if isinstance(p, str) else "robots.txt" if polite.excluded(p, url) else ""


def get(url, limit=5_000_000, timeout=15, etag=None, modified=None, hops=5, probe=False):
    """GET [url]; follows redirects itself, each checked like the first address and against its robots.txt. probe: asks for one byte and reads none, only whether it answers."""
    headers = {"Range": "bytes=0-0"} if probe else {}
    if etag:
        headers["If-None-Match"] = etag
    if modified:
        headers["If-Modified-Since"] = modified
    for _ in range(hops + 1):
        try:
            parts = urllib.parse.urlsplit(url)
            host = (parts.hostname or "").lower()
            port = parts.port
        except ValueError:
            return Answer(-1, url=url, why="address")
        if parts.scheme not in ("http", "https") or not host or port not in (None, 80, 443, 8080, 8443, 8000):
            return Answer(-1, url=url, why="address")
        if no_contact(host):
            return Answer(0, url=url, why="needs a contact")
        if refused(url):
            return Answer(-1, url=url, why="refused before")
        if polite.closed(url):
            return Answer(-1, url=url, why="robots.txt")
        ok = public(host)
        if not ok:
            return Answer(0 if ok is None else -1, url=url, why="no such host" if ok is None else "private address")
        with _guard:
            site = _sites[site_of(host)]
        with site.lock:
            if refused(url):
                return Answer(-1, url=url, why="refused before")
            if site.fails >= 4:
                return Answer(0, url=url, why="site down")
            if site.until > time.monotonic():  # it said when to come back
                time.sleep(site.until - time.monotonic())
            no = _refusal(site, host, url)
            if no:
                return Answer(0 if no.endswith("no answer") else -1, url=url, why=no if no.endswith("no answer") else "robots.txt")
            for attempt in range(3):
                time.sleep(max(0.0, site.last + gap(host) - time.monotonic()))
                try:
                    a = _once(url, limit, timeout, headers, not probe)
                    site.fails = 0
                except Exception as e:
                    a = Answer(0, url=url, why=type(e).__name__)
                    site.fails += 1
                finally:
                    site.last = time.monotonic()
                if a.status == 429 and wikimedia(host) and not site.warned:  # its rules: wait as told; the second one of a run is the end
                    site.warned = True
                    wait = a.headers.get("retry-after", "")
                    wait = int(wait) if wait.isdigit() else 600
                    print("  %s: too many requests, waiting %ds" % (host, wait), flush=True)
                    if wait <= 7200:
                        time.sleep(wait + 1)
                        continue
                if a.status in (401, 403, 429):
                    turn_away(url, a.status)
                    break
                if a.status == 503 and attempt < 2:
                    wait = a.headers.get("retry-after", "")
                    wait = int(wait) if wait.isdigit() else 30
                    if wait > 900:
                        site.until = time.monotonic() + 900
                        break
                    time.sleep(wait + 1)
                    continue
                break
        if 300 <= a.status < 400 and a.status != 304 and a.url != url:
            url = a.url
            continue
        return a
    return Answer(-1, url=url, why="redirects")


def download(url, f):
    """A published data file of any size, to disk; goes on where a broken connection stopped."""
    host = host_of(url)
    if refusal(url):
        raise RuntimeError("not allowed: " + url)
    have = 0
    for _ in range(20):
        time.sleep(GAP)
        try:
            with _session().get(url, headers={"Range": "bytes=%d-" % have, "Accept-Encoding": "identity"}, stream=True, timeout=(10, 60)) as r:
                if r.status_code in (401, 403, 429):
                    turn_away(url, r.status_code)
                if r.status_code not in (200, 206):
                    raise RuntimeError("%s: %d" % (url, r.status_code))
                have = have if r.status_code == 206 else 0
                total = have + int(r.headers["Content-Length"])
                with open(f, "ab" if have else "wb") as a:
                    for chunk in r.iter_content(1 << 20):
                        a.write(chunk)
                        have += len(chunk)
            if have >= total:
                return
        except requests.RequestException:
            have = os.path.getsize(f) if os.path.exists(f) else 0
    raise RuntimeError("cut off: " + url)


# ---- DNS: CNAME and SRV, which Python's own look-up lacks ----

RESOLVERS = ("1.1.1.1", "8.8.8.8", "9.9.9.9", "1.0.0.1", "8.8.4.4")
CNAME, SRV = 5, 33


def _name(packet, at):
    parts, jumped, end = [], 0, at
    while True:
        n = packet[at]
        if n == 0:
            return ".".join(parts), end if jumped else at + 1
        if n & 0xC0:
            if jumped > 20:
                raise ValueError("loop")
            if not jumped:
                end = at + 2
            at = (n & 0x3F) << 8 | packet[at + 1]
            jumped += 1
            continue
        parts.append(packet[at + 1:at + 1 + n].decode("ascii", "replace"))
        at += n + 1


def dns(name, kind):
    """The answers of [kind]: names (CNAME) or (priority, port, host) (SRV); None when no resolver answered."""
    ident = random.randrange(65536)
    q = struct.pack(">HHHHHH", ident, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\0" + struct.pack(">HH", kind, 1)
    for server in random.sample(RESOLVERS, 4):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(4)
            try:
                s.sendto(q, (server, 53))
                p, _ = s.recvfrom(4096)
                got, flags, qd, an = struct.unpack(">HHHH", p[:8])
                if got != ident or flags & 15 not in (0, 3):
                    continue
                at, out = 12, []
                for _ in range(qd):
                    at = _name(p, at)[1] + 4
                for _ in range(an):
                    at = _name(p, at)[1]
                    t, _c, _ttl, n = struct.unpack(">HHIH", p[at:at + 10])
                    at += 10
                    if t == kind == CNAME:
                        out.append(_name(p, at)[0].lower())
                    elif t == kind == SRV:
                        pr, _w, port = struct.unpack(">HHH", p[at:at + 6])
                        out.append((pr, port, _name(p, at + 6)[0].lower()))
                    at += n
                return sorted(out) if kind == SRV else out
            except (OSError, ValueError, IndexError, struct.error):
                continue
    return None
