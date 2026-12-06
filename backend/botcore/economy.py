import asyncio
import io
from datetime import datetime, timedelta
from typing import Optional

import time

import discord
from discord import app_commands
from discord.ext import commands

from .games import add_coins, feature_on, member, money
from .state import db, get_config, is_bot_owner, ival, log, new_id, now, role, temp_reply

COLLECT_GAP = timedelta(hours=24)
STARTER = [("Cotton Candy", "🍭", 0xFFBCD9), ("Lilac Dream", "💜", 0xD7B8F3), ("Peach Fizz", "🍑", 0xFFCBA4),
           ("Sky Sorbet", "🫐", 0xA7D8FF), ("Mint Cream", "🍃", 0xB8F2D8)]
_chat_cd: dict = {}


def is_admin(m: discord.Member, cfg) -> bool:
    if is_bot_owner(m.id) or m.id == m.guild.owner_id:
        return True
    p = m.guild_permissions
    admin = role(m.guild, cfg, "admin_role")
    return p.administrator or p.manage_guild or bool(admin and admin in m.roles)


def admin_only():
    async def pred(i: discord.Interaction):
        if is_admin(i.user, await get_config(i.guild_id)):
            return True
        raise app_commands.CheckFailure("admin")
    return app_commands.check(pred)


async def take_coins(gid, uid, n: int) -> bool:
    if n <= 0:
        return True
    res = await db.members.update_one({"guild_id": str(gid), "user_id": str(uid), "coins": {"$gte": n}}, {"$inc": {"coins": -n}})
    return bool(res.modified_count)


async def remove_coins_floor(gid, uid, n: int) -> int:
    await db.members.update_one({"guild_id": str(gid), "user_id": str(uid)},
                                [{"$set": {"coins": {"$max": [0, {"$subtract": [{"$ifNull": ["$coins", 0]}, n]}]}}}], upsert=True)
    return (await member(gid, uid)).get("coins", 0)


async def change_stock(gid, item_id, delta: int) -> bool:
    from .state import _cfg_cache
    match = {"id": item_id, "stock": {"$gt": 0}} if delta < 0 else {"id": item_id, "stock": {"$gte": 0}}
    res = await db.guild_configs.update_one({"guild_id": str(gid), "shop.items": {"$elemMatch": match}}, {"$inc": {"shop.items.$.stock": delta}})
    _cfg_cache.pop(str(gid), None)
    return bool(res.modified_count)


def shop_items(cfg):
    return [it for it in cfg["shop"].get("items", []) if it.get("enabled", True) and it.get("name")]


def item_line(cfg, it):
    stock = "" if int(it.get("stock", -1)) < 0 else f" · {it['stock']} left"
    kind = f"<@&{it['role_id']}>" if it.get("kind") == "role" and it.get("role_id") else "custom reward"
    return f"{it.get('emoji') or '🎁'} **{it['name']}** — {money(cfg, int(it.get('price', 0)))}{stock}\n╰ {it.get('description') or kind}"


async def item_autocomplete(i: discord.Interaction, current: str):
    cfg = await get_config(i.guild_id)
    return [app_commands.Choice(name=f"{it['name']} ({it.get('price', 0)})"[:100], value=it["id"])
            for it in shop_items(cfg) if current.lower() in it["name"].lower()][:25]


async def notify_staff(i, cfg, it):
    cid = ival(cfg["channels"].get("shop_log")) or ival(cfg["channels"].get("modlog"))
    ch = i.guild.get_channel(cid) if cid else None
    if not ch:
        return
    admin = role(i.guild, cfg, "admin_role")
    try:
        await ch.send(f"{admin.mention if admin else ''} 🛍️ {i.user.mention} bought **{it['name']}** — please hand it out, "
                      "then mark it done in the dashboard (Coin shop tab).",
                      allowed_mentions=discord.AllowedMentions(everyone=False, roles=True, users=False))
    except discord.HTTPException as e:
        log.warning("shop notify failed: %s", e)


async def purchase(i: discord.Interaction, cfg, it) -> tuple[bool, str]:
    price, stock = int(it.get("price", 0)), int(it.get("stock", -1))
    r = i.guild.get_role(ival(it.get("role_id")) or 0) if it.get("kind") == "role" else None
    if it.get("kind") == "role" and not r:
        return False, "That role reward isn't set up correctly — ask an admin."
    if r and r in i.user.roles:
        return False, "You already have that role! 💖"
    if stock >= 0 and not await change_stock(i.guild_id, it["id"], -1):
        return False, "😿 That item is sold out."
    if not await take_coins(i.guild_id, i.user.id, price):
        if stock >= 0:
            await change_stock(i.guild_id, it["id"], 1)
            refresh_board_soon(i.guild)
        return False, f"You need {money(cfg, price)} for that. Try /collect!"
    if r:
        try:
            await i.user.add_roles(r, reason=f"Bought in coin shop: {it['name']}")
        except discord.HTTPException:
            await add_coins(i.guild_id, i.user.id, price)
            if stock >= 0:
                await change_stock(i.guild_id, it["id"], 1)
            return False, "I couldn't give you that role (my role is too low). Your coins were refunded."
    if stock >= 0:
        refresh_board_soon(i.guild)
    await db.purchases.insert_one({"id": new_id(), "guild_id": str(i.guild_id), "user_id": str(i.user.id), "name": i.user.display_name,
                                   "item_id": it["id"], "item": it["name"], "kind": it.get("kind", "custom"), "price": price,
                                   "role_id": str(r.id) if r else "", "status": "done" if r else "pending", "at": now().isoformat()})
    if not r:
        await notify_staff(i, cfg, it)
    return True, (f"🛍️ **{i.user.display_name}** bought **{it['name']}** for {money(cfg, price)}!"
                  + ("" if r else " A staff member will hand it out soon 💌"))


def safe_emoji(e):
    e = (e or "").strip()
    return e if e and len(e) <= 8 and not any(c.isascii() and c.isalnum() for c in e) else "🎁"


class ShopView(discord.ui.View):
    def __init__(self, owner_id, cfg):
        super().__init__(timeout=300)
        self.owner_id, self.cfg, self.items = owner_id, cfg, shop_items(cfg)[:25]
        self.selected, self.note = None, ""
        if self.items:
            sel = discord.ui.Select(placeholder="🛍️ Pick an item to look at…", options=[
                discord.SelectOption(label=it["name"][:100], value=it["id"], emoji=safe_emoji(it.get("emoji")),
                                     description=f"{int(it.get('price', 0)):,} {cfg['economy'].get('currency', 'taffies')}"[:100])
                for it in self.items])
            sel.callback = self.on_select
            self.add_item(sel)
        self.buy_btn = discord.ui.Button(label="Buy", emoji="💳", style=discord.ButtonStyle.success, disabled=True)
        self.buy_btn.callback = self.on_buy
        self.add_item(self.buy_btn)
        back = discord.ui.Button(label="All items", emoji="🏪", style=discord.ButtonStyle.secondary)
        back.callback = self.on_back
        self.add_item(back)

    async def interaction_check(self, i: discord.Interaction) -> bool:
        return i.user.id == self.owner_id

    async def render(self, i: discord.Interaction) -> discord.Embed:
        bal = (await member(i.guild_id, i.user.id)).get("coins", 0)
        cfg, it = self.cfg, self.selected
        if not it:
            lines = []
            for x in self.items:
                price = int(x.get("price", 0))
                mark = "✅" if bal >= price else "🔒"
                lines.append(f"{mark} {x.get('emoji') or '🎁'} **{x['name']}** — {money(cfg, price)}")
            e = discord.Embed(title="🛍️ Coin shop", color=0xFFD1DC,
                              description="\n".join(lines) or "The shop is empty right now — check back soon!")
            e.add_field(name="Your wallet", value=money(cfg, bal))
            e.set_footer(text="✅ you can afford it · 🔒 keep saving! · pick an item below")
        else:
            price = int(it.get("price", 0))
            stock = int(it.get("stock", -1))
            r = i.guild.get_role(ival(it.get("role_id")) or 0) if it.get("kind") == "role" else None
            owned = bool(r and r in i.user.roles)
            e = discord.Embed(title=f"{it.get('emoji') or '🎁'} {it['name']}", color=r.colour.value if r and r.colour.value else 0xFFD1DC,
                              description=it.get("description") or ("Gives you the " + r.mention + " role" if r else "A custom reward from the staff"))
            e.add_field(name="Price", value=money(cfg, price))
            e.add_field(name="Your wallet", value=money(cfg, bal))
            e.add_field(name="Stock", value="unlimited" if stock < 0 else f"{stock} left")
            if owned:
                e.set_footer(text="You already own this 💖")
            elif bal < price:
                e.set_footer(text=f"You need {price - bal:,} more — try /collect and chatting!")
            self.buy_btn.disabled = owned or bal < price or stock == 0
        if not it:
            self.buy_btn.disabled = True
        if self.note:
            e.description = f"{self.note}\n\n{e.description or ''}"
        return e

    async def on_select(self, i: discord.Interaction):
        self.selected = next((x for x in self.items if x["id"] == i.data["values"][0]), None)
        self.note = ""
        await i.response.edit_message(embed=await self.render(i), view=self)

    async def on_back(self, i: discord.Interaction):
        self.selected, self.note = None, ""
        await i.response.edit_message(embed=await self.render(i), view=self)

    async def on_buy(self, i: discord.Interaction):
        self.cfg = await get_config(i.guild_id)
        it = next((x for x in shop_items(self.cfg) if self.selected and x["id"] == self.selected["id"]), None)
        if not it:
            self.note = "😿 That item isn't for sale anymore."
            self.selected = None
            return await i.response.edit_message(embed=await self.render(i), view=self)
        ok, msg = await purchase(i, self.cfg, it)
        self.selected = it
        self.note = ("🎉 " if ok else "⚠️ ") + msg
        await i.response.edit_message(embed=await self.render(i), view=self)
        if ok:
            try:
                await i.channel.send(msg, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass


BOARD_ID = "overseer:openshop"


def board_embed(guild, cfg) -> discord.Embed:
    items = shop_items(cfg)
    e = discord.Embed(title=f"🛍️ {guild.name} Coin Shop", color=0xFFD1DC,
                      description="Spend your coins on pretty things! Earn coins with **/collect** every 24 hours "
                                  "and by chatting. Press **Open shop** below to browse and buy 💖")
    for it in items[:24]:
        stock = int(it.get("stock", -1))
        kind = f"<@&{it['role_id']}>" if it.get("kind") == "role" and it.get("role_id") else "🎁 custom reward"
        extra = "" if stock < 0 else (" · **sold out**" if stock == 0 else f" · {stock} left")
        e.add_field(name=f"{it.get('emoji') or '🎁'} {it['name']}",
                    value=f"{money(cfg, int(it.get('price', 0)))}{extra}\n{it.get('description') or kind}"[:1024], inline=True)
    if not items:
        e.add_field(name="Nothing for sale yet", value="Check back soon!")
    e.set_footer(text="Updates automatically when the shop changes")
    e.timestamp = now()
    return e


class BoardView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Open shop", emoji="🛍️", style=discord.ButtonStyle.success, custom_id=BOARD_ID)
    async def open_shop(self, i: discord.Interaction, _b):
        cfg = await get_config(i.guild_id)
        if not cfg["features"].get("shop"):
            return await i.response.send_message("The coin shop is turned off right now.", ephemeral=True)
        view = ShopView(i.user.id, cfg)
        await i.response.send_message(embed=await view.render(i), view=view, ephemeral=True)


async def publish_board(guild: discord.Guild, create: bool = True):
    from . import state
    from .state import set_cfg
    if not state.authorized(guild.id):
        return
    cfg = await get_config(guild.id)
    if not cfg["features"].get("shop"):
        return
    ch = guild.get_channel(ival(cfg["channels"].get("coin_shop")) or 0)
    try:
        if not ch:
            if not create:
                return
            ch = discord.utils.get(guild.text_channels, name="coin-shop") or await guild.create_text_channel(
                "coin-shop", topic="🛍️ Spend your coins here! Press Open shop or use /coinshop",
                overwrites={guild.default_role: discord.PermissionOverwrite(send_messages=False, add_reactions=False),
                            guild.me: discord.PermissionOverwrite(send_messages=True, embed_links=True)},
                reason="Coin shop board")
            await set_cfg(guild.id, "channels.coin_shop", str(ch.id))
        mid = ival(cfg["shop"].get("board_message_id"))
        if mid:
            try:
                msg = await ch.fetch_message(mid)
                await msg.edit(embed=board_embed(guild, cfg), view=BoardView())
                return None
            except discord.NotFound:
                pass
        msg = await ch.send(embed=board_embed(guild, cfg), view=BoardView())
        await set_cfg(guild.id, "shop.board_message_id", str(msg.id))
    except discord.DiscordException as e:
        log.warning("coin shop board failed in %s: %s", guild.id, e)
        return str(e)


def refresh_board_soon(guild):
    import asyncio
    asyncio.get_running_loop().create_task(publish_board(guild, create=False))


class Economy(commands.Cog):
    coinsadmin = app_commands.Group(name="coinsadmin", description="Reward, remove or reset coins (admins)", guild_only=True)
    xpadmin = app_commands.Group(name="xpadmin", description="Reward, remove or reset XP (admins)", guild_only=True)

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        from . import state
        if msg.author.bot or not msg.guild or not state.authorized(msg.guild.id):
            return
        await db.members.update_one({"guild_id": str(msg.guild.id), "user_id": str(msg.author.id)},
                                    {"$inc": {"messages": 1}, "$set": {"name": msg.author.display_name}}, upsert=True)
        cfg = await get_config(msg.guild.id)
        ec = cfg["economy"]
        amount = int(ec.get("chat_coins", 5) or 0)
        if not cfg["features"].get("economy") or amount <= 0:
            return
        key, t = (msg.guild.id, msg.author.id), time.monotonic()
        if t - _chat_cd.get(key, -1e9) < int(ec.get("chat_cooldown", 600)):
            return
        _chat_cd[key] = t
        await db.members.update_one({"guild_id": str(msg.guild.id), "user_id": str(msg.author.id)},
                                    {"$inc": {"coins": amount}, "$set": {"name": msg.author.display_name}}, upsert=True)

    @app_commands.command(description="Collect your daily coins (once every 24 hours)")
    async def collect(self, i: discord.Interaction):
        cfg = await feature_on(i, "economy", "The economy")
        if not cfg:
            return
        doc, ts = await member(i.guild_id, i.user.id), now()
        last = datetime.fromisoformat(doc["last_daily"]) if doc.get("last_daily") else None
        if last and ts - last < COLLECT_GAP:
            left = COLLECT_GAP - (ts - last)
            return await temp_reply(i, f"⏳ Come back in **{left.seconds // 3600}h {left.seconds % 3600 // 60}m** to collect again.")
        ec = cfg["economy"]
        streak = doc.get("streak", 0) + 1 if last and ts - last < timedelta(hours=48) else 1
        amount = int(ec.get("daily", 150)) + min(streak - 1, int(ec.get("streak_max", 10))) * int(ec.get("streak_bonus", 10))
        await db.members.update_one({"guild_id": str(i.guild_id), "user_id": str(i.user.id)},
                                    {"$inc": {"coins": amount}, "$set": {"last_daily": ts.isoformat(), "streak": streak}}, upsert=True)
        await i.response.send_message(f"🎁 You collected {money(cfg, amount)}! 🔥 Streak: **{streak}** day{'s' if streak != 1 else ''}")

    @app_commands.command(name="coins", description="See how many coins you (or someone else) have")
    @app_commands.rename(member_="member")
    async def coins_view(self, i: discord.Interaction, member_: Optional[discord.Member] = None):
        await self.balance.callback(self, i, member_)

    @app_commands.command(description="Top 10 members with the most coins")
    async def coinboard(self, i: discord.Interaction):
        cfg = await feature_on(i, "economy", "The economy")
        if not cfg:
            return
        allowed = [c for c in cfg["economy"].get("board_channels", []) if c]
        here = {str(i.channel_id), str(getattr(i.channel, "parent_id", "") or "")}
        if allowed and not here & set(allowed):
            return await temp_reply(i, "📍 /coinboard only works in " + ", ".join(f"<#{c}>" for c in allowed) + ".")
        await i.response.defer()
        docs = await db.members.find({"guild_id": str(i.guild_id), "coins": {"$gt": 0}}, {"_id": 0}).sort("coins", -1).to_list(30)
        docs = [d for d in docs if i.guild.get_member(int(d["user_id"]))][:10]
        if not docs:
            return await i.followup.send("Nobody has coins yet — try /collect! 🍬")
        from zoneinfo import ZoneInfo
        from .cards import fetch, render_leaderboard_gif
        from .profiles import medal_images
        cur = cfg["economy"].get("currency", "taffies")
        rows = []
        for d in docs:
            m = i.guild.get_member(int(d["user_id"]))
            rows.append({"name": m.display_name, "value": f"{int(d.get('coins', 0)):,} {cur}",
                         "avatar": await fetch(m.display_avatar.replace(size=64, format="png").url)})
        date = datetime.now(ZoneInfo("America/New_York")).strftime("%B %d, %Y")
        gif = await asyncio.to_thread(render_leaderboard_gif, rows, await medal_images(i.guild), date, i.guild.name,
                                      "Coin Board", ((255, 243, 196), (255, 214, 230)))
        me = await db.members.find_one({"guild_id": str(i.guild_id), "user_id": str(i.user.id)}, {"_id": 0, "coins": 1}) or {}
        place = await db.members.count_documents({"guild_id": str(i.guild_id), "coins": {"$gt": int(me.get("coins", 0))}}) + 1
        e = discord.Embed(color=0xFFCC66, description=f"💰 **Richest members of {i.guild.name}**\n-# You're **#{place}** with {money(cfg, int(me.get('coins', 0)))}")
        e.set_image(url="attachment://coinboard.gif")
        await i.followup.send(embed=e, file=discord.File(io.BytesIO(gif), filename="coinboard.gif"), allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Check a wallet")
    @app_commands.rename(member_="member")
    async def balance(self, i: discord.Interaction, member_: Optional[discord.Member] = None):
        cfg = await feature_on(i, "economy", "The economy")
        if not cfg:
            return
        m = member_ or i.user
        doc = await member(i.guild_id, m.id)
        await i.response.send_message(f"👛 **{m.display_name}** has {money(cfg, doc.get('coins', 0))}")

    @app_commands.command(description="Give some of your coins to someone")
    @app_commands.rename(member_="member")
    async def give(self, i: discord.Interaction, member_: discord.Member, amount: app_commands.Range[int, 1, 1_000_000]):
        cfg = await feature_on(i, "economy", "The economy")
        if not cfg:
            return
        if member_.bot or member_.id == i.user.id:
            return await temp_reply(i, "Pick another (human) member.")
        if not await take_coins(i.guild_id, i.user.id, amount):
            return await temp_reply(i, "You don't have enough coins for that.")
        await add_coins(i.guild_id, member_.id, amount)
        await i.response.send_message(f"💝 **{i.user.display_name}** gave {money(cfg, amount)} to {member_.mention}!")

    @coinsadmin.command(name="reward", description="Give coins to a member")
    @app_commands.rename(member_="member")
    @admin_only()
    async def coins_add(self, i: discord.Interaction, member_: discord.Member, amount: app_commands.Range[int, 1, 9_007_199_254_740_991]):
        cfg = await get_config(i.guild_id)
        await add_coins(i.guild_id, member_.id, amount)
        bal = (await member(i.guild_id, member_.id)).get("coins", 0)
        await i.response.send_message(f"➕ Added {money(cfg, amount)} to {member_.mention}. New balance: {money(cfg, bal)}",
                                      allowed_mentions=discord.AllowedMentions.none())

    @coinsadmin.command(name="remove", description="Remove coins from a member")
    @app_commands.rename(member_="member")
    @admin_only()
    async def coins_remove(self, i: discord.Interaction, member_: discord.Member, amount: app_commands.Range[int, 1, 9_007_199_254_740_991]):
        cfg = await get_config(i.guild_id)
        bal = await remove_coins_floor(i.guild_id, member_.id, amount)
        await i.response.send_message(f"➖ Removed {money(cfg, amount)} from {member_.mention}. New balance: {money(cfg, bal)}",
                                      allowed_mentions=discord.AllowedMentions.none())

    @coinsadmin.command(name="reset", description="Set a member's coins to zero")
    @app_commands.rename(member_="member")
    @admin_only()
    async def coins_reset(self, i: discord.Interaction, member_: discord.Member):
        await db.members.update_one({"guild_id": str(i.guild_id), "user_id": str(member_.id)}, {"$set": {"coins": 0}}, upsert=True)
        await i.response.send_message(f"🧹 Reset {member_.mention}'s coins to 0.", allowed_mentions=discord.AllowedMentions.none())

    async def set_xp(self, i, m: discord.Member, change: int | None = None, reset: bool = False):
        from .games import level_from
        from .profiles import sync_level_role
        key = {"guild_id": str(i.guild_id), "user_id": str(m.id)}
        doc = await db.members.find_one(key, {"_id": 0, "xp": 1}) or {}
        xp = 0 if reset else max(0, int(doc.get("xp", 0)) + change)
        lvl = level_from(xp)[0]
        await db.members.update_one(key, {"$set": {"xp": xp, "level": lvl}}, upsert=True)
        await sync_level_role(m, lvl, await get_config(i.guild_id))
        return xp, lvl

    @xpadmin.command(name="reward", description="Give XP to a member")
    @app_commands.rename(member_="member")
    @admin_only()
    async def xp_reward(self, i: discord.Interaction, member_: discord.Member, amount: app_commands.Range[int, 1, 10_000_000]):
        await i.response.defer()
        xp, lvl = await self.set_xp(i, member_, amount)
        await i.followup.send(f"✨ Gave {amount:,} XP to {member_.mention}. They now have {xp:,} XP (level {lvl}).", allowed_mentions=discord.AllowedMentions.none())

    @xpadmin.command(name="remove", description="Take XP away from a member")
    @app_commands.rename(member_="member")
    @admin_only()
    async def xp_remove(self, i: discord.Interaction, member_: discord.Member, amount: app_commands.Range[int, 1, 10_000_000]):
        await i.response.defer()
        xp, lvl = await self.set_xp(i, member_, -amount)
        await i.followup.send(f"➖ Removed {amount:,} XP from {member_.mention}. They now have {xp:,} XP (level {lvl}).", allowed_mentions=discord.AllowedMentions.none())

    @xpadmin.command(name="reset", description="Set a member's XP to zero")
    @app_commands.rename(member_="member")
    @admin_only()
    async def xp_reset(self, i: discord.Interaction, member_: discord.Member):
        await i.response.defer()
        await self.set_xp(i, member_, reset=True)
        await i.followup.send(f"🧹 Reset {member_.mention}'s XP to 0.", allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Browse the coin shop")
    async def shop(self, i: discord.Interaction):
        cfg = await feature_on(i, "shop", "The coin shop")
        if not cfg:
            return
        items = shop_items(cfg)
        bal = (await member(i.guild_id, i.user.id)).get("coins", 0)
        e = discord.Embed(title=f"🛍️ {i.guild.name} coin shop", color=0xFFD1DC,
                          description="\n\n".join(item_line(cfg, it) for it in items) or "The shop is empty right now — check back soon!")
        e.set_footer(text=f"You have {bal:,} {cfg['economy'].get('currency', 'taffies')} · buy with /buy")
        await i.response.send_message(embed=e, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Buy something from the coin shop")
    @app_commands.autocomplete(item=item_autocomplete)
    async def buy(self, i: discord.Interaction, item: str):
        cfg = await feature_on(i, "shop", "The coin shop")
        if not cfg:
            return
        it = next((x for x in shop_items(cfg) if x["id"] == item or x["name"].lower() == item.lower()), None)
        if not it:
            return await temp_reply(i, "I couldn't find that item. Use /coinshop to see what's available.")
        ok, msg = await purchase(i, cfg, it)
        await (i.response.send_message(msg) if ok else temp_reply(i, msg))

    @app_commands.command(description="Open the coin shop: see your coins and buy things")
    async def coinshop(self, i: discord.Interaction):
        cfg = await feature_on(i, "shop", "The coin shop")
        if not cfg:
            return
        view = ShopView(i.user.id, cfg)
        await i.response.send_message(embed=await view.render(i), view=view, ephemeral=True)

    @app_commands.command(description="See what you've bought")
    async def inventory(self, i: discord.Interaction):
        docs = await db.purchases.find({"guild_id": str(i.guild_id), "user_id": str(i.user.id)}, {"_id": 0}).sort("at", -1).to_list(15)
        lines = [f"{'✅' if d['status'] == 'done' else '⏳'} **{d['item']}** — {d['price']:,}" for d in docs]
        await i.response.send_message("🎒 **Your purchases**\n" + ("\n".join(lines) or "Nothing yet — check out /coinshop!"), ephemeral=True)


async def setup(bot):
    await bot.add_cog(Economy(bot))
