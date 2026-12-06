import asyncio
import io
import logging
import math
import secrets
import os
from datetime import datetime, timedelta, timezone

import discord
from cryptography.fernet import Fernet
from discord.ext import commands, tasks
from PIL import Image, ImageDraw, ImageOps

from . import state
from .cards import font
from .state import db, get_config, ival, log_embed, modlog, now, temp_reply

log = logging.getLogger("overseer.adult")
OPEN_ID, YES_ID, NO_ID, CLOSE_ID = "taffy:adult_open", "taffy:adult_yes", "taffy:adult_no", "taffy:adult_close"
VIEW_PREFIX = "taffy:adult_view:"
GIF_NAME = "overseer-18.gif"
MAX_BYTES = 10 * 1024 * 1024
UNVIEWED_TTL = timedelta(hours=23)
ALLOWED_FORMATS = {"PNG", "JPEG", "GIF", "WEBP"}


def sanitize_image(raw: bytes):
    """Checks the real file type and re-saves it so EXIF/GPS and other metadata are dropped."""
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                return None
            probe.verify()
        with Image.open(io.BytesIO(raw)) as im:
            im.seek(0)
            im = ImageOps.exif_transpose(im.convert("RGB"))
            im.thumbnail((2400, 2400))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=90)
            return out.getvalue()
    except Exception:
        return None
DEFAULT_TEXT = (
    "**How it works** 💖\n"
    "Press **Start 18+ verification** below. Overseer opens a private ticket that only you and the admins can see.\n\n"
    "**Trusted adult verification**\n"
    "If staff already know you, or you're verified in a trusted partnered 18+ community, you may only be asked for your birth year.\n\n"
    "**Accepted proof**\n• State ID / driver's license\n• School ID showing date of birth\n• Other admin-approved proof of age\n\n"
    "**🔒 Your privacy**\n"
    "• Cover everything except your **photo** and **date of birth** before uploading.\n"
    "• Overseer hides your upload the moment you send it. Nobody in the ticket can see it.\n"
    "• **One** admin can unlock it **once**, privately, for 2 minutes — then it's destroyed for good.\n"
    "• IDs and full birth dates are **never stored**. We only keep: your Discord ID, Yes/No, the date and who checked.\n\n"
    "**Important**\nIf someone is reasonably suspected of being under 18, staff may remove 18+ access until they verify again."
)
TICKET_TEXT = (
    "Hi {member}! 💖 Upload a photo of your ID here (cover everything except your **photo** and **date of birth**).\n\n"
    "🔒 Your image is hidden the second you send it. Only **one** admin can unlock it, once, privately — it self-destructs after 2 minutes "
    "and never appears in the transcript. Links and forwarded messages are removed, so please upload the file directly."
)


def fernet() -> Fernet:
    return Fernet(os.environ["ADULT_IMAGE_KEY"].encode())


def acfg(cfg: dict) -> dict:
    return {"enabled": False, "panel_channel": "", "panel_message_id": "", "category": "", "grant_role": "",
            "admin_role": "", "mod_role": "", "trial_role": "", "viewer_roles": [], "view_seconds": 120,
            "panel_text": DEFAULT_TEXT, "gif_url": "", **(cfg.get("adult") or {})}


def staff_role(guild, ac, key, name):
    return guild.get_role(ival(ac.get(key)) or 0) or discord.utils.find(lambda r: r.name.lower().startswith(name), guild.roles)


def staff_roles(guild, ac):
    return (staff_role(guild, ac, "admin_role", "grand corner guard"), staff_role(guild, ac, "mod_role", "corner guard"),
            staff_role(guild, ac, "trial_role", "corner cadet"))


def can_view_ids(member, ac) -> bool:
    if not isinstance(member, discord.Member):
        return False
    if member.id == member.guild.owner_id or member.id in state.OWNER_IDS or member.guild_permissions.administrator:
        return True
    ids = {ival(r) for r in ac.get("viewer_roles") or []} - {None}
    admin = staff_roles(member.guild, ac)[0]
    if admin:
        ids.add(admin.id)
    return any(r.id in ids for r in member.roles)


def render_gif() -> bytes:
    w, h, n = 560, 170, 18
    title, sub = font("Fredoka", 46, "SemiBold"), font("Nunito", 20, "Bold")
    frames = []
    for f in range(n):
        t = f / n
        im = Image.new("RGB", (w, h))
        d = ImageDraw.Draw(im)
        for x in range(w):
            k = (x / w + t) % 1
            a, b = (255, 209, 220), (200, 182, 240)
            m = (math.sin(k * math.tau) + 1) / 2
            d.line([(x, 0), (x, h)], fill=tuple(int(a[i] * m + b[i] * (1 - m)) for i in range(3)))
        for s in range(9):
            sx = (s * 71 + int(t * 120)) % w
            sy = 20 + (s * 37) % (h - 40) + int(6 * math.sin((t + s / 9) * math.tau))
            r = 3 + (s % 3)
            d.polygon([(sx, sy - r * 2), (sx + r, sy), (sx, sy + r * 2), (sx - r, sy)], fill=(255, 255, 255))
        bob = int(4 * math.sin(t * math.tau))
        d.rounded_rectangle([40, 62 + bob, 100, 122 + bob], 12, fill=(93, 74, 138))
        d.arc([52, 36 + bob, 88, 82 + bob], 180, 360, fill=(93, 74, 138), width=8)
        d.ellipse([64, 82 + bob, 76, 94 + bob], fill=(255, 209, 220))
        d.text((125, 40), "18+ Verification", font=title, fill=(74, 58, 110))
        d.text((128, 104), "private  ·  one-view  ·  self-destructing", font=sub, fill=(93, 74, 138))
        frames.append(im.convert("P", palette=Image.ADAPTIVE, colors=64))
    buf = io.BytesIO()
    frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:], duration=90, loop=0, optimize=True)
    return buf.getvalue()


def watermark(data: bytes, viewer: str, guild: str) -> tuple[bytes, str]:
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return data, "file"
    im = im.convert("RGB")
    im.thumbnail((1400, 1400))
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    f = font("Nunito", max(14, im.width // 30), "Bold")
    text = f"{guild} age check only · viewed by {viewer} · {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · do not save"
    step = max(60, im.height // 6)
    for i, y in enumerate(range(-step, im.height + step, step)):
        d.text(((i % 2) * -120, y), (text + "   ") * 3, font=f, fill=(255, 255, 255, 110), stroke_width=2, stroke_fill=(0, 0, 0, 90))
    out = Image.alpha_composite(im.convert("RGBA"), over).convert("RGB")
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=80)
    return buf.getvalue(), "image"


def ticket_view(decided=False):
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="ID Verified: Yes", emoji="✅", style=discord.ButtonStyle.success, custom_id=YES_ID, disabled=decided))
    v.add_item(discord.ui.Button(label="ID Verified: No", emoji="❌", style=discord.ButtonStyle.danger, custom_id=NO_ID, disabled=decided))
    v.add_item(discord.ui.Button(label="Close Ticket", emoji="🔒", style=discord.ButtonStyle.secondary, custom_id=CLOSE_ID))
    return v


def lock_view(img_id, viewed=False):
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Being viewed — closing soon" if viewed else "Open ID image (private)", emoji="🔓",
                                 style=discord.ButtonStyle.secondary if viewed else discord.ButtonStyle.primary,
                                 custom_id=VIEW_PREFIX + img_id, disabled=viewed))
    return v


def panel_embed(guild, ac):
    e = discord.Embed(title="🔞 18+ Verification", description=(ac.get("panel_text") or DEFAULT_TEXT)[:3500], color=0xFFD1DC)
    for (label, r) in zip(("👑 Admins", "🛡️ Mods", "🌱 Trial Mods"), staff_roles(guild, ac)):
        people = sorted((m for m in (r.members if r else []) if not m.bot), key=lambda m: m.display_name.lower())
        val = "\n".join(f"• {m.mention} ({m.name})" for m in people)[:1000] or "—"
        e.add_field(name=f"{label} ({len(people)})", value=val, inline=True)
    e.set_image(url=ac.get("gif_url") or f"attachment://{GIF_NAME}")
    e.set_footer(text="This list updates by itself whenever staff roles change.")
    return e


def panel_view():
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Start 18+ verification", emoji="🔞", style=discord.ButtonStyle.primary, custom_id=OPEN_ID))
    return v


async def publish_adult_panel(guild: discord.Guild) -> str:
    ac = acfg(await get_config(guild.id))
    ch = guild.get_channel(ival(ac.get("panel_channel")) or 0)
    if not ch:
        raise ValueError("Pick the 18+ verification channel first")
    e = panel_embed(guild, ac)
    if ac.get("panel_message_id"):
        try:
            m = await ch.fetch_message(int(ac["panel_message_id"]))
            await m.edit(embed=e, view=panel_view())
            return "18+ panel updated"
        except discord.NotFound:
            pass
    files = [] if ac.get("gif_url") else [discord.File(io.BytesIO(await asyncio.to_thread(render_gif)), filename=GIF_NAME)]
    m = await ch.send(embed=e, view=panel_view(), files=files)
    await state.set_cfg(guild.id, "adult.panel_message_id", str(m.id))
    return "18+ panel posted"


async def open_ticket(i: discord.Interaction, ac):
    from .tickets import create_ticket
    if not ac.get("enabled"):
        return await temp_reply(i, "18+ verification is turned off right now.")
    grant = i.guild.get_role(ival(ac.get("grant_role")) or 0)
    if grant and grant in i.user.roles:
        return await temp_reply(i, "You're already 18+ verified! 💖")
    existing = await db.tickets.find_one({"guild_id": str(i.guild_id), "opener_id": str(i.user.id), "kind": "adult", "status": "open"}, {"_id": 0})
    if existing and i.guild.get_channel(int(existing["channel_id"])):
        return await temp_reply(i, f"You already have an 18+ ticket: <#{existing['channel_id']}>", 10)
    if existing:
        await db.tickets.update_one({"id": existing["id"]}, {"$set": {"status": "closed"}})
    await i.response.defer(ephemeral=True, thinking=True)
    try:
        ch = await create_ticket(i.guild, i.user, "adult")
    except discord.HTTPException:
        return await i.followup.send("I couldn't create your ticket — please DM an admin.", ephemeral=True)
    state.ADULT_CHANNELS.add(ch.id)
    await i.followup.send(f"🔞 Your private 18+ ticket is ready: {ch.mention}", ephemeral=True)


async def show_private(i: discord.Interaction, data: bytes, secs: int, note: str):
    shown, _ = await asyncio.to_thread(watermark, data, i.user.name, i.guild.name)
    gone = int(now().timestamp()) + secs
    e = discord.Embed(title="🔒 Private ID view", color=0xB19CD9,
                      description=f"Only you can see this. It disappears <t:{gone}:R>. {note}\nPlease don't save, screenshot or share it.")
    e.set_image(url="attachment://id.jpg")
    msg = await i.followup.send(embed=e, file=discord.File(io.BytesIO(shown), filename="id.jpg"), ephemeral=True, wait=True)
    del shown
    return msg


async def drop_later(msg, secs):
    await asyncio.sleep(secs)
    try:
        await msg.delete()
    except discord.HTTPException:
        pass


async def view_image(i: discord.Interaction, img_id: str, ac):
    doc = await db.adult_images.find_one({"id": img_id, "guild_id": str(i.guild_id)}, {"_id": 0, "uploader_id": 1, "data": 1, "viewed_by": 1})
    if not doc:
        return await temp_reply(i, "This image is no longer available.")
    secs = max(30, min(int(ac.get("view_seconds") or 120), 300))
    if doc["uploader_id"] == str(i.user.id):
        if not doc.get("data"):
            return await temp_reply(i, "This image is no longer available.")
        await i.response.defer(ephemeral=True, thinking=True)
        msg = await show_private(i, fernet().decrypt(doc["data"]), secs, "You uploaded this, so you can open it as often as you like.")
        return asyncio.create_task(drop_later(msg, secs))
    if not can_view_ids(i.user, ac):
        return await temp_reply(i, "Only admins can open ID images.")
    until = now() + timedelta(seconds=secs)
    claimed = await db.adult_images.find_one_and_update(
        {"id": img_id, "guild_id": str(i.guild_id), "viewed_by": None, "data": {"$exists": True}},
        {"$set": {"viewed_by": str(i.user), "viewer_id": str(i.user.id), "viewed_at": now().isoformat(), "view_expires": until}})
    if not claimed:
        who = doc.get("viewed_by")
        return await temp_reply(i, f"This image was already opened by **{who}**." if who else "This image is no longer available.", 10)
    await i.response.defer(ephemeral=True, thinking=True)
    msg = await show_private(i, fernet().decrypt(claimed["data"]), secs, "Nobody else can open it now.")
    try:
        await i.message.edit(embed=discord.Embed(description=f"👁️ Being viewed by **{i.user}** — this disappears <t:{int(until.timestamp())}:R>.", color=0x95D5B2),
                             view=lock_view(img_id, True))
    except discord.HTTPException:
        pass
    asyncio.create_task(drop_later(msg, secs))


async def expire_images(bot):
    """Restart-safe cleanup: wipes viewed/expired images and removes their buttons."""
    t = now()
    async for d in db.adult_images.find({"done": {"$ne": True}, "$or": [{"view_expires": {"$lte": t}}, {"expires_at": {"$lte": t}}]},
                                        {"_id": 0, "id": 1, "channel_id": 1, "lock_message_id": 1}):
        await db.adult_images.update_one({"id": d["id"]}, {"$unset": {"data": ""}, "$set": {"done": True}})
        ch = bot.get_channel(int(d["channel_id"]))
        if ch and d.get("lock_message_id"):
            try:
                await ch.get_partial_message(int(d["lock_message_id"])).delete()
            except discord.HTTPException:
                pass


async def decide(i: discord.Interaction, ac, yes: bool):
    if not can_view_ids(i.user, ac):
        return await temp_reply(i, "Only admins can decide 18+ verification.")
    doc = await db.tickets.find_one({"channel_id": str(i.channel_id), "kind": "adult", "status": "open"}, {"_id": 0})
    if not doc:
        return await temp_reply(i, "This isn't an open 18+ ticket.")
    if doc.get("adult_verified"):
        return await temp_reply(i, f"Already decided: {doc['adult_verified']} by {doc.get('adult_by')}.")
    await i.response.defer()
    viewers = sorted({d["viewed_by"] async for d in db.adult_images.find({"channel_id": str(i.channel_id), "viewed_by": {"$ne": None}}, {"_id": 0, "viewed_by": 1})})
    member = i.guild.get_member(int(doc["opener_id"]))
    note = ""
    if yes and member and (grant := i.guild.get_role(ival(ac.get("grant_role")) or 0)):
        try:
            await member.add_roles(grant, reason=f"18+ verified by {i.user}")
        except discord.HTTPException:
            note = "\n-# ⚠️ I couldn't add the 18+ role — move my role above it."
    word = "Yes" if yes else "No"
    await db.tickets.update_one({"id": doc["id"]}, {"$set": {"adult_verified": word, "adult_by": str(i.user), "adult_viewers": viewers,
                                                              "adult_at": now().isoformat()}})
    line = f"**Is ID Verified: {word}** — by {i.user.mention}" + (f" · ID viewed by {', '.join(viewers)}" if viewers else " · no ID image was viewed")
    await i.followup.send(line + note, allowed_mentions=discord.AllowedMentions.none())
    try:
        await i.message.edit(view=ticket_view(True))
    except discord.HTTPException:
        pass
    await modlog(i.guild, log_embed("🔞 18+ verification", f"<@{doc['opener_id']}>", **{"ID verified": word, "By": str(i.user),
                                                                                       "Viewed by": ", ".join(viewers) or "—"}))


class Adult(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.pending: dict[int, asyncio.Task] = {}
        self.refresh_loop.start()
        self.cleanup_loop.start()

    def cog_unload(self):
        self.refresh_loop.cancel()
        self.cleanup_loop.cancel()

    async def cog_load(self):
        await db.adult_images.create_index("created", expireAfterSeconds=86400)
        async for t in db.tickets.find({"kind": "adult", "status": "open"}, {"_id": 0, "channel_id": 1}):
            state.ADULT_CHANNELS.add(int(t["channel_id"]))

    async def refresh(self, guild, delay=8):
        await asyncio.sleep(delay)
        ac = acfg(await get_config(guild.id))
        if not ac.get("panel_message_id"):
            return
        ch = guild.get_channel(ival(ac.get("panel_channel")) or 0)
        try:
            m = await ch.fetch_message(int(ac["panel_message_id"]))
            await m.edit(embed=panel_embed(guild, ac), view=panel_view())
        except (discord.HTTPException, AttributeError) as e:
            log.info("18+ panel refresh skipped: %s", e)

    def schedule(self, guild):
        t = self.pending.get(guild.id)
        if t and not t.done():
            t.cancel()
        self.pending[guild.id] = asyncio.create_task(self.refresh(guild))

    async def touches_staff(self, guild, roles) -> bool:
        ac = acfg(await get_config(guild.id))
        if not ac.get("panel_message_id"):
            return False
        ids = {r.id for r in staff_roles(guild, ac) if r}
        return any(r.id in ids for r in roles)

    @tasks.loop(seconds=15)
    async def cleanup_loop(self):
        try:
            await expire_images(self.bot)
        except Exception:
            log.exception("ID image cleanup failed")

    @cleanup_loop.before_loop
    async def _wait_cleanup(self):
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=30)
    async def refresh_loop(self):
        for g in self.bot.guilds:
            if state.authorized(g.id):
                await self.refresh(g, 0)

    @refresh_loop.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_member_update(self, b: discord.Member, a: discord.Member):
        if set(b.roles) != set(a.roles) and await self.touches_staff(a.guild, set(b.roles) ^ set(a.roles)):
            self.schedule(a.guild)
        elif b.display_name != a.display_name and await self.touches_staff(a.guild, a.roles):
            self.schedule(a.guild)

    @commands.Cog.listener()
    async def on_member_remove(self, m: discord.Member):
        if await self.touches_staff(m.guild, m.roles):
            self.schedule(m.guild)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if not msg.guild or msg.author.bot or msg.channel.id not in state.ADULT_CHANNELS:
            return
        snaps = getattr(msg, "message_snapshots", None) or []
        links = "http://" in msg.content or "https://" in msg.content
        if not msg.attachments and not snaps and not links:
            return
        files, rejected = [], 0
        for a in msg.attachments:
            raw = None
            if a.size <= MAX_BYTES:
                try:
                    raw = await a.read()
                except discord.HTTPException:
                    raw = None
            clean = await asyncio.to_thread(sanitize_image, raw) if raw else None
            if clean:
                files.append(clean)
            else:
                rejected += 1
            del raw
        try:
            await msg.delete()
        except discord.HTTPException as e:
            log.warning("couldn't hide ID upload in channel %s (HTTP %s)", msg.channel.id, e.status)
        if (snaps or links) and not msg.attachments:
            return await msg.channel.send(f"{msg.author.mention} for privacy, links and forwarded messages are removed here. Please upload the photo directly. 🔒",
                                          delete_after=15)
        for data in files:
            img_id = secrets.token_urlsafe(12)
            created = datetime.now(timezone.utc)
            await db.adult_images.insert_one({"id": img_id, "guild_id": str(msg.guild.id), "channel_id": str(msg.channel.id),
                                              "uploader_id": str(msg.author.id), "data": fernet().encrypt(data), "viewed_by": None,
                                              "created": created, "expires_at": created + UNVIEWED_TTL, "done": False})
            del data
            e = discord.Embed(description=f"🔒 **Hidden ID image** from {msg.author.mention}\nThe uploader can open it any time. Only **one** admin can open it, **once** — "
                                          "then this button disappears after the private view ends.", color=0xB19CD9)
            if msg.content:
                e.add_field(name="Their message", value=msg.content[:1000])
            lock = await msg.channel.send(embed=e, view=lock_view(img_id), allowed_mentions=discord.AllowedMentions.none())
            await db.adult_images.update_one({"id": img_id}, {"$set": {"lock_message_id": str(lock.id)}})
        if rejected:
            await msg.channel.send(f"{msg.author.mention} {rejected} file(s) were removed — only PNG, JPEG, GIF or WEBP photos up to 10 MB work here.",
                                   delete_after=20, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[msg.author]))

    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id", "") if i.type == discord.InteractionType.component else ""
        if not (cid in (OPEN_ID, YES_ID, NO_ID, CLOSE_ID) or cid.startswith(VIEW_PREFIX)) or not i.guild or not state.authorized(i.guild_id):
            return
        ac = acfg(await get_config(i.guild_id))
        if cid == OPEN_ID:
            return await open_ticket(i, ac)
        if cid == CLOSE_ID:
            from .tickets import handle_close
            return await handle_close(i)
        if cid.startswith(VIEW_PREFIX):
            return await view_image(i, cid[len(VIEW_PREFIX):], ac)
        await decide(i, ac, cid == YES_ID)


async def setup(bot):
    await bot.add_cog(Adult(bot))
