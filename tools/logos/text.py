"""Names of stations, compared strictly: letters and digits only, no accents, no case."""
import re
import unicodedata

CALL_COUNTRIES = ("US", "CA", "MX")
STREAM = re.compile(r"\b(AAC\+?|MP3|HLS|OGG|OPUS|FLAC)(\s*\d{2,3}\b)?|\b\d{2,3}\s?k(bps|bit/?s?)?\b|\bkbps\b", re.I)
STREAM_WORDS = re.compile(r"\b(HD|HQ|LQ|live\s?stream|web\s?stream|stream|live|online|en vivo|ao vivo|en directo)\b", re.I)
HD_SIDE = re.compile(r"\bHD\s?[2-9]\b", re.I)
CALL = re.compile(r"\b([KW][A-Z]{2,3}|C[BFGHIJKY][A-Z]{2}|X[EH][A-Z]{2,5})(?=\b|-(?:FM|AM|LP|TV|HD))")
MHZ = re.compile(r"(?<![0-9.,])(\d{2,3})[.,](\d)\d?(?![0-9])")
# Words that say nothing about which station it is.
EMPTY = set("""radio fm am dab the la le les el il los das der die station stereo hd live de of and a en di do da das dos web online
tv media network 1 2 3 4 5 radyo radijo radyjo raadio rádio radios music musik musica news sound hits hit emisora broadcasting
stream official home homepage site index welcome www com listen""".split())


def fold(s):
    s = unicodedata.normalize("NFKD", s or "").casefold()
    return "".join(c for c in s if not unicodedata.combining(c)).replace("ß", "ss").replace("ø", "o").replace("ł", "l").replace("đ", "d")


def cjk(s):
    """Chinese names carry their town: the name alone tells the station."""
    return bool(re.search(r"[一-鿿]", s or ""))


def same(name):
    """The form two names are compared in."""
    return "".join(c for c in fold((name or "").replace("+", " plus ").replace("&", " and ")) if c.isalnum())


def plain(name):
    """[same] of a stream directory's name, without what it adds about the stream."""
    n = re.sub(r"\([^)]*\)|\[[^\]]*]", " ", name or "")
    return same(STREAM_WORDS.sub(" ", STREAM.sub(" ", n)))


def tokens(name):
    return [t for t in re.split(r"[^\w]+", fold(name).replace("_", " ")) if t]


def telling(name):
    """The words of a name that tell stations apart; all of its words when none does ("Radio 1")."""
    t = tokens(name)
    return [x for x in t if x not in EMPTY and len(x) > 1] or t


def within(a, b):
    """True when [a]'s letters stand in [b] as whole words ("BBC Radio 1" is not in "BBC Radio 1Xtra")."""
    x, y, ends = same(a), "", {0}
    for t in tokens((b or "").replace("+", " plus ").replace("&", " and ")):
        y += same(t)
        ends.add(len(y))
    at = y.find(x)
    while at >= 0:
        if at in ends and at + len(x) in ends:
            return True
        at = y.find(x, at + 1)
    return False


def agree(a, b):
    """True when two names may mean one station: the same, one inside the other, or all telling words of one in the other.
    Their numbers must be the same ones."""
    x, y = same(a), same(b)
    if not x or not y:
        return False
    if x == y:
        return True
    if digits(a) != digits(b):
        return False
    if min(len(x), len(y)) >= 4 and (telling(a) != ["radio"] and within(a, b) or telling(b) != ["radio"] and within(b, a)):
        return True
    s, t = set(telling(a)), set(telling(b))
    return s <= t or t <= s


def child(name, parent):
    """True when [name] is [parent]'s with more words: "Antenne Bayern 80er" of "Antenne Bayern", never "BBC Radio 1" of "BBC Radio 2"."""
    need = set(telling(parent)) | set(re.findall(r"\d+", parent or ""))
    return bool(need - EMPTY) and need <= set(tokens(name))


def digits(name):
    """The numbers in a name: "Radio 2" is never "Radio 3"."""
    return set(re.findall(r"\d+", name or ""))


FILL = {"fm", "am", "radio", "emisora", "la", "the", "stereo", "estereo", "de"}


def core(name):
    """[plain] without a frequency and the words every station uses: only good together with the frequency itself."""
    n = re.sub(r"\([^)]*\)|\[[^\]]*]", " ", MHZ.sub(" ", STREAM_WORDS.sub(" ", STREAM.sub(" ", name or ""))))
    return "".join(same(t) for t in tokens(n) if t not in FILL and t not in ("mhz", "khz"))


def mhz(khz):
    return "%d.%d" % (int(khz) // 1000, int(khz) % 1000 // 100)


def frequencies(text):
    return {"%s.%s" % m for m in MHZ.findall(text or "") if 64 <= int(m[0]) <= 108}


def pi_of_call(call):
    """The RDS code of a US call sign of four letters (NRSC-4-B annex D); None for the special three-letter table."""
    if not re.fullmatch(r"[KW][A-Z]{3}", call or ""):
        return None
    a, b, c = (ord(x) - 65 for x in call[1:])
    return "%04X" % ((4096 if call[0] == "K" else 21672) + a * 676 + b * 26 + c)
