"""Trials and bans for servers and personal (user-installed) use. Payment-ready: any source can grant time via grant()."""
import time

from . import state
from .state import db

CACHE = {"at": 0.0, "enabled": False, "length": 0, "off": set(), "recs": {}}


async def load():
    s = await db.settings.find_one({"id": "trials"}, {"_id": 0}) or {}
    p = await db.settings.find_one({"id": "personal_cmds"}, {"_id": 0}) or {}
    CACHE.update(enabled=bool(s.get("enabled")), length=int(s.get("length_seconds") or 0), off=set(p.get("off") or []),
                 recs={(d["kind"], d["id"]): d async for d in db.access.find({}, {"_id": 0})}, at=time.monotonic())


async def fresh(max_age=15):
    if time.monotonic() - CACHE["at"] > max_age:
        await load()


def rec(kind, oid):
    return CACHE["recs"].get((kind, str(oid)))


def banned(kind, oid) -> bool:
    r = rec(kind, oid)
    return bool(r and r.get("banned"))


def locked(kind, oid) -> bool:
    r = rec(kind, oid)
    return bool(r and r.get("status") == "trial" and (r.get("ends") or 0) <= time.time())


def on_trial(kind, oid) -> bool:
    r = rec(kind, oid)
    return bool(r and r.get("status") == "trial" and (r.get("ends") or 0) > time.time())


async def _put(kind, oid, upd: dict, insert: dict | None = None):
    await db.access.update_one({"kind": kind, "id": str(oid)}, {"$set": upd, "$setOnInsert": {"kind": kind, "id": str(oid), **(insert or {})}}, upsert=True)
    doc = await db.access.find_one({"kind": kind, "id": str(oid)}, {"_id": 0})
    CACHE["recs"][(kind, str(oid))] = doc
    return doc


async def ensure(kind, oid, name="", owner_id=""):
    """First time we see a new server or personal user: a trial if Trials is on, otherwise free."""
    if r := rec(kind, oid):
        return r
    t = time.time()
    trial = CACHE["enabled"] and CACHE["length"] > 0
    doc = {"kind": kind, "id": str(oid), "name": name, "owner_id": str(owner_id or ""), "status": "trial" if trial else "free",
           "started": t, "ends": t + CACHE["length"] if trial else None, "banned": False, "source": "auto"}
    await db.access.update_one({"kind": kind, "id": str(oid)}, {"$setOnInsert": doc}, upsert=True)
    doc = await db.access.find_one({"kind": kind, "id": str(oid)}, {"_id": 0})
    CACHE["recs"][(kind, str(oid))] = doc
    return doc


async def grant(kind, oid, seconds: int, source="owner"):
    """Adds (or with a negative number removes) time. A free record becomes a timed trial starting now."""
    r = rec(kind, oid) or await ensure(kind, oid)
    t = time.time()
    base = r["ends"] if r.get("status") == "trial" and r.get("ends") else t
    if r.get("status") == "trial" and base < t and seconds > 0:
        base = t
    return await _put(kind, oid, {"status": "trial", "ends": base + int(seconds), "source": source})


async def end_now(kind, oid):
    return await _put(kind, oid, {"status": "trial", "ends": time.time()})


async def make_free(kind, oid):
    return await _put(kind, oid, {"status": "free", "ends": None})


async def set_ban(kind, oid, value: bool, name=""):
    return await _put(kind, oid, {"banned": bool(value), **({"name": name} if name else {})}, {"status": "free", "started": time.time()})


async def seed_existing(bot):
    """One time: servers Overseer is already in, and their members, are never put on a trial."""
    if await db.settings.find_one({"id": "trials_seeded"}):
        return
    from pymongo import UpdateOne
    t = time.time()
    ops = []
    for g in bot.guilds:
        ops.append(UpdateOne({"kind": "guild", "id": str(g.id)}, {"$setOnInsert": {"kind": "guild", "id": str(g.id), "name": g.name, "owner_id": str(g.owner_id),
                                                                                    "status": "free", "started": t, "ends": None, "banned": False, "source": "existing"}}, upsert=True))
        for m in g.members:
            if not m.bot:
                ops.append(UpdateOne({"kind": "user", "id": str(m.id)}, {"$setOnInsert": {"kind": "user", "id": str(m.id), "name": str(m), "status": "free",
                                                                                          "started": t, "ends": None, "banned": False, "source": "existing"}}, upsert=True))
    for n in range(0, len(ops), 1000):
        await db.access.bulk_write(ops[n:n + 1000], ordered=False)
    await db.settings.update_one({"id": "trials_seeded"}, {"$set": {"id": "trials_seeded", "at": t}}, upsert=True)
    await load()


async def enforce_bans(bot):
    """Leaves servers that are banned or owned by a banned user."""
    for g in list(bot.guilds):
        if banned("guild", g.id) or banned("user", g.owner_id):
            if not banned("guild", g.id):
                await set_ban("guild", g.id, True, g.name)
            state.log.info("Leaving banned server %s", g.id)
            await g.leave()


EXT_PREFIX = "taffy:trial_ext:"
DAY = 86400


def due_warning(r, t) -> bool:
    """A trial gets one warning when a day is left (or half its length, for trials shorter than two days)."""
    if r.get("status") != "trial" or r.get("banned") or not r.get("ends") or r.get("warned_for") == r["ends"]:
        return False
    left, total = r["ends"] - t, r["ends"] - (r.get("started") or t)
    return 0 < left <= min(DAY, max(total / 2, 60))


async def warn_trials(bot):
    """DMs people (or the server owner) before a trial ends, with a button to ask the bot owner for more time."""
    import discord
    await fresh()
    t = time.time()
    for r in [r for r in CACHE["recs"].values() if due_warning(r, t)]:
        await _put(r["kind"], r["id"], {"warned_for": r["ends"]})
        uid = r["id"] if r["kind"] == "user" else r.get("owner_id")
        if not uid:
            continue
        what = "your personal Overseer trial" if r["kind"] == "user" else f"Overseer's trial in **{r.get('name') or 'your server'}**"
        v = discord.ui.View(timeout=None)
        v.add_item(discord.ui.Button(label="Ask for more time", emoji="⏳", style=discord.ButtonStyle.primary, custom_id=f"{EXT_PREFIX}{r['kind']}:{r['id']}"))
        try:
            u = bot.get_user(int(uid)) or await bot.fetch_user(int(uid))
            await u.send(embed=discord.Embed(title="⏳ Your trial is ending soon", color=0xFFD166,
                                             description=f"{what} ends <t:{int(r['ends'])}:R> (<t:{int(r['ends'])}:f>). After that Overseer locks.\n"
                                                         "Want to keep using it? Press the button and the bot owner gets your request."), view=v)
        except Exception as e:
            state.log.info("trial warning DM failed for %s: %s", uid, e)


async def request_extension(i, kind, oid):
    import discord
    r = rec(kind, oid)
    allowed = r and str(i.user.id) in (r["id"] if kind == "user" else "", r.get("owner_id") or "")
    if not allowed:
        return await i.response.send_message("This button isn't for you.", ephemeral=True)
    if r.get("ext_requested_for") == r.get("ends") or r.get("ext_dismissed_for") == r.get("ends"):
        return await i.response.send_message("You already asked — the bot owner has your request. 💌", ephemeral=True)
    await _put(kind, oid, {"ext_requested_for": r.get("ends"), "ext_requested_at": time.time()})
    where = "personal use" if kind == "user" else f"server **{r.get('name') or oid}** (`{oid}`)"
    for owner in state.OWNER_IDS:
        try:
            u = i.client.get_user(owner) or await i.client.fetch_user(owner)
            await u.send(f"⏳ **{i.user}** (`{i.user.id}`) asked for more trial time for {where}. "
                         f"It ends <t:{int(r.get('ends') or time.time())}:R>. Add time on the **Trials** page.")
        except discord.HTTPException:
            pass
    await i.response.send_message("💌 Sent! The bot owner will see your request.", ephemeral=True)


def personal(i) -> bool:
    """True when Overseer is used from someone's own account (DMs, group chats, or a server Overseer isn't in)."""
    return not i.guild_id or i.client.get_guild(i.guild_id) is None


def everywhere(cmd):
    """Lets a command be used from people's own accounts too: DMs, group chats and any server."""
    from discord import app_commands
    return app_commands.allowed_installs(guilds=True, users=True)(app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)(cmd))
