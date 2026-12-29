#!/usr/bin/env python3
"""Writes tools/tests/fixture: a small made-up source tree (no real station) that the tests and the lookup vectors use."""
import base64
import csv
import os
import subprocess
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture")
S = "conf src seen".split()
OK = ["3", "x-test", "2026-12-01"]
T = {
    "de/stations": ("id kind name lang name_latin network regional", [
        ("de-00001", "network", "Netz Eins", "de", "", "", "1"), ("de-00002", "station", "Netz Eins Nord", "de", "", "de-00001", ""),
        ("de-00003", "station", "Netz Eins Süd", "de", "", "de-00001", ""), ("de-00004", "station", "Lokalfunk A", "de", "", "", ""),
        ("de-00005", "station", "Lokalfunk B", "de", "", "", ""), ("de-00006", "station", "Alt", "de", "", "", ""),
        ("de-00007", "station", "Doppel A", "de", "", "", ""), ("de-00008", "station", "Doppel B", "de", "", "", ""),
        ("de-00009", "network", "Netz Zwei", "de", "", "", "1"), ("de-0000a", "station", "Netz Zwei West", "de", "", "de-00009", ""),
        ("de-0000b", "network", "Netz Drei", "de", "", "", "1"), ("de-0000c", "station", "Netz Drei Ost", "de", "", "de-0000b", "")]),
    "de/fm": ("station pi ecc ps freq_khz region site site_kind lat lon erp_kw shared until", [
        ("de-00001", "D211", "E0", "NETZ 1", "", "", "", "", "", "", "", "", ""),
        ("de-00002", "D411", "E0", "NETZ 1", "90000", "", "Nord", "tx", "53.50", "10.00", "100", "", ""),
        ("de-00003", "D511", "E0", "NETZ 1", "92000", "", "Süd", "tx", "48.10", "11.50", "100", "", ""),
        ("de-0000a", "D412", "E0", "", "93000", "", "West", "tx", "51.50", "7.00", "100", "", ""),
        ("de-0000a", "D513", "E0", "", "93500", "", "West", "tx", "51.50", "7.00", "100", "", ""),
        ("de-0000c", "D613", "E0", "", "94000", "", "Ost", "tx", "52.50", "14.00", "100", "", ""),
        ("de-00004", "D011", "E0", "LOKAL A", "95000", "", "A-Stadt", "tx", "50.00", "8.00", "1", "", ""),
        ("de-00005", "D011", "E0", "LOKAL B", "101000", "", "B-Stadt", "tx", "52.00", "13.00", "1", "", ""),
        ("de-00004", "D012", "E0", "", "96000", "", "A-Stadt", "tx", "50.00", "8.00", "1", "", ""),
        ("de-00005", "D012", "E0", "", "", "", "", "", "", "", "", "", ""),
        ("de-0000c", "", "", "", "97000", "", "C-Dorf", "tx", "51.05", "9.10", "1", "", ""),
        ("de-00006", "D299", "E0", "", "99000", "", "Alt", "tx", "50.00", "9.00", "1", "", "2020-01-01"),
        ("de-00007", "D022", "E0", "DOPPEL", "97000", "", "C", "tx", "51.00", "9.00", "1", "1", ""),
        ("de-00008", "D022", "E0", "DOPPEL", "97000", "", "C", "tx", "51.00", "9.00", "1", "1", "")]),
    "gb/stations": ("id kind name lang network", [("gb-00001", "station", "Radio One", "en", ""), ("gb-00002", "station", "Radio Two", "en", ""),
                                                  ("gb-00003", "station", "Rumour FM", "en", ""), ("gb-00004", "station", "Radio One North", "en", "gb-00001")]),
    "gb/fm": ("station pi ecc ps freq_khz", [("gb-00001", "C201", "E1", "R ONE", ""), ("gb-00002", "C202", "E1", "", ""), ("gb-00003", "C203", "E1", "", ""),
                                              ("gb-00004", "C204", "E1", "", ""), ("gb-00001", "C205", "E1", "", ""), ("gb-00004", "C205", "E1", "", "")]),
    "gb/dab": ("station sid ecc eid label", [("gb-00001", "C221", "E1", "", "Radio One"), ("gb-00002", "C222", "E1", "CE15", "Radio Two"),
                                             ("gb-00001", "C222", "E1", "CE16", "Radio One")]),
    "gb/ensembles": ("ecc eid mux label block", [("E1", "", "L-77", "Mux C", "5A"), ("E1", "CE15", "", "Mux A", "12B"), ("E1", "CE16", "L-16", "Mux B", "11C")]),
    "gb/dabtx": ("ecc eid mux block site site_kind lat lon erp_kw", [("E1", "", "L-77", "5A", "C Hill", "tx", "51.00", "-1.00", "2"),
                                                                    ("E1", "CE16", "", "11C", "B Hill", "tx", "52.00", "-1.00", "5")]),
    # A country with regions (be) beside one nearly whole without regions (fr) and one with a short list (lu).
    "be/stations": ("id kind name lang", [("be-00001", "station", "Radio Hainaut", "fr"), ("be-00002", "station", "Radio Arlon", "fr")]),
    "be/fm": ("station freq_khz region site site_kind lat lon erp_kw", [
        ("be-00001", "88000", "BE-WHT", "", "", "", "", ""), ("be-00002", "89000", "BE-WLX", "Arlon", "tx", "49.68", "5.82", "10"),
        ("be-00002", "89500", "BE-WLX", "Arlon", "tx", "49.68", "5.82", "10")]),
    "be/regions": ("code name name_latin neighbours anchors", [("BE-WHT", "Hainaut", "", "", "50.45,3.95"), ("BE-WLX", "Luxembourg", "", "FR-GES", "49.68,5.82")]),
    "fr/stations": ("id kind name lang network regional", [
        ("fr-00001", "station", "Radio Lorraine", "fr", "", ""), ("fr-00002", "network", "Ici Radio", "fr", "", ""),
        ("fr-00003", "station", "Ici Nord", "fr", "fr-00002", ""), ("fr-00004", "station", "Ici Sud", "fr", "fr-00002", "")]),
    "fr/fm": ("station pi ecc ps freq_khz shared", [
        ("fr-00001", "", "", "", "89500", ""), ("fr-00003", "F205", "E1", "ici", "", "1"), ("fr-00004", "F205", "E1", "ici", "", "1")]),
    "lu/stations": ("id kind name lang", [("lu-00001", "station", "Radio Lux", "lb")]),
    "lu/fm": ("station freq_khz", [("lu-00001", "92000")]),
    "jp/stations": ("id kind name lang name_latin", [("jp-00001", "station", "試験ラジオ", "ja", "Shiken Radio"), ("jp-00002", "station", "西ラジオ", "ja", "Nishi Radio"),
                                                     ("jp-00003", "station", "東ラジオ", "ja", "Higashi Radio"),
                                                     ("jp-00004", "station", "山ラジオ", "ja", "Yama Radio")]),
    "jp/names": ("station kind lang name", [("jp-00001", "official", "en", "Test Radio")]),
    "jp/fm": ("station freq_khz region site site_kind lat lon erp_kw", [
        ("jp-00001", "80000", "JP-13", "", "", "", "", ""), ("jp-00004", "81000", "JP-25", "Hieizan", "tx", "35.07", "135.83", "50"),
        ("jp-00002", "82000", "JP-14", "Yokohama", "town", "35.44", "139.64", "1"),
        ("jp-00003", "82000", "JP-13", "Tokyo", "town", "35.69", "139.69", "1")]),
    "jp/regions": ("code name name_latin neighbours anchors", [("JP-13", "東京都", "Tokyo", "JP-14", "35.69,139.69 35.75,139.10"),
                                                               ("JP-14", "神奈川県", "Kanagawa", "JP-13", "35.44,139.64"), ("JP-25", "滋賀県", "Shiga", "", "35.00,135.87"), ("JP-27", "大阪府", "Osaka", "", "34.69,135.50")]),
    "us/stations": ("id kind name lang", [("us-00001", "station", "KABC", "zxx"), ("us-00002", "station", "KFI", "zxx"), ("us-00003", "station", "KABD", "zxx"),
                                          ("us-00004", "station", "KBYU", "zxx"), ("us-00005", "station", "WMIA", "zxx")]),
    "us/fm": ("station freq_khz callsign facility region site site_kind lat lon erp_kw", [
        ("us-00001", "95500", "KABC", "101", "US-CA", "Los Angeles", "tx", "34.10", "-118.30", "50"),
        ("us-00001", "101500", "K268AA", "102", "US-CA", "Oxnard", "tx", "34.20", "-119.20", "0.25"),
        ("us-00003", "95500", "KABD", "103", "US-CA", "Fresno", "tx", "36.70", "-119.80", "50"),
        ("us-00004", "96500", "KBYU", "105", "US-CA", "Fresno", "tx", "36.70", "-119.80", "50"),
        ("us-00005", "96500", "WMIA-FM", "106", "US-FL", "Miami", "tx", "25.80", "-80.20", "50"),
        ("us-00005", "97500", "WMIA-FM", "107", "US-FL", "Naples", "tx", "26.10", "-81.70", "50")]),
    "ca/stations": ("id kind name lang", [("ca-00001", "station", "CJXY-FM", "zxx"), ("ca-00002", "station", "CKZZ-FM", "zxx")]),
    "ca/fm": ("station freq_khz callsign facility region site site_kind lat lon erp_kw", [
        ("ca-00001", "107900", "CJXY-FM", "201", "CA-ON", "Hamilton", "tx", "43.20", "-79.80", "50"),
        ("ca-00002", "107900", "CKZZ-FM", "202", "CA-BC", "Vancouver", "tx", "49.30", "-122.90", "50"),
        ("ca-00001", "99100", "CJXY-FM-1", "203", "CA-ON", "Barrie", "tx", "44.40", "-79.70", "5")]),
    "us/am": ("station freq_khz callsign facility region site site_kind lat lon kw_day kw_night", [
        ("us-00002", "640", "KFI", "104", "US-CA", "Los Angeles", "tx", "33.88", "-118.01", "50", "50")]),
}
LINKS = [("gb-00001", "schedule", "https://example.org/one", "text/html", "x-test", ""),
         ("gb-00002", "schedule", "https://example.org/gone", "text/html", "x-test", "2026-12-01")]
COUNTRY = {"de": ("Germany", "yes", 87500, "major", "none", "none"), "be": ("Belgium", "no", 87500, "complete", "none", "none"),
           "fr": ("France", "no", 87500, "most", "none", "none"), "lu": ("Luxembourg", "no", 87500, "major", "none", "none"),
           "gb": ("United Kingdom", "yes", 87500, "national", "none", "national"),
           "jp": ("Japan", "no", 76000, "complete", "none", "n/a"), "us": ("United States", "yes", 87500, "complete", "complete", "n/a"),
           "ca": ("Canada", "yes", 87500, "complete", "none", "n/a")}
# 256x256, transparent, lossless
WEBP = "UklGRiIAAABXRUJQVlA4TBUAAAAv/8A/EAcQEREAUKT//ymi/6n//QcA"


def main():
    for name, (head, rows) in T.items():
        head = head.split() + (S if name.split("/")[1] not in ("regions", "ensembles") else {"regions": [], "ensembles": ["src", "seen"]}[name.split("/")[1]])
        path = os.path.join(HERE, "data", name + ".csv")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tail = {"regions": [], "ensembles": OK[1:]}.get(name.split("/")[1], OK)
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head)
            for r in rows:
                w.writerow(list(r) + (["1"] + OK[1:] if r[0] == "gb-00003" else tail))
    with open(os.path.join(HERE, "data", "gb", "links.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerows([("station", "kind", "url", "format", "src", "dead")] + LINKS)
    for cc, (name, rds, low, fm, am, dab) in COUNTRY.items():
        with open(os.path.join(HERE, "data", cc, "country.yaml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(f"code: {cc.upper()}\nname: {name}\nrds: {rds}\nfm_low_khz: {low}\nfm_high_khz: 108000\nfm_step_khz: 100\n")
            for k, level in (("fm", fm), ("am", am), ("dab", dab)):
                f.write(f"{k}_level: {level}\n" + (f"{k}_as_of: 2026-12-01\n{k}_basis: made up\n" if level not in ("none", "n/a") else ""))
    os.makedirs(os.path.join(HERE, "data", "_sources"), exist_ok=True)
    with open(os.path.join(HERE, "data", "_sources", "x-test.yaml"), "w", encoding="utf-8", newline="\n") as f:
        f.write("id: x-test\ntitle: Made up for the tests\nurl: https://example.org/\nkind: observation\nlicence: CC0-1.0\nattribution: Test\nredistribute: yes\nfetched: 2026-12-01\nobtained: program\n")
    os.makedirs(os.path.join(HERE, "logos", "gb", "0"), exist_ok=True)
    with open(os.path.join(HERE, "logos", "gb", "0", "gb-00001.webp"), "wb") as f:
        f.write(base64.b64decode(WEBP))
    with open(os.path.join(HERE, "logos", "logos.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("hash,station,bg,origin_url,fetched,basis\n0123456789abcdef,gb-00001,any,https://example.org/logo.svg,2026-12-01,free\n")

    subprocess.run([sys.executable, os.path.join(HERE, "..", "..", "check.py"), "--sort"], env={**os.environ, "FMBASSY_ROOT": HERE}, check=True)


if __name__ == "__main__":
    main()
