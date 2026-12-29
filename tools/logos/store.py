"""What was fetched, kept in <cache>/work: lists as JSON files, pictures and pages in one SQLite file, masters by hash."""
import csv
import datetime
import gzip
import json
import os
import sqlite3
import threading

import net
import quiet  # noqa: F401  every tool that opens the store calculates at idle priority

_lock = threading.RLock()
_db = None


def path(*parts):
    p = os.path.join(net.CACHE, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def today():
    return datetime.date.today().isoformat()


def listed(name, make):
    """A list read once: <cache>/work/<name>.json.gz."""
    f = path("work", name + ".json.gz")
    if os.path.exists(f):
        with gzip.open(f, "rt", encoding="utf-8") as a:
            return json.load(a)
    v = make()
    with gzip.open(f + ".part", "wt", encoding="utf-8") as a:
        json.dump(v, a, ensure_ascii=False)
    os.replace(f + ".part", f)
    return v


def db():
    global _db
    if _db is None:
        _db = sqlite3.connect(path("work", "cache.sqlite"), check_same_thread=False, timeout=60)
        _db.executescript("""
            PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS picture(url TEXT PRIMARY KEY, status INT, why TEXT, hash TEXT, side INT, etag TEXT,
                modified TEXT, fetched TEXT, checked TEXT);
            CREATE TABLE IF NOT EXISTS master(hash TEXT PRIMARY KEY, ext TEXT, width INT, height INT, bytes INT, phash TEXT, bg TEXT,
                plate TEXT, tile INT, fault TEXT, flat REAL, packed INT);
            CREATE TABLE IF NOT EXISTS original(url TEXT PRIMARY KEY, hash TEXT, file TEXT, exact INT, why TEXT, fetched TEXT);
            CREATE TABLE IF NOT EXISTS larger(url TEXT PRIMARY KEY, bigger TEXT);
            CREATE TABLE IF NOT EXISTS page(url TEXT PRIMARY KEY, status INT, final TEXT, facts TEXT, fetched TEXT);
            CREATE TABLE IF NOT EXISTS doubt(hash TEXT PRIMARY KEY, kinds TEXT);
            CREATE TABLE IF NOT EXISTS dns(name TEXT PRIMARY KEY, hosts TEXT, fetched TEXT);""")
    return _db


def one(sql, *args):
    with _lock:
        return db().execute(sql, args).fetchone()


def rows(sql, *args):
    with _lock:
        return db().execute(sql, args).fetchall()


def put(table, *values):
    with _lock:
        db().execute("INSERT OR REPLACE INTO %s VALUES(%s)" % (table, ",".join("?" * len(values))), values)
        db().commit()


def put_packed(h, size):
    with _lock:
        db().execute("UPDATE master SET packed=? WHERE hash=?", (size, h))
        db().commit()


net.answers = lambda host: one("SELECT count(*) FROM picture WHERE status=200 AND url LIKE ?", "http%://" + host + "/%")[0]
_held = None


def held(*urls):
    """The site whose terms forbid the use of its own logo and which one of the addresses belongs to, else "": <cache>/held_sites.csv, read by a person."""
    global _held
    if _held is None:
        f = path("held_sites.csv")
        _held = set()
        if os.path.exists(f):
            with open(f, encoding="utf-8", newline="") as a:
                _held = {r["site"] for r in csv.DictReader(a)}
    for u in filter(None, urls):
        parts = net.host_of(u).split(".")
        for i in range(len(parts) - 1):
            if ".".join(parts[i:]) in _held:
                return ".".join(parts[i:])
    return ""
