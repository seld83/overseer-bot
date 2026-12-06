"""/purge with filters. Nothing is stored: matching messages are held in memory, deleted, and a transcript is DMed to whoever ran it."""
import io
import re
import zipfile
from datetime import timedelta
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .access import everywhere
from .state import log_embed, modlog, now, temp_reply
from .timeparse import time_range, user_tz, zone

MAX, SCAN, ZIP_LIMIT = 1500, 10000, 8 * 1024 * 1024
CUSTOM_EMOJI = re.compile(r"<a?:\w{2,32}:\d{15,21}>")
UNICODE_EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\u2B50\u2B55\u203C\u2049]")
LINK = re.compile(r"https?://\S+", re.I)
HAS = ["anything", "files", "images", "emotes", "stickers", "links", "embeds", "no text"]


def terms(text: str | None):
    """'love, "good night", hug' -> exact phrases in quotes, whole words otherwise."""
    out = []
    for phrase, word in re.findall(r'\s*(?:"([^"]+)"|([^,]+))', text or ""):
        t = (phrase or word).strip()
        if t:
            out.append(re.compile(re.escape(t), re.I) if phrase or " " in t else re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.I))
    return out


def matches(m, words, wrapped: str | None, has: str, user_id: int | None) -> bool:
    if user_id and m.author.id != user_id:
        return False
    text = m.content or ""
    if words and not any(w.search(text) for w in words):
        return False
    if wrapped:
        s = text.strip()
        if not (len(s) > 2 * len(wrapped) and s.startswith(wrapped) and s.endswith(wrapped)):
            return False
    return {
        "anything": True, "files": bool(m.attachments), "links": bool(LINK.search(text)), "embeds": bool(m.embeds),
        "images": any((a.content_type or "").startswith("image/") for a in m.attachments),
        "emotes": bool(CUSTOM_EMOJI.search(text) or UNICODE_EMOJI.search(text)), "stickers": bool(m.stickers), "no text": not text.strip(),
    }[has]


def line(m) -> str:
    bits = [f"[{m.created_at:%Y-%m-%d %H:%M:%S} UTC] {m.author} ({m.author.id})", m.content or "(no text)"]
    bits += [f"  📎 {a.filename} — {a.url}" for a in m.attachments]
    bits += [f"  🏷️ sticker: {s.name}" for s in m.stickers]
    bits += [f"  🔗 embed: {e.title or e.url or 'embed'}" for e in m.embeds]
    return "\n".join(bits)


async def transcript(msgs, where: str):
    txt = f"Overseer /purge transcript — {where}\n{len(msgs)} messages, oldest first. Overseer kept no copy.\n\n" + "\n\n".join(line(m) for m in reversed(msgs))
    files = [discord.File(io.BytesIO(txt.encode()), filename="purge-transcript.txt")]
    buf, total, skipped = io.BytesIO(), 0, 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        async with aiohttp.ClientSession() as s:
            for m in msgs:
                for a in m.attachments:
                    if total + a.size > ZIP_LIMIT:
                        skipped += 1
                        continue
                    try:
                        async with s.get(a.url) as r:
                            data = await r.read()
                        z.writestr(f"{m.id}-{a.filename}", data)
                        total += len(data)
                    except aiohttp.ClientError:
                        skipped += 1
    if total:
        files.append(discord.File(io.BytesIO(buf.getvalue()), filename="purge-files.zip"))
    return files, skipped


async def wipe(channel, msgs, bulk_ok: bool):
    cutoff = now() - timedelta(days=13, hours=23)
    recent = [m for m in msgs if bulk_ok and m.created_at > cutoff]
    old = [m for m in msgs if m not in recent]
    done = 0
    for n in range(0, len(recent), 100):
        chunk = recent[n:n + 100]
        try:
            if len(chunk) == 1:
                await chunk[0].delete()
            else:
                await channel.delete_messages(chunk)
            done += len(chunk)
        except discord.HTTPException:
            pass
    for m in old:
        try:
            await m.delete()
            done += 1
        except discord.HTTPException:
            pass
    return done


class Confirm(discord.ui.View):
    def __init__(self, uid):
        super().__init__(timeout=120)
        self.uid, self.ok = uid, None

    async def interaction_check(self, i):
        return i.user.id == self.uid

    @discord.ui.button(label="Delete them", emoji="🧽", style=discord.ButtonStyle.danger)
    async def yes(self, i, _b):
        self.ok = True
        self.stop()
        await i.response.edit_message(content="🧽 Deleting… I'll DM you the transcript when it's done.", view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def no(self, i, _b):
        self.ok = False
        self.stop()
        await i.response.edit_message(content="Cancelled — nothing was deleted.", view=None)


class Purge(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @everywhere
    @app_commands.command(description="Delete messages by words, *actions*, emotes, files, a person or a time range (max 1500)")
    @app_commands.describe(
        count="How many matching messages to delete (1-1500)", contains='Words or "exact phrases", comma separated — e.g. love, "good night"',
        wrapped="Only messages that start AND end with this, e.g. * for *hugs tightly*", has="Only messages that have this",
        user="Only this person's messages", start="From this time, e.g. 12:00, 12:00 PM or 2026-12-01 14:00 (your /settime zone)",
        end="Until this time, e.g. 12:30 PM")
    @app_commands.choices(has=[app_commands.Choice(name=h.title(), value=h) for h in HAS])
    async def purge(self, i: discord.Interaction, count: app_commands.Range[int, 1, MAX] = 100, contains: Optional[str] = None,
                    wrapped: Optional[app_commands.Range[str, 1, 10]] = None, has: str = "anything", user: Optional[discord.User] = None,
                    start: Optional[str] = None, end: Optional[str] = None):
        guild = i.guild if i.guild_id and self.bot.get_guild(i.guild_id) else None
        if guild:
            if not i.permissions.manage_messages:
                return await temp_reply(i, "🔒 You need the **Manage Messages** permission in this server to use /purge.")
            if not (i.app_permissions.manage_messages and i.app_permissions.read_message_history):
                return await temp_reply(i, "I need **Manage Messages** and **Read Message History** in this channel.")
            channel, mine_only, where = i.channel, False, f"#{getattr(i.channel, 'name', 'channel')} in {guild.name}"
        else:
            dm = await i.user.create_dm()
            if i.channel_id != dm.id:
                return await temp_reply(i, "🔒 Discord doesn't let any app read or delete messages in other people's DMs or group chats. "
                                           "/purge works in servers Overseer is in (with Manage Messages) and in your DM with Overseer.", 15)
            channel, mine_only, where = dm, True, "your DM with Overseer"
        tz = zone(await user_tz(i.user.id))
        after, before = time_range(start, end, tz)
        if (start and not after) or (end and not before):
            return await temp_reply(i, "I couldn't read that time. Try **12:00**, **12:30 PM** or **2026-12-01 14:00**.", 12)
        await i.response.defer(ephemeral=True, thinking=True)
        words, uid = terms(contains), self.bot.user.id if mine_only else (user.id if user else None)
        found = []
        async for m in channel.history(limit=SCAN, after=after, before=before, oldest_first=False):
            if m.id != getattr(i, "id", 0) and matches(m, words, wrapped, has, uid):
                found.append(m)
                if len(found) >= count:
                    break
        if not found:
            return await i.followup.send("No messages matched those filters.", ephemeral=True)
        old = sum(1 for m in found if m.created_at < now() - timedelta(days=14))
        slow = f"\n-# {old} are older than 14 days and are deleted one by one, so this may take ~{max(1, old // 60)} min." if old else ""
        note = "\n-# Discord only lets me delete my own messages here." if mine_only else ""
        view = Confirm(i.user.id)
        await i.followup.send(f"Found **{len(found)}** matching messages in {where}. Delete them?{slow}{note}", view=view, ephemeral=True)
        if await view.wait() or not view.ok:
            return
        files, skipped = await transcript(found, where)
        done = await wipe(channel, found, bulk_ok=bool(guild))
        extra = f"\n-# {skipped} file(s) were too big to include, but their names are in the transcript." if skipped else ""
        try:
            await i.user.send(f"🧽 **/purge finished** in {where}: deleted **{done}** of {len(found)} messages. Here's your transcript.{extra}", files=files)
        except discord.HTTPException:
            pass
        try:
            await i.edit_original_response(content=f"🧽 Done — deleted **{done}** messages. Transcript sent to your DMs.", view=None)
        except discord.HTTPException:
            pass
        if guild:
            await modlog(guild, log_embed("🧽 Purge", channel.mention, By=str(i.user), Count=done,
                                          Filter=", ".join(x for x in (contains and f"contains {contains}", wrapped and f"wrapped {wrapped}",
                                                                       has != "anything" and has, user and str(user), start and f"from {start}", end and f"to {end}") if x) or "none"))


async def setup(bot):
    await bot.add_cog(Purge(bot))
