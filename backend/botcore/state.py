import time
import asyncio
import copy
import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError

from .wordlist import SEED_WORDS, compile_word

load_dotenv(Path(__file__).parent.parent / ".env")
client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]
log = logging.getLogger("taffy")

BOT = None  # set by server startup
ALLOW = {"enabled": True, "ids": set()}
OWNER_IDS: set[int] = set()
ADULT_CHANNELS: set[int] = set()
PREVIEW_READONLY = "preview.emergentagent.com" in os.environ.get("APP_URL", "") and os.environ.get("BOT_IN_PREVIEW") != "1"
MUZZLES: dict = {}  # (gid, uid) -> set(expected role ids)

RULES = ["words", "mass_ping", "spam", "caps", "mentions", "invites", "links", "stickers", "emojis"]
FUN_COMMANDS = ["8ball", "boop", "hug", "kiss", "pickup", "pat", "slap", "cuddle", "poke", "high5", "bite",
                "coinflip", "roll", "rps", "rpsls", "diceguess", "highcard", "luckyguess", "quickmath", "ship", "rate",
                "trivia", "wyr", "truth", "dare", "tictactoe", "slots", "scramble", "guessnumber", "higherlower"]
GIF_ACTIONS = ["boop", "hug", "kiss", "pat", "slap", "cuddle", "poke", "high5", "bite"]
FEATURES = ["automod", "warnings", "welcome", "reaction_roles", "tickets", "modlog", "fun", "giveaways", "polls", "purge_backup", "levels", "economy", "shop", "birthdays", "gifs"]


def now():
    return datetime.now(timezone.utc)


async def claim_event(event_id: str) -> bool:
    try:
        await db.event_guards.insert_one({"_id": f"event:{event_id}", "expires_at": now() + timedelta(days=1)})
        return True
    except DuplicateKeyError:
        return False


async def release_event(event_id: str):
    await db.event_guards.delete_one({"_id": f"event:{event_id}"})


async def claim_cooldown(key: str, seconds: int) -> bool:
    at = now()
    try:
        result = await db.event_guards.update_one(
            {"_id": f"cooldown:{key}", "at": {"$lte": at - timedelta(seconds=seconds)}},
            {"$set": {"at": at, "expires_at": at + timedelta(seconds=max(seconds, 1) + 60)}}, upsert=True)
    except DuplicateKeyError:
        return False
    return bool(result.modified_count or result.upserted_id)


def new_id():
    return uuid.uuid4().hex[:12]


def _role(name, emoji, color=""):
    return {"role_id": "", "name": name, "emoji": emoji, "color": color}


def default_panels():
    return [
        {"key": "sexuality", "title": "Sexuality", "enabled": True, "message_id": "", "channel_id": "", "roles": [
            _role("Pansexual", "💖", "#FF9ECF"), _role("Bisexual", "💜", "#C39BD3"), _role("Bi-curious", "🩷", "#F8BBD0"),
            _role("Straight", "🤍", "#E0E0E0"), _role("Gay", "🌈", "#81D4FA"), _role("Lesbian", "🧡", "#FFAB91"),
            _role("Ask", "❓", "#FFE082")]},
        {"key": "location", "title": "Where you're from", "enabled": True, "message_id": "", "channel_id": "", "roles": [
            _role("US", "🇺🇸"), _role("UK", "🇬🇧"), _role("Canada", "🇨🇦"), _role("Australia", "🇦🇺"),
            _role("Europe", "🇪🇺"), _role("Asia", "🌏"), _role("Latin America", "🌎"), _role("Africa", "🌍")]},
        {"key": "colors", "title": "Color roles", "enabled": True, "message_id": "", "channel_id": "", "roles": [
            _role("Pink", "🌸", "#FFB6C1"), _role("Lavender", "🍇", "#C8A2C8"), _role("Mint", "🍃", "#98E2C6"),
            _role("Peach", "🍑", "#FFCBA4"), _role("Baby Blue", "🫐", "#A7C7E7"), _role("Lemon", "🍋", "#FFF59D")]},
        {"key": "custom1", "title": "Custom roles 1", "enabled": False, "message_id": "", "channel_id": "", "roles": []},
        {"key": "custom2", "title": "Custom roles 2", "enabled": False, "message_id": "", "channel_id": "", "roles": []},
    ]


def default_config(gid: str) -> dict:
    return {
        "guild_id": gid,
        "rev": 0,
        "features": {f: f not in ("levels", "gifs") for f in FEATURES},
        "channels": {"welcome": "", "modlog": "", "warnlog": "", "ticket_category": "", "roles_channel": "", "levelup": "", "birthdays": "", "shop_log": "", "coin_shop": "", "transcripts": "", "suggest": ""},
        "roles": {"admin_role": "", "mod_role": "", "guard_role": "", "muzzle_role": "", "muted_role": "",
                  "lock_role": "", "autorole": "", "muzzle_keep": [], "mention_allowlist": [], "ping_protected": []},
        "ticket_users": [],
        "automod": {
            "block_words": True, "mass_ping": True, "spam": True, "caps": True, "mentions": True, "invites": True, "links": False, "block_stickers": False, "block_emojis": False,
            "link_allowlist": ["tenor.com", "giphy.com", "youtube.com", "youtu.be", "discord.com",
                               "cdn.discordapp.com", "media.discordapp.net", "twitch.tv"],
            "letter_repeat": 25, "word_repeat": 5, "spam_char_limit": 100, "spam_delete_after": 6,
            "spam_warn_after": 10, "caps_percent": 70, "caps_min_length": 12, "mention_limit": 5,
            "notice_delete_seconds": 10,
        },
        "ignored": {r: [] for r in RULES},
        "adult_channels": [],
        "welcome": {"message": "Welcome {member} to {server}!", "card_enabled": True,
                    "card_title": "Welcome!", "card_subtitle": "to {server}", "card_style": {}, "bg_path": "",
                    "allow_custom_card": False},
        "fun": {c: True for c in FUN_COMMANDS},
        "levels": {"announce": True, "cooldown": 60, "xp_min": 15, "xp_max": 25,
                   "message": "🎉 {member} reached **level {level}**!", "rewards": [],
                   "multipliers": [], "no_xp_channels": [], "stack_rewards": True, "dm_levelup": False,
                   "level_roles": True, "xp_role": "", "top_role": "", "leaderboard_channel": "", "leaderboard_message_id": ""},
        "custom": {"join_dm": False, "join_dm_text": "👋 Welcome to **{server}**, {name}! Have fun and read the rules 💖",
                   "goodbye": False, "goodbye_text": "👋 **{name}** left the server. We'll miss you!", "bot_nick": "",
                   "suggest_anonymous": False, "suggest_up": "👍", "suggest_down": "👎"},
        "command_perms": {},
        "backups_auto": True,
        "starboard": {"enabled": False, "channel": "", "emoji": "⭐", "threshold": 3, "self_star": False},
        "autoresponders": [],
        "trivia": {"rewards": {"easy": 25, "medium": 50, "hard": 100, "extreme": 250, "impossible": 500}, "cooldown_hours": 1},
        "art": {"enabled": True, "channels": [], "forward_channel": "", "emoji": "⭐"},
        "applications": {"enabled": True, "panel_channel": "", "panel_message_id": "", "forms": []},
        "verification": {"enabled": False, "panel_channel": "", "panel_message_id": "", "category": "", "questions": "",
                         "panel_text": "Press **Verify** to open a private verification ticket with Overseer. Your questions will be waiting inside! 💖",
                         "remove_role": "", "add_role": "", "accept_message": "🎉 Congrats {member}, you've been accepted!",
                         "deny_message": "💌 Sorry {member}, you weren't accepted this time."},
        "adult": {"enabled": False, "panel_channel": "", "panel_message_id": "", "category": "", "grant_role": "", "admin_role": "",
                  "mod_role": "", "trial_role": "", "viewer_roles": [], "view_seconds": 120, "panel_text": "", "gif_url": ""},
        "antiraid": {"enabled": False, "joins": 8, "seconds": 15, "min_account_days": 0, "action": "lock", "alert_role": ""},
        "schedules": [],
        "economy": {"currency": "taffies", "emoji": "🍬", "daily": 150, "streak_bonus": 10, "streak_max": 10,
                    "chat_coins": 5, "chat_cooldown": 600, "board_channels": []},
        "shop": {"items": [], "board_message_id": ""},
        "birthdays": {"hour": 9, "gift": 100, "role_id": "", "ping_role_id": "",
                      "message": "🎂 Happy birthday {member}! Have the sweetest day! 💖"},
        "reaction_panels": default_panels(),
        "locked": False,
        "allow_view": False,
        "dashboard_perms": {},
    }


def merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


_cfg_cache: dict = {}
_cfg_time: dict = {}
_word_cache: dict = {}


async def seed_words(gid: str):
    if await db.blocked_words.count_documents({"guild_id": gid}):
        return
    docs = [{"id": new_id(), "guild_id": gid, "word": w, "category": c, "severity": s,
             "created_at": now().isoformat()} for (c, s), words in SEED_WORDS.items() for w in words]
    await db.blocked_words.insert_many(docs)


async def get_config(gid, fresh: bool = False) -> dict:
    gid = str(gid)
    hit = _cfg_cache.get(gid)
    if hit and not fresh and time.monotonic() - _cfg_time.get(gid, 0) < 15:
        return hit
    doc = await db.guild_configs.find_one({"guild_id": gid}, {"_id": 0})
    if not doc:
        doc = default_config(gid)
        await db.guild_configs.insert_one(copy.deepcopy(doc))
        await seed_words(gid)
    else:
        doc = merge(default_config(gid), doc)
    _cfg_cache[gid] = doc
    _cfg_time[gid] = time.monotonic()
    return doc


async def save_config(gid, cfg: dict):
    gid = str(gid)
    cfg = {**cfg, "guild_id": gid, "rev": int(cfg.get("rev") or 0) + 1}
    await db.guild_configs.replace_one({"guild_id": gid}, copy.deepcopy(cfg), upsert=True)
    _cfg_cache[gid] = merge(default_config(gid), cfg)
    _cfg_time[gid] = time.monotonic()


async def set_cfg(gid, path: str, value):
    gid = str(gid)
    await get_config(gid)
    upd = {"$set": {path: value}}
    if not path.endswith("message_id"):
        upd["$inc"] = {"rev": 1}
    await db.guild_configs.update_one({"guild_id": gid}, upd)
    _cfg_cache.pop(gid, None)


async def get_words(gid) -> list:
    gid = str(gid)
    if gid not in _word_cache:
        await get_config(gid)
        docs = await db.blocked_words.find({"guild_id": gid}, {"_id": 0}).to_list(5000)
        docs.sort(key=lambda d: d.get("severity") != "severe")
        _word_cache[gid] = [(*c, d) for d in docs if (c := compile_word(d.get("word", "")))]
    return _word_cache[gid]


def invalidate_words(gid):
    _word_cache.pop(str(gid), None)


def ival(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def chan(guild: discord.Guild, cfg: dict, key: str):
    i = ival(cfg["channels"].get(key))
    return guild.get_channel(i) if i else None


def role(guild: discord.Guild, cfg: dict, key: str):
    i = ival(cfg["roles"].get(key))
    return guild.get_role(i) if i else None


def is_bot_owner(uid: int) -> bool:
    return uid in OWNER_IDS


def is_staff(member, cfg) -> bool:
    if not isinstance(member, discord.Member):
        return False
    p = member.guild_permissions
    if p.administrator or p.manage_guild or p.moderate_members or p.ban_members or p.kick_members:
        return True
    ids = {ival(cfg["roles"].get("admin_role")), ival(cfg["roles"].get("mod_role"))} - {None}
    return any(r.id in ids for r in member.roles)


def authorized(gid) -> bool:
    from . import access
    if gid and access.banned("guild", gid):
        return False
    if gid and access.rec("guild", gid) and access.rec("guild", gid).get("status") == "trial":
        return access.on_trial("guild", gid)
    return str(gid) in ALLOW["ids"]


async def set_active(ids: list, active: bool, names: dict | None = None) -> list:
    doc = await db.settings.find_one({"id": "allowlist"}, {"_id": 0}) or {"servers": []}
    servers = doc.get("servers", [])
    have = {s["id"] for s in servers}
    ids = [str(i) for i in ids if str(i).isdigit()]
    added = [i for i in ids if i not in have] if active else []
    servers = servers + [{"id": i, "note": (names or {}).get(i, "")[:80]} for i in added] if active else [s for s in servers if s["id"] not in set(ids)]
    await db.settings.update_one({"id": "allowlist"}, {"$set": {"servers": servers}}, upsert=True)
    if active:
        await db.settings.delete_many({"id": "unauth_notified", "guild_id": {"$in": ids}})
    await load_allowlist()
    return added


async def card_bg(cfg) -> bytes | None:
    path = (cfg.get("welcome") or {}).get("bg_path")
    if not path:
        return None
    if path not in _BG_CACHE:
        from auth import _get
        try:
            _BG_CACHE[path] = (await asyncio.to_thread(_get, path))[0]
        except Exception:
            return None
    return _BG_CACHE[path]


_BG_CACHE: dict = {}


async def global_settings() -> dict:
    return await db.settings.find_one({"id": "global"}, {"_id": 0}) or {}


async def load_allowlist():
    doc = await db.settings.find_one({"id": "allowlist"}, {"_id": 0})
    if not doc:
        home = os.environ.get("HOME_GUILD_ID", "").strip()
        doc = {"id": "allowlist", "enabled": True, "servers": [{"id": home, "note": "Home server"}] if home.isdigit() else []}
        await db.settings.insert_one(dict(doc))
    ALLOW["enabled"] = doc.get("enabled", True)
    ALLOW["ids"] = {s["id"] for s in doc.get("servers", [])}
    return doc


async def modlog(guild, embed=None, content=None, file=None):
    if not authorized(guild.id):
        return
    cfg = await get_config(guild.id)
    if not cfg["features"].get("modlog"):
        return
    ch = chan(guild, cfg, "modlog")
    if not ch:
        return
    try:
        await ch.send(content=content, embed=embed, file=file, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as e:
        log.warning("modlog send failed: %s", e)


def log_embed(title, desc="", color=0xB19CD9, **fields):
    e = discord.Embed(title=title, description=desc, color=color, timestamp=now())
    for k, v in fields.items():
        e.add_field(name=k.replace("_", " ").title(), value=str(v)[:1024] or "—", inline=True)
    return e


DUR = re.compile(r"(\d+)\s*([smhdw])", re.I)


def parse_duration(text: str):
    if not text:
        return None
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    total = sum(int(n) * mult[u.lower()] for n, u in DUR.findall(text))
    if not total and text.strip().isdigit():
        total = int(text.strip()) * 60
    return timedelta(seconds=total) if total else None


def human(td: timedelta) -> str:
    s = int(td.total_seconds())
    for n, u in ((86400, "d"), (3600, "h"), (60, "m")):
        if s >= n and s % n == 0:
            return f"{s // n}{u}"
    return f"{s}s"


async def autodetect(guild: discord.Guild):
    cfg = await get_config(guild.id)
    names = {
        ("roles", "guard_role"): ["grand corner guard"], ("roles", "admin_role"): ["purrh~", "purrh"],
        ("roles", "mod_role"): ["hhnyaa"], ("roles", "muzzle_role"): ["muzzled", "muzzle"],
        ("roles", "muted_role"): ["muted"], ("roles", "lock_role"): ["server locked"],
    }
    for (sec, key), opts in names.items():
        if not cfg[sec].get(key):
            r = next((r for r in guild.roles if r.name.lower() in opts), None)
            if r:
                await set_cfg(guild.id, f"{sec}.{key}", str(r.id))
    chans = {"roles_channel": ["get-ur-roles"], "modlog": ["mod-log", "modlog", "mod-logs"],
             "welcome": ["welcome", "welcomes"], "warnlog": ["warnings", "warn-log"]}
    for key, opts in chans.items():
        if not cfg["channels"].get(key):
            c = next((c for c in guild.text_channels if c.name.lower() in opts), None)
            if c:
                await set_cfg(guild.id, f"channels.{key}", str(c.id))
    if not cfg["roles"].get("ping_protected"):
        r = next((r for r in guild.roles if "corner dweller" in r.name.lower()), None)
        if r:
            await set_cfg(guild.id, "roles.ping_protected", [str(r.id)])
    if not cfg["art"].get("channels"):
        c = next((c for c in guild.text_channels if "your-art" in c.name.lower()), None)
        if c:
            await set_cfg(guild.id, "art.channels", [str(c.id)])
    if not cfg["channels"].get("ticket_category"):
        c = next((c for c in guild.categories if "ticket" in c.name.lower()), None)
        if c:
            await set_cfg(guild.id, "channels.ticket_category", str(c.id))


async def track(gid, kind: str, detail: str = "", name: str = ""):
    await db.events.insert_one({"guild_id": str(gid), "type": kind, "detail": detail, "name": name, "at": now()})


async def temp_reply(interaction: discord.Interaction, text: str, seconds: int = 8):
    try:
        if interaction.response.is_done():
            m = await interaction.followup.send(text, ephemeral=True, wait=True)
            await asyncio.sleep(seconds)
            await m.delete()
        else:
            await interaction.response.send_message(text, ephemeral=True, delete_after=seconds)
    except discord.HTTPException:
        pass
