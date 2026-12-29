#!/usr/bin/env python3
"""Which logos may stand in a public tree or a release, and why the others may not: the one place for this rule.

  python -I public.py                  counts by reason, and the stations left without a public logo
  python -I public.py offer FOLDER     the originals of the public logos into FOLDER, without personal metadata; PNG and ICO as lossless
                                       WebP where that is smaller and gives the same pixels. rebuild.py --from FOLDER makes the logos of it

publish.py writes the answer to logos/public.csv, a row for each logo of logos.csv and others.csv. Exports and packs read that file. A logo that is
not public is in no public tree. Where the logo shown is not public but another one of the station is, that one lies ready in
logos/public/<cc>/<c>/<station>.webp (`file`).
"""
import base64
import collections
import csv
import hashlib
import io
import os
import re
import struct
import sys
import urllib.parse
from concurrent import futures

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(HERE))
import stationdb as db  # noqa: E402
sys.path.append(HERE)
import quiet  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "logos")
COLUMNS = "station hash public why file bg plate width height".split()  # the last four as in logos.csv, for rows with a file

# Directories of stations, app stores, streaming services, fan wikis and search engines: they show logos of others.
DIRECTORY = re.compile(r"(^|\.)(radio\.(net|de|es|at|fr|it|pt|pl|dk|se)|phonostar\.de|celsoazevedo\.com|live24\.gr|e-radio\.gr|onradio\.gr|qingting\.fm|qtfm\.cn|"
                       r"radioarg\.net|radios\.com\.br|tudoradio\.com|minhawebradio\.com|anii\.io|noiceid\.cc|liveradio\.(ie|uk)|radioline\.fr|instant\.audio|"
                       r"worldradiomap\.com|radiostationusa\.fm|emisorascolombianas\.online|radia-online\.com|radiosonline\.app|onlineradiohub\.com|"
                       r"radio-streaming\.it|ecatolico\.com|tunedradios\.com|top-radio\.ru|myonlineradio\.hu|onlinestream\.live|mytuner\.mobi|radoxo\.com|mytuner-radio\.com|"
                       r"radios\.rs|radioplayer\.(de|org)|media\.info|inmystream\.app|fm-world\.it|radioszene\.de|radiotoday\.co\.uk|radioinsight\.com|"
                       r"radioink\.com|haoqu99\.com|tvyan\.com|onlineradiobox\.com|tunein\.com|streema\.com|radio-browser\.info|zeno\.fm|raddios\.com|"
                       r"mzstatic\.com|media-amazon\.com|play-lh\.googleusercontent\.com|sndcdn\.com|spotifycdn\.com|scdn\.co|mixcloud\.com|podbean\.com|"
                       r"blubrry\.com|wikia\.nocookie\.net|fandom\.com|behance\.net|medium\.com|brave\.com|brandfetch\.io|favicon\.run|googlesyndication\.com|"
                       r"bcebos\.com|51yuansu\.com|logopedia\.\w+|github\.io|githubusercontent\.com|github\.com)$")
# Anybody may put a picture there; nothing says that the station did. No refusal either, so they are public (what nobody refuses goes in,
# and out on request), with the reason noted: the first to be replaced by the station's own file.
UPLOADS = re.compile(r"(^|\.)(postimg\.cc|ibb\.co(\.com)?|imgur\.com|takenupload\.com|sinaimg\.cn|itc\.cn|qpic\.cn|imageshack\.\w+|photobucket\.com)$")
FREE = ("pd-text", "free", "permission")
PORTAL = re.compile(r"iheart|(^|\.)audacy\.com$")  # an owner's portal for hundreds of stations, not a station's own site; its terms keep the logos


def host(url):
    return (urllib.parse.urlsplit(url or "").hostname or "").lower()


_refusing = None


def refusing(url):
    """The host of [url], or a domain above it, keeps programs off, turned us away or forbids the use of what it shows, in one of the four lists."""
    global _refusing
    if _refusing is None:
        _refusing = {r["host"] for name in ("no_program", "closed_hosts") for r in db.table(name)}
        _refusing |= {r["host"] for r in db.table("world2_terms") if r["status"] == "forbidden"}
        _refusing |= {host(r["address"]) for r in db.table("blocked") if r["status"] in ("forbidden", "refuses-programs", "asked", "removed")}
        _refusing = {h.lower().removeprefix("www.") for h in _refusing} - {""}
    parts = host(url).split(".")
    return bool(PORTAL.search(host(url))) or any(".".join(parts[i:]) in _refusing for i in range(len(parts)))


def why_not(row, held=(), refused=(), shut=()):
    """"" when the logo of [row] (basis, origin_url, page_url, hash, station) may be public, else the reason.
    [held], [refused]: pairs of hash and station, from held.csv and refused.csv;
    [shut]: stations whose own site refuses: a copy of its logo elsewhere is no way around that, one with a free licence is."""
    key, basis = (row["hash"], row["station"]), row["basis"]
    if key in refused:
        return "refused by a person"
    if key in held:
        return "the site's terms forbid it"
    if refusing(row["origin_url"]) or refusing(row.get("page_url")):
        return "its host refuses programs or this use"
    if basis in FREE:
        return ""
    if row["station"] in shut:
        return "the station's site refuses programs or this use"
    if basis == "pack":
        return "from a collection without a licence"
    if basis == "radiodns":
        return "RadioDNS: the terms forbid an archive"
    if basis == "commons" or re.search(r"(^|\.)(wikipedia|wikimedia)\.org$", host(row["origin_url"])):
        return "on Wikimedia without a free licence"
    where = [host(row["origin_url"])] + ([host(row.get("page_url"))] if basis in ("web", "identification") else [])
    if any(DIRECTORY.search(h) for h in where):
        return "from a directory, store or fan page"
    return ""


def remark(row):
    """What is said about a public logo: it should be replaced first."""
    return "from an image host, uploader unknown" if row["basis"] in ("radio-browser", "web") and UPLOADS.search(host(row["origin_url"])) else ""


def read(name):
    f = os.path.join(OUT, name)
    if not os.path.exists(f):
        return []
    with open(f, encoding="utf-8", newline="") as a:
        return list(csv.DictReader(a))


def rows():
    """The rows of public.csv: (the row, the logo's row), the logo shown before the others of its station."""
    held, refused = ({(r["hash"], r["station"]) for r in read(n)} for n in ("held.csv", "refused.csv"))
    import stations
    shut = {s["id"] for v in stations.load().values() for s in v if s["website"] and refusing(s["website"])}
    of = collections.OrderedDict()
    for r in sorted(read("logos.csv"), key=lambda r: r["station"]):
        of.setdefault(r["station"], []).append(r)
    for r in sorted(read("others.csv"), key=lambda r: (r["station"], int(r["rank"]))):
        of.setdefault(r["station"], []).append(r)
    out = []
    for station, logos in sorted(of.items()):
        done = "rank" not in logos[0] and not why_not(logos[0], held, refused, shut)
        for r in logos:
            why, file = why_not(r, held, refused, shut), ""
            if "rank" not in r:
                file = "" if why else db.logo_file(station)
            elif not why and not done:
                file, done = "public/" + db.logo_file(station), True
            out.append((dict(station=station, hash=r["hash"], public="no" if why else "yes", why=why or remark(r), file=file), r))
    return out


# ---- originals that are handed out: without names, places and paths ----

def clean(data):
    """The same picture without its metadata (EXIF, XMP, comments, texts, editors' notes); the pixels are not touched."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        out, at = [data[:8]], 8
        while at + 12 <= len(data):
            n = struct.unpack(">I", data[at:at + 4])[0]
            if data[at + 4:at + 8] not in (b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"):
                out.append(data[at:at + 12 + n])
            if data[at + 4:at + 8] == b"IEND":
                break  # what is hung on behind the picture is left out too
            at += 12 + n
        return b"".join(out)
    if data[:2] == b"\xff\xd8":
        out, at, turned = [data[:2]], 2, b""
        while at + 4 <= len(data) and data[at] == 0xFF and data[at + 1] != 0xDA:
            kind, n = data[at + 1], struct.unpack(">H", data[at + 2:at + 4])[0]
            if kind == 0xFF:
                at += 1
                continue
            if kind == 0xE1 and data[at + 4:at + 8] == b"Exif":
                turned = turned or _turned(data)
            if not (kind == 0xFE or 0xE0 < kind <= 0xEF and kind not in (0xE2, 0xEE)):  # APP2: colour profile, APP14: Adobe's colour order
                out.append(data[at:at + 2 + n])
            at += 2 + n
        return b"".join(out[:1] + [turned] + out[1:]) + data[at:]
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        out, at = [], 12
        while at + 8 <= len(data):
            n = struct.unpack("<I", data[at + 4:at + 8])[0]
            part = data[at:at + 8 + n + (n & 1)]
            if part[:4] == b"VP8X":
                part = part[:8] + bytes([part[8] & ~0x0C]) + part[9:]
            if part[:4] in (b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ICCP", b"ANIM", b"ANMF"):  # not EXIF, XMP or a program's own (PSAI)
                out.append(part)
            at += 8 + n + (n & 1)
        body = b"WEBP" + b"".join(out)
        return b"RIFF" + struct.pack("<I", len(body)) + body
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return _gif(data)
    if re.match(rb"\s*(\xef\xbb\xbf)?\s*<", data[:200]):
        data = re.sub(rb"(data:image/[\w+.-]+;base64,)([^\"')]+)", _inner, data)
        for part in (rb"(?s)<(?:title|desc)\b[^>]*/>", rb"(?s)<title\b[^>]*>.*?</title\s*>", rb"(?s)<desc\b[^>]*>.*?</desc\s*>",
                     rb"""(?s)\sdata-name\s*=\s*(?:"[^"]*"|'[^']*')""",
                     rb"(?s)<!--.*?-->", rb"(?s)<metadata\b.*?</metadata\s*>", rb"(?s)<metadata\b[^>]*/>", rb"(?s)<sodipodi:namedview\b[^>]*/>",
                     rb"(?s)<sodipodi:namedview\b.*?</sodipodi:namedview\s*>", rb"""(?s)\s(?:sodipodi|inkscape):[\w-]+\s*=\s*(?:"[^"]*"|'[^']*')""",
                     rb"""(?s)\s[\w:]*href\s*=\s*(?:"file:[^"]*"|'file:[^']*')"""):
            data = re.sub(part, b"", data)
    return data


def _inner(m):
    """A picture inside an SVG, cleaned as well."""
    try:
        was = base64.b64decode(re.sub(rb"\s|&#\w+;|%0[aAdD]", b"", m[2]), validate=True)
    except ValueError:
        return m[0]
    new = clean(was)
    return m[0] if new == was else m[1] + base64.b64encode(new)


def _gif(data):
    """A GIF without comments, programs' own blocks (XMP, paths) and what is hung on behind it; loop count and colour profile stay."""
    def after(at):
        while data[at]:
            at += 1 + data[at]
        return at + 1

    def table(flags):
        return 3 << (flags & 7) + 1 if flags & 0x80 else 0
    at = 13 + table(data[10])
    out = [data[:at]]
    try:
        while data[at] != 0x3B:
            if data[at] == 0x21:
                end = after(at + 2)
                keep = data[at + 1] in (0xF9, 0x01) or data[at + 1] == 0xFF and data[at + 3:at + 14] in (b"NETSCAPE2.0", b"ANIMEXTS1.0", b"ICCRGBG1012")
            elif data[at] == 0x2C:
                end, keep = after(at + 11 + table(data[at + 9])), True
            else:
                break
            if keep:
                out.append(data[at:end])
            at = end
    except IndexError:  # cut off: up to the last whole block
        pass
    return b"".join(out) + b";"


def _turned(data):
    """An EXIF part that says nothing but how the picture is turned, when it is."""
    from PIL import Image
    with Image.open(io.BytesIO(data), formats=("JPEG",)) as im:
        way = im.getexif().get(0x0112, 1)
    if way in (None, 0, 1):
        return b""
    e = Image.Exif()
    e[0x0112] = way
    e = e.tobytes()
    e = e if e[:4] == b"Exif" else b"Exif\0\0" + e
    return b"\xff\xe1" + struct.pack(">H", len(e) + 2) + e


def smaller(data, end):
    """(picture, its ending): a PNG or ICO as lossless WebP, when that is smaller and every pixel, the invisible ones too, stays the same."""
    from PIL import Image
    if end not in ("png", "ico"):
        return data, end
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "ICO")) as im:
            if getattr(im, "n_frames", 1) > 1 or im.mode not in ("1", "L", "LA", "P", "RGB", "RGBA") or max(im.size) > 16383 or im.width * im.height > 40_000_000:
                return data, end
            was, icc = im.convert("RGBA"), im.info.get("icc_profile")
        b = io.BytesIO()
        was.save(b, "WEBP", lossless=True, exact=True, quality=100, method=4, **({"icc_profile": icc} if icc else {}))
        with Image.open(b, formats=("WEBP",)) as im:
            same = im.size == was.size and im.convert("RGBA").tobytes() == was.tobytes()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return data, end
    return (b.getvalue(), "webp") if same and len(b.getvalue()) < len(data) else (data, end)


def ready(job):
    """One original, cleaned and as small as it gets, written: (its name, bytes before, bytes after)."""
    source, folder = job
    with open(source, "rb") as f:
        was = f.read()
    data, end = smaller(clean(was), source.rsplit(".", 1)[1])
    name = hashlib.sha256(data).hexdigest()[:16] + "." + end
    os.makedirs(os.path.join(folder, name[:2]), exist_ok=True)
    with open(os.path.join(folder, name[:2], name), "wb") as f:
        f.write(data)
    return name[:2] + "/" + name, len(was), len(data)


def offer(folder):
    """The originals of the public logos, cleaned, named like the others by their content, with their own originals.csv
    (`format`: what the server gave)."""
    original, out = {r["hash"]: r for r in read("originals.csv")}, {}
    for p, _ in rows():
        r = original.get(p["hash"])
        if p["public"] == "yes" and r:
            out[p["hash"]] = r
    out = [out[h] for h in sorted(out)]
    with futures.ProcessPoolExecutor(quiet.WORKERS) as pool:
        done = list(pool.map(ready, [(os.path.join(OUT, "originals", *r["original"].split("/")), folder) for r in out], chunksize=20))
    with open(os.path.join(folder, "originals.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, "hash original format origin_url fetched exact".split(), lineterminator="\n")
        w.writeheader()
        w.writerows(dict(r, original=name, format=r["original"].rsplit(".", 1)[1]) for r, (name, _, _) in zip(out, done))
    print("%d originals of public logos: %.1fMB as kept here, %.1fMB in %s; %d of %d PNG and ICO became WebP" % (
        len(out), sum(d[1] for d in done) / 1e6, sum(d[2] for d in done) / 1e6, folder,
        sum(n.endswith(".webp") and r["original"][-3:] in ("png", "ico") for r, (n, _, _) in zip(out, done)), sum(r["original"][-3:] in ("png", "ico") for r in out)))


def report():
    every = rows()
    shown = [(p, r) for p, r in every if "rank" not in r]
    print("%d logos shown, %d of them public; all with the runners-up: %d, %d public" % (
        len(shown), sum(p["public"] == "yes" for p, _ in shown), len(every), sum(p["public"] == "yes" for p, _ in every)))
    for name, some in (("shown", shown), ("all", every)):
        print(name + ": " + ", ".join("%s %d" % x for x in collections.Counter(p["why"] for p, _ in some if p["why"]).most_common()))
    have, public = {p["station"] for p, _ in every}, {p["station"] for p, _ in every if p["public"] == "yes"}
    print("stations: %d with a logo, %d with a public one (%d by a runner-up), %d without a public one" % (
        len(have), len(public), sum(p["file"].startswith("public/") for p, _ in every), len(have - public)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    offer(sys.argv[2]) if sys.argv[1:2] == ["offer"] else report()
