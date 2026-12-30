"""May a program read this address? The one answer for every tool here that fetches something.

No, when the host is in data/_tables/no_program.csv, or when its robots.txt excludes our own name or any program (*). Rules for other programs by their names,
the crawlers of AI companies among them, are not about this database. We always ask as what we are, AGENT.
A robots.txt that answers 4xx does not exist (RFC 9309); a server error or no answer is a no. A host that refuses the pages themselves goes into the table."""
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

import stationdb as db

AGENT = "FMbassy/0.1"
NAMES = ("fmbassy", "*")
_closed, _robots = None, {}


def host_of(url):
    return (urllib.parse.urlsplit(url).hostname or "").lower()


def closed(url):
    """The host, or a domain above it, refuses programs (data/_tables/no_program.csv) or its terms forbid reading it (closed_hosts.csv)."""
    global _closed
    if _closed is None:
        _closed = {r["host"] for name in ("no_program", "closed_hosts") for r in db.table(name)}
    parts = host_of(url).split(".")
    return any(".".join(parts[i:]) in _closed for i in range(len(parts)))


def rules(text):
    r = urllib.robotparser.RobotFileParser()
    r.parse([] if "<html" in text[:1000].lower() else text.lstrip("﻿").splitlines())
    return r


def excluded(parsed, url):
    """The names this robots.txt keeps off the address."""
    return [n for n in NAMES if not parsed.can_fetch(n, url)]


def read(url, limit=3_000_000, timeout=60):
    ask = urllib.request.Request(urllib.parse.quote(url, safe=":/?&=%+,;@~#()"), headers={"User-Agent": AGENT})
    with urllib.request.urlopen(ask, timeout=timeout) as answer:
        return answer.read(limit)


def why_not(url, get=read, wait=1):
    """Why no program may read the address; "" when one may."""
    if closed(url):
        return "data/_tables/no_program.csv has the host: only a person may save this page"
    part = urllib.parse.urlsplit(url)
    root = part.scheme + "://" + part.netloc
    if root not in _robots:
        try:
            _robots[root] = rules(get(root + "/robots.txt").decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            _robots[root] = rules("") if 400 <= e.code < 500 else f"robots.txt answers {e.code}"
        except OSError as e:
            _robots[root] = f"robots.txt cannot be read: {e}"[:120]
        time.sleep(wait)
    if isinstance(_robots[root], str):
        return _robots[root]
    names = excluded(_robots[root], url)
    return "robots.txt excludes " + ", ".join(names[:4]) + (" and others" if len(names) > 4 else "") if names else ""
