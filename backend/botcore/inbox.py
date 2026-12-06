import re
import asyncio
import io
import mimetypes
import os
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands
from pymongo.errors import DuplicateKeyError

from . import state
from .state import db, log, new_id, now

MAX_FILE = 10 * 1024 * 1024
ROUTE_IN = timedelta(minutes=30)
ROUTE_OUT = timedelta(hours=24)
_pending: dict = {}


def store_file(path: str, data: bytes, ctype: str) -> str:
    from auth import _put
    return _put(path, data, ctype)


async def save_files(thread_gid: str, uid: str, files: list) -> list:
    out = []
    for name, data, ctype in files:
        ext = re.sub(r"[^a-z0-9]", "", name.rsplit(".", 1)[-1].lower())[:8] if "." in name else ""
        ext = ext or "bin"
        path = f"overseer/dm/{thread_gid}/{uid}/{new_id()}.{ext}"
        try:
            stored = await asyncio.to_thread(store_file, path, data, ctype)
            out.append({"path": stored, "name": name[:120], "type": ctype, "size": len(data)})
        except Exception as e:
            log.warning("dm file store failed: %s", e)
    return out


async def record(gid: str, user: discord.abc.User, direction: str, text: str, files: list, by: str = "",
                 source_message_id: str = "", by_id: str = "", by_discord_id: str = "",
                 discord_message_id: str = "") -> bool:
    uid = str(user.id)
    message = {"id": new_id(), "guild_id": gid, "user_id": uid, "dir": direction, "text": text[:4000],
               "files": files, "by": by, "at": now().isoformat()}
    if source_message_id:
        message["_id"] = source_message_id
    if by_id:
        message["by_id"] = by_id
    if by_discord_id:
        message["by_discord_id"] = by_discord_id
    if discord_message_id:
        message["discord_message_id"] = discord_message_id
    try:
        await db.dm_messages.insert_one(message)
    except DuplicateKeyError:
        log.info("Ignoring replayed inbound DM message_id=%s", source_message_id)
        return False
    preview = text[:120] or (f"📎 {files[0]['name']}" if files else "")
    await db.dm_threads.update_one({"guild_id": gid, "user_id": uid}, {
        "$set": {"user_name": f"{user.display_name} (@{user.name})", "avatar": user.display_avatar.replace(size=64).url,
                 "last_at": now().isoformat(), "last_text": preview, "last_dir": direction},
        "$inc": {"unread": 1 if direction == "in" else 0}}, upsert=True)
    return True


def recipients(bot, gid: str) -> list[int]:
    if gid == "overseer":
        return list(state.OWNER_IDS)
    g = bot.get_guild(int(gid))
    if not g:
        return []
    cfg = state._cfg_cache.get(gid) or {}
    perms = cfg.get("dashboard_perms") or {}
    staff = [int(k) for k, v in perms.items() if v in ("admin", "mod") and k.isdigit() and g.get_member(int(k))]
    role_ids = {state.ival((cfg.get("roles") or {}).get(k)) for k in ("admin_role", "mod_role")} - {None}
    for rid in role_ids:
        r = g.get_role(rid)
        staff += [m.id for m in (r.members if r else []) if not m.bot and perms.get(str(m.id)) != "viewer"]
    return [g.owner_id, *staff]


async def remember_target(staff_id: int, gid: str, sender: discord.abc.User, where: str):
    doc = await db.dm_reply_targets.find_one({"staff_id": str(staff_id)}, {"_id": 0}) or {}
    recent = [t for t in doc.get("recent", []) if not (t["gid"] == gid and t["user_id"] == str(sender.id))]
    recent.insert(0, {"gid": gid, "user_id": str(sender.id), "name": f"{sender.display_name} (@{sender.name})", "where": where})
    await db.dm_reply_targets.update_one({"staff_id": str(staff_id)}, {"$set": {"recent": recent[:10]}}, upsert=True)


async def notify(bot, gid: str, msg: discord.Message):
    sender = msg.author
    where = "the Overseer" if gid == "overseer" else bot.get_guild(int(gid)).name
    files = "\n".join(f"📎 [{a.filename}]({a.url})" for a in msg.attachments[:5])
    text = (msg.content or "").strip()
    body = (f"📩 **{sender.mention} said:** · *{where}*\n"
            f"> {text[:1500] if text else '*(no text)*'}" + (f"\n{files}" if files else "") +
            "\n-# Type **/r** to reply · send **stop dms** to turn these alerts off")
    muted = {int(d["user_id"]) async for d in db.dm_optout.find({}, {"_id": 0, "user_id": 1})}
    for rid in set(recipients(bot, gid)) - {sender.id} - muted:
        try:
            u = await bot.fetch_user(rid)
            await u.send(body[:2000], allowed_mentions=discord.AllowedMentions.none())
            await remember_target(rid, gid, sender, where)
        except discord.HTTPException:
            pass


async def deliver(bot, gid: str, msg: discord.Message):
    log.info("Inbound DM event message_id=%s guild_id=%s pid=%s", msg.id, gid, os.getpid())
    files = []
    for a in msg.attachments:
        if a.size <= MAX_FILE:
            try:
                files.append((a.filename, await a.read(), a.content_type or mimetypes.guess_type(a.filename)[0] or "application/octet-stream"))
            except discord.HTTPException:
                pass
    stored = await save_files(gid, str(msg.author.id), files)
    recorded = await record(gid, msg.author, "in", msg.content, stored, source_message_id=str(msg.id))
    if not recorded:
        return False
    await db.dm_routes.update_one({"user_id": str(msg.author.id)},
                                  {"$set": {"guild_id": gid, "until": (now() + ROUTE_IN).isoformat()}}, upsert=True)
    try:
        await msg.add_reaction("✅")
    except discord.HTTPException:
        pass
    await notify(bot, gid, msg)
    return True


async def send_staff_dm(gid: str, user_id, text: str, files: list, actor: dict, header: str = ""):
    bot = state.BOT
    user = await bot.fetch_user(int(user_id))
    if not header:
        header = "📨 **Message from the Overseer** (bot owner)" if gid == "overseer" else f"📨 **Message from the {bot.get_guild(int(gid)).name} staff**"
    body = f"{header}\n\n{text}".strip()[:1990] if text else header
    dfiles = [discord.File(io.BytesIO(d), filename=n) for n, d, _ in files]
    sent = await user.send(content=body + "\n-# Reply here to answer them.", files=dfiles)
    stored = await save_files(gid, str(user.id), files)
    by = actor.get("username") or actor.get("email") or "dashboard"
    await record(gid, user, "out", text, stored, by=by, by_id=actor.get("user_id", ""),
                 by_discord_id=str(actor.get("discord_id") or ""), discord_message_id=str(sent.id))
    await db.dm_routes.update_one({"user_id": str(user.id)},
                                  {"$set": {"guild_id": gid, "until": (now() + ROUTE_OUT).isoformat()}}, upsert=True)


def shared_guilds(bot, uid: int) -> list[discord.Guild]:
    return [g for g in bot.guilds if state.authorized(g.id) and g.get_member(uid)]


class PickServer(discord.ui.View):
    def __init__(self, bot, uid: int, guilds: list):
        super().__init__(timeout=600)
        self.bot, self.uid = bot, uid
        sel = discord.ui.Select(placeholder="Which server is this message for?",
                                options=[discord.SelectOption(label=g.name[:100], value=str(g.id)) for g in guilds[:25]])
        sel.callback = self.chosen
        self.add_item(sel)

    async def chosen(self, i: discord.Interaction):
        gid = i.data["values"][0]
        g = self.bot.get_guild(int(gid))
        msgs = _pending.pop(self.uid, [])
        await i.response.edit_message(content=f"📬 Sent to the **{g.name}** owner and admins! Anything else you send in the next 30 minutes goes to them too.",
                                      view=None)
        for m in msgs:
            await deliver(self.bot, gid, m)


class Inbox(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="r", description="Reply to a member who messaged your server through Overseer's DMs")
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @app_commands.describe(message="Your reply", to="Who to reply to (defaults to the latest message)", file="Optional file to send")
    async def reply(self, i: discord.Interaction, message: str, to: str = "", file: discord.Attachment | None = None):
        doc = await db.dm_reply_targets.find_one({"staff_id": str(i.user.id)}, {"_id": 0}) or {}
        recent = doc.get("recent", [])
        t = next((x for x in recent if f"{x['gid']}:{x['user_id']}" == to), None) if to else (recent[0] if recent else None)
        if not t:
            return await i.response.send_message("📭 There's nobody to reply to yet. You'll get a DM from me when a member messages your server.", ephemeral=True)
        if i.user.id not in recipients(self.bot, t["gid"]):
            return await i.response.send_message("🔒 You can't reply for that server anymore.", ephemeral=True)
        await i.response.defer(ephemeral=True, thinking=True)
        files = []
        if file and file.size <= MAX_FILE:
            files.append((file.filename, await file.read(), file.content_type or "application/octet-stream"))
        try:
            await send_staff_dm(t["gid"], t["user_id"], message, files,
                                {"username": f"{i.user.name} (via /r)", "discord_id": str(i.user.id)})
        except (discord.HTTPException, ValueError):
            return await i.followup.send("⚠️ Discord wouldn't deliver it (they may have DMs turned off).", ephemeral=True)
        await i.followup.send(f"✅ Sent to **{t['name']}** for *{t['where']}*. It's in the dashboard Inbox too.", ephemeral=True)

    @reply.autocomplete("to")
    async def reply_to_auto(self, i: discord.Interaction, current: str):
        doc = await db.dm_reply_targets.find_one({"staff_id": str(i.user.id)}, {"_id": 0}) or {}
        return [app_commands.Choice(name=f"{t['name']} · {t['where']}"[:100], value=f"{t['gid']}:{t['user_id']}")
                for t in doc.get("recent", []) if current.lower() in t["name"].lower()][:25]

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.guild or msg.author.bot or not (msg.content or msg.attachments):
            return
        uid = msg.author.id
        cmd = msg.content.strip().lower().rstrip("!.")
        if cmd in ("stop dms", "resume dms"):
            if cmd == "stop dms":
                await db.dm_optout.update_one({"user_id": str(uid)}, {"$set": {"user_id": str(uid), "at": now().isoformat()}}, upsert=True)
                return await msg.channel.send("🔕 Got it! I won't DM you when members message the server anymore. Send **resume dms** to turn them back on.")
            await db.dm_optout.delete_one({"user_id": str(uid)})
            return await msg.channel.send("🔔 Welcome back! I'll DM you again when members send a message to your server.")
        route = await db.dm_routes.find_one({"user_id": str(uid), "until": {"$gt": now().isoformat()}}, {"_id": 0})
        if route and (route["guild_id"] == "overseer" or self.bot.get_guild(int(route["guild_id"]))):
            return await deliver(self.bot, route["guild_id"], msg)
        guilds = shared_guilds(self.bot, uid)
        if not guilds:
            return await msg.channel.send("👋 Hi! I'm Overseer. I'm not in any server you're in, so there's nobody to pass your message to.")
        if len(guilds) == 1:
            delivered = await deliver(self.bot, str(guilds[0].id), msg)
            if delivered:
                await msg.channel.send(f"📬 Sent to the **{guilds[0].name}** owner and admins.")
            return
        first = uid not in _pending
        _pending.setdefault(uid, []).append(msg)
        if first:
            await msg.channel.send("📬 Which server should get your message? Pick one below:", view=PickServer(self.bot, uid, guilds))


async def setup(bot):
    await bot.add_cog(Inbox(bot))
