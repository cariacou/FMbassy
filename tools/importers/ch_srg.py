"""Switzerland: SRG's own table of the FM transmitters it has switched on again since 12 November 2026.

    python tools/importers/europe.py ch && python tools/importers/ch_srg.py <ukw.html>

SRG left FM at the end of 2024, so a licence in BAKOM's list does not say that a transmitter is on. A row SRG's page shows with a
green dot becomes the page's (src ch-srg-ukw, since 2026; the day of each is not given). The page has no legend: the seven gray
dots stand at two sites BAKOM does not list for them either (Medel, Montmagny), so gray is read as "not yet" and left out."""
import html
import re
import sys

import areas
import ch_codes
from common import CACHE, coord, db, title

SRC, DAB = "ch-srg-ukw", "ch-bakom-srg-dab"
LOGOS = {"csm_radio_srf_1_": "Radio SRF 1", "RADIO_SRF_2KULTUR": "Radio SRF 2 Kultur", "RADIO_SRF_3": "Radio SRF 3", "RTS_Premiere_": "RTS La Première",
         "RTS_Espace2_": "RTS Espace 2", "RTS_Couleur3_": "RTS Couleur 3", "Radio_RTR_": "Radio RTR", "RSI_ReteUno": "RSI Rete Uno", "RSI_ReteDue": "RSI Rete Due",
         "RSI_ReteTre": "RSI Rete Tre"}
# Sites the map has no FM row for: roughly, to find them in the licence file.
# SRG's name of a site -> a word of BAKOM's, where they share none.
SITES = {"Biel Magglingen": "Evilard", "La Dôle": "Gingins", "Säntis": "Saentis", "Schaffhausen": "Cholfirst", "Solothurn": "Nesselboden", "Ziegelbrücke": "Biberlichopf",
         "La Chaux-de-Fonds": "Fonds", "St. Chrischona": "Chrischona", "Monte San Salvatore": "Salvatore", "Castel San Pietro": "Castel", "Haute-Nendaz": "Nendaz",
         "Pizzo Matro": "Matro", "Les Ordons": "Ordons"}
PLACES = {"Tarasp": ("46.78", "10.28"), "Sta. Maria": ("46.59", "10.42")}


def table(path):
    """-> [(site, programme, kHz, on air)]"""
    with open(path, encoding="utf-8", errors="replace") as f:
        t = f.read()
    t = t[t.index('<table class="contenttable">'):]
    out = []
    for tr in re.findall(r"<tr.*?</tr>", t[:t.index("</table>")], re.S)[1:]:
        cells = re.findall(r"<td.*?</td>", tr, re.S)
        text = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in cells]
        logo, dot = (re.search(r'src="[^"]*/([^"/]+)"', cells[i]).group(1) for i in (1, 3))
        names = [n for k, n in LOGOS.items() if logo.startswith(k)]
        assert len(names) == 1 and ("gruen" in dot) != ("grau" in dot), (text, logo, dot)
        out.append((text[0], names[0], round(float(text[2]) * 1000), "gruen" in dot))
    return out


def at_site(site, row):
    return SITES.get(site, site).lower() in row["site"].lower()


def fm(page, ids, fm, licences, seen):
    """Marks the transmitters SRG's page shows on air and adds those BAKOM's map lacks."""
    where = {}  # each site's place, from the transmitters both lists have
    for site, name, freq, on in page:
        for r in fm:
            if at_site(site, r) and r["station"] == ids[name] and int(r["freq_khz"] or 0) == freq:
                where.setdefault(site, (r["lat"], r["lon"]))
    counts, named = dict(both=0, new=0, off=0), set()
    for site, name, freq, on in page:
        rows = [r for r in fm if r["station"] == ids[name] and int(r["freq_khz"] or 0) == freq and at_site(site, r)]
        if not on:
            assert not rows, (site, name, freq, "gray, but in BAKOM's list")
            counts["off"] += 1
            continue
        if rows:
            counts["both" if rows[0]["src"] != SRC else "new"] += 1
            licence = None if any(r["pi"] for r in rows) else licences.find(freq, name, rows[0]["lat"], rows[0]["lon"], reach=8)
            if licence:  # a row written before the licence file was read
                cells = licences.cells(licence)
                more = [dict(rows[0], pi=pi, erp_kw=cells["erp_kw"]) for pi in cells["pis"]]
                fm[:] = [r for r in fm if r not in rows] + more
                rows = more or rows
        else:
            counts["new"] += 1
            lat, lon = where.get(site) or PLACES[site]
            r = licences.find(freq, name, lat, lon, reach=8)
            assert r, (site, name, freq, "not in the licence file")
            cells = licences.cells(r)
            lat, lon = coord(float(r["Latitude"])), coord(float(r["Longitude"]))
            at = dict(station=ids[name], freq_khz=str(freq), site=title(r["site_name"]), site_kind="tx", lat=lat, lon=lon, region=areas.locate("CH", lat, lon) or "",
                      erp_kw=cells["erp_kw"])
            rows = [dict(at, pi=pi) for pi in cells["pis"] or [""]]
            fm += rows
        for r in rows:
            r.update(since="2026", until="", conf="3", src=SRC, seen=seen)
            named.add(id(r))
    srg = {ids[n] for n in LOGOS.values()}
    left = [r for r in fm if r["station"] in srg and r["freq_khz"] and not r.get("until") and id(r) not in named]
    print(f"{len(page)} transmitters on SRG's page: {counts['both']} confirm BAKOM's rows, {counts['new']} are new, {counts['off']} not on yet; "
          f"{len(left)} SRG rows of BAKOM's are not on the page")


def main(path):
    sources = db.sources()
    seen, dab_seen = sources[SRC]["fetched"], sources[DAB]["fetched"]
    page, stations = table(path), db.read("ch", "stations")
    ids = {s["name"]: s["id"] for s in stations}
    taken = set(ids.values())
    for name, lang, src in [("Radio RTR", "rm", SRC)] + [(n, g, DAB) for n, g in ch_codes.DAB_ONLY.items()]:
        if name not in ids:
            ids[name] = db.new_id("ch", taken)
            stations.append(dict(id=ids[name], kind="station", name=name, lang=lang, conf="3", src=src, seen=sources[src]["fetched"]))
    rows = [r for r in db.read("ch", "fm") if r["src"] != DAB]
    coded = {(r["station"], r["freq_khz"], r["lat"], r["lon"]) for r in rows if r["pi"]}
    rows = [r for r in rows if r["pi"] or r["src"] != SRC or (r["station"], r["freq_khz"], r["lat"], r["lon"]) not in coded]
    fm(page, ids, rows, ch_codes.Concessions(CACHE), seen)
    services = {sid: name for sid, name in ch_codes.SRG_DAB.items() if name}
    # SRF 1's regional editions send their own PI on FM; which site sends which is not published.
    rows += [dict(station=ids[name], pi=sid, ecc="E1", conf="2", src=DAB, seen=dab_seen) for sid, name in services.items() if name == "Radio SRF 1"]
    db.write("ch", "stations", stations)
    db.write("ch", "fm", rows)
    db.write("ch", "dab", [r for r in db.read("ch", "dab") if r["src"] != DAB]
             + [dict(station=ids[name], sid=sid, ecc="E1", conf="3", src=DAB, seen=dab_seen) for sid, name in services.items()])


if __name__ == "__main__":
    main(sys.argv[1])
