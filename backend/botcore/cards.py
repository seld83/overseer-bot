import io
import random
import re
from pathlib import Path

import aiohttp
from .richtext import RichDraw
from PIL import Image, ImageFont, ImageOps, ImageSequence

FONT_DIR = Path(__file__).parent.parent / "fonts"
EMOJI_CACHE: dict = {}
INK = (74, 58, 110)
GRADIENTS = [((255, 214, 230), (222, 210, 255)), ((210, 240, 230), (255, 228, 210)), ((214, 232, 255), (255, 214, 238))]


def font(name, size, var=None):
    f = ImageFont.truetype(str(FONT_DIR / f"{name}.ttf"), size)
    if var:
        try:
            f.set_variation_by_name(var)
        except Exception:
            pass
    return f


def hex_rgb(h, default=(200, 190, 230)):
    h = (h or "").lstrip("#")
    if len(h) != 6:
        return default
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def gradient(w, h, c1, c2):
    base = Image.new("RGB", (w, h), c1)
    top = Image.new("RGB", (w, h), c2)
    g = Image.linear_gradient("L")
    mask = Image.blend(g.resize((w, h)), g.rotate(90).resize((w, h)), 0.5)
    return Image.composite(top, base, mask).convert("RGBA")


def heart(d, x, y, s, fill):
    r = s // 4
    d.ellipse([x - 2 * r, y - r, x, y + r], fill=fill)
    d.ellipse([x, y - r, x + 2 * r, y + r], fill=fill)
    d.polygon([(x - 2 * r + 1, y + r // 3), (x + 2 * r - 1, y + r // 3), (x, y + 2 * r + r // 2)], fill=fill)


def sparkle(d, x, y, s, fill):
    d.polygon([(x, y - s), (x + s // 4, y - s // 4), (x + s, y), (x + s // 4, y + s // 4),
               (x, y + s), (x - s // 4, y + s // 4), (x - s, y), (x - s // 4, y - s // 4)], fill=fill)


def decorate(img, seed):
    rnd = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = RichDraw(layer)
    w, h = img.size
    for _ in range(26):
        x, y, s = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(10, 34)
        col = rnd.choice([(255, 255, 255, 150), (255, 182, 210, 140), (200, 180, 255, 140), (255, 240, 180, 150)])
        (heart if rnd.random() < 0.5 else sparkle)(d, x, y, s, col)
    for _ in range(40):
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(2, 5)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 170))
    return Image.alpha_composite(img, layer)


async def fetch(url):
    async with aiohttp.ClientSession() as s:
        async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200:
                return None
            return await r.read()


async def emoji_image(emoji: str, size: int):
    emoji = (emoji or "").strip()
    if not emoji:
        return None
    if emoji in EMOJI_CACHE:
        raw = EMOJI_CACHE[emoji]
    else:
        raw = None
        m = re.match(r"<a?:\w+:(\d+)>", emoji)
        urls = [f"https://cdn.discordapp.com/emojis/{m.group(1)}.png"] if m else []
        if not m:
            cps = [f"{ord(c):x}" for c in emoji]
            urls = [f"https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/72x72/{'-'.join(cps)}.png",
                    f"https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/72x72/{'-'.join(c for c in cps if c != 'fe0f')}.png"]
        for u in urls:
            try:
                raw = await fetch(u)
            except Exception:
                raw = None
            if raw:
                break
        EMOJI_CACHE[emoji] = raw
    if not raw:
        return None
    return Image.open(io.BytesIO(raw)).convert("RGBA").resize((size, size), Image.LANCZOS)


def rounded(d, box, r, fill, outline=None, width=0):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def centered(d, cx, y, text, f, fill, shadow=None):
    w = d.textlength(text, font=f)
    if shadow:
        d.text((cx - w / 2 + 3, y + 3), text, font=f, fill=shadow)
    d.text((cx - w / 2, y), text, font=f, fill=fill)


def to_png(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


async def render_panel(title: str, roles: list, seed: int = 1, exclusive: bool = False) -> bytes:
    n = max(len(roles), 1)
    cols = 1 if n <= 5 else 2
    rows = (n + cols - 1) // cols
    W, row_h, top = 1000, 86, 190
    H = top + rows * row_h + 90
    c1, c2 = GRADIENTS[seed % len(GRADIENTS)]
    img = decorate(gradient(W, H, c1, c2), seed)
    d = RichDraw(img)
    rounded(d, [24, 24, W - 24, H - 24], 40, None, outline=(255, 255, 255, 230), width=5)
    centered(d, W / 2, 46, title, font("Pacifico", 64), INK, shadow=(255, 255, 255))
    sub = "react below to pick one!" if exclusive else "react below to grab your roles"
    centered(d, W / 2, 140, sub, font("Fredoka", 26, "Medium"), (120, 100, 160))
    col_w = (W - 120) // cols
    max_text = col_w - 20 - 122 - 22
    for i, r in enumerate(roles):
        cx, cy = 60 + (i % cols) * col_w, top + (i // cols) * row_h
        box = [cx, cy, cx + col_w - 20, cy + row_h - 16]
        rounded(d, box, 30, (255, 255, 255, 215), outline=(255, 255, 255), width=2)
        em = await emoji_image(r.get("emoji"), 46)
        if em:
            img.alpha_composite(em, (cx + 16, cy + 12))
        sw = hex_rgb(r.get("color"))
        d.ellipse([cx + 76, cy + 20, cx + 106, cy + 50], fill=sw, outline=(255, 255, 255), width=3)
        name, size = r.get("name", ""), 34
        name_f = font("Nunito", size, "Bold")
        while size > 16 and d.textlength(name, font=name_f) > max_text:
            size -= 2
            name_f = font("Nunito", size, "Bold")
        while d.textlength(name, font=name_f) > max_text and len(name) > 1:
            name = name[:-2] + "…"
        bbox = d.textbbox((0, 0), name, font=name_f)
        d.text((cx + 122, cy + (row_h - 16) / 2 - (bbox[1] + bbox[3]) / 2), name, font=name_f, fill=INK)
    heart(d, W // 2, H - 58, 34, (255, 170, 200))
    return to_png(img)


BACKGROUNDS = {"pastel": ((255, 214, 230), (214, 226, 255)), "sunset": ((255, 196, 160), (255, 150, 190)),
               "ocean": ((160, 215, 255), (130, 150, 235)), "mint": ((195, 245, 222), (255, 240, 200)),
               "night": ((42, 36, 74), (96, 64, 150)), "candy": ((255, 204, 240), (198, 255, 248)),
               "lemon": ((255, 246, 184), (255, 204, 214)), "lavender": ((232, 220, 255), (196, 178, 245))}
FONTS = {"Fredoka": "SemiBold", "Nunito": "Bold", "Pacifico": None, "Baloo2": "Bold", "Lobster": None,
         "BebasNeue": None, "PressStart2P": None, "DancingScript": "Bold", "Bangers": None}
DEFAULT_STYLE = {"bg": "pastel", "sparkles": True, "title_font": "Pacifico", "name_font": "Fredoka", "sub_font": "Fredoka",
                 "title_size": 78, "name_size": 58, "sub_size": 36, "layout": "side", "position": "middle",
                 "title_color": "#4A3A6E", "name_color": "#D65C96", "sub_color": "#7864A0"}


def styled_font(name, size):
    name = name if name in FONTS else "Fredoka"
    return font(name, max(12, min(int(size or 40), 140)), FONTS[name])


def card_background(W, H, st, bg_bytes, seed):
    if st.get("bg") == "custom" and bg_bytes:
        img = ImageOps.fit(Image.open(io.BytesIO(bg_bytes)).convert("RGBA"), (W, H), Image.LANCZOS)
    else:
        c1, c2 = BACKGROUNDS.get(st.get("bg"), BACKGROUNDS["pastel"])
        img = gradient(W, H, c1, c2)
    return decorate(img, seed) if st.get("sparkles", True) else img


def paste_avatar(img, avatar, size, x, y):
    av = ImageOps.fit(Image.open(io.BytesIO(avatar)).convert("RGBA"), (size, size), Image.LANCZOS) if avatar \
        else Image.new("RGBA", (size, size), (200, 180, 240, 255))
    mask = Image.new("L", (size, size), 0)
    RichDraw(mask).ellipse([0, 0, size, size], fill=255)
    ring = Image.new("RGBA", (size + 20, size + 20), (0, 0, 0, 0))
    RichDraw(ring).ellipse([0, 0, size + 19, size + 19], fill=(255, 255, 255, 255))
    img.alpha_composite(ring, (x - 10, y - 10))
    img.paste(av, (x, y), mask)


def fit_text(d, text, f, width):
    while text and d.textlength(text, font=f) > width:
        text = text[:-2] + "…" if len(text) > 2 else ""
    return text


def draw_lines(img, lines, layout, position, x0):
    """lines: [(text, font, color)] drawn as a block, left of x0 or centred."""
    W, H = img.size
    d = RichDraw(img)
    gap = 14
    heights = [d.textbbox((0, 0), t or " ", font=f)[3] for t, f, _ in lines]
    block = sum(heights) + gap * (len(lines) - 1)
    top = {"top": 50, "bottom": H - block - 50}.get(position, (H - block) // 2)
    if layout == "center":
        top = max(top, 250) if position != "bottom" else top
    y = top
    for (t, f, col), h in zip(lines, heights):
        if layout == "center":
            t = fit_text(d, t, f, W - 80)
            d.text(((W - d.textlength(t, font=f)) // 2, y), t, font=f, fill=col)
        else:
            d.text((x0, y), fit_text(d, t, f, W - x0 - 50), font=f, fill=col)
        y += h + gap


async def render_welcome(avatar: bytes | None, name: str, title: str, subtitle: str, count: int | None,
                         style: dict | None = None, bg_bytes: bytes | None = None) -> bytes:
    st = {**DEFAULT_STYLE, **(style or {})}
    W, H = 1100, 400 if st["layout"] != "center" else 600
    img = card_background(W, H, st, bg_bytes, len(name))
    d = RichDraw(img)
    rounded(d, [20, 20, W - 20, H - 20], 44, None, outline=(255, 255, 255, 230), width=5)
    if st["layout"] == "center":
        paste_avatar(img, avatar, 190, (W - 190) // 2, 40)
    else:
        paste_avatar(img, avatar, 240, 80, (H - 240) // 2)
    lines = [(title or "Welcome!", styled_font(st["title_font"], st["title_size"]), hex_rgb(st["title_color"], INK)),
             (name, styled_font(st["name_font"], st["name_size"]), hex_rgb(st["name_color"], (214, 92, 150))),
             (subtitle or "", styled_font(st["sub_font"], st["sub_size"]), hex_rgb(st["sub_color"], (120, 100, 160)))]
    if count:
        lines.append((f"you are member #{count}", font("Nunito", 26, "Bold"), hex_rgb(st["sub_color"], (140, 125, 175))))
    draw_lines(img, lines, st["layout"], st["position"], 380)
    return to_png(img)


async def render_profile(avatar: bytes | None, name: str, rows: list, style: dict | None = None, bg_bytes: bytes | None = None) -> bytes:
    """rows: [(label, value)] already filtered by the member's privacy choices."""
    st = {**DEFAULT_STYLE, **(style or {})}
    W, H = 1100, 300 + 64 * max(2, (len(rows) + 1) // 2)
    img = card_background(W, H, st, bg_bytes, len(name) + 7)
    d = RichDraw(img)
    rounded(d, [20, 20, W - 20, H - 20], 44, None, outline=(255, 255, 255, 230), width=5)
    paste_avatar(img, avatar, 170, 70, 55)
    d.text((280, 70), fit_text(d, name, styled_font(st["name_font"], 64), W - 330), font=styled_font(st["name_font"], 64), fill=hex_rgb(st["name_color"]))
    d.text((282, 160), "member card", font=styled_font(st["sub_font"], 30), fill=hex_rgb(st["sub_color"]))
    lab, val = font("Nunito", 22, "Bold"), styled_font(st["title_font"] if st["title_font"] != "Pacifico" else "Fredoka", 34)
    for n, (k, v) in enumerate(rows):
        x, y = 70 + (n % 2) * 500, 260 + (n // 2) * 64
        rounded(d, [x - 14, y - 8, x + 470, y + 52], 18, (255, 255, 255, 170))
        d.text((x, y), k.upper(), font=lab, fill=hex_rgb(st["sub_color"]))
        d.text((x + 150, y - 2), fit_text(d, str(v), val, 310), font=val, fill=hex_rgb(st["title_color"], INK))
    return to_png(img)


async def render_rank(avatar: bytes | None, name: str, level: int, into: int, need: int, rank: int, coins: int, emoji_name: str) -> bytes:
    W, H = 1000, 300
    img = decorate(gradient(W, H, (222, 210, 255), (255, 214, 230)), level + len(name))
    d = RichDraw(img)
    rounded(d, [16, 16, W - 16, H - 16], 40, None, outline=(255, 255, 255, 230), width=5)
    size = 190
    av = ImageOps.fit(Image.open(io.BytesIO(avatar)).convert("RGBA"), (size, size), Image.LANCZOS) if avatar \
        else Image.new("RGBA", (size, size), (200, 180, 240, 255))
    mask = Image.new("L", (size, size), 0)
    RichDraw(mask).ellipse([0, 0, size, size], fill=255)
    ring = Image.new("RGBA", (size + 16, size + 16), (0, 0, 0, 0))
    RichDraw(ring).ellipse([0, 0, size + 15, size + 15], fill=(255, 255, 255, 255))
    img.alpha_composite(ring, (47, (H - size) // 2 - 8))
    img.paste(av, (55, (H - size) // 2), mask)
    x = 290
    nf = font("Fredoka", 50, "SemiBold")
    shown = name if d.textlength(name, font=nf) < 420 else name[:14] + "…"
    d.text((x, 50), shown, font=nf, fill=INK)
    rf = font("Fredoka", 30, "Medium")
    stat = f"#{rank}   LVL {level}"
    d.text((W - 60 - d.textlength(stat, font=rf), 64), stat, font=rf, fill=(214, 92, 150))
    bx, by, bw, bh = x, 150, W - x - 60, 42
    rounded(d, [bx, by, bx + bw, by + bh], bh // 2, (255, 255, 255, 200))
    pct = max(0.0, min(1.0, into / need if need else 0))
    if pct > 0:
        rounded(d, [bx, by, bx + max(bh, int(bw * pct)), by + bh], bh // 2, (255, 150, 190))
    sf = font("Nunito", 24, "Bold")
    d.text((x, 210), f"{into:,} / {need:,} XP", font=sf, fill=(120, 100, 160))
    ct = f"{coins:,} {emoji_name}"
    d.text((W - 60 - d.textlength(ct, font=sf), 210), ct, font=sf, fill=(120, 100, 160))
    heart(d, W - 70, 270, 22, (255, 170, 200))
    return to_png(img)


async def render_birthday(avatar: bytes | None, name: str, title: str = "Happy Birthday!") -> bytes:
    W, H = 1100, 420
    img = decorate(gradient(W, H, (255, 220, 200), (255, 205, 230)), len(name) + 7)
    d = RichDraw(img)
    rnd = random.Random(name)
    palette = [(255, 150, 190), (190, 160, 255), (150, 220, 200), (255, 220, 120), (140, 200, 255)]
    for _ in range(60):
        x, y, s = rnd.randint(30, W - 30), rnd.randint(30, H - 30), rnd.randint(6, 14)
        d.rounded_rectangle([x, y, x + s, y + s // 2], radius=2, fill=rnd.choice(palette))
    rounded(d, [20, 20, W - 20, H - 20], 44, None, outline=(255, 255, 255, 230), width=5)
    size = 250
    av = ImageOps.fit(Image.open(io.BytesIO(avatar)).convert("RGBA"), (size, size), Image.LANCZOS) if avatar \
        else Image.new("RGBA", (size, size), (255, 190, 210, 255))
    mask = Image.new("L", (size, size), 0)
    RichDraw(mask).ellipse([0, 0, size, size], fill=255)
    ring = Image.new("RGBA", (size + 20, size + 20), (0, 0, 0, 0))
    RichDraw(ring).ellipse([0, 0, size + 19, size + 19], fill=(255, 255, 255, 255))
    img.alpha_composite(ring, (70, (H - size) // 2 - 10))
    img.paste(av, (80, (H - size) // 2), mask)
    hx = 80 + size // 2
    d.polygon([(hx - 45, 70), (hx + 45, 70), (hx, -10)], fill=(190, 160, 255))
    d.ellipse([hx - 12, -22, hx + 12, 2], fill=(255, 220, 120))
    x = 390
    d.text((x, 70), title, font=font("Pacifico", 76), fill=INK)
    nf = font("Fredoka", 60, "SemiBold")
    shown = name if d.textlength(name, font=nf) < W - x - 60 else name[:15] + "…"
    d.text((x, 200), shown, font=nf, fill=(214, 92, 150))
    d.text((x, 285), "wishing you the sweetest day ♡", font=font("Fredoka", 34, "Medium"), fill=(120, 100, 160))
    heart(d, W - 90, 80, 40, (255, 170, 200))
    sparkle(d, W - 150, 340, 22, (255, 255, 255))
    return to_png(img)


MEDAL_COLORS = {1: [(255, 236, 150), (230, 170, 40), (255, 214, 90)], 2: [(240, 244, 250), (160, 168, 184), (214, 220, 232)],
                3: [(250, 200, 160), (176, 104, 54), (222, 150, 100)]}


def gradient_text(size, text, f, stops, shine=None):
    """Text filled with a vertical gradient; shine = x position (0..1) of a glossy highlight band."""
    w, h = size
    mask = Image.new("L", size, 0)
    RichDraw(mask).text((0, 0), text, font=f, fill=255)
    grad = Image.new("RGBA", size)
    gd = RichDraw(grad)
    for y in range(h):
        t = y / max(1, h - 1)
        a, b = (stops[0], stops[1]) if t < 0.5 else (stops[1], stops[2])
        k = (t * 2) if t < 0.5 else (t - 0.5) * 2
        gd.line([(0, y), (w, y)], fill=tuple(int(a[n] + (b[n] - a[n]) * k) for n in range(3)) + (255,))
    if shine is not None:
        band = Image.new("L", size, 0)
        cx = int(-w * 0.3 + shine * w * 1.6)
        RichDraw(band).polygon([(cx, 0), (cx + 40, 0), (cx + 10, h), (cx - 30, h)], fill=200)
        grad = Image.composite(Image.new("RGBA", size, (255, 255, 255, 255)), grad, band)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out


def gif_frames(data, n):
    if not data:
        return [None] * n
    try:
        im = Image.open(io.BytesIO(data))
        frames = [f.convert("RGBA").resize((54, 54), Image.LANCZOS) for f in ImageSequence.Iterator(im)]
    except Exception:
        return [None] * n
    return [frames[int(k * len(frames) / n) % len(frames)] for k in range(n)]


def render_leaderboard_gif(rows: list, medals: dict, date: str, server: str, title: str = "Leaderboard",
                           colors=((255, 220, 236), (220, 214, 255))) -> bytes:
    W, top, rh, N = 900, 168, 74, 20
    H = top + rh * max(1, len(rows)) + 80
    base = decorate(gradient(W, H, *colors), 7)
    d = RichDraw(base)
    rounded(d, [16, 16, W - 16, H - 16], 40, None, outline=(255, 255, 255, 230), width=5)
    centered(d, W // 2, 34, title, font("Pacifico", 64), INK)
    centered(d, W // 2, 120, server, font("Fredoka", 26, "Medium"), (120, 100, 160))
    nf, lf = font("Fredoka", 34, "SemiBold"), font("Nunito", 24, "Bold")
    for n, r in enumerate(rows):
        y = top + n * rh
        rounded(d, [40, y + 4, W - 40, y + rh - 6], 22, (255, 255, 255, 185))
        if n > 3:
            d.text((62, y + 18), f"#{n + 1}", font=nf, fill=INK)
        if r.get("avatar"):
            av = ImageOps.fit(Image.open(io.BytesIO(r["avatar"])).convert("RGBA"), (52, 52), Image.LANCZOS)
            m = Image.new("L", (52, 52), 0)
            RichDraw(m).ellipse([0, 0, 52, 52], fill=255)
            base.paste(av, (130, y + 10), m)
        val = r.get("value") or f"Lv {r['level']} · {r['xp']:,} XP"
        d.text((W - 60 - d.textlength(val, font=lf), y + 24), val, font=lf, fill=(120, 100, 160))
    d.text((40, H - 52), date, font=font("Nunito", 24, "Bold"), fill=(120, 100, 160))
    emoji = {k: gif_frames(medals.get(k), N) for k in range(4)}
    frames = []
    for k in range(N):
        fr = base.copy()
        for n, r in enumerate(rows):
            y = top + n * rh
            if n < 4 and emoji[n][k] is not None:
                fr.alpha_composite(emoji[n][k], (56, y + 9))
            name = r["name"][:22]
            size = (int(RichDraw(fr).textlength(name, font=nf)) + 8, 48)
            if n == 0:
                txt = gradient_text(size, name, nf, [(235, 250, 255), (120, 200, 255), (210, 170, 255)], shine=k / N)
            elif n in MEDAL_COLORS:
                txt = gradient_text(size, name, nf, MEDAL_COLORS[n], shine=None)
            else:
                txt = None
            if txt:
                fr.alpha_composite(txt, (200, y + 14))
            else:
                RichDraw(fr).text((200, y + 14), name, font=nf, fill=INK)
        frames.append(fr.convert("RGB").quantize(colors=200, method=Image.Quantize.MEDIANCUT))
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=70, loop=0, disposal=1)
    return out.getvalue()
