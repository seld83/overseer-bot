import asyncio
import io

import discord

from .state import (chan, db, get_config, is_staff, ival, log_embed, modlog, new_id, now, role,
                    temp_reply)

CLOSE_ID = "taffy:ticket_close"


class CloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close Ticket", emoji="🔒", style=discord.ButtonStyle.danger, custom_id=CLOSE_ID)
    async def close(self, interaction: discord.Interaction, _):
        await handle_close(interaction)


async def handle_close(interaction: discord.Interaction):
    doc = await db.tickets.find_one({"channel_id": str(interaction.channel_id), "status": "open"}, {"_id": 0})
    if not doc:
        return await temp_reply(interaction, "This ticket is already closed.")
    cfg = await get_config(interaction.guild_id)
    u = interaction.user
    guard = role(interaction.guild, cfg, "guard_role")
    allowed = is_staff(u, cfg) or (guard and guard in u.roles) \
        or (doc["kind"] != "investigation" and doc["opener_id"] == str(u.id))
    if doc["kind"] == "adult":
        from .adult import acfg, can_view_ids
        allowed = allowed or can_view_ids(u, acfg(cfg))
    if not allowed:
        return await temp_reply(interaction, "You can't close this ticket.")
    await interaction.response.send_message("🔒 Closing ticket in 5 seconds… the transcript is saved for the server owner.")
    await asyncio.sleep(5)
    await close_ticket(interaction.channel, u, "Closed with button")


async def owner_members(guild):
    from . import state
    return [m for m in (guild.get_member(o) for o in state.OWNER_IDS) if m]


async def create_ticket(guild: discord.Guild, opener, kind="ticket", subject=None, reason=""):
    cfg = await get_config(guild.id)
    category = chan(guild, cfg, "ticket_category")
    if kind == "verify":
        category = guild.get_channel(ival(cfg["verification"].get("category")) or 0) or category
    if kind == "adult":
        category = guild.get_channel(ival((cfg.get("adult") or {}).get("category")) or 0) or category
    if not isinstance(category, discord.CategoryChannel):
        category = discord.utils.get(guild.categories, name="Tickets") or await guild.create_category("Tickets")
    allow = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                        attach_files=True, embed_links=True)
    ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
          guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True,
                                                read_message_history=True, manage_messages=True)}
    if guild.owner:
        ow[guild.owner] = allow
    pings = []
    if kind == "investigation":
        guard = role(guild, cfg, "guard_role") or discord.utils.get(guild.roles, name="Grand Corner Guard")
        if guard:
            ow[guard] = allow
            pings.append(guard.mention)
        target = subject
    elif kind == "adult":
        from .adult import acfg, staff_roles
        ac = acfg(cfg)
        ow[opener] = allow
        for r in [staff_roles(guild, ac)[0]] + [guild.get_role(ival(x) or 0) for x in ac.get("viewer_roles") or []]:
            if r:
                ow[r] = allow
                pings.append(r.mention)
        target = opener
    else:
        ow[opener] = allow
        for key in ("admin_role", "mod_role"):
            r = role(guild, cfg, key)
            if r:
                ow[r] = allow
                pings.append(r.mention)
        for uid in cfg.get("ticket_users", []):
            m = guild.get_member(ival(uid) or 0)
            if m and m != opener:
                ow[m] = allow
                pings.append(m.mention)
        target = opener
    name = f"{'18plus' if kind == 'adult' else kind}-{target.name}"[:90]
    channel = await guild.create_text_channel(name, category=category, overwrites=ow, reason=f"{kind} for {target}")
    doc = {"id": new_id(), "guild_id": str(guild.id), "channel_id": str(channel.id), "channel_name": channel.name,
           "kind": kind, "opener_id": str(opener.id), "opener_name": str(opener),
           "subject_id": str(target.id), "subject_name": str(target), "reason": reason, "status": "open",
           "created_at": now().isoformat(), "closed_at": None, "transcript": ""}
    await db.tickets.insert_one(doc.copy())
    from .adult import TICKET_TEXT as ADULT_TEXT
    title = {"investigation": "🔎 Muzzle Investigation", "appeal": "📝 Warning Appeal", "verify": "🪪 Verification", "adult": "🔞 18+ Verification"}.get(kind, "🎫 Support Ticket")
    desc = {"investigation": f"Investigation for {target.mention}.\nReason: {reason or '—'}",
            "appeal": f"{opener.mention} is appealing a warning.\n{reason}\n\nTell staff why this warning should be removed.",
            "verify": f"Hi {opener.mention}, welcome! 💖 Please answer these questions in this channel. "
                      f"Press **Copy questions** to copy them, paste them in a message and add your answers.\n\n{cfg['verification'].get('questions') or ''}",
            "adult": ADULT_TEXT.replace("{member}", opener.mention),
            }.get(kind, f"Hi {opener.mention}! Staff will be with you shortly. Describe your issue below.")
    emb = discord.Embed(title=title, description=desc[:4096], color=0xFFD1DC)
    if kind == "verify":
        from .verification import verify_view
        view = verify_view()
    elif kind == "adult":
        from .adult import ticket_view
        view = ticket_view()
    else:
        view = CloseView()
    await channel.send(content=" ".join(pings + ([opener.mention] if kind != "investigation" else [])) or None,
                       embed=emb, view=view,
                       allowed_mentions=discord.AllowedMentions(everyone=False, roles=True, users=True))
    await modlog(guild, log_embed(f"{title} opened", channel.mention, User=f"{target} ({target.id})", By=str(opener)))
    return channel


async def transcript_text(channel, hide_files=False) -> str:
    lines = []
    async for m in channel.history(limit=None, oldest_first=True):
        att = "[file hidden]" if hide_files and m.attachments else " ".join(a.url for a in m.attachments)
        emb = " ".join(f"[embed: {e.title or ''} {e.description or ''}]" for e in m.embeds)
        lines.append(f"[{m.created_at:%Y-%m-%d %H:%M}] {m.author}: {m.content} {att} {emb}".rstrip())
    return "\n".join(lines)


async def transcript_channel(guild):
    from .state import set_cfg
    cfg = await get_config(guild.id)
    ch = guild.get_channel(ival(cfg["channels"].get("transcripts")) or 0)
    if ch:
        return ch
    try:
        ch = discord.utils.get(guild.text_channels, name="ticket-transcripts") or await guild.create_text_channel(
            "ticket-transcripts", topic="📄 Ticket transcripts — only the server owner can see this channel",
            overwrites={guild.default_role: discord.PermissionOverwrite(view_channel=False),
                        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, embed_links=True)},
            reason="Ticket transcripts")
        await set_cfg(guild.id, "channels.transcripts", str(ch.id))
        return ch
    except discord.HTTPException:
        return None


async def close_ticket(channel, closer, reason=""):
    guild = channel.guild
    doc = await db.tickets.find_one({"channel_id": str(channel.id), "status": "open"}, {"_id": 0})
    adult = bool(doc and doc["kind"] == "adult")
    text = await transcript_text(channel, hide_files=adult)
    if adult:
        from . import state
        state.ADULT_CHANNELS.discard(channel.id)
        await db.adult_images.delete_many({"channel_id": str(channel.id)})
        viewers = ", ".join(doc.get("adult_viewers") or []) or "nobody"
        text = (f"Is ID Verified: {doc.get('adult_verified') or 'Not decided'}"
                + (f" — by {doc['adult_by']}" if doc.get("adult_by") else "") + f" (ID viewed by: {viewers})\n"
                "ID images are never included in transcripts.\n\n" + text)
    if doc:
        await db.tickets.update_one({"id": doc["id"]}, {"$set": {
            "status": "closed", "closed_at": now().isoformat(), "transcript": text,
            "closed_by": str(closer), "close_reason": reason}})
        if doc["kind"] == "appeal":
            await db.warnings.update_one({"appeal_channel_id": str(channel.id)}, {"$set": {"appeal_status": "closed"}})
    file = discord.File(io.BytesIO(text.encode()), filename=f"transcript-{channel.name}.txt")
    await modlog(guild, log_embed("📄 Ticket closed", f"#{channel.name}", By=str(closer), Reason=reason or "—"))
    tch = await transcript_channel(guild)
    if tch:
        try:
            await tch.send(embed=log_embed("📄 Ticket transcript", f"#{channel.name}", By=str(closer), Reason=reason or "—"), file=file)
        except discord.HTTPException:
            pass
    try:
        await channel.delete(reason=f"Ticket closed by {closer}")
    except discord.HTTPException:
        pass


async def open_ticket_for(interaction: discord.Interaction):
    cfg = await get_config(interaction.guild_id)
    if not cfg["features"].get("tickets"):
        return await temp_reply(interaction, "Tickets are turned off in this server.")
    existing = await db.tickets.find_one({"guild_id": str(interaction.guild_id), "opener_id": str(interaction.user.id),
                                          "kind": "ticket", "status": "open"}, {"_id": 0})
    if existing and interaction.guild.get_channel(ival(existing["channel_id"])):
        return await temp_reply(interaction, f"You already have an open ticket: <#{existing['channel_id']}>")
    if existing:
        await db.tickets.update_one({"id": existing["id"]}, {"$set": {"status": "closed"}})
    await interaction.response.defer(ephemeral=True, thinking=True)
    ch = await create_ticket(interaction.guild, interaction.user, "ticket")
    await interaction.followup.send(f"Your ticket is ready: {ch.mention}", ephemeral=True)


APPEAL_PREFIX = "taffy:appeal:"


def appeal_view(warning_id):
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Appeal this warning", emoji="📝", style=discord.ButtonStyle.secondary,
                                 custom_id=f"{APPEAL_PREFIX}{warning_id}"))
    return v


async def handle_appeal(interaction: discord.Interaction, warning_id: str):
    w = await db.warnings.find_one({"id": warning_id, "guild_id": str(interaction.guild_id)}, {"_id": 0})
    if not w:
        return await temp_reply(interaction, "That warning no longer exists.")
    if w["user_id"] != str(interaction.user.id):
        return await temp_reply(interaction, "Only the warned member can appeal this warning.")
    if w.get("removed"):
        return await temp_reply(interaction, "This warning was already removed.")
    if w.get("appeal_channel_id") and interaction.guild.get_channel(ival(w["appeal_channel_id"])):
        return await temp_reply(interaction, f"You already have an appeal open: <#{w['appeal_channel_id']}>")
    await interaction.response.defer(ephemeral=True, thinking=True)
    label = f"{w['number']}/5" if w.get("counted") else "formal"
    ch = await create_ticket(interaction.guild, interaction.user, "appeal",
                             reason=f"Warning `{w['id']}` ({label}) on {w['created_at'][:10]} — reason: {w['reason']}")
    await db.warnings.update_one({"id": warning_id}, {"$set": {"appeal_status": "open", "appeal_channel_id": str(ch.id),
                                                                "appealed_at": now().isoformat()}})
    await interaction.followup.send(f"Your appeal is open: {ch.mention}", ephemeral=True)
