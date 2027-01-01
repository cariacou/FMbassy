#!/usr/bin/env python3
"""Makes a build folder ready for a release, whose files lie side by side.  python tools/release.py <build folder> [<folder of originals>] --previous <index.json of the last release>

The folder json/ becomes fmbassy-json-<version>.zip and the originals (tools/logos/public.py offer) fmbassy-logo-originals-<version>.zip, only those whose logo
is in logos/logos.csv. Both are added to index.json, and SHA256SUMS lists every file. The same input gives the same bytes. Sign index.json after this.
Run it in the exported copy: it refuses a tree, and a build, with logos that are not for the public."""
import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import zipfile

import build
import stationdb as db


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def pack(path, members, method=zipfile.ZIP_STORED):
    """[members]: (name in the archive, file or bytes)."""
    with zipfile.ZipFile(path, "w") as z:
        for name, what in sorted(members, key=lambda m: m[0]):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr, info.create_system = method, 0o644 << 16, 3
            if not isinstance(what, bytes):
                with open(what, "rb") as f:
                    what = f.read()
            z.writestr(info, what)


def originals(folder):
    """The members of the archive of originals: what the logos of this tree were made of, and the part of the list that speaks of them."""
    shown = {r["hash"] for r in db.read_csv(os.path.join(db.ROOT, "logos", "logos.csv"))[1]}
    header, rows = db.read_csv(os.path.join(folder, "originals.csv"))
    rows = [r for r in rows if r["hash"] in shown]
    if lacking := shown - {r["hash"] for r in rows}:
        raise SystemExit(f"{len(lacking)} logos without an original: {sorted(lacking)[:5]}")
    out = io.StringIO()
    w = csv.DictWriter(out, header, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return [(n, os.path.join(folder, *n.split("/"))) for n in sorted({r["original"] for r in rows})] + [("originals.csv", out.getvalue().encode("utf-8"))]


def strangers(folder):
    """The logos in the packs of a build that this tree does not have: it was built from another tree."""
    path = os.path.join(folder, "fmbassy-world-nologo.sqlite")
    if not os.path.exists(path):
        return set()
    return build.column(path, "SELECT hash FROM logo") - {p["hash"] for p in build.logos("all").values()}


def higher(version, previous):
    """2026.12.10 is higher than 2026.12.9."""
    return [int(n) for n in version.split(".")] > [int(n) for n in previous.split(".")]


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("folder", help="the build")
    a.add_argument("originals", nargs="?", help="the folder of originals")
    since = a.add_mutually_exclusive_group(required=True)
    since.add_argument("--previous", metavar="INDEX", help="index.json of the last release: the new version must be higher")
    since.add_argument("--first", action="store_true", help="there was no release before")
    args = a.parse_args()
    folder = args.folder
    if db.private():
        raise SystemExit("this tree has logos that are not for the public: export it, and build and run this in the exported copy")
    if strange := strangers(folder):
        raise SystemExit(f"{len(strange)} logos of this build are not in this tree, the first {min(strange)}: build it here, from the exported copy")
    path = os.path.join(folder, "index.json")
    with open(path, encoding="utf-8") as f:
        index = json.load(f)
    version, added = index["version"], []
    if args.previous and not higher(version, build.version_of(args.previous)):
        raise SystemExit(f"{version} is not higher than the last release, {build.version_of(args.previous)}: devices would refuse it")

    def add(name, kind, licence, members, method):
        pack(os.path.join(folder, name), members, method)
        added.append({"name": name, "kind": kind, "licence": licence, "bytes": os.path.getsize(os.path.join(folder, name)), "sha256": digest(os.path.join(folder, name))})
    single = ["json/" + n for n in sorted(os.listdir(os.path.join(folder, "json")))] if os.path.isdir(os.path.join(folder, "json")) else []
    if single:
        add(f"fmbassy-json-{version}.zip", "json-archive", "mixed", [(n, os.path.join(folder, *n.split("/"))) for n in single], zipfile.ZIP_DEFLATED)
        shutil.rmtree(os.path.join(folder, "json"))
    if args.originals:
        add(f"fmbassy-logo-originals-{version}.zip", "originals", "none", originals(args.originals), zipfile.ZIP_STORED)
    names = {f["name"] for f in added}
    index["files"] = [f for f in index["files"] if f["name"] not in names] + added
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    with open(os.path.join(folder, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f:
        for n in sorted(os.listdir(folder)):
            if n not in ("SHA256SUMS", "index.json.sig") and os.path.isfile(os.path.join(folder, n)):
                f.write(f"{digest(os.path.join(folder, n))}  {n}\n")
    for a in added:
        print(f"{a['name']}: {a['bytes'] / 1e6:.1f}MB")


if __name__ == "__main__":
    main()
