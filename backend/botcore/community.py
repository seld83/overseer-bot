import io
import random
from datetime import datetime
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .cards import fetch, render_panel, render_welcome
from .access import everywhere
from .state import db, get_config, ival, log, new_id, now, parse_duration, role, save_config, temp_reply
from .tickets import APPEAL_PREFIX, handle_appeal, open_ticket_for

EIGHTBALL = ["It is certain.", "Without a doubt.", "Yes, definitely!", "You may rely on it.", "Most likely.",
             "Outlook good.", "Signs point to yes.", "Reply hazy, try again.", "Ask again later.",
             "Better not tell you now.", "Cannot predict now.", "Don't count on it.", "My reply is no.",
             "Outlook not so good.", "Very doubtful.", "The stars say... maybe? ✨"]
PICKUP = ["Are you a magician? Whenever I look at you, everyone else disappears.",
          "Do you have a map? I keep getting lost in your eyes.",
          "Are you made of copper and tellurium? Because you're Cu-Te.",
          "Is your name Wi-Fi? Because I'm feeling a connection.",
          "If you were a vegetable, you'd be a cute-cumber.",
          "Do you believe in love at first sight, or should I walk by again?",
          "Are you a parking ticket? Because you've got FINE written all over you.",
          "Are you a bank loan? Because you have my interest.",
          "I must be a snowflake, because I've fallen for you.",
          "You must be tired, because you've been running through my mind all day."]
ACTIONS = {"boop": ("boops", "🐽"), "hug": ("hugs", "🤗"), "kiss": ("kisses", "💋"), "pat": ("pats", "🫳"),
           "slap": ("slaps", "👋"), "cuddle": ("cuddles", "🧸"), "poke": ("pokes", "👉"),
           "high5": ("high-fives", "🙌"), "bite": ("bites", "😬")}
VOTE_PREFIX, GW_PREFIX = "taffy:poll:", "taffy:gw:"


async def fun_enabled(i, name):
    from .access import personal
    if personal(i):
        return True
    cfg = await get_config(i.guild_id)
    if not cfg["features"].get("fun") or not cfg["fun"].get(name, True):
        await temp_reply(i, "That command is turned off in this server.")
        return False
    return True


async def gif_for(action):
    doc = await db.gifs.find_one({"action": action}, {"_id": 0})
    urls = (doc or {}).get("urls", [])
    return random.choice(urls) if urls else None


def make_action(name, verb, emoji):
    @app_commands.command(name=name, description=f"{verb.capitalize()} someone {emoji}")
    async def cmd(i: discord.Interaction, member: discord.Member):
        if not await fun_enabled(i, name):
            return
        e = discord.Embed(description=f"**{i.user.display_name}** {verb} **{member.display_name}**! {emoji}",
                          color=0xFFD1DC)
        if url := await gif_for(name):
            e.set_image(url=url)
        await i.response.send_message(content=member.mention, embed=e)
    return cmd


async def publish_panel(guild: discord.Guild, idx: int) -> str:
    cfg = await get_config(guild.id)
    panel = cfg["reaction_panels"][idx]
    channel = guild.get_channel(ival(cfg["channels"].get("roles_channel")))
    if not channel:
        return "No roles channel set"
    old = None
    if panel.get("message_id"):
        try:
            old = await channel.fetch_message(int(panel["message_id"]))
        except discord.HTTPException:
            old = None
    if not panel.get("enabled") or not panel["roles"]:
        if panel.get("message_id") and not old:
            panel["message_id"] = ""
            await save_config(guild.id, cfg)
        if not old:
            return "not ready"
        try:
            await old.delete()
        except discord.HTTPException as e:
            return f"error: couldn't remove the old post ({e.text or e.status})"
        panel["message_id"] = ""
        await save_config(guild.id, cfg)
        return "disabled"
    if any(not (r.get("name") or "").strip() or not r.get("emoji") for r in panel["roles"]):
        return "error: every role row needs a name and an emoji"
    for r in panel["roles"]:
        dr = guild.get_role(ival(r.get("role_id"))) if r.get("role_id") else None
        dr = dr or discord.utils.get(guild.roles, name=r["name"])
        color = discord.Colour(int(r["color"].lstrip("#"), 16)) if (r.get("color") or "").startswith("#") else None
        try:
            if not dr:
                dr = await guild.create_role(name=r["name"], colour=color or discord.Colour.default(),
                                             reason="Reaction role")
            elif color and dr.colour != color and dr < guild.me.top_role:
                await dr.edit(colour=color, reason="Reaction role color")
        except discord.HTTPException as e:
            log.warning("role setup failed: %s", e)
        if dr:
            r["role_id"] = str(dr.id)
    img = await render_panel(panel["title"], panel["roles"], seed=idx, exclusive=panel.get("exclusive", False))
    file = discord.File(io.BytesIO(img), filename=f"{panel['key']}.png")
    try:
        if old:
            msg = await old.edit(attachments=[file])
            await msg.clear_reactions()
        else:
            msg = await channel.send(file=file)
    except discord.HTTPException as e:
        return f"error: Discord refused the post — check Overseer can send messages, attach files and manage messages in #{channel.name} ({e.text or e.status})"
    for r in panel["roles"]:
        try:
            await msg.add_reaction(r["emoji"])
        except discord.HTTPException:
            pass
    panel["message_id"], panel["channel_id"] = str(msg.id), str(channel.id)
    await save_config(guild.id, cfg)
    return "posted"


async def refresh_panel_image(guild, idx):
    """Re-render a posted card in place (keeps reactions)."""
    cfg = await get_config(guild.id)
    p = cfg["reaction_panels"][idx]
    ch = guild.get_channel(ival(p.get("channel_id")))
    if not ch or not p.get("message_id"):
        return
    try:
        msg = await ch.fetch_message(int(p["message_id"]))
        img = await render_panel(p["title"], p["roles"], seed=idx, exclusive=p.get("exclusive", False))
        await msg.edit(attachments=[discord.File(io.BytesIO(img), filename=f"{p['key']}.png")])
    except discord.DiscordException as e:
        log.warning("panel refresh failed: %s", e)


def norm_emoji(e: str) -> str:
    return (e or "").replace("\ufe0f", "").strip()


async def panel_role(payload):
    if not payload.guild_id or not state.authorized(payload.guild_id):
        return None, None, None
    cfg = await get_config(payload.guild_id)
    if not cfg["features"].get("reaction_roles"):
        return None, None, None
    for p in cfg["reaction_panels"]:
        if p.get("message_id") == str(payload.message_id):
            for r in p["roles"]:
                em = r.get("emoji", "")
                if (payload.emoji.id and str(payload.emoji.id) in em) or norm_emoji(em) == norm_emoji(str(payload.emoji)):
                    g = state.BOT.get_guild(payload.guild_id)
                    return g, g.get_role(ival(r.get("role_id"))), p
    return None, None, None


class Community(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        for name, (verb, emoji) in ACTIONS.items():
            bot.tree.add_command(make_action(name, verb, emoji))

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        if not state.authorized(m.guild.id):
            return
        cfg = await get_config(m.guild.id)
        auto = role(m.guild, cfg, "autorole")
        if auto and not m.bot:
            try:
                await m.add_roles(auto, reason="Auto-role")
            except discord.HTTPException:
                pass
        if not cfg["features"].get("welcome"):
            return
        ch = m.guild.get_channel(ival(cfg["channels"].get("welcome")))
        if not ch:
            return
        w = cfg["welcome"]
        text = w["message"].replace("{member}", m.mention).replace("{server}", m.guild.name).replace("{name}", m.display_name)
        file = None
        if w.get("card_enabled"):
            avatar = await fetch(m.display_avatar.replace(size=256, format="png").url)
            from .state import card_bg
            fill = lambda t: (t or "").replace("{server}", m.guild.name).replace("{name}", m.display_name)  # noqa: E731
            img = await render_welcome(avatar, m.display_name, fill(w.get("card_title")), fill(w.get("card_subtitle")), m.guild.member_count,
                                       w.get("card_style"), await card_bg(cfg))
            file = discord.File(io.BytesIO(img), filename="welcome.png")
        await ch.send(text, file=file, allowed_mentions=discord.AllowedMentions(users=[m], roles=False, everyone=False))

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        if before.name == after.name and before.colour == after.colour:
            return
        cfg = await get_config(after.guild.id)
        changed = []
        for idx, p in enumerate(cfg["reaction_panels"]):
            for r in p["roles"]:
                if r.get("role_id") == str(after.id):
                    r["name"] = after.name
                    if after.colour.value:
                        r["color"] = str(after.colour)
                    changed.append(idx)
        if changed:
            await save_config(after.guild.id, cfg)
            for idx in set(changed):
                await refresh_panel_image(after.guild, idx)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        if payload.user_id == self.bot.user.id:
            return
        g, r, panel = await panel_role(payload)
        m = payload.member or (g and g.get_member(payload.user_id))
        if not (r and m):
            return
        if panel.get("exclusive"):
            others = [g.get_role(ival(x.get("role_id"))) for x in panel["roles"]]
            others = [o for o in others if o and o != r and o in m.roles]
            if others:
                await m.remove_roles(*others, reason="Reaction role (pick one)")
            ch = g.get_channel(payload.channel_id)
            try:
                msg = await ch.fetch_message(payload.message_id)
                for re_ in msg.reactions:
                    if norm_emoji(str(re_.emoji)) != norm_emoji(str(payload.emoji)):
                        await msg.remove_reaction(re_.emoji, m)
            except discord.HTTPException:
                pass
        if r not in m.roles:
            await m.add_roles(r, reason="Reaction role")

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload):
        g, r, _ = await panel_role(payload)
        m = g and g.get_member(payload.user_id)
        if r and m and r in m.roles:
            await m.remove_roles(r, reason="Reaction role removed")

    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id", "") if i.type == discord.InteractionType.component else ""
        if cid.startswith(VOTE_PREFIX):
            await self.vote(i, cid[len(VOTE_PREFIX):])
        elif cid.startswith(GW_PREFIX):
            await self.enter(i, cid[len(GW_PREFIX):])
        elif cid.startswith(APPEAL_PREFIX):
            await handle_appeal(i, cid[len(APPEAL_PREFIX):])

    @everywhere
    @app_commands.command(name="8ball", description="Ask the magic 8-ball")
    async def eightball(self, i: discord.Interaction, question: str):
        if await fun_enabled(i, "8ball"):
            await i.response.send_message(f"🎱 **{question}**\n{random.choice(EIGHTBALL)}")

    @app_commands.command(description="Send a cheesy pickup line")
    async def pickup(self, i: discord.Interaction, member: Optional[discord.Member] = None):
        if await fun_enabled(i, "pickup"):
            await i.response.send_message(f"{member.mention + ' ' if member else ''}💘 {random.choice(PICKUP)}")

    @app_commands.command(description="Change your own nickname")
    async def nick(self, i: discord.Interaction, nickname: Optional[str] = None):
        try:
            await i.user.edit(nick=nickname[:32] if nickname else None)
            await i.response.send_message(f"✨ Nickname {'set to **' + nickname + '**' if nickname else 'reset'}.", ephemeral=True)
        except discord.HTTPException:
            await temp_reply(i, "I can't change your nickname (role hierarchy).")

    @app_commands.command(description="Open a private support ticket")
    async def openticket(self, i: discord.Interaction):
        await open_ticket_for(i)

    @app_commands.command(description="Info about a member")
    async def userinfo(self, i: discord.Interaction, member: Optional[discord.Member] = None):
        m = member or i.user
        e = discord.Embed(title=str(m), color=m.colour if m.colour.value else 0xB19CD9)
        e.set_thumbnail(url=m.display_avatar.url)
        e.add_field(name="ID", value=m.id)
        e.add_field(name="Joined", value=discord.utils.format_dt(m.joined_at, "D") if m.joined_at else "—")
        e.add_field(name="Created", value=discord.utils.format_dt(m.created_at, "D"))
        e.add_field(name=f"Roles ({len(m.roles) - 1})", value=" ".join(r.mention for r in m.roles[1:][-15:]) or "none", inline=False)
        await i.response.send_message(embed=e)

    @app_commands.command(description="Info about this server")
    async def serverinfo(self, i: discord.Interaction):
        g = i.guild
        e = discord.Embed(title=g.name, color=0xB19CD9)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        for k, v in {"Owner": f"<@{g.owner_id}>", "Members": g.member_count, "Roles": len(g.roles),
                     "Channels": len(g.channels), "Boosts": g.premium_subscription_count,
                     "Created": discord.utils.format_dt(g.created_at, "D")}.items():
            e.add_field(name=k, value=v)
        await i.response.send_message(embed=e)

    @app_commands.command(description="Show someone's avatar")
    async def avatar(self, i: discord.Interaction, member: Optional[discord.Member] = None):
        m = member or i.user
        e = discord.Embed(title=f"{m.display_name}'s avatar", color=0xFFD1DC)
        e.set_image(url=m.display_avatar.replace(size=1024).url)
        await i.response.send_message(embed=e)

    @app_commands.command(description="Create a poll")
    @app_commands.describe(options="Options separated by | (max 10)", duration="Optional, e.g. 1h, 1d",
                           max_votes="How many options each person can pick (default 1)")
    async def poll(self, i: discord.Interaction, question: str, options: str, duration: Optional[str] = None,
                   max_votes: app_commands.Range[int, 1, 10] = 1):
        cfg = await get_config(i.guild_id)
        if not cfg["features"].get("polls"):
            return await temp_reply(i, "Polls are turned off in this server.")
        opts = [o.strip() for o in options.split("|") if o.strip()][:10]
        if len(opts) < 2:
            return await temp_reply(i, "Give at least 2 options separated by |")
        d = parse_duration(duration)
        pid = new_id()
        doc = {"id": pid, "guild_id": str(i.guild_id), "channel_id": str(i.channel_id), "question": question,
               "options": opts, "votes": {}, "max_votes": max_votes, "author": str(i.user),
               "ends_at": (now() + d).isoformat() if d else None, "ended": False, "created_at": now().isoformat()}
        await db.polls.insert_one(doc.copy())
        await i.response.send_message(embed=poll_embed(doc), view=poll_view(doc))
        msg = await i.original_response()
        await db.polls.update_one({"id": pid}, {"$set": {"message_id": str(msg.id)}})

    async def vote(self, i, rest):
        pid, idx = rest.rsplit(":", 1)
        doc = await db.polls.find_one({"id": pid}, {"_id": 0})
        if not doc or doc["ended"]:
            return await temp_reply(i, "This poll has ended.")
        uid, idx = str(i.user.id), int(idx)
        mine = doc["votes"].get(uid, [])
        if idx in mine:
            mine.remove(idx)
        elif len(mine) >= doc["max_votes"]:
            mine = (mine + [idx])[-doc["max_votes"]:]
        else:
            mine.append(idx)
        doc["votes"][uid] = mine
        await db.polls.update_one({"id": pid}, {"$set": {f"votes.{uid}": mine}})
        await i.response.edit_message(embed=poll_embed(doc), view=poll_view(doc))

    @app_commands.command(description="Start a giveaway (auto-ends and picks winners)")
    @app_commands.describe(duration="e.g. 30m, 1h, 2d", max_entries="Max entries per person (0 = unlimited)")
    async def giveaway(self, i: discord.Interaction, prize: str, duration: str,
                       winners: app_commands.Range[int, 1, 20] = 1, max_entries: app_commands.Range[int, 0, 100] = 0):
        cfg = await get_config(i.guild_id)
        if not cfg["features"].get("giveaways"):
            return await temp_reply(i, "Giveaways are turned off in this server.")
        if not state.is_staff(i.user, cfg):
            return await temp_reply(i, "Only staff can start giveaways.")
        d = parse_duration(duration)
        if not d:
            return await temp_reply(i, "Use a duration like 30m, 1h or 2d.")
        gid = new_id()
        doc = {"id": gid, "guild_id": str(i.guild_id), "channel_id": str(i.channel_id), "prize": prize,
               "winners": winners, "max_entries": max_entries, "entries": {}, "host": str(i.user),
               "ends_at": (now() + d).isoformat(), "ended": False, "created_at": now().isoformat()}
        await db.giveaways.insert_one(doc.copy())
        await i.response.send_message(embed=gw_embed(doc), view=gw_view(gid))
        msg = await i.original_response()
        await db.giveaways.update_one({"id": gid}, {"$set": {"message_id": str(msg.id)}})

    async def enter(self, i, gid):
        doc = await db.giveaways.find_one({"id": gid}, {"_id": 0})
        if not doc or doc["ended"]:
            return await temp_reply(i, "This giveaway has ended.")
        uid = str(i.user.id)
        n = doc["entries"].get(uid, 0)
        if doc["max_entries"] and n >= doc["max_entries"]:
            return await temp_reply(i, f"You've reached the max of {doc['max_entries']} entries.")
        doc["entries"][uid] = n + 1
        await db.giveaways.update_one({"id": gid}, {"$set": {f"entries.{uid}": n + 1}})
        await i.response.edit_message(embed=gw_embed(doc))
        await temp_reply(i, f"🎉 You're entered! ({n + 1} entr{'y' if n == 0 else 'ies'})", 5)


def poll_embed(doc):
    counts = [0] * len(doc["options"])
    for v in doc["votes"].values():
        for x in v:
            counts[x] += 1
    total = max(sum(counts), 1)
    lines = [f"**{k + 1}. {o}** — {c} vote{'s' if c != 1 else ''}\n`{'█' * round(10 * c / total)}{'░' * (10 - round(10 * c / total))}`"
             for k, (o, c) in enumerate(zip(doc["options"], counts))]
    e = discord.Embed(title=f"📊 {doc['question']}", description="\n".join(lines), color=0xB8E0D2)
    foot = f"Pick up to {doc['max_votes']}" + (" · ENDED" if doc["ended"] else "")
    if doc.get("ends_at") and not doc["ended"]:
        foot += " · ends"
        e.timestamp = datetime.fromisoformat(doc["ends_at"])
    e.set_footer(text=foot)
    return e


def poll_view(doc):
    v = discord.ui.View(timeout=None)
    for k, o in enumerate(doc["options"]):
        v.add_item(discord.ui.Button(label=o[:70], custom_id=f"{VOTE_PREFIX}{doc['id']}:{k}",
                                     style=discord.ButtonStyle.secondary, disabled=doc["ended"]))
    return v


def gw_embed(doc):
    people = len(doc["entries"])
    total = sum(doc["entries"].values())
    end = datetime.fromisoformat(doc["ends_at"])
    desc = (f"Prize: **{doc['prize']}**\nWinners: {doc['winners']}\nEntries: {total} from {people} people\n"
            f"Max entries per person: {doc['max_entries'] or 'unlimited'}\n"
            + ("**Ended**" if doc["ended"] else f"Ends {discord.utils.format_dt(end, 'R')}"))
    return discord.Embed(title="🎉 Giveaway!", description=desc, color=0xFFD1DC)


def gw_view(gid, disabled=False):
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Enter", emoji="🎉", style=discord.ButtonStyle.success,
                                 custom_id=f"{GW_PREFIX}{gid}", disabled=disabled))
    return v


async def end_due(bot):
    ts = now().isoformat()
    async for doc in db.giveaways.find({"ended": False, "ends_at": {"$lte": ts}}, {"_id": 0}):
        await db.giveaways.update_one({"id": doc["id"]}, {"$set": {"ended": True}})
        doc["ended"] = True
        pool = [u for u, n in doc["entries"].items() for _ in range(n)]
        winners = []
        while pool and len(winners) < doc["winners"]:
            w = random.choice(pool)
            winners.append(w)
            pool = [u for u in pool if u != w]
        await db.giveaways.update_one({"id": doc["id"]}, {"$set": {"winner_ids": winners}})
        ch = bot.get_channel(int(doc["channel_id"]))
        if not ch:
            continue
        try:
            if doc.get("message_id"):
                m = await ch.fetch_message(int(doc["message_id"]))
                await m.edit(embed=gw_embed(doc), view=gw_view(doc["id"], True))
            text = (f"🎉 Congratulations {', '.join(f'<@{w}>' for w in winners)}! You won **{doc['prize']}**!"
                    if winners else f"😢 The giveaway for **{doc['prize']}** ended with no entries.")
            await ch.send(text, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        except discord.HTTPException as e:
            log.warning("giveaway end failed: %s", e)
    async for doc in db.polls.find({"ended": False, "ends_at": {"$ne": None, "$lte": ts}}, {"_id": 0}):
        await db.polls.update_one({"id": doc["id"]}, {"$set": {"ended": True}})
        doc["ended"] = True
        ch = bot.get_channel(int(doc["channel_id"]))
        try:
            if ch and doc.get("message_id"):
                m = await ch.fetch_message(int(doc["message_id"]))
                await m.edit(embed=poll_embed(doc), view=poll_view(doc))
                await ch.send(f"📊 Poll **{doc['question']}** has ended!", reference=m)
        except discord.HTTPException:
            pass


async def setup(bot):
    await bot.add_cog(Community(bot))
