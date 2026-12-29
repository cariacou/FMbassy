#!/usr/bin/env python3
"""data/_tables/blocked.csv -> docs/BLOCKED.md: the sources we may not or cannot use, why, and what would change that.  python tools/blocked.py"""
import collections
import os
import re

import stationdb as db

PAGE = os.path.join(db.REPO, "docs", "BLOCKED.md")
STATUS = {"forbidden": "The terms forbid it", "rights-reserved": "All rights reserved, or consent needed", "no-terms": "No terms of reuse found",
          "asked": "Asked, no answer yet", "removed": "Removed on request", "refuses-programs": "The site refuses programs or did not answer", "quality": "Not good enough"}
NEEDED = ("id", "title", "publisher", "address", "holds", "status", "terms", "terms_address", "checked", "instead", "unblock")
HOLDS = {"names", "FM", "AM", "DAB", "PI", "logos"}


def problems(rows):
    out = [f"{r['id']}: {k} is empty" for r in rows for k in NEEDED if not r[k]]
    out += [f"{r['id']}: status {r['status']!r}" for r in rows if r["status"] not in STATUS]
    out += [f"{r['id']}: holds {r['holds']!r}" for r in rows if set(r["holds"].split()) - HOLDS]
    out += [f"{r['id']}: countries {r['countries']!r}" for r in rows if not re.fullmatch(r"([A-Z]{2}( [A-Z]{2})*)?", r["countries"])]
    out += [f"{r['id']}: checked {r['checked']!r}" for r in rows if not re.fullmatch(r"\d{4}-\d\d-\d\d", r["checked"])]
    out += [f"{r['id']}: stations is a number" for r in rows if not (r["stations"] + "0").isdigit()]
    out += [f"{r['id']}: replaced_by {i} is no source of ours" for r in rows for i in r["replaced_by"].split() if i not in db.sources(db.REPO)]
    out += [f"{i}: twice" for i, n in collections.Counter(r["id"] for r in rows).items() if n > 1]
    return out


def country_lines(rows):
    """country code -> what is known but not usable there, in one line."""
    out = collections.defaultdict(list)
    for r in rows:
        for cc in r["countries"].split():
            out[cc].append(f"{r['id']} ({r['holds'].replace(' ', ', ')})" + (f": still missing here: {r['missing']}" if r["missing"] else ""))
    return dict(sorted(out.items()))


def page(rows):
    lines = ["# Sources we do not use, and why", "",
             "Made by `python tools/blocked.py` from `data/_tables/blocked.csv`; edit the table, not this page.", "",
             "Each of these was looked at. The page is here so that the next person need not look again, and sees what would change it.",
             "It names the sources only. Their rows are not here and must not be added, not even marked as unusable.",
             "Every source we do use is a file in `data/_sources/`. The same fact may come from another source that is independent of the blocked one: not a copy",
             "or mirror of it. `replaced_by` names the sources that did, `missing` what nobody else has given yet.", "", "## By country", "", "| Country | Known, not usable |", "|---|---|"]
    lines += [f"| {cc} | {'<br>'.join(v)} |" for cc, v in country_lines(rows).items()]
    for status, title in STATUS.items():
        some = [r for r in rows if r["status"] == status]
        if not some:
            continue
        lines += ["", f"## {title}"]
        for r in some:
            lines += ["", f"### {r['id']}", "", f"{r['title']}. {r['publisher']}, <{r['address']}>", "",
                      f"- Holds: {r['holds'].replace(' ', ', ')}" + (f"; about {r['stations']} stations" if r["stations"] else "")
                      + (f"; {r['countries']}" if r["countries"] else "; many countries"),
                      f"- Terms: {r['terms']}" + (f" (<{r['terms_address']}>)" if r["terms_address"] != r["address"] else ""),
                      f"- Checked: {r['checked']}", f"- Used instead: {r['instead']}" + (f" ({', '.join(r['replaced_by'].split())})" if r["replaced_by"] else ""),
                      *([f"- Still missing here: {r['missing']}"] if r["missing"] else []), f"- What would change it: {r['unblock']}"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    table = db.table("blocked")
    wrong = problems(table)
    if wrong:
        raise SystemExit("\n".join(wrong))
    with open(PAGE, "w", encoding="utf-8", newline="\n") as f:
        f.write(page(table))
    print(len(table), "sources,", PAGE)
