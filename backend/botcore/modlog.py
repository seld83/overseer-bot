import hashlib

import discord
from discord.ext import commands

from . import state
from .state import get_config, log_embed, modlog, track


class ModLog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message_delete(self, m: discord.Message):
        if not m.guild or m.author.bot or m.channel.id in state.ADULT_CHANNELS:
            return
        if not await state.claim_event(f"modlog:message-delete:{m.guild.id}:{m.id}"):
            return
        await modlog(m.guild, log_embed("🗑️ Message deleted", f"{m.author.mention} in {m.channel.mention}",
                                        color=0xFFAB91, Content=f"||{(m.content or '(no text)')[:900]}||"))

    @commands.Cog.listener()
    async def on_message_edit(self, b: discord.Message, a: discord.Message):
        if not a.guild or a.author.bot or b.content == a.content or a.channel.id in state.ADULT_CHANNELS:
            return
        signature = hashlib.sha256(f"{b.content}\0{a.content}\0{a.edited_at}".encode()).hexdigest()
        if not await state.claim_event(f"modlog:message-edit:{a.guild.id}:{a.id}:{signature}"):
            return
        await modlog(a.guild, log_embed("✏️ Message edited", f"{a.author.mention} in {a.channel.mention} [jump]({a.jump_url})",
                                        Before=b.content[:1000], After=a.content[:1000]))

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        joined_at = m.joined_at.isoformat() if m.joined_at else ""
        if not await state.claim_event(f"modlog:member-join:{m.guild.id}:{m.id}:{joined_at}"):
            return
        await track(m.guild.id, "join", name=m.display_name)
        await modlog(m.guild, log_embed("📥 Member joined", f"{m.mention} ({m})", color=0x95D5B2,
                                        Account_created=m.created_at.strftime("%Y-%m-%d")))

    @commands.Cog.listener()
    async def on_member_remove(self, m: discord.Member):
        joined_at = m.joined_at.isoformat() if m.joined_at else ""
        if not await state.claim_event(f"modlog:member-leave:{m.guild.id}:{m.id}:{joined_at}"):
            return
        await track(m.guild.id, "leave", name=m.display_name)
        await modlog(m.guild, log_embed("📤 Member left", f"{m.mention} ({m})", color=0xF4A261,
                                        Roles=", ".join(r.name for r in m.roles[1:]) or "none"))

    @commands.Cog.listener()
    async def on_member_update(self, b: discord.Member, a: discord.Member):
        added = [r.name for r in a.roles if r not in b.roles]
        removed = [r.name for r in b.roles if r not in a.roles]
        nick_changed = b.nick != a.nick
        timeout_changed = b.timed_out_until != a.timed_out_until
        if not (added or removed or nick_changed or timeout_changed):
            return
        before_state = (tuple(sorted(r.id for r in b.roles)), b.nick or "", str(b.timed_out_until or ""))
        after_state = (tuple(sorted(r.id for r in a.roles)), a.nick or "", str(a.timed_out_until or ""))
        signature = hashlib.sha256(repr((before_state, after_state)).encode()).hexdigest()
        if not await state.claim_event(f"modlog:member-update:{a.guild.id}:{a.id}:{signature}"):
            return
        if added or removed:
            await modlog(a.guild, log_embed("🎭 Roles changed", a.mention, Added=", ".join(added) or "—",
                                            Removed=", ".join(removed) or "—"))
        if nick_changed:
            await modlog(a.guild, log_embed("🏷️ Nickname changed", a.mention, Before=b.nick or "—", After=a.nick or "—"))
        if timeout_changed and a.timed_out_until:
            await modlog(a.guild, log_embed("⏳ Member timed out", a.mention,
                                            Until=a.timed_out_until.strftime("%Y-%m-%d %H:%M UTC")))

    @commands.Cog.listener()
    async def on_member_ban(self, g: discord.Guild, u):
        if not await state.claim_event(f"modlog:member-ban:{g.id}:{u.id}"):
            return
        await modlog(g, log_embed("🔨 Member banned", f"{u} ({u.id})", color=0xFF8FA3))

    @commands.Cog.listener()
    async def on_member_unban(self, g: discord.Guild, u):
        fresh_event = await state.claim_event(f"modlog:member-unban:{g.id}:{u.id}")
        await state.release_event(f"modlog:member-ban:{g.id}:{u.id}")
        if not fresh_event:
            return
        await modlog(g, log_embed("🕊️ Member unbanned", f"{u} ({u.id})", color=0x95D5B2))

    @commands.Cog.listener()
    async def on_guild_channel_create(self, c):
        cfg = await get_config(c.guild.id)
        from .state import role
        from .actions import RESTRICT
        for key in ("lock_role", "muzzle_role", "muted_role"):
            r = role(c.guild, cfg, key)
            if r:
                try:
                    await c.set_permissions(r, **RESTRICT)
                except discord.HTTPException:
                    pass


async def setup(bot):
    await bot.add_cog(ModLog(bot))
