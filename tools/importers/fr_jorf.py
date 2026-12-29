"""France: reads the extracts of the Journal officiel's open bulk file (DILA, Licence Ouverte 2.0; https://echanges.dila.gouv.fr/OPENDATA/JORF/).
  python tools/importers/fr_jorf.py extract <Freemium_jorf_global_...tar.gz>   keeps the articles about RDS codes and FM licences in the cache
Then codes() and licences() read those. No other part of the file is kept."""
import html
import json
import os
import re
import sys
import tarfile

from euwest_lib import cached

RDS, FM, ENDED = (cached("dl", f) for f in ("jorf_hits.jsonl", "jorf_fm.jsonl", "jorf_ended.jsonl"))
SRC = "fr-jorf-csa-arcom"
FRESH = "2021-01-01"  # a private licence runs five years and each renewal is published with its annex


def extract(path, skip=0):
    """One pass over the stream; nothing is kept in memory. [skip]: entries an earlier run has read already (it appends)."""
    is_rds = re.compile(rb"codes? RDS|code PI|codes? d.identification RDS|RDS PI|PI hexa|param.{1,2}tres RDS", re.I)
    is_fm = re.compile(rb"modulation de fr.{1,2}quence|T-DAB|DAB\+|radio num.{1,2}rique", re.I)
    is_end = re.compile(rb"abrog|caducit", re.I)
    n, mode = 0, "a" if skip else "w"
    with tarfile.open(path, "r|gz") as t, open(RDS, mode, encoding="utf-8") as a, open(FM, mode, encoding="utf-8") as b, open(ENDED, mode, encoding="utf-8") as c:
        while (m := t.next()) is not None:
            t.members = []  # tarfile keeps every entry otherwise: gigabytes for this archive
            if not (m.isfile() and m.name.endswith(".xml") and ("/article/" in m.name or "/texte/" in m.name)):
                continue
            n += 1
            if n % 200000 == 0:
                print(n, flush=True)
                a.flush(), b.flush()
            if n > skip:
                x = t.extractfile(m).read()
                out = a if is_rds.search(x) else b if is_fm.search(x) and re.search(rb"MHz|EID|SId", x) else None
                if out is None and is_end.search(x) and is_fm.search(x):
                    out = c
                if out:
                    out.write(json.dumps([m.name, x.decode("utf-8", "replace")], ensure_ascii=False) + "\n")
    print("done", n)


def articles(path):
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            name, x = json.loads(line)
        except ValueError:
            continue
        d = re.search(r'date_publi="(\d{4}-\d\d-\d\d)"', x) or re.search(r"<DATE_PUBLI>(\d{4}-\d\d-\d\d)", x)
        yield name, d[1] if d and d[1] < "2900" else "", x


def cell(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", x))).strip()


def codes():
    """{(name as printed, PI): (PS stem, territory, date)} after all additions, changes and withdrawals, in order of date."""
    now, log = {}, {"tables": 0, "withdrawn": 0}
    docs = sorted((d, n, x) for n, d, x in articles(RDS) if "/article/" in n and d and re.search(r"<t[dr]", x))
    for d, n, x in docs:
        body = x[x.find("<BLOC_TEXTUEL>"):]
        pos = 0
        for m in re.finditer(r"<table.*?</table>", body, re.S):
            before = cell(body[pos:m.start()])[-400:]
            pos = m.end()
            rows = [[cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", m[0], re.S)]
            if not any(re.search("CODE PI", c, re.I) for r in rows[:3] for c in r):
                continue
            log["tables"] += 1
            words = list(re.finditer(r"suppression|retrait|retir|abrog|supprim|ajout|modification|modifi", before, re.I))
            gone = bool(words) and bool(re.match("supp|retr|retir|abrog", words[-1][0], re.I))
            for r in rows:
                pi = next((i for i, c in enumerate(r) if re.fullmatch(r"F[0-9A-F]{3}", c.replace(" ", ""))), None)
                if pi is None or pi == 0 or not r[pi - 1]:
                    continue
                key = (r[pi - 1], r[pi].replace(" ", ""))
                if gone:
                    log["withdrawn"] += now.pop(key, None) is not None
                else:
                    now[key] = (r[pi + 1] if len(r) > pi + 1 else "", r[pi + 2] if len(r) > pi + 2 else "", d)
    return now, log


FIELD = re.compile(r"(Nom du service|Zone d.implantation de l..metteur|Zone g.ographique(?: mise (?:en|à l.) ?appel)?|Identification de l..metteur|Fr.quence|Adresse du site|Puissance apparente rayonn.e[^:]*) ?: ?(.*)", re.I)


NUMBER = re.compile(r"n[°os]* ?(\d{4}-(?:[A-Z]{2}-)?\d+)")
OVERSEAS = re.compile(r"-(?:RM|AG|PF|NC|WF|SPM)-")


def title(x):
    m = re.search(r"<TITRE_TXT[^>]*>([^<]*)", x)
    return html.unescape(m[1]) if m else ""


def ended():
    """{number of a decision: day} for the licences a later decision withdrew."""
    out = {}
    for path in (ENDED, FM):
        for n, d, x in articles(path):
            t = title(x)
            if "/article/" not in n or not re.search("abrog|caducit", t, re.I) or re.search("partiel", t, re.I):
                continue
            own = (NUMBER.search(t) or [0, ""])[1]
            for m in NUMBER.finditer(t):
                if m[1] != own:
                    out[m[1]] = d
    return out


def licences():
    """{(town, kHz): dict of n service, a site address, kw, d day, public, no decision, z town as printed}: the latest decision for
    a frequency at a place, without withdrawn ones and without the frequencies Radio France gave up in its rearrangements."""
    now, gone, moved = {}, ended(), []
    for n, d, x in articles(FM):
        if "/article/" not in n or not d:
            continue
        i, t = x.find("<BLOC_TEXTUEL>"), title(x)
        public = "Radio France" in x[:i]
        no = (NUMBER.search(t) or [0, ""])[1]
        if public and re.search("r.{1,2}am.{1,2}nag", x):
            moved += [(d, *r) for r in rearranged(x)]
        cur = {}
        for l in [cell(l) for l in re.split(r"<br ?/?>|</p>|</td>|<p>", x[i:])] + ["Nom du service : ."]:
            m = FIELD.match(l)
            if not m:
                continue
            f, v = m[1].lower(), m[2].strip().rstrip(".").strip()
            if f.startswith("nom"):
                put(now, cur, d, public, no)
                cur = {"n": v}
            elif f.startswith(("zone", "ident")):
                if "z" in cur:
                    put(now, cur, d, public, no)
                    cur = {"n": cur.get("n", "")}
                cur["z"] = v
            elif f.startswith("fr"):
                cur["f"] = v
            elif f.startswith("adr"):
                cur["a"] = v
            else:
                cur["p"] = v
    left = 0
    for d, town, prog, khz in moved:
        r = now.get((town, khz))
        if r and r["d"] < d and r["public"]:
            del now[(town, khz)]
            left += 1
    out = {k: r for k, r in now.items() if not (r["no"] in gone and gone[r["no"]] >= r["d"])}
    print("licences", len(now), "withdrawn", len(now) - len(out), "Radio France frequencies given up", left)
    return out


def rearranged(x):
    """(town, programme, old kHz) of Radio France's tables of changed frequencies."""
    for m in re.finditer(r"<table.*?</table>", x, re.S):
        rows = [[cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", m[0], re.S)]
        head = next((r for r in rows[:2] if any("autoris" in c for c in r) and any("aménag" in c for c in r)), None)
        if not head:
            continue
        old, town = next(i for i, c in enumerate(head) if "autoris" in c), next((i for i, c in enumerate(head) if c.startswith("Zone")), 1)
        for r in rows:
            f = r[old] if len(r) == len(head) else ""
            if re.fullmatch(r"\d{2,3}(,\d)?", f):
                yield r[town].casefold(), r[town + 1], round(float(f.replace(",", ".")) * 1000)


def put(now, cur, d, public, no):
    m = re.match(r"(\d{2,3}(?:[.,]\d{1,2})?) ?MHz", cur.get("f", ""), re.I)
    if not m or not cur.get("z") or not cur.get("n"):
        return
    khz = round(float(m[1].replace(",", ".")) * 1000)
    p = re.search(r"([\d ]+(?:,\d+)?) ?(k?W)", cur.get("p", ""))
    kw = float(p[1].replace(" ", "").replace(",", ".") or 0) / (1 if p[2] == "kW" else 1000) if p and p[1].strip() else 0
    k = (re.sub(r"\s*\(\w{2,3}\)$", "", cur["z"]).casefold(), khz)
    if not (87500 <= khz <= 108000 and khz % 100 == 0):
        return
    # A town can have the main transmitter and small ones in a tunnel or a valley on one frequency, each with a decision of its own: the strongest speaks.
    was, name = now.get(k), cur["n"].casefold()
    sites = dict(was["sites"]) if was and was["n"].casefold() == name else {}
    at = cell(cur.get("a", "")).casefold()
    if at not in sites or sites[at][0] <= d:
        sites[at] = (d, kw, cur.get("a", ""))
    if was and was["d"] > d:
        if was["n"].casefold() != name:
            return
        d, public, no = was["d"], was["public"], was["no"]
    _, kw, a = max((s for s in sites.values() if s[0] >= f"{int(d[:4]) - 5}{d[4:]}"), key=lambda s: (s[1], s[0]))  # a licence runs five years
    now[k] = {"n": cur["n"], "a": a, "kw": kw, "d": d, "public": public, "no": no, "z": re.sub(r"\s*\(\w{2,3}\)$", "", cur["z"]), "sites": sites}


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "extract":
    extract(sys.argv[2], int((sys.argv + [0])[3]))
