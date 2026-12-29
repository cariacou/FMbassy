#!/usr/bin/env python3
"""Writes the list of the pack's tables into docs/CONTRACT.md, from the build's own definition: python tools/contract.py"""
import os
import re
import sqlite3

import build
import stationdb as db

PATH = os.path.join(db.REPO, "docs", "CONTRACT.md")
BETWEEN = re.compile(r"(<!-- tables: python tools/contract\.py -->\n).*?(<!-- /tables -->)", re.S)


def tables():
    con = sqlite3.connect(":memory:")
    con.executescript(build.DDL + build.INDEXES)
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') ORDER BY rowid")]
    if set(names) != set(build.TABLES):
        raise SystemExit(f"build.TABLES does not describe {set(names) ^ set(build.TABLES)}")
    lines = ["| Table | Columns | |", "|---|---|---|"]
    for n in names:
        rows = con.execute(f"PRAGMA table_info({n})").fetchall()
        lines.append(f"| `{n}` | {', '.join('**' + r[1] + '**' if r[5] else r[1] for r in rows)} | {build.TABLES[n]} |")
    con.close()
    return "\n".join(lines) + "\n"


def updated(text):
    return BETWEEN.sub(lambda m: m[1] + tables() + m[2], text)


if __name__ == "__main__":
    with open(PATH, encoding="utf-8", newline="") as f:
        text = f.read()
    with open(PATH, "w", encoding="utf-8", newline="") as f:
        f.write(updated(text))
