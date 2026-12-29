"""Denmark: the media board's documents (frequency permits of the fifth and sixth FM network; the non-commercial local licences of 6 April 2020 joined with the
frequency table of the same networks), the commercial stations' own frequency pages and, for the rest of Bauer's stations, Wikipedia."""
import os
import re
import sys

import pdfplumber

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, khz, norm, source, title, town, wiki_source, wiki_tables  # noqa: E402
from nordeast_pages import plain  # noqa: E402

SEEN, BAUER, JFM = "2026-12-28", "Bauer Media", "Jysk Fynske Medier"
SITE = {"SYDVESTJYLLAND": "Sydvestjylland", "AARHUS": "Aarhus", "TINGLEV BYLDERUP": "Tinglev", "SOENDERJYLLAND": "Sønderjylland", "KOEBENHAVN": "København", "MOEGELTOENDER": "Møgeltønder", "SYDSJAELLAND": "Sydsjælland", "NEKSOE": "Nexø",
        "ROENNE": "Rønne", "GRENAA": "Grenaa"}
# Station, page, owner, genre, order on the page ("place first" or "frequency first"), start and end of the list.
PAGES = (("Globus Guld", "https://globusguld.dk/frekvenser/", "", "", "place", "Område Frekvens", "Facebook"), ("ANR", "https://www.anr.dk/frekvenser/", "Det Nordjyske Mediehus", "", "place", "ANR Vendsyssel", "ANR er en del"),
         ("Radio ABC", "https://radioabc.dk/", "", "", "freq", "Hør os her", "DAB"), ("Radio Silkeborg", "https://radiosilkeborg.dk/", "Mediehuset Midtjyllands Avis", "", "place", "Frekvenser", "Find os"),
         ("Radio go!FM", "https://gofm.dk/", "", "", "freq", "Hør os på:", "Via go!FM"), ("Radio Solo", "https://www.radiosolo.dk/", "", "", "freq", "Hør os her", "Netradio"),
         ("Djurslandskanalen", "https://www.djurslandskanalen.dk/", "", "", "place", "på FM/DAB+ FM", ""))


def permits(b, name, path, src, **kw):
    text = "\n".join(p.extract_text() or "" for p in pdfplumber.open(cached("dk", path)).pages)
    key = b.network(name, src, 3, SEEN, **kw)
    found = re.findall(r"(?m)^([A-Z][A-Z ]+?) FM[56] (\d{2,3},\d) MHz\n(?:.*\n){0,4}?L\S+ \(WGS 84\) (\d{3})E(\d\d) (\d\d)\nB\S+ \(WGS 84\) (\d\d)N(\d\d) (\d\d)", text)
    assert found, path
    for site, f, a, m, s, c, n, t in found:
        b.fm(key, "", khz(f), src, 3, SEEN, site=SITE.get(site, title(site)), site_kind="tx", lat=f"{int(c) + int(n) / 60 + int(t) / 3600:.2f}", lon=f"{int(a) + int(m) / 60 + int(s) / 3600:.2f}")
    print(name, len(found))
    return key


def nets():
    """Network -> [(municipality, frequency, site)], from the tender's annex."""
    out, net = {}, ""
    for page in pdfplumber.open(cached("dk", "bilag3b.pdf")).pages:
        for table in page.extract_tables():
            for r in table:
                net = re.sub(r"\s+", " ", r[0]).strip() if r[0] else net
                if r[2] and re.fullmatch(r"\d{2,3},\d", r[2]):
                    out.setdefault(net, []).append((r[1], r[2], r[3]))
    return out


def licences():
    """(network, station) of the licences: the columns are told apart by the place of the words on the page."""
    for page in pdfplumber.open(cached("dk", "ik2020.pdf")).pages:
        words = page.extract_words()
        club, name, mins = (next(w["x0"] for w in words if w["text"] == t) for t in ("Forening", "Stationsnavn", "tilladelse"))
        mins = max(w["x0"] for w in words if w["text"] == "minutter")
        lines, net = {}, ""
        for w in words:
            lines.setdefault(round(w["bottom"]), []).append(w)
        for _, line in sorted(lines.items()):
            text = " ".join(w["text"] for w in line)
            first = " ".join(w["text"] for w in line if w["x0"] < club - 60)
            m = re.match(r"([A-ZÆØÅ].*? \d+)$", first) or re.match(r"([A-ZÆØÅ].*? \d+) \d+$", first)
            net = m[1] if m else net
            station = " ".join(w["text"] for w in line if name - 2 <= w["x0"] < mins - 2)
            if net and station and re.search(r"\d\d\.\d\d\.\d{4}$", text):
                yield net, re.sub(r" \d{2,3},\d MHz$", "", station)


def old_list():
    """Station -> [(frequency, municipality)] in the board's list of May 2015."""
    out = {}
    for page in pdfplumber.open(cached("dk", "ik2015.pdf")).pages:
        for line in (page.extract_text() or "").split("\n"):
            m = re.match(r"(.+?) (\d{2,3},\d) (.+)$", line)
            if m and 87.5 <= float(m[2].replace(",", ".")) <= 108:
                out.setdefault(norm(m[1]), []).append((m[2], m[3].split(" ")[0]))
    return out


def main():
    b = Build("dk", "da")
    fm5, fm6 = "dk-slks-fm5", "dk-slks-fm6"
    base = "https://slks.dk/fileadmin/user_upload/"
    source(fm5, "Frequency permit of the fifth FM network, annex", "Energistyrelsen, published by Slots- og Kulturstyrelsen", base + "SLKS/Omraader/Medier/Radio/Landsdaekkende_radio/FM_5/Bilag_2_-_Udkast_til_frekvenstilladelse_med_bilag.pdf", "regulator", SEEN,
           terms="Public tender annex; site, coordinates and frequency taken as facts")
    source(fm6, "Frequency permit of the sixth FM network, annex", "Energistyrelsen, published by Slots- og Kulturstyrelsen", base + "0_SLKS/Dokumenter/Medier/Radio/2017/FM6/Bilag_2_Udkast_til_frekvenstilladelse_til_FM6_inkl_teknisk_bilag.pdf", "regulator", SEEN,
           terms="Public tender annex; site, coordinates and frequency taken as facts")
    nova = permits(b, "Nova", "fm5.pdf", fm5, owner=BAUER, genre="top-40", languages="da")
    permits(b, "Pop FM", "fm6.pdf", fm6, owner=BAUER, genre="pop", languages="da")
    pages = "dk-station-pages"
    source(pages, "Frequencies on the stations' own sites", "The stations themselves (address in stations.csv)", "https://radioabc.dk/", "broadcaster", SEEN, terms="Single facts: frequency and place that the station's own page names")
    keys = {}
    for name, url, owner, genre, order, start, end in PAGES:
        text = plain(url)
        text = text[text.index(start) + len(start):]
        text = text[: text.index(end)] if end else text[:400]
        f = r"((?:8[7-9]|9\d|10[0-7])[.,]\d|107(?= MHz))"
        place = r"([A-ZÆØÅ][\w.æøå/ -]*?)"
        found = re.findall(place + r":? " + f + r" ?MHz", text) if order == "place" else [(p, x) for x, p in re.findall(f + r"(?: MHz)? \(?" + place + r"(?=\)| \d| DAB| SOLO|\s*$| FM)", text)]
        key = keys[name] = b.station(name, pages, 3, SEEN, owner=owner, genre=genre, languages="da", website=url)
        b.link(key, "frequencies", url, pages, SEEN)
        for p, x in found:
            p = re.sub(r"^(ANR (Aalborg|Himmerland)|MHz|ANR) ", "", p).strip(" -")
            b.fm(key, "", khz(x), pages, 3, SEEN, site=p, **town("dk", re.split(r"[/ ]", p)[0] if p.split(" ")[0] not in ("Yding", "Hobro") else "Hobro" if "Hobro" in p else p))
    for name, page, genre in (("Radio 100", "Radio 100", "adult-hits"), ("The Voice", "The Voice", "top-40"), ("Radio Soft", "Radio Soft", "soft-rock"), ("myROCK", "MyRock", "rock")):
        src = wiki_source("dk-wikipedia-" + norm(name).replace(" ", ""), page, "da", page, SEEN)
        key = keys[name] = b.network(name, src, 1, SEEN, owner=BAUER, genre=genre, languages="da")
        n = 0
        for _, table in wiki_tables(cached("wp", f"da_{page}.txt")):
            for r in table:
                c = [x[0].strip() for x in r]
                if len(c) >= 2 and re.fullmatch(r"\d{2,3}[.,]\d", c[0]) and c[1]:
                    b.fm(key, "", khz(c[0]), src, 1, SEEN, site=c[1], **town("dk", re.split(r"[/ ]", c[1])[0]))
                    n += 1
        print(name, n)
    lic, table, old = "dk-slks-local-2020", {k.lower(): v for k, v in nets().items()}, old_list()
    source(lic, "Oversigt over tilladelser til ikkekommerciel lokalradio (6 April 2020), with Bilag 3b (frequencies of the networks)", "Radio- og tv-nævnet (Slots- og Kulturstyrelsen)",
           base + "SLKS/Omraader/Medier/Radio/Lokalradio/Ikkekommerciel_lokalradio/Oversigt_tilladelser_ikkekommerciel_lokalradio_6.04.2020.pdf", "regulator", SEEN,
           terms="Public documents; station and network from one, the network's frequencies from the other, or from the board's station list of 13 May 2015. Confidence 2: licences of 2018 to 2020")
    left = []
    for net, name in licences():
        if norm(name) in keys:  # Counted with its own page.
            continue
        places = [(f, site) for _, f, site in table.get(net.lower(), [])] or old.get(norm(name), [])
        if not places:
            left.append((net, name))
            continue
        key = b.station(title(name) if name.isupper() and len(name) > 6 else name, lic, 2, SEEN, languages="da", key=norm(name) + net if name == "Lokalradioforeningen" else None)
        for f, site in places:
            b.fm(key, "", khz(f), lic, 2, SEEN, site=site, **town("dk", site.split(" ")[0] if site.startswith(("Aalborg", "København")) else site))
    print("without a frequency:", left)
    b.write(dict(code="DK", name="Denmark", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="100", am_step_khz="9", fm_level="none", am_level="none", dab_level="none",
                 notes="Missing: the frequencies and codes of DR's programmes (no open table found) and all DAB ids. The media board's list of 2017 gives each local network a PI series such as 9v75 with v free (4 to F): not a code, so not imported"))


if __name__ == "__main__":
    main()
