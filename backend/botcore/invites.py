import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .state import db, now

_uses: dict = {}


async def snapshot(guild: discord.Guild):
    try:
        _uses[guild.id] = {inv.code: (inv.uses or 0, inv.inviter.id if inv.inviter else None) for inv in await guild.invites()}
    except discord.HTTPException:
        pass


class Invites(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        for g in self.bot.guilds:
            await snapshot(g)

    @commands.Cog.listener()
    async def on_invite_create(self, inv: discord.Invite):
        if inv.guild:
            _uses.setdefault(inv.guild.id, {})[inv.code] = (inv.uses or 0, inv.inviter.id if inv.inviter else None)

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        if m.bot or not state.authorized(m.guild.id):
            return
        before = _uses.get(m.guild.id, {})
        try:
            current = await m.guild.invites()
        except discord.HTTPException:
            current = []
        used = None
        for inv in current:
            old = before.get(inv.code, (0, None))[0]
            if (inv.uses or 0) > old:
                used = inv
                break
        if not used:
            gone = set(before) - {i.code for i in current}
            code = next(iter(gone), None)
            inviter_id = before.get(code, (0, None))[1] if code else None
        else:
            code, inviter_id = used.code, used.inviter.id if used.inviter else None
        _uses[m.guild.id] = {i.code: (i.uses or 0, i.inviter.id if i.inviter else None) for i in current}
        inviter = m.guild.get_member(inviter_id) if inviter_id else None
        await db.invite_joins.insert_one({"guild_id": str(m.guild.id), "member_id": str(m.id), "member_name": f"{m.display_name} (@{m.name})",
                                          "inviter_id": str(inviter_id or ""), "inviter_name": f"{inviter.display_name} (@{inviter.name})" if inviter else ("unknown" if not code else "someone who left"),
                                          "code": code or ("vanity" if m.guild.vanity_url_code else "unknown"), "at": now().isoformat()})

    @app_commands.command(name="checkinvite", description="Check if a member joined using someone's invite")
    @app_commands.describe(inviter="Who made the invite", member="Who they say they invited")
    async def checkinvite(self, i: discord.Interaction, inviter: discord.Member, member: discord.Member):
        doc = await db.invite_joins.find_one({"guild_id": str(i.guild_id), "member_id": str(member.id)}, {"_id": 0}, sort=[("at", -1)])
        if not doc:
            text = f"🤷 I don't have a record of how {member.mention} joined (they may have joined before I started tracking)."
        elif doc["inviter_id"] == str(inviter.id):
            text = f"✅ Yes! {member.mention} joined with {inviter.mention}'s invite (`{doc['code']}`)."
        else:
            who = f"<@{doc['inviter_id']}>" if doc["inviter_id"] else doc["inviter_name"]
            text = f"❌ No — {member.mention} joined with an invite from {who} (`{doc['code']}`)."
        await i.response.send_message(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="checkinvites", description="See who a member invited and how many")
    async def checkinvites(self, i: discord.Interaction, member: discord.Member):
        docs = await db.invite_joins.find({"guild_id": str(i.guild_id), "inviter_id": str(member.id)}, {"_id": 0}).sort("at", -1).to_list(500)
        lines = [f"• <@{d['member_id']}> · <t:{int(__import__('datetime').datetime.fromisoformat(d['at']).timestamp())}:d>" for d in docs[:25]]
        e = discord.Embed(title=f"📨 {member.display_name} invited {len(docs)} member(s)", color=0xFFD1DC,
                          description="\n".join(lines) or "No tracked joins yet.")
        if len(docs) > 25:
            e.set_footer(text=f"…and {len(docs) - 25} more (see the dashboard)")
        await i.response.send_message(embed=e, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Invites(bot))
