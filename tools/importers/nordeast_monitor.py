"""The open receivers of digitalbroadcasting.org (Vrhnika, Koper): decoded RDS of the FM band and the services of every DAB block, with their ids."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import rows, source  # noqa: E402
from nordeast_pages import file_of, get, plain  # noqa: E402

ROOT = "https://digitalbroadcasting.org/monitoring/"


def monitor_source(seen):
    return source("ne-dab-fm-monitor", "Monitoring of FM (RDS) and DAB at Vrhnika and Koper", "DigitalBroadcasting.org", ROOT + "vrhnika", "observation", seen,
                  terms="Open page of an automatic receiver, no licence stated and no restriction on use; ids read as facts and only for our countries, names written by us")


def fm(place):
    """[(kHz, PS, PI, date)] of one receiver."""
    page = ROOT + ("vrhnika/fm" if place == "vrhnika" else place)
    get(page)
    out = []
    table = rows(file_of(page))
    for i, r in enumerate(table):
        if len(r) > 5 and re.fullmatch(r"\d+\.\d", r[0]) and re.fullmatch(r"[0-9A-F]{4}", r[2]):
            date = re.search(r"\d{4}-\d\d-\d\d", " ".join(r[9:]) + " " + " ".join(table[i + 1] if i + 1 < len(table) else []))
            out.append((round(float(r[0]) * 1000), r[1], r[2], date[0] if date else "2026-12-28"))
    return out


def dab(place, block):
    """(EId, date, [(label, SId)]) of one block."""
    text = plain(ROOT + place + "/" + block.lower())
    m = re.search(r"(\d{4}-\d\d-\d\d) \d\d:\d\d EID ([0-9A-F]{4})", text)
    found = re.findall(r"(?:Sampling|kHz|kbit/s) \d+ (\S(?:(?!kbit/s).)*?) ([0-9A-F]{4}) \d+ [EU]EP", text[m.end():])
    return m[2], m[1], found
