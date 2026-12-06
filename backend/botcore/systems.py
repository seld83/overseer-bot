import time
from collections import deque
from datetime import datetime, timedelta

import discord
from discord.ext import commands

from . import state
from .state import db, get_config, ival, log, log_embed, modlog, now, set_cfg

_joins: dict = {}


class Systems(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # --- Starboard ---
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, p: discord.RawReactionActionEvent):
        if not p.guild_id or not state.authorized(p.guild_id):
            return
        cfg = await get_config(p.guild_id)
        sb = cfg["starboard"]
        if not sb.get("enabled") or str(p.emoji) != (sb.get("emoji") or "⭐"):
            return
        g = self.bot.get_guild(p.guild_id)
        board = g and g.get_channel(ival(sb.get("channel")) or 0)
        src = g and g.get_channel(p.channel_id)
        if not board or not src or src.id == board.id:
            return
        try:
            msg = await src.fetch_message(p.message_id)
        except discord.HTTPException:
            return
        react = next((r for r in msg.reactions if str(r.emoji) == str(p.emoji)), None)
        count = (react.count - (1 if react.me else 0)) if react else 0
        if react and not sb.get("self_star"):
            async for u in react.users():
                if u.id == msg.author.id:
                    count -= 1
                    break
        if count < int(sb.get("threshold", 3)) or msg.author.bot:
            return
        key = {"guild_id": str(g.id), "message_id": str(msg.id)}
        doc = await db.starboard.find_one(key, {"_id": 0})
        label = f"{sb.get('emoji') or '⭐'} **{count}** · {src.mention}"
        if doc:
            try:
                posted = await board.fetch_message(int(doc["board_id"]))
                return await posted.edit(content=label)
            except discord.HTTPException:
                return
        e = discord.Embed(description=msg.content or None, color=0xFFD166, timestamp=msg.created_at)
        e.set_author(name=msg.author.display_name, icon_url=msg.author.display_avatar.url)
        e.add_field(name="Original", value=f"[Jump to message]({msg.jump_url})")
        img = next((a.url for a in msg.attachments if (a.content_type or "").startswith("image/")), None)
        if img:
            e.set_image(url=img)
        posted = await board.send(content=label, embed=e)
        await db.starboard.insert_one({**key, "board_id": str(posted.id), "at": now().isoformat()})

    # --- Art showcase ---
    async def art_showcase(self, msg: discord.Message, cfg: dict):
        art = cfg.get("art") or {}
        media = [a for a in msg.attachments if (a.content_type or "").split("/")[0] in ("image", "video", "audio")
                 or a.filename.lower().rsplit(".", 1)[-1] in ("mp3", "wav", "ogg", "flac", "m4a", "png", "jpg", "jpeg", "gif", "webp", "mp4", "mov")]
        if not art.get("enabled") or not media or str(msg.channel.id) not in (art.get("channels") or []):
            return
        try:
            await msg.add_reaction(art.get("emoji") or "⭐")
        except discord.HTTPException:
            pass
        out = msg.guild.get_channel(ival(art.get("forward_channel")) or 0)
        if not out or out.id == msg.channel.id:
            return
        files, links = [], []
        for a in media[:10]:
            if a.size <= msg.guild.filesize_limit:
                try:
                    files.append(await a.to_file())
                    continue
                except discord.HTTPException:
                    pass
            links.append(f"[{a.filename}]({a.url})")
        kinds = {(a.content_type or "").split("/")[0] for a in media}
        icon = "🎵" if kinds == {"audio"} else "🎬" if kinds == {"video"} else "🎨"
        e = discord.Embed(description=(msg.content or "")[:3500] or None, color=0xF7A8C4, timestamp=msg.created_at)
        e.set_author(name=msg.author.display_name, icon_url=msg.author.display_avatar.url)
        e.add_field(name="Original", value=f"[Jump to post]({msg.jump_url}) · {msg.channel.mention}")
        if links:
            e.add_field(name="Big files", value="\n".join(links)[:1024], inline=False)
        try:
            await out.send(content=f"{icon} New creation by {msg.author.mention}!", embed=e, files=files,
                           allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        except discord.HTTPException as err:
            log.warning("art forward failed: %s", err)

    # --- Auto-responders ---
    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild or not state.authorized(msg.guild.id):
            return
        cfg = await get_config(msg.guild.id)
        await self.art_showcase(msg, cfg)
        text = msg.content.lower().strip()
        for ar in cfg.get("autoresponders") or []:
            trig = (ar.get("trigger") or "").lower().strip()
            if not trig or not ar.get("response"):
                continue
            hit = text == trig if ar.get("match") == "exact" else (text.startswith(trig) if ar.get("match") == "starts" else trig in text)
            if not hit:
                continue
            if not await state.claim_cooldown(f"autoresponder:{msg.guild.id}:{trig}", 10):
                return
            out = ar["response"].replace("{user}", msg.author.mention).replace("{name}", msg.author.display_name).replace("{server}", msg.guild.name)
            try:
                await msg.channel.send(out[:1900], allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
            except discord.HTTPException:
                pass
            return

    # --- Anti-raid (owner-only settings) ---
    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        if m.bot or not state.authorized(m.guild.id):
            return
        cfg = await get_config(m.guild.id)
        ar = cfg["antiraid"]
        if not ar.get("enabled"):
            return
        days = int(ar.get("min_account_days") or 0)
        if days and (discord.utils.utcnow() - m.created_at) < timedelta(days=days):
            try:
                await m.send(f"👋 Your Discord account is too new to join **{m.guild.name}** (needs to be {days}+ days old). Try again later!")
            except discord.HTTPException:
                pass
            try:
                await m.kick(reason=f"Anti-raid: account younger than {days} days")
                await modlog(m.guild, log_embed("🛡️ Anti-raid kick", f"{m} — account too new", Age=str((discord.utils.utcnow() - m.created_at).days) + " days"))
            except discord.HTTPException:
                pass
            return
        q = _joins.setdefault(m.guild.id, deque())
        t = time.monotonic()
        q.append(t)
        window = int(ar.get("seconds") or 15)
        while q and t - q[0] > window:
            q.popleft()
        if len(q) >= int(ar.get("joins") or 8) and not cfg.get("locked"):
            q.clear()
            alert = m.guild.get_role(ival(ar.get("alert_role")) or 0)
            if ar.get("action") == "lock":
                await set_cfg(m.guild.id, "locked", True)
            await modlog(m.guild, log_embed("🚨 Possible raid detected", f"{ar.get('joins')} joins in {window}s.",
                                            Action="Server locked (unlock with /unlockserver)" if ar.get("action") == "lock" else "Alert only"),
                         content=alert.mention if alert else None)


async def run_schedules(bot):
    ts = now()
    for g in bot.guilds:
        if not state.authorized(g.id):
            continue
        cfg = await get_config(g.id)
        items = cfg.get("schedules") or []
        changed = False
        for s in items:
            if not s.get("enabled", True) or not s.get("message"):
                continue
            last = datetime.fromisoformat(s["last_sent"]) if s.get("last_sent") else None
            if last and ts - last < timedelta(hours=max(1, int(s.get("every_hours") or 24))):
                continue
            ch = g.get_channel(ival(s.get("channel")) or 0)
            if not ch:
                continue
            try:
                await ch.send(s["message"][:1900], allowed_mentions=discord.AllowedMentions(everyone=False, roles=True))
            except discord.HTTPException as e:
                log.warning("schedule send failed: %s", e)
            s["last_sent"] = ts.isoformat()
            changed = True
        if changed:
            await db.guild_configs.update_one({"guild_id": str(g.id)}, {"$set": {"schedules": items}})
            state._cfg_cache.pop(str(g.id), None)


async def setup(bot):
    await bot.add_cog(Systems(bot))
