from datetime import timedelta
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .actions import (SIX_MONTHS, active_count, apply_warning, get_or_create_role, lock_server, muzzle_member,
                      offense_summary, unlock_server, unmuzzle_member)
from .state import (MUZZLES, RULES, db, get_config, human, is_staff, ival, log_embed, modlog, now,
                    parse_duration, role, set_cfg)

RuleChoice = Literal["all", "words", "spam", "caps", "mentions", "invites", "links"]


def staff_only():
    async def pred(i: discord.Interaction):
        cfg = await get_config(i.guild_id)
        if is_staff(i.user, cfg):
            return True
        raise app_commands.CheckFailure("staff")
    return app_commands.check(pred)


def owner_only():
    async def pred(i: discord.Interaction):
        if i.user.id == i.guild.owner_id:
            return True
        raise app_commands.CheckFailure("owner")
    return app_commands.check(pred)


def protected(target, actor=None) -> Optional[str]:
    """Server-side hierarchy check: nobody can moderate the owner, bots, admins or people at/above the bot or themselves."""
    if not isinstance(target, discord.Member):
        return None
    g = target.guild
    if target.id == g.owner_id:
        return "You can't do that to the server owner."
    if target.bot:
        return "You can't do that to a bot."
    if actor is not None and target.id == actor.id:
        return "You can't do that to yourself."
    if g.me and target.top_role >= g.me.top_role:
        return "That member's role is at or above mine, so I can't act on them."
    if actor is not None and actor.id != g.owner_id and target.top_role >= actor.top_role:
        return "That member's role is at or above yours."
    if target.guild_permissions.administrator and (actor is None or actor.id != g.owner_id):
        return "Admins can't be moderated with Overseer."
    return None


class ChannelPicker(discord.ui.View):
    def __init__(self, author_id, apply):
        super().__init__(timeout=180)
        self.author_id, self.apply = author_id, apply

    async def interaction_check(self, i):
        return i.user.id == self.author_id

    @discord.ui.select(cls=discord.ui.ChannelSelect, min_values=1, max_values=25, placeholder="Pick one or more channels",
                       channel_types=[discord.ChannelType.text, discord.ChannelType.voice, discord.ChannelType.news,
                                      discord.ChannelType.forum, discord.ChannelType.stage_voice])
    async def pick(self, i: discord.Interaction, select):
        msg = await self.apply(i.guild, [str(c.id) for c in select.values])
        await i.response.edit_message(content=msg, view=None)

    @discord.ui.button(label="All channels", style=discord.ButtonStyle.primary, emoji="🌐")
    async def all(self, i: discord.Interaction, _):
        ids = [str(c.id) for c in i.guild.channels if not isinstance(c, discord.CategoryChannel)]
        msg = await self.apply(i.guild, ids)
        await i.response.edit_message(content=msg, view=None)


async def edit_list(gid, path_get, path_set, ids, add: bool):
    cfg = await get_config(gid)
    cur = set(path_get(cfg))
    cur = cur | set(ids) if add else cur - set(ids)
    await set_cfg(gid, path_set, sorted(cur))
    return len(ids)


class EmbedModal(discord.ui.Modal, title="Create an embed"):
    e_title = discord.ui.TextInput(label="Title", max_length=256, required=False)
    e_desc = discord.ui.TextInput(label="Message", style=discord.TextStyle.paragraph, max_length=4000, required=False)
    e_color = discord.ui.TextInput(label="Colour (hex, e.g. #FFB6C1)", max_length=7, required=False, placeholder="#FFB6C1")
    e_image = discord.ui.TextInput(label="Image or GIF link (optional)", required=False, placeholder="https://...")
    e_footer = discord.ui.TextInput(label="Footer (optional)", max_length=2048, required=False)

    def __init__(self, channel, ping):
        super().__init__()
        self.channel, self.ping = channel, ping

    async def on_submit(self, i: discord.Interaction):
        if not (self.e_title.value or self.e_desc.value or self.e_image.value):
            return await i.response.send_message("Add at least a title, message or image.", ephemeral=True)
        hexv = self.e_color.value.strip().lstrip("#")
        try:
            color = int(hexv, 16) if len(hexv) == 6 else 0xFFB6C1
        except ValueError:
            color = 0xFFB6C1
        e = discord.Embed(title=self.e_title.value or None, description=self.e_desc.value or None, color=color)
        img = self.e_image.value.strip()
        if img.startswith(("http://", "https://")):
            e.set_image(url=img)
        if self.e_footer.value:
            e.set_footer(text=self.e_footer.value)
        try:
            await self.channel.send(content=self.ping.mention if self.ping else None, embed=e,
                                    allowed_mentions=discord.AllowedMentions(roles=True, everyone=True))
        except discord.HTTPException as err:
            return await i.response.send_message(f"I couldn't post there: {err.text or err}", ephemeral=True)
        await i.response.send_message(f"✨ Embed posted in {self.channel.mention}!", ephemeral=True)


class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(description="Send a message as a pretty embed (staff)")
    @app_commands.describe(channel="Where to post (default: here)", ping="Optional role to ping with it")
    @staff_only()
    async def embed(self, i: discord.Interaction, channel: Optional[discord.TextChannel] = None, ping: Optional[discord.Role] = None):
        await i.response.send_modal(EmbedModal(channel or i.channel, ping))

    @app_commands.command(description="Ban a member, or a user ID who isn't in the server")
    @app_commands.describe(member="Member to ban (default)", user_id="Or: a user ID not in the server")
    @staff_only()
    async def ban(self, i: discord.Interaction, member: Optional[discord.Member] = None, user_id: Optional[str] = None,
                  reason: Optional[str] = "No reason given", delete_days: app_commands.Range[int, 0, 7] = 0):
        target = member or (discord.Object(id=ival(user_id)) if ival(user_id) else None)
        if not target:
            return await state.temp_reply(i, "Give a member or a valid user ID.")
        if err := protected(target, i.user):
            return await state.temp_reply(i, err)
        await i.guild.ban(target, reason=f"{i.user}: {reason}", delete_message_days=delete_days)
        label = member.mention if member else f"`{user_id}`"
        await i.response.send_message(f"🔨 Banned {label}. Reason: {reason}")
        await modlog(i.guild, log_embed("🔨 Ban", label, color=0xFF8FA3, Reason=reason, By=str(i.user)))

    @app_commands.command(description="Kick a member")
    @staff_only()
    async def kick(self, i: discord.Interaction, member: discord.Member, reason: Optional[str] = "No reason given"):
        if err := protected(member, i.user):
            return await state.temp_reply(i, err)
        await member.kick(reason=f"{i.user}: {reason}")
        await i.response.send_message(f"👢 Kicked {member.mention}. Reason: {reason}")
        await modlog(i.guild, log_embed("👢 Kick", member.mention, color=0xFFAB91, Reason=reason, By=str(i.user)))

    @app_commands.command(description="Mute a member with the Muted role")
    @app_commands.describe(duration="e.g. 30m, 2h, 1d (empty = until unmuted)")
    @staff_only()
    async def mute(self, i: discord.Interaction, member: discord.Member, duration: Optional[str] = None,
                   reason: Optional[str] = "No reason given"):
        if err := protected(member, i.user):
            return await state.temp_reply(i, err)
        await i.response.defer()
        r = await get_or_create_role(i.guild, "muted_role", "Muted")
        await member.add_roles(r, reason=f"{i.user}: {reason}")
        d = parse_duration(duration)
        if d:
            await db.timed_mutes.update_one({"guild_id": str(i.guild_id), "user_id": str(member.id)},
                                            {"$set": {"until": (now() + d).isoformat()}}, upsert=True)
        await i.followup.send(f"🔇 Muted {member.mention}{f' for {human(d)}' if d else ''}. Reason: {reason}")
        await modlog(i.guild, log_embed("🔇 Mute", member.mention, Reason=reason, By=str(i.user),
                                        Duration=human(d) if d else "indefinite"))

    @app_commands.command(description="Remove the Muted role")
    @staff_only()
    async def unmute(self, i: discord.Interaction, member: discord.Member):
        cfg = await get_config(i.guild_id)
        r = role(i.guild, cfg, "muted_role")
        if r:
            await member.remove_roles(r, reason=f"Unmuted by {i.user}")
        await db.timed_mutes.delete_one({"guild_id": str(i.guild_id), "user_id": str(member.id)})
        await i.response.send_message(f"🔊 Unmuted {member.mention}.")
        await modlog(i.guild, log_embed("🔊 Unmute", member.mention, By=str(i.user)))

    @app_commands.command(description="Timeout a member")
    @app_commands.describe(duration="e.g. 10m, 2h, 1d (max 28d)")
    @staff_only()
    async def timeout(self, i: discord.Interaction, member: discord.Member, duration: str,
                      reason: Optional[str] = "No reason given"):
        if err := protected(member, i.user):
            return await state.temp_reply(i, err)
        d = parse_duration(duration)
        if not d or d > timedelta(days=28):
            return await state.temp_reply(i, "Use a duration like 10m, 2h or 3d (max 28d).")
        await member.timeout(d, reason=f"{i.user}: {reason}")
        await i.response.send_message(f"⏳ Timed out {member.mention} for {human(d)}. Reason: {reason}")
        await modlog(i.guild, log_embed("⏳ Timeout", member.mention, Reason=reason, By=str(i.user), Duration=human(d)))

    @app_commands.command(description="Remove a member's timeout")
    @staff_only()
    async def untimeout(self, i: discord.Interaction, member: discord.Member):
        await member.timeout(None, reason=f"By {i.user}")
        await i.response.send_message(f"✅ Removed timeout for {member.mention}.")

    @app_commands.command(description="Warn a member (follows the 5-strike ladder)")
    @app_commands.describe(slur="Was this a slur? (longer timeouts)")
    @staff_only()
    async def warn(self, i: discord.Interaction, member: discord.Member, reason: str, slur: bool = False):
        if err := protected(member, i.user):
            return await state.temp_reply(i, err)
        await i.response.defer(ephemeral=True)
        n, action = await apply_warning(i.guild, member, reason, slur=slur, moderator=i.user, channel=i.channel)
        await i.followup.send(f"Warning recorded ({'formal' if n == 0 else f'{n}/5'}){f' — {action}' if action else ''}.",
                              ephemeral=True)

    @app_commands.command(description="Remove a warning (latest one if no ID given)")
    @staff_only()
    async def removewarn(self, i: discord.Interaction, member: discord.Member, warning_id: Optional[str] = None):
        q = {"guild_id": str(i.guild_id), "user_id": str(member.id), "removed": False}
        if warning_id:
            q["id"] = warning_id
        doc = await db.warnings.find_one(q, {"_id": 0}, sort=[("created_at", -1)])
        if not doc:
            return await state.temp_reply(i, "No matching warning found.")
        await db.warnings.update_one({"id": doc["id"]}, {"$set": {"removed": True, "removed_by": str(i.user),
                                                                   "removed_at": now().isoformat()}})
        left = await active_count(i.guild_id, member.id)
        await i.response.send_message(f"🧹 Removed warning `{doc['id']}` from {member.mention}. Active warnings: {left}/5",
                                      ephemeral=True)
        await modlog(i.guild, log_embed("🧹 Warning removed", member.mention, By=str(i.user), Warning=doc["reason"],
                                        Active=left))

    @app_commands.command(description="View a member's warnings")
    @staff_only()
    async def viewwarn(self, i: discord.Interaction, member: discord.Member):
        docs = await db.warnings.find({"guild_id": str(i.guild_id), "user_id": str(member.id)}, {"_id": 0}) \
            .sort("created_at", -1).to_list(25)
        since = (now() - SIX_MONTHS).isoformat()
        active = await active_count(i.guild_id, member.id)
        e = discord.Embed(title=f"Warnings for {member}", color=0xB19CD9,
                          description=f"Active: **{active}/5** | Offenses: {await offense_summary(i.guild_id, member.id)}")
        for d in docs[:15]:
            tag = "removed" if d["removed"] else ("expired" if d["created_at"] < since else
                                                  ("counted" if d["counted"] else "formal"))
            e.add_field(name=f"`{d['id']}` · {d['created_at'][:10]} · {tag}", value=d["reason"][:200], inline=False)
        if not docs:
            e.description += "\nNo warnings on record."
        await i.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(description="Muzzle a member: strip roles and open an investigation")
    @staff_only()
    async def muzzle(self, i: discord.Interaction, member: discord.Member, reason: Optional[str] = "No reason given"):
        if err := protected(member, i.user):
            return await state.temp_reply(i, err)
        await i.response.defer(ephemeral=True)
        msg = await muzzle_member(i.guild, member, reason, i.user)
        await i.followup.send(msg, ephemeral=True)

    @app_commands.command(description="Release a muzzle and restore roles")
    @staff_only()
    async def unmuzzle(self, i: discord.Interaction, member: discord.Member):
        await i.response.defer(ephemeral=True)
        msg = await unmuzzle_member(i.guild, member, i.user)
        try:
            await i.followup.send(msg, ephemeral=True)
        except discord.HTTPException:
            pass

    @app_commands.command(description="Lock the server for everyone except staff")
    @staff_only()
    async def lockserver(self, i: discord.Interaction):
        await i.response.send_message("🔒 Locking the server… backing up everyone's roles (can take a minute).")
        n = await lock_server(i.guild, i.user)
        await i.followup.send(f"🔒 Server locked — {n} members locked, their roles are saved.")

    @app_commands.command(description="Unlock the server")
    @staff_only()
    async def unlockserver(self, i: discord.Interaction):
        await i.response.send_message("🔓 Unlocking the server and giving everyone their roles back…")
        n = await unlock_server(i.guild, i.user)
        await i.followup.send(f"🔓 Server unlocked — roles restored for {n} members.")

    @app_commands.command(description="Exempt channels from an automod rule (pick multiple or all)")
    @staff_only()
    async def ignorechannel(self, i: discord.Interaction, rule: RuleChoice, action: Literal["add", "remove"] = "add"):
        rules = RULES if rule == "all" else [rule]

        async def apply(guild, ids):
            for r in rules:
                await edit_list(guild.id, lambda c, r=r: c["ignored"].get(r, []), f"ignored.{r}", ids, action == "add")
            return f"✅ {'Ignoring' if action == 'add' else 'No longer ignoring'} `{rule}` in {len(ids)} channel(s)."
        await i.response.send_message(f"Pick channels to {action} for rule `{rule}`:", ephemeral=True,
                                      view=ChannelPicker(i.user.id, apply))

    @app_commands.command(description="Mark channels as 18+ (only the worst words stay blocked)")
    @staff_only()
    async def set18(self, i: discord.Interaction, action: Literal["add", "remove"] = "add"):
        async def apply(guild, ids):
            await edit_list(guild.id, lambda c: c.get("adult_channels", []), "adult_channels", ids, action == "add")
            return f"🔞 {'Marked' if action == 'add' else 'Unmarked'} {len(ids)} channel(s) as 18+."
        await i.response.send_message("Pick the channels:", ephemeral=True, view=ChannelPicker(i.user.id, apply))

    async def _set_channel(self, i, key, channel, label):
        await set_cfg(i.guild_id, f"channels.{key}", str(channel.id))
        await i.response.send_message(f"✅ {label} channel set to {channel.mention}.", ephemeral=True)

    @app_commands.command(description="Set the public warnings channel")
    @owner_only()
    async def setwarnchannel(self, i: discord.Interaction, channel: discord.TextChannel):
        await self._set_channel(i, "warnlog", channel, "Warnings")

    @app_commands.command(description="Set the mod-log channel")
    @owner_only()
    async def setmodlog(self, i: discord.Interaction, channel: discord.TextChannel):
        await self._set_channel(i, "modlog", channel, "Mod-log")

    @app_commands.command(description="Set the welcome channel")
    @owner_only()
    async def setwelcomechannel(self, i: discord.Interaction, channel: discord.TextChannel):
        await self._set_channel(i, "welcome", channel, "Welcome")

    @app_commands.command(description="Let regular members view this server's bot setup on the dashboard")
    @owner_only()
    async def allowpermview(self, i: discord.Interaction, allow: bool):
        await set_cfg(i.guild_id, "allow_view", allow)
        await i.response.send_message(f"👀 Dashboard view for members is now **{'ON' if allow else 'OFF'}**.", ephemeral=True)
        await modlog(i.guild, log_embed("👀 Dashboard view setting changed", f"Set to {allow}", By=str(i.user)))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        g = after.guild
        if not state.authorized(g.id):
            return
        cfg = await get_config(g.id)
        lr = role(g, cfg, "lock_role")
        exp = MUZZLES.get((g.id, after.id))
        if exp is not None:
            now_ids = {r.id for r in after.roles[1:]}
            target = exp | (now_ids & ({lr.id} if lr else set()))
            if now_ids != target:
                roles = [g.get_role(x) for x in target]
                try:
                    await after.edit(roles=[r for r in roles if r], reason="Muzzle role-lock")
                    await modlog(g, log_embed("🔁 Muzzle role-lock reverted a role edit", after.mention))
                except discord.HTTPException:
                    pass
                return
        if cfg.get("locked") and lr and not after.bot:
            was, now_staff = is_staff(before, cfg), is_staff(after, cfg)
            if was and not now_staff and lr not in after.roles:
                await after.add_roles(lr, reason="Lost staff perms while server locked")
            elif not was and now_staff and lr in after.roles:
                await after.remove_roles(lr, reason="Staff perms restored")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        g = member.guild
        if not state.authorized(g.id):
            return
        cfg = await get_config(g.id)
        doc = await db.muzzles.find_one({"guild_id": str(g.id), "user_id": str(member.id), "active": True})
        if doc:
            mr = role(g, cfg, "muzzle_role")
            if mr:
                MUZZLES[(g.id, member.id)] = {mr.id}
                await member.add_roles(mr, reason="Rejoined while muzzled")
        lr = role(g, cfg, "lock_role")
        if cfg.get("locked") and lr and not member.bot:
            await member.add_roles(lr, reason="Server locked")


async def expire_mutes(bot):
    async for d in db.timed_mutes.find({"until": {"$lte": now().isoformat()}}, {"_id": 0}):
        g = bot.get_guild(int(d["guild_id"]))
        await db.timed_mutes.delete_one({"guild_id": d["guild_id"], "user_id": d["user_id"]})
        if not g:
            continue
        cfg = await get_config(g.id)
        m, r = g.get_member(int(d["user_id"])), role(g, cfg, "muted_role")
        if m and r and r in m.roles:
            await m.remove_roles(r, reason="Mute expired")


async def setup(bot):
    await bot.add_cog(Moderation(bot))
