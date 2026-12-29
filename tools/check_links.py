#!/usr/bin/env python3
"""The monthly check of links.csv and of the stations' websites.

    python tools/check_links.py [cc ...] --state <file outside git> [--limit N] [--websites] [--again] [--dry-run]

Asks each address once (conditional: If-None-Match / If-Modified-Since from the state file), at most one request a second per
site, several sites at a time, robots.txt respected. When an address was asked and how often it failed stays in the state file; links.csv only
gets `dead`, at the third failure in a row: the row stays, the pack leaves it out until it answers again. Websites (stations.csv, facts.csv) are only reported.
A failure is: no such host, no answer, 404, 410 or a 5xx. 401, 403 and 429 mean the site is there and does not want tools.
A second run in the same month counts nothing twice: addresses asked less than 20 days ago are left out."""
import argparse
import collections
import concurrent.futures
import datetime
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

import stationdb as db

AGENT = "FMbassy/0.1"
IDS = ("wikidata", "radio_browser")  # ids in other databases, not addresses
FRESH_DAYS = 20


def ask(url, state, timeout=20):
    """-> True (it answers), False (it does not), None (not to be judged)"""
    headers = {"User-Agent": AGENT, "Range": "bytes=0-0"}
    known = state.get(url, {})
    if known.get("etag"):
        headers["If-None-Match"] = known["etag"]
    if known.get("modified"):
        headers["If-Modified-Since"] = known["modified"]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
            state[url] = {**{k: v for k, v in known.items() if k in ("checked", "fails")},
                          **{k: v for k, v in (("etag", r.headers.get("ETag")), ("modified", r.headers.get("Last-Modified"))) if v}}
            return True
    except urllib.error.HTTPError as e:
        if e.code in (304, 416):
            return True
        return False if e.code in (404, 410) or e.code >= 500 else None
    except (OSError, ValueError):  # URLError, time-outs and refused connections are OSErrors
        return False


def check_site(site, urls, state):
    """All addresses of one site, one after the other, a second apart."""
    out = {}
    robots = urllib.robotparser.RobotFileParser()
    try:
        with urllib.request.urlopen(urllib.request.Request(site + "/robots.txt", headers={"User-Agent": AGENT}), timeout=20) as r:
            robots.parse(r.read(500_000).decode("utf-8", "replace").splitlines())
    except (OSError, ValueError):
        robots.allow_all = True  # there is none, or the addresses themselves will tell
    for url in urls:
        time.sleep(1)
        out[url] = ask(url, state) if robots.can_fetch(AGENT, url) else None
    return out


def judge(known, answer, today):
    """Writes one answer into what the state file knows of the address. -> the date it counts as dead since, "" when it lives, None: not to be judged"""
    if answer is None:
        return None
    known["checked"] = today
    known["fails"] = 0 if answer else known.get("fails", 0) + 1
    return today if known["fails"] >= 3 else ""


def online():
    try:
        socket.create_connection(("example.org", 443), 10).close()
        return True
    except OSError:
        return False


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("country", nargs="*")
    a.add_argument("--state", required=True, help="JSON with each address's ETag and date; keep it outside git")
    a.add_argument("--limit", type=int, default=0, help="at most so many addresses, those asked longest ago first")
    a.add_argument("--websites", action="store_true", help="also the stations' websites (reported, not marked)")
    a.add_argument("--again", action="store_true", help="also those asked in the last %d days" % FRESH_DAYS)
    a.add_argument("--dry-run", action="store_true", help="ask and report, write nothing")
    args = a.parse_args()
    if not online():
        raise SystemExit("no network: nothing judged")
    ccs = [c.lower() for c in args.country] or db.countries()
    state = {}
    if os.path.exists(args.state):
        with open(args.state, encoding="utf-8") as f:
            state = json.load(f)
    today = datetime.date.today()
    old = "9999" if args.again else (today - datetime.timedelta(days=FRESH_DAYS)).isoformat()
    links = {cc: db.read(cc, "links") for cc in ccs}
    urls = list(dict.fromkeys(u for _, u in sorted((state.get(r["url"], {}).get("checked", ""), r["url"]) for rows in links.values() for r in rows
                                                   if r["kind"] not in IDS and state.get(r["url"], {}).get("checked", "") <= old)))
    sites_of = collections.defaultdict(list)
    if args.websites:
        for cc in ccs:
            closed = {s["id"] for s in db.read(cc, "stations") if s["until"]}
            for i, url in [(s["id"], s["website"]) for s in db.read(cc, "stations")] + [(r["station"], r["website"]) for r in db.read(cc, "facts") if r["conf"] > "1"]:
                if url and i not in closed:
                    sites_of[url].append(i)
        urls = list(dict.fromkeys(urls + list(sites_of)))
    if args.limit:
        urls = urls[:args.limit]
    by_site = collections.defaultdict(list)
    for u in urls:
        p = urllib.parse.urlsplit(u)
        by_site[f"{p.scheme}://{p.netloc}"].append(u)
    answers = {}
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        for found in pool.map(lambda kv: check_site(kv[0], kv[1], state), by_site.items()):
            answers.update(found)
    failed = sum(v is False for v in answers.values())
    if failed > max(20, 0.5 * len(answers)):
        raise SystemExit("more than half failed: that is this network, not the sites; nothing written")
    dead, linked = 0, {r["url"] for rows in links.values() for r in rows}
    since = {u: judge(state.setdefault(u, {}), v, today.isoformat()) for u, v in answers.items() if u in linked}
    for cc, rows in links.items():
        if any(r["url"] in answers for r in rows):
            for r in rows:
                if since.get(r["url"]) is not None:
                    r["dead"] = since[r["url"]] and (r["dead"] or since[r["url"]])
                    dead += bool(r["dead"])
            if not args.dry_run:
                db.write(cc, "links", rows)
    if not args.dry_run:
        with open(args.state, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=0, sort_keys=True)
    for u, v in sorted(answers.items()):
        if not v and u not in sites_of:
            print(("does not answer: " if v is False else "not judged: ") + u)
    for u, ids in sites_of.items():
        if answers.get(u) is False:
            print(f"website does not answer: {u} ({', '.join(ids)})")
    print(f"{len(answers)} addresses: {sum(v is True for v in answers.values())} answer, {failed} do not, "
          f"{sum(v is None for v in answers.values())} not judged; {dead} links marked dead")


if __name__ == "__main__":
    main()
