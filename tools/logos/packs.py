"""Collections of station logos made for car radios, keyed by country and code. Pinned commits; only their pictures are read."""
import csv
import glob
import os
import re
import subprocess
import urllib.parse

import store
import text

REPOS = {
    "arco": ("arco/PSA_Radio_Logos", "7e23bdcb375f1219b38f09031a88160db546094e", ["*.png"]),
    "kev": ("kevinbioj/psa-nac-wave2-system-tweaks", "0ce464347a13904ba6c7937e7f76932e4a96f18c15f61906fa78a0058ac5b91a",
            ["/radio-logos/assets/stationLogos/", "/radio-logos/**/*.json", "/radio-logos/**/*.csv"]),
    "smeu": ("smeukinou/AugmentedNacWave4", "9c498f454f710cc70342befe9bc0933568416bf6",
             ["/new_radio_icons/sources_raw/", "/new_radio_icons/*.json", "/new_radio_icons/*.csv"]),
}
ISO3 = dict(ALB="AL", AUT="AT", BEL="BE", BGR="BG", BIH="BA", CHE="CH", CYP="CY", CZE="CZ", DEU="DE", DNK="DK", ESP="ES", EST="EE", FIN="FI",
            FRA="FR", GBR="GB", GRC="GR", HRV="HR", HUN="HU", IRL="IE", ISL="IS", ITA="IT", LTU="LT", LUX="LU", LVA="LV", MAR="MA", MDA="MD",
            MKD="MK", MNE="ME", NLD="NL", NOR="NO", POL="PL", PRT="PT", ROU="RO", RUS="RU", SRB="RS", SVK="SK", SVN="SI", SWE="SE",
            TUN="TN", TUR="TR", UKR="UA")
# The two French collections took many pictures by a loose name search: under these codes they hold another station's logo or a
# placeholder (each looked at by a person, 2026-12-28).
WRONG_FR = set("""F20F F230 F442 F446 F45C F460 F480 F489 F496 F4AB F548 F580 F583 F589 F58A F5A1 F634 F635 F636 F642 F655 F658 F660 F671 F685
F6A0 F6A8 F6C5 F6C7 F6C8 F6D3 F6E0 F6E3 F75B F795 F798 F7B0 F7B4 F7C0 F7FB F7FD F843 F868 F86C F870 F886 F888 F895 F897 F8A7
F8AC F8C0 F935 F948 F953 F982 F985 F986 F988 F989 F994 F9EF F9F4 F9F8 FA55 FA58 FA83 FA95 FA96 FAA1 FAA4 FAFA FAFB FB43 FB91
FC51 FC82 FD59 FDA9 FE32 FE41 FE50 FE58 FE60 FE69 FE6C FE6F FE71 FE80 FE84 FE86 FE87 FE90 FE92 FE95 FE96 FE97 FEA0 FEA3 FEA5
FEA6 FEA7 FEB3 FEE7 FEE8 FF3B FF42 FF47 FF70 FF85 FFFF""".split())
WRONG = {("NO", "FE01")}  # Hordaland's under Rogaland's code
_kept = None


def checkout():
    for name, (repo, commit, parts) in REPOS.items():
        d = store.path("packs", name)
        if os.path.isdir(d):
            continue
        git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.symlinks=false"]
        subprocess.run(git + ["clone", "-q", "--no-checkout", "--filter=blob:none", "https://github.com/%s.git" % repo, d], check=True)
        subprocess.run(git + ["-C", d, "sparse-checkout", "set", "--no-cone"] + parts, check=True)
        subprocess.run(git + ["-C", d, "checkout", "-q", commit], check=True)


def index():
    """(country, code) -> [(file, its address, the collection's name for it or "")]"""
    global _kept
    if _kept is None:
        checkout()
        _kept = {}
        names, twins = {}, {}
        # The list of the second collection names every code: "191,FR,F201,FR_F201_INTER"; a row may point at another code's file.
        for f in glob.glob(os.path.join(store.path("packs", "smeu"), "new_radio_icons", "PI_Code_List.csv")):
            with open(f, encoding="utf-8", errors="replace", newline="") as a:
                for r in csv.reader(a):
                    m = len(r) > 3 and re.fullmatch(r"([A-Z]{2})_([0-9A-F]{4})_(.+)", r[3])
                    if m and m[1] == r[1]:
                        names[r[1], r[2]] = m[3].replace("_", " ")
                        if m[2] != r[2]:
                            twins[r[1], r[2]] = m[2]
        for repo, folder, land in [("arco", iso, cc) for iso, cc in ISO3.items()] + \
                [("smeu", "new_radio_icons/sources_raw", "FR"), ("kev", "radio-logos/assets/stationLogos/FRA", "FR")]:
            base = store.path("packs", repo)
            d = os.path.join(base, folder)
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                m = re.fullmatch(r"(?:DAB_)?([0-9A-F]{4})\.(png|jpg|jpeg|webp|svg)", f, re.I)
                if m and (land, m[1].upper()) not in WRONG and not (repo != "arco" and m[1].upper() in WRONG_FR):
                    url = "https://raw.githubusercontent.com/%s/%s/%s/%s" % (*REPOS[repo][:2], folder, urllib.parse.quote(f))
                    _kept.setdefault((land, m[1].upper()), []).append((os.path.join(d, f), url, names.get((land, m[1].upper()), "")))
        for (land, code), other in twins.items():
            if (land, code) not in _kept and (land, other) in _kept:
                _kept[land, code] = [(f, u, names[land, code]) for f, u, _ in _kept[land, other]]
    return _kept
