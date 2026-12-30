"""Untrusted pictures: decoding with limits, cleaning and drawing SVG, the master, the pack's WebP, its background hint
and its perceptual hash."""
import base64
import hashlib
import io
import os
import re
import subprocess
import threading
import warnings
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageCms, ImageOps

FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "ICO", "BMP", "AVIF")
MAX_BYTES, MAX_SIDE, MAX_PIXELS = 5_000_000, 8000, 40_000_000
MASTER = 1024
# FROZEN (docs/UPDATES.md): an app keys a picture by the SHA-256 of its WebP, so other values here make every app load every picture again.
PACK, QUALITY = 512, 80  # the only place for the size (at most) and quality of the published pictures; after a change: repack.py
SMALLEST, SMALL = 64, 128  # below 64px never; below 128px only when nothing else exists
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
warnings.simplefilter("ignore")


class Refused(Exception):
    pass


# ---- SVG ----

SVG, XLINK = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"
ELEMENTS = set("""svg g path rect circle ellipse line polyline polygon defs use symbol linearGradient radialGradient stop clipPath
mask pattern marker switch style image filter feGaussianBlur feOffset feBlend feColorMatrix feComposite feFlood feMerge feMergeNode
feComponentTransfer feFuncR feFuncG feFuncB feFuncA feMorphology feDropShadow title""".split())
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)
_render = threading.Semaphore(4)


def looks_svg(data):
    head = data[:3000].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return head.startswith(b"<") and b"<svg" in data[:20000].lower() and not head.startswith(b"<!doctype html")


def _style_ok(css):
    """CSS that can only draw: no import, no address but a fragment of the file."""
    low = css.lower().replace(" ", "")
    if "@import" in low or "expression(" in low or "javascript:" in low or "\\" in low:
        return False
    return all(u.strip("'\"").startswith("#") for u in re.findall(r"url\(([^)]*)\)", low))


def clean_svg(data):
    """The drawing alone: known elements, no scripts, events, texts or addresses outside the file; Refused otherwise."""
    if data[:2] == b"\x1f\x8b" or len(data) > MAX_BYTES:
        raise Refused("svg size")
    if data.count(b"<!ENTITY") > 40 or re.search(rb"<!ENTITY[^>]*\b(SYSTEM|PUBLIC)\b", data) or re.search(rb"<!ENTITY[^>]*&", data):
        raise Refused("svg entities")
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, ValueError, LookupError):
        raise Refused("svg syntax")
    if root.tag not in ("{%s}svg" % SVG, "svg"):
        raise Refused("not svg")

    def walk(e, depth):
        if depth > 60:
            raise Refused("svg depth")
        out = ET.Element("{%s}%s" % (SVG, e.tag.split("}")[-1]))
        if out.tag.endswith("}a"):
            out.tag = "{%s}g" % SVG
        for k, v in e.attrib.items():
            name = k.split("}")[-1]
            low = name.lower()
            if low.startswith("on") or (k.startswith("{") and not k.startswith(("{%s}" % XLINK, "{http://www.w3.org/XML/"))):
                continue
            if low in ("href", "src"):
                m = re.fullmatch(r"\s*data:image/(png|jpe?g);base64,([A-Za-z0-9+/=\s]*)", v)
                if not v.startswith("#"):
                    if not m or not e.tag.endswith("}image"):
                        continue
                    try:
                        inner = decode(base64.b64decode(m[2]), svg=False)
                    except (Refused, ValueError):
                        raise Refused("svg picture")
                    b = io.BytesIO()
                    inner.save(b, "PNG")
                    v = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
                out.set("{%s}href" % XLINK, v)
                continue
            if low in ("base", "class", "id") or _style_ok(v):
                if low != "base":
                    out.set(k if k.startswith("{") else name, v)
        for c in e:
            if not isinstance(c.tag, str):
                continue
            kind = c.tag.split("}")[-1]
            ours = not c.tag.startswith("{") or c.tag.startswith("{%s}" % SVG)
            if ours and kind in ("text", "foreignObject"):
                # Drawn with a font of this machine it would not be the station's logo.
                if "".join(c.itertext()).strip():
                    raise Refused("svg text")
                continue
            if ours and (kind in ELEMENTS or kind == "a") and kind != "title":
                new = walk(c, depth + 1)
                if kind == "style":
                    css = "".join(c.itertext())
                    css = re.sub(r"@font-face\s*{[^}]*}", "", css)
                    if not _style_ok(css):
                        raise Refused("svg style")
                    new.text = css
                out.append(new)
        return out
    clean = walk(root, 0)
    n = sum(1 for _ in clean.iter())
    if n < 2 or n > 20000:
        raise Refused("svg elements")
    if not clean.get("viewBox"):
        size = [re.match(r"\s*([\d.]+)\s*(px)?\s*$", clean.get(k, "")) for k in ("width", "height")]
        if all(size):
            clean.set("viewBox", "0 0 %s %s" % (size[0][1], size[1][1]))
    return ET.tostring(clean, encoding="utf-8")


def draw_svg(clean, side=MASTER):
    """[clean] as a picture, its longest side [side]: librsvg, without network, as nobody, with limits (in WSL on Windows)."""
    tool = ["rsvg-convert", "--keep-aspect-ratio", "-w", str(side), "-h", str(side), "-f", "png"]
    cage = ["unshare", "-n", "setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--no-new-privs",
            "prlimit", "--as=2000000000", "--cpu=15", "--nofile=64"]
    cmd = ["wsl.exe", "-d", "Ubuntu-24.04", "-u", "root", "--"] + cage + tool if os.name == "nt" else tool
    with _render:
        try:
            r = subprocess.run(cmd, input=clean, capture_output=True, timeout=180)
        except subprocess.TimeoutExpired:
            raise Refused("svg time")
    if r.returncode or not r.stdout.startswith(b"\x89PNG"):
        raise Refused("svg drawing")
    return decode(r.stdout, svg=False)


# ---- decoding ----

def decode(data, svg=True):
    """The first frame as RGBA in sRGB."""
    if svg and looks_svg(data):
        return draw_svg(clean_svg(data))
    if len(data) > MAX_BYTES * 4:
        raise Refused("bytes")
    try:
        im = Image.open(io.BytesIO(data), formats=FORMATS)
        if im.format == "ICO":
            im.size = max(im.info.get("sizes", {im.size}))
        if max(im.size) > MAX_SIDE or im.width * im.height > MAX_PIXELS:
            raise Refused("dimensions")
        im.load()
        im = ImageOps.exif_transpose(im)
        profile = im.info.get("icc_profile")
        if im.mode in ("I;16", "I", "F"):
            im = im.convert("I").point(lambda x: x / 256).convert("L")
        if im.mode == "CMYK" and not profile:
            im = im.convert("RGB")
        if profile and im.mode in ("RGB", "RGBA", "CMYK", "L"):
            try:
                alpha = im.getchannel("A") if im.mode == "RGBA" else None
                im = ImageCms.profileToProfile(im if alpha is None else im.convert("RGB"), ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                               ImageCms.createProfile("sRGB"), outputMode="RGB")
                if alpha is not None:
                    im.putalpha(alpha)
            except (ImageCms.PyCMSError, OSError, ValueError):
                pass
        im = im.convert("RGBA")
        im.info = {}
        return im
    except Refused:
        raise
    except Exception as e:
        raise Refused("not a picture: " + type(e).__name__)


# ---- looking at it ----

def luminance(rgb):
    c = rgb.astype(np.float32) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def contrast(a, b):
    return (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)


BLACK = 0.011  # luminance of #1C1C1E, a dark theme's ground
WHITE = 1.0


def hexa(rgb):
    return "#%02X%02X%02X" % tuple(int(round(float(x))) for x in rgb)


def background(im):
    """(bg, plate, tile): where the picture can stand. Judged by its outline: what touches the ground must differ from it."""
    small = im.copy()
    small.thumbnail((192, 192), Image.BOX)
    a = np.asarray(small)
    a = np.pad(a, ((1, 1), (1, 1), (0, 0)))
    alpha = a[..., 3]
    ink = alpha >= 128
    inside = a[1:-1, 1:-1]
    edge = np.concatenate([inside[0], inside[-1], inside[:, 0], inside[:, -1]])
    solid = edge[..., 3] >= 200
    if solid.mean() >= 0.97:
        rgb = edge[solid][:, :3].astype(float)
        mid = np.median(rgb, 0)
        even = (np.abs(rgb - mid).max(1) <= 24).mean() >= 0.9
        return "any", hexa(mid) if even else "", True
    out = np.zeros_like(ink)
    for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        out |= np.roll(~ink, (dy, dx), (0, 1))
    line = ink & out
    if not line.any():
        return "any", "", False
    lum = luminance(a[line][:, :3])
    on_white, on_black = (contrast(lum, WHITE) < 1.5).mean(), (contrast(lum, BLACK) < 1.5).mean()
    if on_white <= 0.15 and on_black <= 0.15:
        return "any", "", False
    if on_black >= on_white:
        return "light", "#FFFFFF", False
    return "dark", "#1C1C1E", False


def content(im):
    """The part of the picture that says something: without transparent or one-coloured margins."""
    a = np.asarray(im.convert("RGBA")).astype(np.int16)
    if (a[..., 3] < 128).mean() > 0.02:
        seen = a[..., 3] >= 64
    else:
        corner = np.median(np.stack([a[0, 0], a[0, -1], a[-1, 0], a[-1, -1]]), 0)
        seen = np.abs(a - corner)[..., :3].max(2) > 24
    ys, xs = np.where(seen.any(1))[0], np.where(seen.any(0))[0]
    if not len(ys):
        return im
    return im.crop((int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1))


def flatten(im, colour):
    out = Image.new("RGBA", im.size, colour)
    out.alpha_composite(im)
    return out.convert("RGB")


def phash(im):
    """128 bits: where the content gets clearly lighter to the right and downwards, on a 9x9 grid. The same logo with other
    margins or another size stays within a few bits; flat areas give no accidental bits."""
    c = content(im)
    bg = background(im)[0]
    g = np.asarray(flatten(c, (28, 28, 30, 255) if bg == "dark" else (255, 255, 255, 255)).convert("L").resize((9, 9), Image.BOX), np.int16)
    bits = np.concatenate([(g[:8, 1:] - g[:8, :8] > 8).flatten(), (g[1:, :8] - g[:8, :8] > 8).flatten()])
    return "%032x" % int("".join("1" if b else "0" for b in bits), 2)


def distance(a, b):
    return (int(a, 16) ^ int(b, 16)).bit_count()


def faults(im):
    """Why the picture cannot be a logo: empty, one colour, a photo ("" = it can)."""
    s = im.copy()
    s.thumbnail((160, 160), Image.BOX)
    a = np.asarray(s).astype(np.int16)
    ink = a[..., 3] >= 64
    if ink.mean() < 0.01:
        return "empty"
    if ink.all() or a[..., 3].std() < 4:
        if a[..., :3].reshape(-1, 3).std(0).max() < 6:
            return "one colour"
    if ink.mean() > 0.95 and min(a.shape[:2]) > 8:
        near = (np.abs(np.diff(a[..., :3], axis=1)).max(2) <= 3).mean()
        if near < 0.22:
            return "photo"
    return ""


def flatness(im):
    s = im.copy()
    s.thumbnail((160, 160), Image.BOX)
    a = np.asarray(s).astype(np.int16)
    return float((np.abs(np.diff(a[..., :3], axis=1)).max(2) <= 3).mean())


# ---- what is kept ----

def square(im, side=PACK):
    """Whole on a square transparent canvas of at most [side], never enlarged: a small picture's canvas is its longer side."""
    side = min(side, max(im.size))
    scale = side / max(im.size)
    size = tuple(max(1, round(x * scale)) for x in im.size)
    if size != im.size:
        # Resized with its colours multiplied by alpha, so no fringe of hidden colour appears.
        im = im.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.paste(im, ((side - size[0]) // 2, (side - size[1]) // 2))
    return out


def webp(im):
    """The pack's picture: at QUALITY, or lossless when that is smaller."""
    best = None
    for kw in (dict(quality=QUALITY, method=6), dict(lossless=True, quality=60, method=4)):
        b = io.BytesIO()
        im.save(b, "WEBP", **kw)
        if best is None or b.tell() < len(best):
            best = b.getvalue()
    return best


def smaller(data, side):
    """-> (WebP, width, height) of a published picture at no more than [side]; as it is when it is that small already."""
    im = Image.open(io.BytesIO(data))
    if max(im.size) <= side:
        return data, *im.size
    im = square(im.convert("RGBA"), side)
    return webp(im), *im.size


def master(data):
    """(master's bytes, its extension, the picture, the longest side the source really had)."""
    if looks_svg(data):
        clean = clean_svg(data)
        return clean, "svg", draw_svg(clean), 4096
    im = decode(data)
    side = max(im.size)
    if side > MASTER:
        im = im.convert("RGBa")
        im.thumbnail((MASTER, MASTER), Image.LANCZOS)
        im = im.convert("RGBA")
    b = io.BytesIO()
    if data[:3] == b"\xff\xd8\xff":
        im.convert("RGB").save(b, "JPEG", quality=95, subsampling=0)
        ext = "jpg"
        im = decode(b.getvalue())
    else:
        (im if np.asarray(im)[..., 3].min() < 255 else im.convert("RGB")).save(b, "WEBP", lossless=True, quality=60, method=4)
        ext = "webp"
    return b.getvalue(), ext, im, side


def name_of(data):
    return hashlib.sha256(data).hexdigest()[:16]


def colour_distance(a, b):
    """How far two pictures' colours are apart, 0-255, on a grey ground at 16x16."""
    x, y = (np.asarray(flatten(content(i), (128, 128, 128, 255)).resize((16, 16), Image.BOX), np.float32) for i in (a, b))
    return float(np.abs(x - y).mean())
