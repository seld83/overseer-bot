import unicodedata
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageDraw, ImageFont

FONT_DIR = Path(__file__).parent.parent / "fonts"
FALLBACKS = ["NotoSans", "NotoSansMath", "NotoSansSymbols", "NotoSansSymbols2", "NotoEmoji", "NotoSansJP", "NotoSansKR",
             "NotoSansSC", "NotoSansArabic", "NotoSansHebrew", "NotoSansThai", "NotoSansDevanagari"]


@lru_cache(maxsize=64)
def cmap(path: str) -> frozenset:
    try:
        f = TTFont(path, lazy=True, fontNumber=0)
        return frozenset(f.getBestCmap() or {})
    except Exception:
        return frozenset()


@lru_cache(maxsize=256)
def fallback_font(name: str, size: int):
    f = ImageFont.truetype(str(FONT_DIR / f"{name}.ttf"), size)
    try:
        f.set_variation_by_name("Bold")
    except Exception:
        pass
    return f


def covers(f, ch) -> bool:
    return ord(ch) in cmap(getattr(f, "path", "") or "")


def runs(text: str, f):
    """Split text into (piece, font) runs so every character uses a font that has it."""
    if not isinstance(f, ImageFont.FreeTypeFont) or all(covers(f, c) or c.isspace() for c in text):
        return [(text, f)]
    out = []
    for ch in text:
        if out and (ch.isspace() or unicodedata.category(ch) in ("Mn", "Me", "Cf")) and not covers(f, ch):
            out[-1][0].append(ch)
            continue
        use = f
        if not covers(f, ch):
            use = next((fallback_font(n, int(f.size)) for n in FALLBACKS if (FONT_DIR / f"{n}.ttf").exists()
                        and ord(ch) in cmap(str(FONT_DIR / f"{n}.ttf"))), None)
            if use is None:
                plain = unicodedata.normalize("NFKC", ch)
                ch, use = (plain, f) if plain != ch and all(covers(f, c) for c in plain) else (ch, f)
        if out and out[-1][1] is use:
            out[-1][0].append(ch)
        else:
            out.append([[ch], use])
    return [("".join(p), u) for p, u in out]


class RichDraw(ImageDraw.ImageDraw):
    def text(self, xy, text, fill=None, font=None, anchor=None, *args, **kw):
        parts = runs(text, font) if isinstance(text, str) and "\n" not in text else [(text, font)]
        if len(parts) == 1 or anchor not in (None, "la"):
            return super().text(xy, text, fill, font, anchor, *args, **kw)
        x, y = xy
        base = y + font.getmetrics()[0]
        for piece, f in parts:
            super().text((x, base), piece, fill, f, "ls", *args, **kw)
            x += super().textlength(piece, font=f)

    def textlength(self, text, font=None, *args, **kw):
        if not isinstance(text, str):
            return super().textlength(text, font, *args, **kw)
        return sum(super(RichDraw, self).textlength(p, font=f, *args, **kw) for p, f in runs(text, font))

    def textbbox(self, xy, text, font=None, anchor=None, *args, **kw):
        parts = runs(text, font) if isinstance(text, str) and "\n" not in text else [(text, font)]
        if len(parts) == 1 or anchor not in (None, "la"):
            return super().textbbox(xy, text, font, anchor, *args, **kw)
        top = super().textbbox(xy, "Hg", font, anchor, *args, **kw)
        return (xy[0], top[1], xy[0] + self.textlength(text, font=font), top[3])
