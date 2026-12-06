import re
import unicodedata

# Seed list kept intentionally lenient: only slurs and clearly explicit terms.
SEED_WORDS = {
    ("slur", "severe"): [
        "nigger", "nigga", "niggers", "faggot", "fag", "tranny", "chink", "spic", "kike", "wetback",
        "gook", "beaner", "sandnigger", "raghead", "towelhead", "jigaboo", "porch monkey", "paki",
        "retard", "zipperhead", "golliwog", "shemale", "coonass",
    ],
    ("nsfw", "severe"): ["lolicon", "shotacon", "child porn", "cheese pizza cp", "pedophile porn"],
    ("nsfw", "mild"): [
        "blowjob", "handjob", "cumshot", "creampie", "gangbang", "pornhub", "xvideos", "xhamster",
        "onlyfans leak", "deepthroat", "rimjob", "bukkake", "jerk off", "jack off", "cum dump",
    ],
}

LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i", "|": "i"})
SPACED = re.compile(r"(?<![a-z])(?:[a-z][\s._\-*~]+){3,}[a-z](?![a-z])")


NO_SPACE_SCRIPTS = re.compile("[\u0E00-\u0EFF\u1000-\u109F\u1780-\u17FF\u3040-\u30FF\u3400-\u9FFF\uAC00-\uD7AF]")


def normalize(text: str) -> str:
    out = []
    for c in unicodedata.normalize("NFKD", text):
        if unicodedata.combining(c) and out and out[-1].isascii():
            continue
        out.append(c)
    return "".join(out).lower().translate(LEET)


def squeeze(text: str) -> str:
    return re.sub(r"(.)\1+", r"\1", text)


def compile_word(word: str):
    w = normalize(word).strip()
    if not any(ch.isalnum() for ch in word) or not any(ch.isalnum() for ch in w):
        return None
    if NO_SPACE_SCRIPTS.search(w):
        rx = re.compile(re.escape(w))
        return rx, rx
    body = r"\s+".join(re.escape(p) for p in w.split())
    sq = r"\s+".join(re.escape(squeeze(p)) for p in w.split())
    suffix = r"(?:s|es|z|ed|ing)?" if w.isascii() else ""
    return (re.compile(rf"(?<![^\W\d_]){body}{suffix}(?![^\W\d_])"),
            re.compile(rf"(?<![^\W\d_]){sq}{suffix}(?![^\W\d_])"))


def find_hit(text: str, compiled: list, adult: bool):
    """compiled: list of (normal_re, squeezed_re, doc). Returns the matching doc or None."""
    n = normalize(text)
    s = squeeze(n)
    joined = " ".join(re.sub(r"[^a-z]", "", m.group(0)) for m in SPACED.finditer(n))
    for rx, rsq, doc in compiled:
        if adult and doc.get("severity") != "severe":
            continue
        if rx.search(n) or rsq.search(s) or (joined and rx.search(joined)):
            return doc
    return None
