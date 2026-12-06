import asyncio
import io
import logging
import re
import secrets
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from . import state
from .adult import MAX_BYTES, fernet, sanitize_image
from .access import everywhere, personal
from .economy import is_admin
from .state import db, get_config, ival, now, temp_reply

log = logging.getLogger("overseer.secret")
OPEN, DELETE = "taffy:secret_open:", "taffy:secret_del:"
TTL = timedelta(days=7)
VIEW_SECONDS = 120


def audio_kind(raw: bytes):
    if raw[:4] == b"OggS":
        return "ogg"
    if raw[:3] == b"ID3" or raw[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "mp3"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        return "wav"
    if raw[4:8] == b"ftyp":
        return "m4a"
    return None


def secret_view(token, spent=False):
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="All views used" if spent else "Open secret message", emoji="🔐", disabled=spent,
                                 style=discord.ButtonStyle.secondary if spent else discord.ButtonStyle.primary, custom_id=OPEN + token))
    v.add_item(discord.ui.Button(label="Delete", emoji="🗑️", style=discord.ButtonStyle.danger, custom_id=DELETE + token))
    return v


def is_privileged(i, doc: dict, cfg) -> bool:
    if str(i.user.id) == doc["sender_id"]:
        return True
    if cfg is not None:
        return is_admin(i.user, cfg)
    return bool(i.guild_id and i.permissions.administrator)


def may_open(i, doc: dict, cfg) -> bool:
    if is_privileged(i, doc, cfg) or str(i.user.id) in doc["members"]:
        return True
    allowed = set(doc.get("role_ids") or []) | ({doc["role_id"]} if doc.get("role_id") else set())
    mine = {str(r) for r in getattr(i.user, "_roles", [])}
    return bool(allowed & mine)


async def cfg_for(i):
    """Server settings when Overseer is in this server, otherwise None (DMs, group chats, servers it isn't in)."""
    return None if personal(i) else await get_config(i.guild_id)


def upload_role(guild, cfg):
    return guild.get_role(ival((cfg.get("upload") or {}).get("role")) or ival(cfg["verification"].get("add_role")) or 0)


async def open_secret(i: discord.Interaction, token: str):
    cfg = await cfg_for(i)
    doc = await db.secret_msgs.find_one({"id": token, "guild_id": str(i.guild_id or ""), "done": {"$ne": True}}, {"_id": 0})
    if not doc:
        return await temp_reply(i, "This secret message is no longer available.")
    if not may_open(i, doc, cfg):
        return await temp_reply(i, "🔒 This secret message isn't for you.")
    privileged = is_privileged(i, doc, cfg)
    if not privileged and doc.get("uses_left") is not None:
        doc = await db.secret_msgs.find_one_and_update({"id": token, "done": {"$ne": True}, "uses_left": {"$gt": 0}},
                                                       {"$inc": {"uses_left": -1}, "$push": {"opened_by": str(i.user.id)}}, return_document=True)
        if not doc:
            return await temp_reply(i, "All views of this secret message have been used.")
    await i.response.defer(ephemeral=True, thinking=True)
    f = fernet()
    text = f.decrypt(doc["text"]).decode() if doc.get("text") else ""
    gone = int(now().timestamp()) + VIEW_SECONDS
    e = discord.Embed(title="🔐 Secret message", color=0xB19CD9,
                      description=(text[:3800] + "\n\n" if text else "") + f"-# Only you can see this. It disappears <t:{gone}:R>. Please don't share it.")
    e.set_author(name=f"From {doc.get('sender_name', 'someone')}")
    files = []
    if doc.get("file"):
        name = "secret.jpg" if doc["kind"] == "image" else f"secret.{doc['kind']}"
        files.append(discord.File(io.BytesIO(f.decrypt(doc["file"])), filename=name))
        if doc["kind"] == "image":
            e.set_image(url=f"attachment://{name}")
    msg = await i.followup.send(embed=e, files=files, ephemeral=True, wait=True)
    if doc.get("uses_left") == 0:
        await finish(i.client, doc, "All views used")
    await asyncio.sleep(VIEW_SECONDS)
    try:
        await msg.delete()
    except discord.HTTPException:
        pass


async def finish(bot, doc, why):
    await db.secret_msgs.update_one({"id": doc["id"]}, {"$unset": {"text": "", "file": ""}, "$set": {"done": True}})
    ch = bot.get_channel(int(doc["channel_id"]))
    if ch and doc.get("message_id"):
        try:
            await ch.get_partial_message(int(doc["message_id"])).edit(
                embed=discord.Embed(description=f"🔐 Secret message from <@{doc['sender_id']}> — {why}.", color=0x8A87A1), view=None)
        except discord.HTTPException:
            pass


async def delete_secret(i: discord.Interaction, token: str):
    cfg = await cfg_for(i)
    doc = await db.secret_msgs.find_one({"id": token, "guild_id": str(i.guild_id or ""), "done": {"$ne": True}}, {"_id": 0, "text": 0, "file": 0})
    if not doc:
        return await temp_reply(i, "This secret message is no longer available.")
    if not is_privileged(i, doc, cfg):
        return await temp_reply(i, "Only the sender or an admin can delete this.")
    await i.response.defer(ephemeral=True)
    await finish(i.client, doc, f"deleted by {i.user.display_name}")
    if not i.client.get_channel(int(doc["channel_id"])):
        try:
            await i.message.edit(embed=discord.Embed(description=f"🔐 Secret message from <@{doc['sender_id']}> — deleted by {i.user.display_name}.", color=0x8A87A1), view=None)
        except discord.HTTPException:
            pass
    await i.followup.send("🗑️ Deleted.", ephemeral=True)


class SecretMsgs(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cleanup.start()

    def cog_unload(self):
        self.cleanup.cancel()

    @tasks.loop(seconds=30)
    async def cleanup(self):
        try:
            async for d in db.secret_msgs.find({"done": {"$ne": True}, "expires_at": {"$lte": now()}}, {"_id": 0, "text": 0, "file": 0}):
                await finish(self.bot, d, "expired")
        except Exception:
            log.exception("secret message cleanup failed")

    @cleanup.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    @everywhere
    @app_commands.command(name="upload", description="Send a secret image, audio or text that only the people you pick can open")
    @app_commands.describe(members="Mention as many people as you like, e.g. @Taffy @Bob", roles="Mention roles whose members can open it, e.g. @Mods",
                           text="Secret text", file="An image (PNG/JPEG/GIF/WEBP) or audio (MP3/OGG/WAV/M4A), max 10 MB",
                           uses="How many times it can be opened (leave empty for unlimited)")
    async def upload(self, i: discord.Interaction, members: str | None = None, roles: str | None = None, text: str | None = None,
                     file: discord.Attachment | None = None, uses: app_commands.Range[int, 1, 100] | None = None):
        here = not personal(i)
        cfg = await get_config(i.guild_id) if here else None
        if here:
            need = upload_role(i.guild, cfg)
            if not is_admin(i.user, cfg) and need and need not in i.user.roles:
                return await temp_reply(i, f"🔒 You need the **{need.name}** role to use /upload.")
        if re.search(r"@(everyone|here)\b", f"{members or ''} {roles or ''}"):
            return await temp_reply(i, "@everyone and @here can't be picked.")
        if roles and not i.guild_id:
            return await temp_reply(i, "DMs and group chats have no roles — pick people in **members** instead.")
        ids = [a or b for a, b in re.findall(r"<@!?(\d{15,21})>|(\d{17,21})", members or "")]
        if not here:
            return await self.upload_anywhere(i, ids, roles, text, file, uses)
        people = list({m.id: m for m in (i.guild.get_member(int(x)) for x in ids) if m}.values())
        names = [n.strip().lstrip("@").strip().lower() for n in re.sub(r"<@&\d+>|\d{15,21}", ",", roles or "").split(",")]
        named = {n: discord.utils.find(lambda r, n=n: r.name.lower() == n, i.guild.roles) for n in names if n}
        if missing := [n for n, r in named.items() if not r]:
            return await temp_reply(i, f"I couldn't find the role(s): **{', '.join(missing)[:200]}**. Pick roles from the @ list, or separate typed names with commas.", 12)
        found = [i.guild.get_role(int(a or b)) for a, b in re.findall(r"<@&(\d+)>|(\d{15,21})", roles or "")] + list(named.values())
        picked_roles = list({r.id: r for r in found if r}.values())
        if any(m.bot for m in people):
            return await temp_reply(i, "Bots can't be picked.")
        if any(r.is_default() or r.managed for r in picked_roles):
            return await temp_reply(i, "Pick normal roles — not @everyone or a bot role.")
        if not people and not picked_roles:
            return await temp_reply(i, "Pick at least one member or role who can open it (mention them in **members** or **roles**).")
        if not text and not file:
            return await temp_reply(i, "Add some text, an image or an audio file.")
        await i.response.defer(ephemeral=True, thinking=True)
        got = await self.store(i, file, text, sorted({str(m.id) for m in people}), [str(r.id) for r in picked_roles], uses)
        if not got:
            return
        token, kind = got
        who = ", ".join([m.mention for m in people][:30] + [f"**{r.name}**" for r in picked_roles]) + (" …" if len(people) > 30 else "")
        ping = " ".join([m.mention for m in people] + [r.mention for r in picked_roles])[:1900] or None
        msg = await i.channel.send(content=ping, embed=self.post_embed(i, kind, text, who, uses), view=secret_view(token),
                                   allowed_mentions=discord.AllowedMentions(users=people, roles=picked_roles, everyone=False))
        await db.secret_msgs.update_one({"id": token}, {"$set": {"message_id": str(msg.id)}})
        await i.followup.send("🔐 Sent! Only the people you picked (and admins) can open it.", ephemeral=True)

    async def upload_anywhere(self, i, ids, roles, text, file, uses):
        """DMs, group chats and servers Overseer isn't in: posted through the command reply itself."""
        role_ids = [a or b for a, b in re.findall(r"<@&(\d+)>|(\d{15,21})", roles or "")]
        if roles and (re.sub(r"<@&\d+>|\d{15,21}|[,\s]", "", roles) or not role_ids):
            return await temp_reply(i, "Here I can only use roles you pick from the @ list (typed names don't work in servers I'm not in).", 12)
        ids = sorted(set(ids) - {str(i.client.user.id)})
        if not ids and not role_ids:
            return await temp_reply(i, "Pick at least one person who can open it (mention them in **members**).")
        if not text and not file:
            return await temp_reply(i, "Add some text, an image or an audio file.")
        await i.response.defer(ephemeral=True, thinking=True)
        got = await self.store(i, file, text, ids, role_ids, uses)
        if not got:
            return
        token, kind = got
        who = ", ".join([f"<@{x}>" for x in ids][:30] + [f"<@&{r}>" for r in role_ids]) + (" …" if len(ids) > 30 else "")
        await i.followup.send("🔐 Sent! Only the people you picked can open it.", ephemeral=True)
        ping = " ".join([f"<@{x}>" for x in ids] + [f"<@&{r}>" for r in role_ids])[:1900] or None
        msg = await i.followup.send(content=ping, embed=self.post_embed(i, kind, text, who, uses), view=secret_view(token), wait=True,
                                    allowed_mentions=discord.AllowedMentions(users=[discord.Object(int(x)) for x in ids],
                                                                             roles=[discord.Object(int(r)) for r in role_ids], everyone=False))
        await db.secret_msgs.update_one({"id": token}, {"$set": {"message_id": str(msg.id)}})

    @staticmethod
    def post_embed(i, kind, text, who, uses):
        what = {"image": "🖼️ image", None: "💬 text"}.get(kind, "🎵 audio") + (" + 💬 text" if kind and text else "")
        return discord.Embed(description=f"🔐 **Secret {what}** from {i.user.mention} for {who}\n"
                                         f"Views: **{uses if uses else 'unlimited'}** · disappears <t:{int((now() + TTL).timestamp())}:R>", color=0xB19CD9)

    async def store(self, i, file, text, member_ids, role_ids, uses):
        kind, blob = None, None
        if file:
            if file.size > MAX_BYTES:
                await i.followup.send("That file is over 10 MB.", ephemeral=True)
                return None
            raw = await file.read()
            if img := await asyncio.to_thread(sanitize_image, raw):
                kind, blob = "image", img
            elif ak := audio_kind(raw):
                kind, blob = ak, raw
            del raw
            if not blob:
                await i.followup.send("Only PNG, JPEG, GIF, WEBP images or MP3, OGG, WAV, M4A audio work.", ephemeral=True)
                return None
        f = fernet()
        token = secrets.token_urlsafe(12)
        await db.secret_msgs.insert_one({
            "id": token, "guild_id": str(i.guild_id or ""), "channel_id": str(i.channel_id), "sender_id": str(i.user.id),
            "sender_name": i.user.display_name, "members": member_ids, "role_ids": role_ids, "role_id": "",
            "uses_left": uses, "kind": kind, "file": f.encrypt(blob) if blob else None, "text": f.encrypt(text.encode()) if text else None,
            "opened_by": [], "created": now(), "expires_at": now() + TTL, "done": False})
        return token, kind

    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id", "") if i.type == discord.InteractionType.component else ""
        if not cid.startswith((OPEN, DELETE)) or (not personal(i) and not state.authorized(i.guild_id)):
            return
        if cid.startswith(OPEN):
            await open_secret(i, cid[len(OPEN):])
        elif cid.startswith(DELETE):
            await delete_secret(i, cid[len(DELETE):])


async def setup(bot):
    await bot.add_cog(SecretMsgs(bot))
