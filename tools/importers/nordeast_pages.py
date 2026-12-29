"""Pages of broadcasters: fetched once into the cache (robots.txt respected, one request a second), as plain text, with the FM frequencies on them."""
import hashlib
import html
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import cached  # noqa: E402
import polite  # noqa: E402

FREQ = re.compile(r"(?<![\d.,])(?:8[789]|9\d|10[0-8])[.,]\d{1,2}(?![\d%])")


def file_of(url):
    return cached("web", hashlib.md5(url.encode()).hexdigest() + ".html")


def get(url):
    """The page, "" when it cannot or may not be read."""
    path = file_of(url)
    if os.path.exists(path):
        return open(path, encoding="utf-8").read()
    os.makedirs(cached("web"), exist_ok=True)
    text = ""
    try:
        why = polite.why_not(url)
        if why:
            print("  not read:", url, why)
            return ""
        time.sleep(1)
        text = polite.read(url, timeout=20).decode("utf-8", "replace")
    except Exception as e:  # A dead site is a normal answer here.
        print("  no page:", url, str(e)[:60])
    open(path, "w", encoding="utf-8", newline="").write(text)
    return text


def plain(url):
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", get(url))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def on_page(url):
    """The FM frequencies in kHz that the page names."""
    return {round(float(f.replace(",", ".")) * 1000) for f in FREQ.findall(plain(url))}
