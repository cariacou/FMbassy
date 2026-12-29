"""Germany: which codes the public broadcasters have registered in RadioDNS, asked of the DNS alone; their files are closed to programs.

    python tools/importers/de_dns.py        after de_medienanstalten.py; writes <cache>/dns_de.json, which its next run reads

Asked are only codes and places the regulators' list gives reason for: a regional network's base code on the frequencies of its
regional ones; each programme's service ids on the ensembles of its broadcaster. An answer counts when it names that broadcaster's
host. Controls: codes no programme has, on the same frequencies and ensembles; the result is worth nothing when they are answered."""
import collections
import concurrent.futures
import json
import os
import sys

from euwest_lib import cached, db

sys.path.insert(0, os.path.join(db.REPO, "tools", "logos"))
import net  # noqa: E402

HOSTS = {"Bayerischer Rundfunk": "debr", "Hessischer Rundfunk": "dehr", "Mitteldeutscher Rundfunk": "demdr", "Norddeutscher Rundfunk": "dendr", "Radio Bremen": "derb",
         "Rundfunk Berlin-Brandenburg": "derbb", "Saarländischer Rundfunk": "desr", "Südwestrundfunk": "deswr", "Westdeutscher Rundfunk": "dewdr"}


def questions(done):
    """{DNS name: (kind, network or station, code, ensemble or frequency, host)}; kind "control" for made-up codes."""
    stations = {r["id"]: r for r in db.read("de", "stations")}
    # Only what the list or an open file says: not the answers of an earlier run.
    fm = [r for r in db.read("de", "fm") if r["src"] != "de-radiodns-names"]
    dab = [r for r in db.read("de", "dab") if r["src"] != "de-radiodns-names"]
    out, codes = {}, collections.defaultdict(dict)
    known = {r["pi"] for r in fm} | {r["sid"] for r in dab}
    ensembles, alone = collections.defaultdict(set), set()
    for r in dab:
        o = stations[r["station"]]["owner"]
        codes[o][r["sid"]] = r["station"]
        if r["eid"]:
            ensembles[o].add(r["eid"])
        else:
            alone.add((o, r["sid"], r["station"]))
    for r in fm:
        s = stations[r["station"]]
        if s["owner"] not in HOSTS or not r["pi"]:
            continue
        host = HOSTS[s["owner"]] + ".radiodns.ard.de"
        codes[s["owner"]].setdefault(r["pi"], r["station"])
        net_id = r["station"] if s["kind"] == "network" else s["network"]
        if r["freq_khz"] and net_id and stations[net_id]["regional"]:
            at = f"{int(r['freq_khz']) // 10:05d}"
            base = r["pi"][0] + "3" + r["pi"][2:]
            if base not in known:
                out[f"{at}.{base.lower()}.de0.fm.radiodns.org"] = ("fm", net_id, base, r["freq_khz"], host)
            fake = r["pi"][0] + "3" + r["pi"][2] + "F"
            if fake not in known:
                out[f"{at}.{fake.lower()}.de0.fm.radiodns.org"] = ("control", net_id, fake, r["freq_khz"], host)
    for q, a in done.items():  # an ensemble only an earlier answer told of
        p = q.split(".")
        if p[4:5] == ["dab"]:
            for o, host in HOSTS.items():
                if host + ".radiodns.ard.de" in a and p[1].upper() in codes[o]:
                    ensembles[o].add(p[2].upper())
    have = {(r["sid"], r["eid"]) for r in dab}
    for o, host in HOSTS.items():
        for eid in sorted(ensembles[o]):
            for sid, station in sorted(codes[o].items()):
                if (sid, eid) not in have:
                    out[f"0.{sid.lower()}.{eid.lower()}.de0.dab.radiodns.org"] = ("dab", station, sid, eid, host + ".radiodns.ard.de")
            for n in range(6):
                sid = f"D{n + 7:X}{n:X}F"
                if sid not in known:
                    out[f"0.{sid.lower()}.{eid.lower()}.de0.dab.radiodns.org"] = ("control", "", sid, eid, host + ".radiodns.ard.de")
    # The list gives Thuringia's programmes no ensemble id: one of theirs on every German number (1000-12FF).
    for o, sid, station in sorted(alone):
        if o in HOSTS and sid == min(s for x, s, _ in alone if x == o):
            for n in range(0x1000, 0x1300):
                out[f"0.{sid.lower()}.{n:04x}.de0.dab.radiodns.org"] = ("dab", station, sid, f"{n:04X}", HOSTS[o] + ".radiodns.ard.de")
    return out


def main():
    path = cached("dns_de.json")
    done = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    asked = questions(done)
    todo = [q for q in asked if q not in done]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for q, a in zip(todo, pool.map(lambda q: net.dns(q, net.CNAME), todo)):
            if a is not None:
                done[q] = a
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(done, f, indent=0, sort_keys=True)
    count, yes = collections.Counter(), collections.defaultdict(list)
    for q, (kind, station, code, where, host) in asked.items():
        ok = host in done.get(q, [])
        count[kind, "yes" if ok else "no" if q in done else "unanswered"] += 1
        if ok:
            yes[kind, code].append(where)
    print(dict(count))
    for k, v in sorted(yes.items()):
        print(*k, " ".join(v))


if __name__ == "__main__":
    main()
