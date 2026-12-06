import discord
from discord.ext import commands

from . import state
from .state import db, get_config, ival, is_staff, log_embed, modlog, now, temp_reply
from .tickets import create_ticket, handle_close

OPEN_ID = "taffy:verify_open"
COPY_ID = "taffy:verify_copy"
ACCEPT_ID = "taffy:verify_accept"
DENY_ID = "taffy:verify_deny"
VCLOSE_ID = "taffy:verify_close"


def verify_view(decided: bool = False) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Copy questions", emoji="📋", style=discord.ButtonStyle.secondary, custom_id=COPY_ID))
    v.add_item(discord.ui.Button(label="Accept", emoji="✅", style=discord.ButtonStyle.success, custom_id=ACCEPT_ID, disabled=decided))
    v.add_item(discord.ui.Button(label="Deny", emoji="❌", style=discord.ButtonStyle.danger, custom_id=DENY_ID, disabled=decided))
    v.add_item(discord.ui.Button(label="Close Ticket", emoji="🔒", style=discord.ButtonStyle.danger, custom_id=VCLOSE_ID))
    return v


def fill(text: str, member) -> str:
    return (text or "").replace("{member}", member.mention).replace("{name}", member.display_name).replace("{server}", member.guild.name)


async def publish_verify_panel(guild: discord.Guild) -> str:
    vc = (await get_config(guild.id))["verification"]
    ch = guild.get_channel(ival(vc.get("panel_channel")) or 0)
    if not ch:
        raise ValueError("Pick a panel channel first")
    e = discord.Embed(title="🪪 Verify with Overseer", description=vc.get("panel_text") or "Press **Verify** to start.", color=0xFFD1DC)
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Verify", emoji="📩", style=discord.ButtonStyle.primary, custom_id=OPEN_ID))
    if vc.get("panel_message_id"):
        try:
            m = await ch.fetch_message(int(vc["panel_message_id"]))
            await m.edit(embed=e, view=v)
            return "Panel updated"
        except discord.HTTPException:
            pass
    m = await ch.send(embed=e, view=v)
    await state.set_cfg(guild.id, "verification.panel_message_id", str(m.id))
    return "Panel posted"


async def open_verify(i: discord.Interaction, vc: dict):
    if not vc.get("enabled"):
        return await temp_reply(i, "Verification is turned off right now.")
    existing = await db.tickets.find_one({"guild_id": str(i.guild_id), "opener_id": str(i.user.id), "kind": "verify", "status": "open"}, {"_id": 0})
    if existing and i.guild.get_channel(int(existing["channel_id"])):
        return await temp_reply(i, f"You already have a verification ticket: <#{existing['channel_id']}>", 10)
    if existing:
        await db.tickets.update_one({"id": existing["id"]}, {"$set": {"status": "closed"}})
    await i.response.defer(ephemeral=True, thinking=True)
    try:
        ch = await create_ticket(i.guild, i.user, "verify")
    except discord.HTTPException:
        return await i.followup.send("I couldn't create your ticket — please ask a staff member.", ephemeral=True)
    await i.followup.send(f"🪪 Your verification ticket is ready: {ch.mention}", ephemeral=True)


async def decide(i: discord.Interaction, vc: dict, accepted: bool, reason: str = "", msg=None):
    doc = await db.tickets.find_one({"channel_id": str(i.channel_id), "kind": "verify"}, {"_id": 0})
    if not doc:
        return await temp_reply(i, "This isn't a verification ticket.")
    if doc.get("verify_status"):
        return await temp_reply(i, f"This member was already {doc['verify_status']}.")
    member = i.guild.get_member(int(doc["opener_id"]))
    if not member:
        return await temp_reply(i, "That member isn't in the server anymore.")
    note = ""
    if accepted:
        rm, add = i.guild.get_role(ival(vc.get("remove_role")) or 0), i.guild.get_role(ival(vc.get("add_role")) or 0)
        try:
            if rm and rm in member.roles:
                await member.remove_roles(rm, reason=f"Verified by {i.user}")
            if add:
                await member.add_roles(add, reason=f"Verified by {i.user}")
        except discord.HTTPException:
            note = "\n-# ⚠️ I couldn't change their roles — make sure my role is above those roles."
    await db.tickets.update_one({"id": doc["id"]}, {"$set": {"verify_status": "accepted" if accepted else "denied",
                                                              "verify_by": str(i.user), "verify_at": now().isoformat()}})
    text = fill(vc.get("accept_message") if accepted else vc.get("deny_message"), member)
    if reason:
        text += f"\n> {reason[:500]}"
    if i.response.is_done():
        await i.followup.send(text + note, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
    else:
        await i.response.send_message(text + note, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
    try:
        if (msg or i.message):
            await (msg or i.message).edit(view=verify_view(decided=True))
    except discord.HTTPException:
        pass
    await modlog(i.guild, log_embed("🪪 Verification " + ("accepted" if accepted else "denied"), f"{member.mention}", By=str(i.user), Reason=reason or "—"))


class DenyModal(discord.ui.Modal, title="Deny verification"):
    reason = discord.ui.TextInput(label="Reason (shown in the ticket, optional)", style=discord.TextStyle.paragraph, required=False, max_length=500)

    def __init__(self, vc: dict, message):
        super().__init__()
        self.vc, self.msg = vc, message

    async def on_submit(self, i: discord.Interaction):
        await decide(i, self.vc, False, self.reason.value or "", self.msg)


class Verification(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id", "") if i.type == discord.InteractionType.component else ""
        if cid not in (OPEN_ID, COPY_ID, ACCEPT_ID, DENY_ID, VCLOSE_ID) or not i.guild or not state.authorized(i.guild_id):
            return
        cfg = await get_config(i.guild_id)
        vc = cfg["verification"]
        if cid == OPEN_ID:
            return await open_verify(i, vc)
        if cid == VCLOSE_ID:
            return await handle_close(i)
        if cid == COPY_ID:
            q = (vc.get("questions") or "No questions set.").replace("```", "'''")
            return await i.response.send_message(f"📋 Copy these, paste them in a message and add your answers:\n```\n{q[:1900]}\n```", ephemeral=True)
        if not is_staff(i.user, cfg):
            return await temp_reply(i, "Only staff can accept or deny verifications.")
        if cid == DENY_ID:
            return await i.response.send_modal(DenyModal(vc, i.message))
        await decide(i, vc, True)


async def setup(bot):
    await bot.add_cog(Verification(bot))
