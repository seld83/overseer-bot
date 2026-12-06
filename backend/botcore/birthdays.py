import calendar
import io
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .cards import fetch, render_birthday
from .games import add_coins, money
from .state import db, get_config, ival, log, now, set_cfg, temp_reply

MONTHS = list(calendar.month_name)[1:]
DEFAULT_TZ = "America/New_York"


def valid_tz(tz: str) -> Optional[str]:
    try:
        ZoneInfo(tz)
        return tz
    except Exception:
        return None


def bday_today(b, local: datetime) -> bool:
    m, d = int(b["month"]), int(b["day"])
    if (m, d) == (2, 29) and not calendar.isleap(local.year):
        d = 28
    return (local.month, local.day) == (m, d)


def next_occurrence(b, ref: datetime) -> datetime:
    local = ref.astimezone(ZoneInfo(b["tz"])).replace(hour=0, minute=0, second=0, microsecond=0)
    for year in (local.year, local.year + 1, local.year + 2):
        d = int(b["day"]) if not (int(b["month"]) == 2 and int(b["day"]) == 29 and not calendar.isleap(year)) else 28
        cand = local.replace(year=year, month=int(b["month"]), day=d)
        if cand >= local:
            return cand
    return local


async def ensure_birthday_setup(guild: discord.Guild, force: bool = False):
    if not state.authorized(guild.id):
        return
    cfg = await get_config(guild.id)
    if not force and (not cfg["features"].get("birthdays") or cfg["birthdays"].get("setup_done")):
        return
    bd, me = cfg["birthdays"], guild.me
    try:
        if not guild.get_channel(ival(cfg["channels"].get("birthdays")) or 0):
            ch = discord.utils.get(guild.text_channels, name="birthdays") or await guild.create_text_channel(
                "birthdays", topic="🎂 Birthday wishes from Overseer — set yours with /birthday set",
                overwrites={guild.default_role: discord.PermissionOverwrite(send_messages=False, add_reactions=True),
                            me: discord.PermissionOverwrite(send_messages=True, embed_links=True, attach_files=True)},
                reason="Birthday announcements")
            await set_cfg(guild.id, "channels.birthdays", str(ch.id))
        for key, name, color in (("role_id", "Birthday", discord.Colour(0xFFB6D9)), ("ping_role_id", "Birthday Ping", discord.Colour.default())):
            if not guild.get_role(ival(bd.get(key)) or 0):
                r = discord.utils.get(guild.roles, name=name) or await guild.create_role(
                    name=name, colour=color, hoist=key == "role_id", mentionable=key == "ping_role_id", reason="Birthday setup")
                await set_cfg(guild.id, f"birthdays.{key}", str(r.id))
        await set_cfg(guild.id, "birthdays.setup_done", True)
    except discord.HTTPException as e:
        log.warning("birthday setup failed in %s: %s", guild.id, e)
        return str(e)


async def announce(bot, guild, cfg, b, m: discord.Member, local: datetime):
    bd = cfg["birthdays"]
    ch = guild.get_channel(ival(cfg["channels"].get("birthdays")) or 0)
    ping = guild.get_role(ival(bd.get("ping_role_id")) or 0)
    text = (bd.get("message") or "🎂 Happy birthday {member}!").replace("{member}", m.mention).replace("{name}", m.display_name)
    gift = int(bd.get("gift", 0) or 0)
    if gift and cfg["features"].get("economy"):
        await add_coins(guild.id, m.id, gift)
        text += f"\n🎁 Here's a gift of {money(cfg, gift)}!"
    if ch:
        avatar = await fetch(m.display_avatar.replace(size=256, format="png").url)
        img = await render_birthday(avatar, m.display_name)
        await ch.send(content=f"{ping.mention + ' ' if ping else ''}{text}",
                      file=discord.File(io.BytesIO(img), filename="birthday.png"),
                      allowed_mentions=discord.AllowedMentions(everyone=False, users=True, roles=True))
    r = guild.get_role(ival(bd.get("role_id")) or 0)
    if r:
        await m.add_roles(r, reason="Birthday!")
        await db.birthdays.update_one({"guild_id": str(guild.id), "user_id": str(m.id)},
                                      {"$set": {"role_until": (now() + timedelta(hours=24)).isoformat()}})


async def tick(bot):
    ts = now()
    for guild in bot.guilds:
        if not state.authorized(guild.id):
            continue
        cfg = await get_config(guild.id)
        if not cfg["features"].get("birthdays"):
            continue
        hour = int(cfg["birthdays"].get("hour", 9))
        async for b in db.birthdays.find({"guild_id": str(guild.id)}, {"_id": 0}):
            if not valid_tz(b.get("tz", "")):
                continue
            local = ts.astimezone(ZoneInfo(b["tz"]))
            if not bday_today(b, local) or local.hour < hour or b.get("last_year") == local.year:
                continue
            await db.birthdays.update_one({"guild_id": b["guild_id"], "user_id": b["user_id"]}, {"$set": {"last_year": local.year}})
            m = guild.get_member(int(b["user_id"]))
            if m:
                try:
                    await announce(bot, guild, cfg, b, m, local)
                except discord.HTTPException as e:
                    log.warning("birthday announce failed: %s", e)
    async for b in db.birthdays.find({"role_until": {"$ne": None, "$lte": ts.isoformat()}}, {"_id": 0}):
        await db.birthdays.update_one({"guild_id": b["guild_id"], "user_id": b["user_id"]}, {"$set": {"role_until": None}})
        guild = bot.get_guild(int(b["guild_id"]))
        cfg = guild and await get_config(guild.id)
        r = guild and guild.get_role(ival(cfg["birthdays"].get("role_id")) or 0)
        m = guild and guild.get_member(int(b["user_id"]))
        if r and m and r in m.roles:
            try:
                await m.remove_roles(r, reason="Birthday is over")
            except discord.HTTPException:
                pass


def fmt(b):
    return f"{MONTHS[int(b['month']) - 1]} {int(b['day'])}"


async def save_everywhere(bot, user, month: int, day: int, last_year=None):
    await db.birthdays_global.update_one({"user_id": str(user.id)}, {"$set": {"month": month, "day": day}}, upsert=True)
    for g in bot.guilds:
        m = g.get_member(user.id)
        if not m or not state.authorized(g.id):
            continue
        doc = {"guild_id": str(g.id), "user_id": str(user.id), "name": m.display_name, "month": month, "day": day, "tz": DEFAULT_TZ}
        if last_year:
            doc["last_year"] = last_year
        await db.birthdays.update_one({"guild_id": doc["guild_id"], "user_id": doc["user_id"]},
                                      {"$set": doc, "$setOnInsert": {"role_until": None}}, upsert=True)


class Birthdays(commands.Cog):
    birthday = app_commands.Group(name="birthday", description="Save your birthday 🎂", guild_only=True)

    def __init__(self, bot):
        self.bot = bot

    async def gate(self, i):
        cfg = await get_config(i.guild_id)
        if not cfg["features"].get("birthdays"):
            await temp_reply(i, "Birthdays are turned off in this server.")
            return None
        return cfg

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        g = await db.birthdays_global.find_one({"user_id": str(m.id)}, {"_id": 0})
        if g and state.authorized(m.guild.id):
            await db.birthdays.update_one({"guild_id": str(m.guild.id), "user_id": str(m.id)},
                                          {"$set": {"name": m.display_name, "month": g["month"], "day": g["day"], "tz": DEFAULT_TZ},
                                           "$setOnInsert": {"role_until": None}}, upsert=True)

    @birthday.command(name="set", description="Save your birthday (in every server with Overseer)")
    @app_commands.describe(month="Month (1-12)", day="Day of the month")
    async def set_(self, i: discord.Interaction, month: app_commands.Range[int, 1, 12], day: app_commands.Range[int, 1, 31]):
        if not await self.gate(i):
            return
        if day > calendar.monthrange(2024, month)[1]:
            return await temp_reply(i, "That date doesn't exist — double-check the day.")
        tz = DEFAULT_TZ
        local = now().astimezone(ZoneInfo(tz))
        doc = {"guild_id": str(i.guild_id), "user_id": str(i.user.id), "name": i.user.display_name, "month": month, "day": day, "tz": tz}
        if bday_today(doc, local):
            doc["last_year"] = local.year
        await save_everywhere(self.bot, i.user, month, day, doc.get("last_year"))
        await i.response.send_message(f"🎂 Saved! Your birthday is **{fmt(doc)}** in every server I share with you. I'll celebrate you on the day 💖", ephemeral=True)

    @birthday.command(name="remove", description="Forget your birthday")
    async def remove(self, i: discord.Interaction):
        await db.birthdays_global.delete_one({"user_id": str(i.user.id)})
        res = await db.birthdays.delete_many({"user_id": str(i.user.id)})
        await temp_reply(i, "🗑️ Your birthday was removed." if res.deleted_count else "You haven't saved a birthday.")

    @birthday.command(name="view", description="See someone's birthday")
    @app_commands.rename(member_="member")
    async def view(self, i: discord.Interaction, member_: Optional[discord.Member] = None):
        m = member_ or i.user
        b = await db.birthdays.find_one({"guild_id": str(i.guild_id), "user_id": str(m.id)}, {"_id": 0})
        await i.response.send_message(f"🎂 **{m.display_name}**'s birthday is **{fmt(b)}**" if b else f"**{m.display_name}** hasn't saved a birthday yet.",
                                      ephemeral=True)

    @birthday.command(name="pings", description="Get pinged (or not) when it's someone's birthday")
    async def pings(self, i: discord.Interaction, on: bool):
        cfg = await self.gate(i)
        if not cfg:
            return
        r = i.guild.get_role(ival(cfg["birthdays"].get("ping_role_id")) or 0)
        if not r:
            return await temp_reply(i, "The Birthday Ping role isn't set up yet — ask an admin.")
        try:
            await (i.user.add_roles if on else i.user.remove_roles)(r, reason="Birthday ping opt-in")
        except discord.HTTPException:
            return await temp_reply(i, "I couldn't change that role (my role is too low).")
        await temp_reply(i, "🔔 You'll be pinged for birthdays now!" if on else "🔕 No more birthday pings.")

    @app_commands.command(description="See upcoming birthdays")
    async def birthdays(self, i: discord.Interaction):
        if not await self.gate(i):
            return
        docs = await db.birthdays.find({"guild_id": str(i.guild_id)}, {"_id": 0}).to_list(2000)
        docs = [d for d in docs if i.guild.get_member(int(d["user_id"]))]
        ref = now()
        docs.sort(key=lambda d: next_occurrence(d, ref).replace(tzinfo=None))
        lines = [f"🎈 **{fmt(d)}** — <@{d['user_id']}>" for d in docs[:12]]
        e = discord.Embed(title="🎂 Upcoming birthdays", color=0xFFD1DC,
                          description="\n".join(lines) or "No birthdays saved yet — add yours with /birthday set!")
        await i.response.send_message(embed=e, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Birthdays(bot))
