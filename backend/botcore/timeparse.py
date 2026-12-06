import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from .state import db

UNITS = {"s": 1, "sec": 1, "second": 1, "m": 60, "min": 60, "minute": 60, "h": 3600, "hr": 3600, "hour": 3600,
         "d": 86400, "day": 86400, "w": 604800, "week": 604800, "mo": 2592000, "month": 2592000, "y": 31536000, "year": 31536000}
DUR = re.compile(r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w|months?|mo|years?|y)\b", re.I)
CLOCK = re.compile(r"^(\d{1,2})(?::(\d{2}))?(?::(\d{2}))?\s*([ap]\.?m\.?)?$", re.I)
DATE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$|^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?$")
ZONES = sorted(available_timezones())


def zone(name: str | None):
    try:
        return ZoneInfo(name) if name else timezone.utc
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


async def user_tz(uid) -> str:
    doc = await db.user_prefs.find_one({"user_id": str(uid)}, {"_id": 0, "tz": 1}) or {}
    return doc.get("tz") or ""


def duration(text: str) -> int | None:
    """'2h 30m', '1 week', '90s' -> seconds."""
    t = (text or "").strip().lower()
    t = t[3:] if t.startswith("in ") else t
    parts = DUR.findall(t)
    if not parts or DUR.sub("", t).replace(",", "").replace("and", "").strip():
        return None
    return int(sum(float(n) * UNITS[u.rstrip("s") if u.rstrip("s") in UNITS else u] for n, u in parts))


def clock(text: str):
    """'12:30 PM', '14:00', '9am' -> (hour, minute, second) — 12h vs 24h is detected automatically."""
    m = CLOCK.match(text.strip())
    if not m:
        return None
    h, mi, s, ap = int(m[1]), int(m[2] or 0), int(m[3] or 0), (m[4] or "").lower().replace(".", "")
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap == "pm" else 0)
    elif m[2] is None:
        return None
    return (h, mi, s) if h < 24 and mi < 60 and s < 60 else None


def moment(text: str, tz, base: datetime | None = None, future=True):
    """Parses '12:30 PM', '2026-12-25 9am', '12/25 14:00', 'tomorrow 8pm', 'in 2h', or a duration. Returns an aware UTC datetime."""
    now = (base or datetime.now(timezone.utc)).astimezone(tz)
    t = " ".join((text or "").strip().lower().split())
    if not t:
        return None
    if (secs := duration(t)) is not None:
        return (now + timedelta(seconds=secs)).astimezone(timezone.utc)
    day, explicit = now.date(), False
    for word, delta in (("today", 0), ("tomorrow", 1), ("yesterday", -1)):
        if t.startswith(word):
            day, t, explicit = day + timedelta(days=delta), t[len(word):].strip(), True
    bits = t.split(" ", 1)
    if (d := DATE.match(bits[0])):
        if d[1]:
            y, mo, dd = int(d[1]), int(d[2]), int(d[3])
        else:
            mo, dd = int(d[4]), int(d[5])
            y = int(d[6]) + (2000 if d[6] and len(d[6]) == 2 else 0) if d[6] else now.year
        try:
            day = datetime(y, mo, dd).date()
        except ValueError:
            return None
        t, explicit = (bits[1] if len(bits) > 1 else ""), True
    hms = clock(t.replace(" ", "")) if t else (0, 0, 0) if explicit else None
    if not hms:
        return None
    out = datetime(day.year, day.month, day.day, *hms, tzinfo=tz)
    if not explicit and future and out <= now:
        out += timedelta(days=1)
    if not explicit and not future and out > now:
        out -= timedelta(days=1)
    return out.astimezone(timezone.utc)


def time_range(start: str | None, end: str | None, tz, base=None):
    """For /purge: 'from 12:00 to 12:30 PM' in the user's zone. Times without a date mean the most recent such time."""
    a = moment(start, tz, base, future=False) if start else None
    b = moment(end, tz, base, future=False) if end else None
    if a and b and b < a:
        b = min(b + timedelta(days=1), base or datetime.now(timezone.utc))
    return a, b
