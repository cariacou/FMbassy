#!/usr/bin/env python3
"""Keeps the data current. Without anything: what is due, and what each job needs.

    python tools/refresh.py [job ...]            the list (--all: also what is not due)
    python tools/refresh.py --run [job ...]      fetches and imports what is due and needs nobody (how = program)
    python tools/refresh.py --import job ...     imports a job whose files a person has saved already

data/_tables/refresh.csv has one line per job. `how`: program (fixed address, the tool fetches it), find (a new address with every state), hand (the host refuses
or excludes programs: a person saves the file in a browser), pages (many pages to read). A job is due when the oldest `fetched` of its sources is `days` old.

A job runs only on a clean data/<cc>. It is undone when a download looks wrong, an importer fails, more than LOSS of a country's transmitters would be
closed, or the check finds an error. Nothing is committed: look at `git diff`, then sh tools/prepush.sh."""
import argparse
import collections
import datetime
import fnmatch
import io
import os
import re
import subprocess
import sys
import time
import zipfile

import polite
import stationdb as db

CACHE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache")
HOW = {"program": "runs by itself", "find": "find the new file", "hand": "by browser", "pages": "pages to read"}
LOSS = 0.05
MAX_BYTES = 200_000_000


def jobs():
    return db.table("refresh")


def sources_of(job, every):
    return [i for i in every if any(fnmatch.fnmatchcase(i, p) for p in job["sources"].split())]


def problems(rows, every):
    out = [f"{r['job']}: how {r['how']!r}" for r in rows if r["how"] not in HOW]
    out += [f"{r['job']}: days {r['days']!r}" for r in rows if not r["days"].isdigit()]
    out += [f"{r['job']}: no source {p}" for r in rows for p in r["sources"].split() if not fnmatch.filter(every, p)]
    out += [f"{r['job']}: no importer {c.split()[0]}" for r in rows for c in commands(r) if not os.path.exists(os.path.join(db.REPO, "tools", "importers", c.split()[0]))]
    out += [f"{r['job']}: runs by itself, but has no address or importer" for r in rows if r["how"] == "program" and not (downloads(r) and r["run"])]
    return out


def without_job(rows, every):
    covered = {i for r in rows for i in sources_of(r, every)}
    return [i for i in every if i not in covered and every[i].get("kind") != "contribution"]


def commands(job):
    return [c.strip() for c in job["run"].split("&&") if c.strip()]


def downloads(job):
    """[(address, path in the cache; a path ending in / : the zip is unpacked there)]"""
    return [tuple(part.split()) for part in job["files"].split("|")] if job["how"] == "program" else []


def due(job, every, today):
    dates = [every[i]["fetched"] for i in sources_of(job, every)]
    oldest = min(dates) if dates else "0000-00-00"
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", oldest) or oldest == "0000-00-00":
        return "never", 0
    left = (datetime.date.fromisoformat(oldest) + datetime.timedelta(days=int(job["days"])) - today).days
    return oldest, left


class Refused(Exception):
    pass


def allowed(url, open_file=False):
    """"" or why not. [open_file]: a regulator's data file under an open licence may be fetched as that one file although robots.txt keeps crawlers
    off (docs/CONTRACT.md); never from a host that refuses us or stands in data/_tables/no_program.csv."""
    why = polite.why_not(url)
    return "" if open_file and why.startswith("robots.txt excludes") else why


def read(url):
    data = polite.read(url, MAX_BYTES + 1, 120)
    if len(data) > MAX_BYTES:
        raise Refused("too big")
    return data


def looks_wrong(data, path, old):
    """Why this download cannot be the file, or None."""
    kind = os.path.splitext(path)[1].lower()
    start = data[:400].lstrip(b"\xef\xbb\xbf \r\n\t").lower()
    if kind in (".csv", ".json", ".pdf", ".xlsx") and (start.startswith(b"<!doctype") or start.startswith(b"<html")):
        return "a web page instead of the file"
    if kind == ".pdf" and not data.startswith(b"%PDF") or (kind == ".xlsx" or path.endswith("/")) and not data.startswith(b"PK"):
        return "not a " + (kind or "zip") + " file"
    if old and len(data) < old / 2:
        return f"{len(data)} bytes, the last one had {old}"
    return None


def fetch(job, get=read, why_not=allowed, cache=None):
    """Loads all files of the job, then puts them into the cache. -> did anything change?"""
    new = []
    for url, path in downloads(job):
        why = why_not(url)
        if why:
            raise Refused(f"{url}: {why}")
        target = os.path.join(cache or CACHE, *path.split("/"))
        old = os.path.getsize(target) if os.path.isfile(target) else 0
        data = get(url)
        wrong = looks_wrong(data, path, old)
        if wrong:
            raise Refused(f"{url}: {wrong}")
        new.append((target, data, path.endswith("/")))
        time.sleep(1 if get is read else 0)
    changed = False
    for target, data, packed in new:
        os.makedirs(target if packed else os.path.dirname(target), exist_ok=True)
        parts = {os.path.join(target, os.path.basename(n)): zipfile.ZipFile(io.BytesIO(data)).read(n)
                 for n in zipfile.ZipFile(io.BytesIO(data)).namelist() if os.path.basename(n)} if packed else {target: data}
        for file, content in parts.items():
            if os.path.exists(file):
                with open(file, "rb") as f:
                    if f.read() == content:
                        os.utime(file)
                        continue
            changed = True
            with open(file, "wb") as f:
                f.write(content)
    return changed


def git(*args):
    return subprocess.run(["git", "-C", db.REPO, *args], capture_output=True, text=True, encoding="utf-8")


def alive(cc):
    return sum(1 for kind in db.BEARERS for r in db.read(cc, kind) if not r["until"])


def on_air(cc):
    """id -> (its name, its transmitters) of the stations on the air"""
    places = {}
    for kind in db.BEARERS:
        for r in db.read(cc, kind):
            if not r["until"]:
                places.setdefault(r["station"], set()).add((kind,) + db.place_of(r))
    return {s["id"]: (s["name"], places[s["id"]]) for s in db.read(cc, "stations") if s["id"] in places}


def turned(before, after):
    """Ids that have another name and none of their transmitters any more: the importer may have given an id to a different station."""
    return [(i, before[i][0], after[i][0]) for i in sorted(before.keys() & after.keys())
            if not db.alike(before[i][0], after[i][0]) and not before[i][1] & after[i][1]]


def mark(ids, today):
    """`fetched` of the sources."""
    for i in ids:
        path = os.path.join(db.REPO, "data", "_sources", i + ".yaml")
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(re.sub(r"(?m)^fetched: [0-9-]+", "fetched: " + today, text))


def run(job, every, today, fetched):
    """-> what happened, in a line; the data is as before when it starts with FAILED."""
    countries, ids = job["countries"].split(), sources_of(job, every)
    paths = [f"data/{cc}" for cc in countries] + [f"data/_sources/{i}.yaml" for i in ids]
    if git("status", "--porcelain", "--", *paths).stdout.strip():
        return "SKIPPED: data or sources have changes that are not committed"
    if not fetched:
        try:
            own = [every[i] for i in ids]
            free = all(s["kind"] == "regulator" and db.licence_group(s) in db.OPEN_LICENCES for s in own)
            if not fetch(job, why_not=lambda url: allowed(url, free)):
                mark(ids, today)
                return "nothing new"
        except (Refused, OSError, zipfile.BadZipFile) as e:
            return f"FAILED: {e}"
    before, stations = {cc: alive(cc) for cc in countries}, {cc: on_air(cc) for cc in countries}

    def undo(why):
        git("checkout", "--", *paths)
        git("clean", "-fdq", "--", *[f"data/{cc}" for cc in countries])
        return "FAILED, undone: " + why
    for command in commands(job):
        name, *args = command.replace("{cache}", CACHE.replace("\\", "/")).split()
        done = subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "importers", name), *args], cwd=db.REPO, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if done.returncode:
            return undo(f"{name}: {(done.stderr.strip() or 'no message').splitlines()[-1][:200]}")
    after = {cc: alive(cc) for cc in countries}
    for cc in countries:
        if after[cc] < before[cc] * (1 - LOSS):
            return undo(f"{cc} would go from {before[cc]} to {after[cc]} transmitters. Look at the new file, then run the importer by hand")
    check = subprocess.run([sys.executable, os.path.join(db.REPO, "tools", "check.py"), "--quiet", *countries], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if check.returncode:
        return undo("tools/check.py: " + (check.stdout.strip().splitlines() or ["error"])[0][:200])
    mark(ids, today)
    other = [f"LOOK {i}: was {a}, is {b}, all its transmitters are others: the same station?" for cc in countries for i, a, b in turned(stations[cc], on_air(cc))]
    return "\n              ".join(["done: " + ", ".join(f"{cc} {before[cc]} -> {after[cc]} transmitters" for cc in countries)] + other)


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("job", nargs="*")
    a.add_argument("--all", action="store_true", help="also what is not due")
    a.add_argument("--run", action="store_true", help="fetch and import the due jobs that need nobody; a named job also when not due")
    a.add_argument("--import", dest="saved", action="store_true", help="import the named jobs from the files in the cache")
    args = a.parse_args()
    today, every, rows = datetime.date.today(), db.sources(), jobs()
    wrong = problems(rows, every)
    if wrong:
        raise SystemExit("\n".join(wrong))
    unknown = set(args.job) - {r["job"] for r in rows}
    if unknown or args.saved and not args.job:
        a.error("no job " + " ".join(sorted(unknown)) if unknown else "--import needs the names of the jobs")
    failed, rows = False, sorted(rows, key=lambda r: due(r, every, today)[1])
    if not args.job and not args.all and due(rows[0], every, today)[1] > 0:
        print(f"Nothing is due. Next: {rows[0]['job']} in {due(rows[0], every, today)[1]} days. The whole list: --all")
    for job in rows:
        oldest, left = due(job, every, today)
        if args.job and job["job"] not in args.job or not args.job and left > 0 and not args.all:
            continue
        print(f"{job['job']:12} {oldest}  {f'due since {-left} days' if left < 0 else 'due today' if not left else f'in {left} days':18} {HOW[job['how']]}"
              + (f"  {job['files']}" if job["files"] and job["how"] != "program" else "") + (f"\n{'':14}{job['note']}" if job["note"] and not args.run else ""))
        if args.saved and job["run"] or args.run and job["how"] == "program":
            result = run(job, every, today.isoformat(), args.saved)
            failed |= result.startswith(("FAILED", "SKIPPED"))
            print(f"{'':14}{result}", flush=True)
    sys.exit(failed)


if __name__ == "__main__":
    main()
