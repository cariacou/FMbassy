#!/usr/bin/env python3
"""The monthly check of links.csv and of the stations' websites.

    python tools/check_links.py [cc ...] --state <file outside git> [--limit N] [--websites] [--again] [--dry-run]

Asks each address once (conditional: If-None-Match / If-Modified-Since from the state file) through logos/net.py: at most one request a second per
registered domain, at most 16 domains at a time, robots.txt respected. A site that answers 401, 403 or 429 goes into the list of refused hosts that all
tools share and is not asked again; a 429, or a second 401 or 403, ends the whole domain for this run. When an address was asked and how often it failed stays in the state file; links.csv only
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
import sys
import time
import urllib.parse

import stationdb as db

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), d) for d in ("logos", "importers")]
import net  # noqa: E402
from station_sites import domain  # noqa: E402

SITES_AT_ONCE = 16
IDS = ("wikidata", "radio_browser")  # ids in other databases, not addresses
FRESH_DAYS = 20


def connects(url):
    p = urllib.parse.urlsplit(url)
    try:
        socket.create_connection((p.hostname, p.port or (443 if p.scheme == "https" else 80)), 10).close()
        return True
    except OSError:
        return False


def ask(url, state, timeout=20):
    """-> (True: it answers, False: it does not, None: not to be judged; the HTTP status)"""
    known = state.get(url, {})
    a = net.get(url, timeout=timeout, etag=known.get("etag"), modified=known.get("modified"), probe=True)
    if 200 <= a.status < 300:
        state[url] = {**{k: v for k, v in known.items() if k in ("checked", "fails")},
                      **{k: v for k, v in (("etag", a.headers.get("etag")), ("modified", a.headers.get("last-modified"))) if v}}
    if 200 <= a.status < 300 or a.status in (304, 416):
        return True, a.status
    if a.status in (404, 410) or a.status >= 500:
        return False, a.status
    if a.status == 0 and a.why not in ("site down", "needs a contact"):  # those two were not asked
        return (None if a.why == "robots.txt gives no answer" and connects(a.url) else False), 0
    return None, a.status


def check_site(urls, state):
    """All addresses of one registered domain, one after the other, a second apart. After a 429, or the second 401 or 403, the rest of them is not asked."""
    out, refusals = dict.fromkeys(urls), 0
    for n, url in enumerate(urls):
        if net.refused(url):  # by any tool, in any run
            continue
        if n:
            time.sleep(net.GAP)  # net.py keeps hosts a second apart, this the subdomains too
        out[url], status = ask(url, state)
        refusals += status in (401, 403)
        if status == 429 or refusals > 1:
            break
    return out


def sites(urls):
    """-> registered domain: its addresses, http and https and every subdomain together"""
    by = collections.defaultdict(list)
    for u in urls:
        by[domain(u)].append(u)
    return by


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
    answers = {}
    with concurrent.futures.ThreadPoolExecutor(SITES_AT_ONCE) as pool:
        for found in pool.map(lambda v: check_site(v, state), sites(urls).values()):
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
