import asyncio
import random
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .community import fun_enabled
from .games import reward_if
from .moderation import staff_only
from .state import db, get_config, ival, log_embed, modlog, new_id, now, set_cfg, temp_reply

WORDS = ["taffy", "rainbow", "kitten", "galaxy", "pancake", "unicorn", "bubble", "cupcake", "dragon", "marshmallow",
         "sunflower", "penguin", "blossom", "lollipop", "treasure", "butterfly", "starlight", "sprinkles", "moonbeam", "honeybee"]
SCRAMBLE = {
    "easy": WORDS,
    "medium": ["adventure", "chocolate", "volcano", "lantern", "whisper", "pumpkin", "carousel", "pineapple", "snowflake", "thunder",
               "mermaid", "compass", "festival", "jellyfish", "kangaroo", "lighthouse", "meadow", "notebook", "octopus", "waterfall"],
    "hard": ["kaleidoscope", "constellation", "hippopotamus", "labyrinth", "chameleon", "silhouette", "rhythm", "algorithm", "symphony",
             "nightingale", "archipelago", "boulevard", "camouflage", "mischievous", "phenomenon", "quarantine", "rendezvous",
             "scavenger", "tranquility", "xylophone"],
    "extreme": ["onomatopoeia", "serendipity", "quintessential", "juxtaposition", "idiosyncrasy", "magnanimous", "perpendicular",
                "photosynthesis", "metamorphosis", "bureaucracy", "conscientious", "entrepreneur", "kindergarten", "mnemonic",
                "pharmaceutical", "questionnaire", "rhinoceros", "surveillance", "worcestershire", "chrysanthemum"],
}
SCRAMBLE_PRIZE = {"easy": (15, 30), "medium": (30, 40), "hard": (60, 50), "extreme": (120, 60)}


def fill(text: str, m: discord.Member) -> str:
    return text.replace("{name}", m.display_name).replace("{member}", m.mention).replace("{server}", m.guild.name)


class HigherLower(discord.ui.View):
    def __init__(self, uid, cfg):
        super().__init__(timeout=120)
        self.uid, self.cfg, self.cur, self.streak, self.message = uid, cfg, random.randint(1, 100), 0, None

    def text(self, extra=""):
        return f"{extra}\n🔢 The number is **{self.cur}**. Will the next one be higher or lower? (streak: **{self.streak}**)".strip()

    async def guess(self, i: discord.Interaction, higher: bool):
        if i.user.id != self.uid:
            return await i.response.send_message("Start your own game with /higherlower!", ephemeral=True)
        nxt = random.randint(1, 100)
        right = nxt >= self.cur if higher else nxt <= self.cur
        self.cur = nxt
        if right:
            self.streak += 1
            return await i.response.edit_message(content=self.text(f"✅ It was **{nxt}**!"), view=self)
        for b in self.children:
            b.disabled = True
        self.stop()
        prize = await reward_if(i, self.cfg, self.streak * 5)
        await i.response.edit_message(content=f"❌ It was **{nxt}**. Game over with a streak of **{self.streak}**!{prize}", view=self)

    @discord.ui.button(label="Higher", emoji="⬆️", style=discord.ButtonStyle.success)
    async def hi(self, i, _b):
        await self.guess(i, True)

    @discord.ui.button(label="Lower", emoji="⬇️", style=discord.ButtonStyle.danger)
    async def lo(self, i, _b):
        await self.guess(i, False)


class Extras(commands.Cog):
    role = app_commands.Group(name="role", description="Give or take a role (staff)", guild_only=True)

    def __init__(self, bot):
        self.bot = bot
        self.games: dict = {}

    # --- moderation ---
    @app_commands.command(description="Set slowmode for this channel (staff)")
    @staff_only()
    async def slowmode(self, i: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]):
        await i.channel.edit(slowmode_delay=seconds, reason=f"/slowmode by {i.user}")
        await i.response.send_message(f"🐢 Slowmode {'off' if not seconds else f'set to {seconds}s'}.")
        await modlog(i.guild, log_embed("🐢 Slowmode", i.channel.mention, By=str(i.user), Seconds=str(seconds)))

    @app_commands.command(name="lock", description="Lock this channel so members can't talk (staff)")
    @staff_only()
    async def lock(self, i: discord.Interaction, reason: Optional[str] = None):
        ow = i.channel.overwrites_for(i.guild.default_role)
        ow.send_messages = False
        await i.channel.set_permissions(i.guild.default_role, overwrite=ow, reason=f"/lock by {i.user}")
        await i.response.send_message(f"🔒 Channel locked.{f' Reason: {reason}' if reason else ''}")
        await modlog(i.guild, log_embed("🔒 Channel locked", i.channel.mention, By=str(i.user), Reason=reason or "—"))

    @app_commands.command(name="unlock", description="Unlock this channel (staff)")
    @staff_only()
    async def unlock(self, i: discord.Interaction):
        ow = i.channel.overwrites_for(i.guild.default_role)
        ow.send_messages = None
        await i.channel.set_permissions(i.guild.default_role, overwrite=ow, reason=f"/unlock by {i.user}")
        await i.response.send_message("🔓 Channel unlocked.")
        await modlog(i.guild, log_embed("🔓 Channel unlocked", i.channel.mention, By=str(i.user)))

    @role.command(name="add", description="Give a member a role")
    @staff_only()
    async def role_add(self, i: discord.Interaction, member: discord.Member, role: discord.Role):
        if role >= i.guild.me.top_role or (role >= i.user.top_role and i.user.id != i.guild.owner_id):
            return await temp_reply(i, "That role is above me or above you.")
        await member.add_roles(role, reason=f"/role add by {i.user}")
        await i.response.send_message(f"✅ Gave {role.mention} to {member.mention}.", allowed_mentions=discord.AllowedMentions.none())

    @role.command(name="remove", description="Take a role from a member")
    @staff_only()
    async def role_remove(self, i: discord.Interaction, member: discord.Member, role: discord.Role):
        if role >= i.guild.me.top_role or (role >= i.user.top_role and i.user.id != i.guild.owner_id):
            return await temp_reply(i, "That role is above me or above you.")
        await member.remove_roles(role, reason=f"/role remove by {i.user}")
        await i.response.send_message(f"✅ Took {role.mention} from {member.mention}.", allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Add a private staff note about a member (staff)")
    @staff_only()
    async def note(self, i: discord.Interaction, member: discord.Member, text: str):
        await db.mod_notes.insert_one({"id": new_id(), "guild_id": str(i.guild_id), "user_id": str(member.id), "text": text[:1000],
                                       "by": str(i.user), "at": now().isoformat()})
        await temp_reply(i, f"📝 Note saved for {member.mention}.")

    @app_commands.command(description="See staff notes about a member (staff)")
    @staff_only()
    async def notes(self, i: discord.Interaction, member: discord.Member):
        docs = await db.mod_notes.find({"guild_id": str(i.guild_id), "user_id": str(member.id)}, {"_id": 0}).sort("at", -1).to_list(15)
        lines = [f"• {d['text']} — *{d['by']}, {d['at'][:10]}*" for d in docs]
        await i.response.send_message(f"📝 **Notes for {member.display_name}**\n" + ("\n".join(lines) or "No notes."), ephemeral=True)

    # --- community ---
    @app_commands.command(description="Suggest something for the server")
    async def suggest(self, i: discord.Interaction, idea: app_commands.Range[str, 3, 1500]):
        cfg = await get_config(i.guild_id)
        ch = i.guild.get_channel(ival(cfg["channels"].get("suggest")) or 0) or discord.utils.get(i.guild.text_channels, name="suggest") \
            or discord.utils.get(i.guild.text_channels, name="suggestions")
        if not ch:
            try:
                ch = await i.guild.create_text_channel("suggest", topic="💡 Ideas from members — use /suggest",
                                                       overwrites={i.guild.default_role: discord.PermissionOverwrite(send_messages=False),
                                                                   i.guild.me: discord.PermissionOverwrite(send_messages=True, embed_links=True, add_reactions=True)})
            except discord.HTTPException:
                return await temp_reply(i, "There's no suggestion channel and I can't create one.")
        if str(ch.id) != cfg["channels"].get("suggest"):
            await set_cfg(i.guild_id, "channels.suggest", str(ch.id))
        cu = cfg["custom"]
        e = discord.Embed(title="💡 New suggestion", description=idea, color=0xFFD1DC, timestamp=now())
        if not cu.get("suggest_anonymous"):
            e.set_author(name=i.user.display_name, icon_url=i.user.display_avatar.url)
        msg = await ch.send(embed=e)
        for em in (cu.get("suggest_up") or "👍", cu.get("suggest_down") or "👎"):
            try:
                await msg.add_reaction(em)
            except discord.HTTPException:
                pass
        await temp_reply(i, f"💡 Thanks! Your suggestion was posted in {ch.mention}.")

    # --- games ---
    @app_commands.command(description="Unscramble the word first to win coins!")
    @app_commands.describe(difficulty="How hard? Harder words win more")
    async def scramble(self, i: discord.Interaction, difficulty: Literal["easy", "medium", "hard", "extreme"] = "easy"):
        if not await fun_enabled(i, "scramble"):
            return
        w = random.choice(SCRAMBLE[difficulty])
        reward, secs = SCRAMBLE_PRIZE[difficulty]
        mixed = w
        while mixed == w:
            mixed = "".join(random.sample(w, len(w)))
        await i.response.send_message(f"🔤 **{difficulty.title()}** scramble! First to unscramble **`{mixed}`** wins! ({secs} seconds)")
        try:
            m = await self.bot.wait_for("message", timeout=secs, check=lambda m: m.channel.id == i.channel_id and not m.author.bot
                                        and m.content.strip().lower() == w)
        except asyncio.TimeoutError:
            return await i.channel.send(f"⏰ Nobody got it! The word was **{w}**.")
        cfg = await get_config(i.guild_id)
        from .games import reward_for
        prize = await reward_for(i.guild_id, m.author.id, cfg, reward)
        await m.reply(f"🎉 **{m.author.display_name}** got it — **{w}**!{prize}")

    @app_commands.command(description="Guess my number from 1 to 100")
    async def guessnumber(self, i: discord.Interaction):
        if not await fun_enabled(i, "guessnumber"):
            return
        n, tries = random.randint(1, 100), 0
        await i.response.send_message("🤔 I'm thinking of a number from **1 to 100**. Type your guesses! You have 7 tries and 60 seconds.")
        end = asyncio.get_running_loop().time() + 60
        while tries < 7:
            left = end - asyncio.get_running_loop().time()
            if left <= 0:
                break
            try:
                m = await self.bot.wait_for("message", timeout=left, check=lambda m: m.channel.id == i.channel_id and m.author.id == i.user.id
                                            and m.content.strip().isdigit())
            except asyncio.TimeoutError:
                break
            tries += 1
            g = int(m.content.strip())
            if g == n:
                prize = await reward_if(i, await get_config(i.guild_id), max(5, 40 - tries * 5))
                return await m.reply(f"🎯 Yes! It was **{n}** — got it in {tries} tries!{prize}")
            await m.reply("⬆️ Higher!" if g < n else "⬇️ Lower!", mention_author=False)
        await i.channel.send(f"😿 Out of tries! The number was **{n}**.")

    @app_commands.command(description="Higher or lower? Build a streak for coins")
    async def higherlower(self, i: discord.Interaction):
        if not await fun_enabled(i, "higherlower"):
            return
        view = HigherLower(i.user.id, await get_config(i.guild_id))
        await i.response.send_message(view.text(), view=view)

    # --- member events ---
    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        if m.bot or not state.authorized(m.guild.id):
            return
        cu = (await get_config(m.guild.id))["custom"]
        if cu.get("join_dm") and cu.get("join_dm_text"):
            try:
                await m.send(fill(cu["join_dm_text"], m)[:1900])
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_member_remove(self, m: discord.Member):
        if m.bot or not state.authorized(m.guild.id):
            return
        cfg = await get_config(m.guild.id)
        cu = cfg["custom"]
        ch = m.guild.get_channel(ival(cfg["channels"].get("welcome")) or 0)
        if cu.get("goodbye") and ch:
            try:
                await ch.send(fill(cu.get("goodbye_text") or "👋 {name} left.", m)[:1900], allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass


async def check_command_perm(i: discord.Interaction) -> Optional[str]:
    """Owner-set per-command access. Returns an error message or None."""
    if not i.guild or not i.command:
        return None
    root = i.command.root_parent.name if i.command.root_parent else i.command.name
    if root == "coinsadmin" and state.is_bot_owner(i.user.id):
        return None
    cfg = await get_config(i.guild_id)
    need = (cfg.get("command_perms") or {}).get(root)
    if not need or need == "default":
        return None
    if need == "off":
        return f"/{root} is turned off in this server."
    if i.user.id == i.guild.owner_id:
        return None
    if need == "owner":
        return f"/{root} is owner-only here."
    p = i.user.guild_permissions
    admin_role = state.role(i.guild, cfg, "admin_role")
    is_admin = p.administrator or p.manage_guild or bool(admin_role and admin_role in i.user.roles)
    if need == "admin":
        return None if is_admin else f"/{root} is admin-only here."
    if need == "mod":
        return None if (is_admin or state.is_staff(i.user, cfg)) else f"/{root} is for moderators here."
    return None


async def setup(bot):
    await bot.add_cog(Extras(bot))
