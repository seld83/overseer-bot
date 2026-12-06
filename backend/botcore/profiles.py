import asyncio
import io
import re
from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands, tasks

from . import state
from .cards import fetch, render_leaderboard_gif, render_profile
from .state import card_bg, db, get_config, ival, log, now

CARD_FIELDS = ["level", "messages", "reactions", "coins", "roles", "past_roles", "joined", "birthday"]
LEVEL_RE = re.compile(r"^Level (\d+)$")
_board_sig: dict = {}
_backfills: set = set()


def total_messages(doc: dict) -> int:
    return int(doc.get("messages", 0)) + int(doc.get("messages_hist", 0))


def level_role_name(lvl: int, cfg: dict) -> str | None:
    generated = cfg["levels"].get("generated_roles") or {}
    if generated:
        levels = [int(level) for level in generated if str(level).isdigit() and int(level) <= min(lvl, 100)]
        return f"Level {max(levels)}" if levels else None
    return f"Level {min(lvl, 100)}" if lvl >= 1 else None


async def sync_level_role(member: discord.Member, lvl: int, cfg: dict):
    if not cfg["levels"].get("level_roles", True) or member.bot:
        return
    g = member.guild
    want = level_role_name(lvl, cfg)
    generated = cfg["levels"].get("generated_roles") or {}
    role_id = generated.get(want.removeprefix("Level ")) if want else None
    role = g.get_role(ival(role_id)) if role_id else None
    if not role and want:
        role = next((r for r in g.roles if r.name == want and r.colour.value == 0), None)
    try:
        if want and not role:
            role = await g.create_role(name=want, colour=discord.Colour.default(), reason="Overseer level role", mentionable=False)
        stale = [r for r in member.roles if LEVEL_RE.match(r.name) and r != role]
        if stale:
            await member.remove_roles(*stale, reason="New level role")
        if role and role not in member.roles:
            await member.add_roles(role, reason=f"Reached level {lvl}")
    except discord.HTTPException as e:
        log.warning("level role sync failed in %s: %s", g.id, e)


async def backfill_messages(guild: discord.Guild):
    """Count every message sent before Overseer started counting (runs once per server, resumable)."""
    key = {"id": "msg_backfill", "guild_id": str(guild.id)}
    doc = await db.settings.find_one(key, {"_id": 0})
    if doc and doc.get("status") == "done" or guild.id in _backfills:
        return
    _backfills.add(guild.id)
    try:
        if not doc:
            doc = {**key, "status": "running", "cutoff": now().isoformat(), "done": [], "counted": 0}
            await db.settings.insert_one(dict(doc))
            await db.members.update_many({"guild_id": str(guild.id)}, {"$set": {"messages": 0, "messages_hist": 0}})
        cutoff = datetime.fromisoformat(doc["cutoff"])
        chans = [c for c in guild.text_channels + list(guild.voice_channels) + list(guild.threads)
                 if c.permissions_for(guild.me).read_message_history and c.permissions_for(guild.me).view_channel]
        for c in guild.text_channels:
            try:
                async for t in c.archived_threads(limit=None):
                    chans.append(t)
            except (discord.HTTPException, AttributeError):
                pass
        for ch in chans:
            if str(ch.id) in doc["done"]:
                continue
            counts: dict = {}
            try:
                async for m in ch.history(limit=None, before=cutoff, oldest_first=False):
                    if not m.author.bot:
                        counts[m.author.id] = counts.get(m.author.id, 0) + 1
            except discord.HTTPException:
                pass
            for uid, n in counts.items():
                await db.members.update_one({"guild_id": str(guild.id), "user_id": str(uid)}, {"$inc": {"messages_hist": n}}, upsert=True)
            doc["done"].append(str(ch.id))
            await db.settings.update_one(key, {"$push": {"done": str(ch.id)}, "$inc": {"counted": sum(counts.values())},
                                               "$set": {"total_channels": len(chans)}})
        await db.settings.update_one(key, {"$set": {"status": "done", "finished_at": now().isoformat()}})
        log.info("message backfill finished for %s", guild.id)
    except Exception:
        log.exception("message backfill failed for %s", guild.id)
    finally:
        _backfills.discard(guild.id)


async def card_rows(guild: discord.Guild, member: discord.Member, hidden: set) -> list:
    from .games import level_from
    doc = await db.members.find_one({"guild_id": str(guild.id), "user_id": str(member.id)}, {"_id": 0}) or {}
    roles = [r.name for r in reversed(member.roles) if not r.is_default() and not LEVEL_RE.match(r.name)]
    past = list(dict.fromkeys(r["name"] for r in reversed(doc.get("past_roles", []))
                              if not member.get_role(int(r["id"])) and not re.match(r"^Level \d+(-\d+)?$", r["name"])))[:6]
    b = await db.birthdays.find_one({"guild_id": str(guild.id), "user_id": str(member.id)}, {"_id": 0, "month": 1, "day": 1}) \
        or await db.birthdays.find_one({"user_id": str(member.id)}, {"_id": 0, "month": 1, "day": 1})
    cfg = await get_config(guild.id)
    vals = {"level": level_from(doc.get("xp", 0))[0], "messages": f"{total_messages(doc):,}", "reactions": f"{doc.get('reactions', 0):,}",
            "coins": f"{doc.get('coins', 0):,} {cfg['economy'].get('currency', 'taffies')}", "roles": ", ".join(roles[:5]) or "—",
            "past_roles": ", ".join(past) or "—", "joined": member.joined_at.strftime("%b %d, %Y") if member.joined_at else "—",
            "birthday": f"{datetime(2000, b['month'], b['day']).strftime('%b %d')}" if b else "—"}
    names = {"past_roles": "Past roles"}
    return [(names.get(k, k.title()), vals[k]) for k in CARD_FIELDS if k not in hidden]


async def card_style_for(cfg: dict, prefs: dict):
    w = cfg["welcome"]
    if w.get("allow_custom_card") and prefs.get("style"):
        return {**(w.get("card_style") or {}), **prefs["style"], **({"bg": "pastel"} if prefs["style"].get("bg") == "custom" else {})}, None
    return w.get("card_style") or {}, await card_bg(cfg)


async def member_card(guild, m, prefs: dict) -> bytes:
    cfg = await get_config(guild.id)
    rows = await card_rows(guild, m, set(prefs.get("hidden", [])))
    style, bg = await card_style_for(cfg, prefs)
    avatar = await fetch(m.display_avatar.replace(size=256, format="png").url)
    return await render_profile(avatar, m.display_name, rows, style, bg)


async def medal_images(g: discord.Guild) -> dict:
    out = {}
    for n, k in enumerate(["Diamond", "Gold", "Silver", "Bronze"]):
        e = discord.utils.get(g.emojis, name=f"Taffcoin_{k}")
        out[n] = await fetch(f"https://cdn.discordapp.com/emojis/{e.id}.{'gif' if e.animated else 'png'}?size=96") if e else None
    return out


class Profiles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.board_loop.start()

    def cog_unload(self):
        self.board_loop.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        await asyncio.sleep(15)
        for g in self.bot.guilds:
            if state.authorized(g.id):
                asyncio.create_task(backfill_messages(g))

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, p: discord.RawReactionActionEvent):
        if not p.guild_id or not state.authorized(p.guild_id) or (p.member and p.member.bot) or p.user_id == self.bot.user.id:
            return
        await db.members.update_one({"guild_id": str(p.guild_id), "user_id": str(p.user_id)}, {"$inc": {"reactions": 1}}, upsert=True)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        lost = [r for r in before.roles if r not in after.roles and not LEVEL_RE.match(r.name)]
        if lost and state.authorized(after.guild.id):
            await db.members.update_one({"guild_id": str(after.guild.id), "user_id": str(after.id)},
                                        {"$push": {"past_roles": {"$each": [{"id": str(r.id), "name": r.name, "at": now().isoformat()} for r in lost], "$slice": -30}}},
                                        upsert=True)

    @app_commands.command(name="viewcard", description="Show someone's member card: messages, reactions, roles and more")
    @app_commands.rename(member_="member")
    async def viewcard(self, i: discord.Interaction, member_: discord.Member | None = None):
        m = member_ or i.user
        await i.response.defer()
        prefs = await db.card_prefs.find_one({"guild_id": str(i.guild_id), "user_id": str(m.id)}, {"_id": 0}) or {}
        img = await member_card(i.guild, m, prefs)
        await i.followup.send(file=discord.File(io.BytesIO(img), filename=f"card-{m.id}-{int(now().timestamp())}.png"))

    @tasks.loop(seconds=30)
    async def board_loop(self):
        for g in list(self.bot.guilds):
            if not state.authorized(g.id):
                continue
            cfg = await get_config(g.id)
            if not cfg["features"].get("levels"):
                continue
            try:
                await self.update_board(g, cfg)
            except Exception:
                log.exception("leaderboard update failed for %s", g.id)

    @board_loop.before_loop
    async def before_board(self):
        await self.bot.wait_until_ready()

    async def update_board(self, g: discord.Guild, cfg: dict):
        from .games import level_from
        lv = cfg["levels"]
        top = [d async for d in db.members.find({"guild_id": str(g.id), "xp": {"$gt": 0}}, {"_id": 0, "user_id": 1, "xp": 1, "name": 1}).sort("xp", -1).limit(25)]
        top = [d for d in top if g.get_member(int(d["user_id"]))][:10]
        yap = g.get_role(ival(lv.get("top_role")) or 0)
        if yap and top:
            leader = g.get_member(int(top[0]["user_id"]))
            for m in yap.members:
                if m != leader:
                    await m.remove_roles(yap, reason="No longer the top yapper")
            if leader and yap not in leader.roles:
                await leader.add_roles(yap, reason="Most XP in the server")
        ch = g.get_channel(ival(lv.get("leaderboard_channel")) or 0)
        if not ch:
            return
        from zoneinfo import ZoneInfo
        date = datetime.now(ZoneInfo("America/New_York")).strftime("%B %d, %Y")
        sig = (tuple((d["user_id"], d["xp"]) for d in top), date, ch.id)
        if _board_sig.get(g.id) == sig:
            return
        rows = []
        for d in top:
            m = g.get_member(int(d["user_id"]))
            rows.append({"name": m.display_name, "level": level_from(d["xp"])[0], "xp": d["xp"],
                         "avatar": await fetch(m.display_avatar.replace(size=64, format="png").url)})
        medal_imgs = await medal_images(g)
        gif = await asyncio.to_thread(render_leaderboard_gif, rows, medal_imgs, date, g.name)
        file = discord.File(io.BytesIO(gif), filename="leaderboard.gif")
        content = "🏆 **Top 10 yappers** — updates by itself"
        msg = None
        if lv.get("leaderboard_message_id"):
            try:
                msg = await ch.fetch_message(int(lv["leaderboard_message_id"]))
            except discord.NotFound:
                msg = None
            except (TypeError, ValueError):
                msg = None
            except discord.HTTPException as e:
                log.warning("leaderboard fetch failed in %s: %s", g.id, e)
                return
        if msg:
            try:
                await msg.edit(content=content, attachments=[file])
            except discord.NotFound:
                msg = None
            except discord.HTTPException as e:
                log.warning("leaderboard edit failed in %s: %s", g.id, e)
                return
        if not msg:
            msg = await ch.send(content, file=file, allowed_mentions=discord.AllowedMentions.none())
            await state.set_cfg(g.id, "levels.leaderboard_message_id", str(msg.id))
        _board_sig[g.id] = sig


async def setup(bot):
    await bot.add_cog(Profiles(bot))
