"""Radio station articles of the English Wikipedia: what their infoboxes say. Facts only, no text.

    python tools/importers/wikipedia.py <folder of saved pages (.html.gz)> <out.json>

The pages are /wiki/<article>, which robots.txt allows (docs/CONTRACT.md), one a second. Their HTML carries the infobox as it was
typed in (data-mw), so the parameters are read by name."""
import gzip
import html
import json
import os
import re
import sys

BOX = re.compile(r"^\s*infobox (radio station|radio|broadcast)\b", re.I)
FIELDS = ("name", "callsign", "call_letters", "branding", "frequency", "city", "area", "format", "language", "owner", "licensee", "website", "facility_id",
          "airdate", "sister_stations", "affiliations", "subchannels")


def plain_text(wikitext):
    """Wiki markup -> text; list items separated by " | "."""
    t = re.sub(r"<!--.*?-->", "", wikitext or "", flags=re.S)
    t = re.sub(r"<ref[^>/]*/>|<ref.*?</ref>|<ref[^>]*>.*$", "", t, flags=re.S | re.I)
    t = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", t, flags=re.I)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", t)
    for _ in range(6):  # innermost templates first
        new = re.sub(r"\{\{([^{}]*)\}\}", _template, t)
        if new == t:
            break
        t = new
    t = re.sub(r"<br\s*/?>|\n\s*[*#]|\n", " | ", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("'''", "").replace("''", "").replace(" ", " ")
    t = re.sub(r"\s+", " ", t)
    return " | ".join(p for p in (x.strip(" ,;") for x in t.split(" | ")) if p)


def _template(m):
    parts = [p.strip() for p in m.group(1).split("|")]
    name, args = parts[0].lower(), [p for p in parts[1:] if not re.match(r"^\w+\s*=", p)]
    if name in ("ubl", "unbulleted list", "plainlist", "hlist", "plain list", "flatlist", "ublist", "cslist", "br separated entries"):
        return " | ".join(args)
    if name in ("lang", "langr", "langx", "nihongo", "transl", "lang-es", "lang-fr") and args:
        return args[-1]
    if name in ("url", "official url", "official website"):
        return args[0] if args else "{official}"
    if name in ("nowrap", "small", "abbr", "nobold", "noitalic", "sic", "big", "smaller", "nobr", "frequency", "color") and args:
        return " ".join(args[:2]) if name == "frequency" else args[0]
    if name in ("dash", "ndash", "snd", "spnd", "spaced ndash", "en dash"):
        return " - "
    if name == "!":
        return " | "
    if name in ("·", "bullet", "•", "dot"):
        return " | "
    return ""


def boxes(page):
    """The station infoboxes of a page: {parameter: wikitext}"""
    for m in re.finditer(r"data-mw='(\{\"parts\":\[.*?\})'", page, re.S):
        if not re.search(r"infobox (radio|broadcast)", m.group(1)[:400], re.I):
            continue
        try:
            parts = json.loads(html.unescape(m.group(1)))["parts"]
        except ValueError:
            continue
        for p in parts:
            t = p.get("template") if isinstance(p, dict) else None
            if t and BOX.match(t["target"].get("wt", "")):
                yield {k.strip().lower().replace(" ", "_"): v.get("wt", "") for k, v in t["params"].items()}


def site_of(wikitext, page):
    """The address of the website row: as typed, else as the page shows it (taken from Wikidata)."""
    m = re.search(r"https?://[^\s|\]}<]+", wikitext or "")
    if m:
        return m.group(0)
    m = re.search(r"\{\{\s*(?:url|official ?(?:url|website))\s*\|\s*(?:1\s*=\s*)?([\w.-]+\.[a-z]{2,}[^\s|}]*)", wikitext or "", re.I)
    if m:
        return "http://" + m.group(1)
    m = re.search(r">\s*Website\s*</th>\s*<td[^>]*>(.*?)</td>", page, re.S)
    if m:
        m = re.search(r'href="(https?://(?!en\.wikipedia|www\.wikidata)[^"]+)"', m.group(1))
    return html.unescape(m.group(1)) if m else ""


def read(folder):
    for f in sorted(os.listdir(folder)):
        page = gzip.open(os.path.join(folder, f)).read().decode("utf-8", "replace")
        if re.search(r"fm(?:list|scan)[.]org", page, re.I):  # it rests on a list we may not use
            continue
        title = re.search(r"<title>(.*?) - Wikipedia</title>", page)
        item = re.search(r'"wgWikibaseItemId":"(Q\d+)"', page)
        for n, box in enumerate(boxes(page)):
            out = {k: plain_text(box[k]) for k in FIELDS if box.get(k)}
            out["website"] = site_of(box.get("website", ""), page)
            out.update(title=html.unescape(title.group(1)) if title else "", item=item.group(1) if item and n == 0 else "")
            yield {k: v for k, v in out.items() if v}


if __name__ == "__main__":
    found = list(read(sys.argv[1]))
    with open(sys.argv[2], "w", encoding="utf-8") as out:
        json.dump(found, out, ensure_ascii=False, indent=0)
    print(len(found), "infoboxes")
