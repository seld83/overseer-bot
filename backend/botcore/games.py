import io
import random
from datetime import datetime, timedelta
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands
from pymongo import ReturnDocument

from . import state
from .cards import fetch, render_rank
from .community import fun_enabled
from .access import everywhere
from .state import db, get_config, ival, log, now, temp_reply
from .trivia_bank import BANK
from .trivia_cats import CAT_BANK, CATEGORIES

WYR = ["be able to fly or be invisible?", "live in a castle or a treehouse?", "only eat pizza or only eat tacos forever?",
       "talk to animals or speak every language?", "have a pet dragon or a pet unicorn?", "never sleep or never eat?",
       "be famous or be rich?", "time travel to the past or the future?", "always be cold or always be hot?",
       "have no internet or no music?", "be a wizard or a superhero?", "live by the beach or in the mountains?",
       "read minds or see the future?", "have a rewind button or a pause button for life?",
       "explore space or the deep ocean?", "be the funniest or the smartest person in the room?"]
TRUTH = ["What's the most embarrassing song on your playlist?", "What's your weirdest habit?",
         "Who in this server would survive a zombie apocalypse the longest?", "What's the last lie you told?",
         "What's your most useless talent?", "What's the silliest thing you've cried over?",
         "What's your guilty-pleasure TV show?", "What's the worst gift you've ever received?",
         "What's a food you pretend to like but secretly hate?", "What was your first username online?",
         "What's the most childish thing you still do?", "Have you ever laughed at the wrong moment?"]
DARE = ["Send the 5th photo in your gallery (keep it SFW!).", "Type your next 3 messages with your nose.",
        "Change your nickname to 'Cutie Patootie' for an hour.", "Send a voice message singing a nursery rhyme.",
        "Write a short poem about the person above you.", "Use only emojis for your next 5 messages.",
        "Compliment the last 3 people who talked.", "Describe your day like a nature documentary narrator.",
        "Send your best impression of a cat in text.", "Speak in rhymes for the next 10 minutes.",
        "Post your current desktop/phone wallpaper.", "Tell us a terrible joke."]
SLOTS = ["🍒", "🍋", "🍇", "🍬", "⭐", "💎"]
GAME_REWARD_COOLDOWN = timedelta(hours=1)


def need_for(level: int) -> int:
    return 3000 + 100 * (max(1, level) - 1)


def level_from(xp: int):
    lvl = 1
    while xp >= need_for(lvl):
        xp -= need_for(lvl)
        lvl += 1
    return lvl, xp, need_for(lvl)


async def member(gid, uid) -> dict:
    doc = await db.members.find_one({"guild_id": str(gid), "user_id": str(uid)}, {"_id": 0})
    return doc or {"guild_id": str(gid), "user_id": str(uid), "xp": 0, "level": 1, "coins": 0}


async def award_message_xp(gid: int | str, uid: int | str, name: str, gain: int, cooldown: int):
    key = {"guild_id": str(gid), "user_id": str(uid)}
    await db.members.update_one(key, {"$setOnInsert": {**key, "xp": 0, "level": 1, "coins": 0}}, upsert=True)
    at = now()
    cutoff = (at - timedelta(seconds=max(0, cooldown))).isoformat()
    before = await db.members.find_one_and_update(
        {**key, "$or": [{"xp_at": {"$exists": False}}, {"xp_at": {"$lte": cutoff}}]},
        {"$inc": {"xp": gain}, "$set": {"xp_at": at.isoformat(), "name": name}},
        return_document=ReturnDocument.BEFORE)
    if not before:
        return None
    old_xp = int(before.get("xp", 0))
    old_level = level_from(old_xp)[0]
    new_level = level_from(old_xp + gain)[0]
    await db.members.update_one(key, {"$max": {"level": new_level}})
    return old_level, new_level


async def add_coins(gid, uid, n: int):
    await db.members.update_one({"guild_id": str(gid), "user_id": str(uid)}, {"$inc": {"coins": n}}, upsert=True)


async def feature_on(i, key, label):
    cfg = await get_config(i.guild_id)
    if not cfg["features"].get(key):
        await temp_reply(i, f"{label} is turned off in this server.")
        return None
    return cfg


def money(cfg, n):
    e = cfg["economy"]
    return f"**{n:,}** {e.get('emoji', '🍬')} {e.get('currency', 'taffies')}"


async def reward_for(gid, uid, cfg, amount):
    if not cfg["features"].get("economy") or not amount:
        return ""
    key = {"guild_id": str(gid), "user_id": str(uid)}
    await db.members.update_one(key, {"$setOnInsert": {**key, "coins": 0}}, upsert=True)
    at = now()
    cutoff = (at - GAME_REWARD_COOLDOWN).isoformat()
    result = await db.members.update_one(
        {**key, "$or": [{"game_reward_at": {"$exists": False}}, {"game_reward_at": {"$lte": cutoff}}]},
        {"$inc": {"coins": int(amount)}, "$set": {"game_reward_at": at.isoformat()}})
    if result.modified_count:
        return f" (+{money(cfg, int(amount))})"
    doc = await db.members.find_one(key, {"game_reward_at": 1}) or {}
    last = datetime.fromisoformat(doc["game_reward_at"])
    left = max(timedelta(), GAME_REWARD_COOLDOWN - (at - last))
    hours, minutes = int(left.total_seconds() // 3600), int(left.total_seconds() % 3600 // 60)
    currency = cfg["economy"].get("currency", "taffies")
    return f"\n-# No {currency} this time — your next game coin reward unlocks in {hours}h {minutes}m. You can keep playing!"


async def reward_if(i, cfg, amount):
    return await reward_for(i.guild_id, i.user.id, cfg, amount)


TRIVIA_DEFAULT_REWARDS = {"easy": 25, "medium": 50, "hard": 100, "extreme": 250, "impossible": 500}


def trivia_pool(level: str, category: str = "any") -> list:
    if category in CAT_BANK:
        return CAT_BANK[category][level]
    return BANK.get(level, []) + [q for c in CATEGORIES for q in CAT_BANK[c].get(level, [])]


async def pick_question(uid, level: str, category: str = "any"):
    bank = trivia_pool(level, category)
    key = level if category not in CAT_BANK else f"{category}:{level}"
    doc = await db.trivia_seen.find_one({"user_id": str(uid), "level": key}, {"_id": 0}) or {}
    seen = set(doc.get("seen") or [])
    left = [n for n in range(len(bank)) if n not in seen]
    if not left:
        seen, left = set(), list(range(len(bank)))
    n = random.choice(left)
    await db.trivia_seen.update_one({"user_id": str(uid), "level": key}, {"$set": {"seen": sorted(seen | {n})}}, upsert=True)
    return bank[n]


BET_COOLDOWN = timedelta(hours=6)
MAX_BET = 10000


async def take_bet(gid, uid, bet: int):
    key = {"guild_id": str(gid), "user_id": str(uid)}
    at = now()
    ok = await db.members.find_one_and_update(
        {**key, "coins": {"$gte": bet}, "$or": [{"trivia_bet_at": {"$exists": False}}, {"trivia_bet_at": {"$lte": (at - BET_COOLDOWN).isoformat()}}]},
        {"$inc": {"coins": -bet}, "$set": {"trivia_bet_at": at.isoformat()}})
    if ok:
        return None
    doc = await db.members.find_one(key, {"_id": 0, "coins": 1, "trivia_bet_at": 1}) or {}
    if doc.get("trivia_bet_at") and at - datetime.fromisoformat(doc["trivia_bet_at"]) < BET_COOLDOWN:
        left = BET_COOLDOWN - (at - datetime.fromisoformat(doc["trivia_bet_at"]))
        return f"🎲 Betting is on cooldown — you can bet again in **{int(left.total_seconds() // 3600)}h {int(left.total_seconds() % 3600 // 60)}m**. You can still play without a bet!"
    return f"🎲 You only have **{int(doc.get('coins', 0)):,}** — you can't bet more than you have."


async def trivia_reward(i, cfg, level: str) -> str:
    if not cfg["features"].get("economy"):
        return ""
    tv = cfg.get("trivia") or {}
    amount = int((tv.get("rewards") or {}).get(level, TRIVIA_DEFAULT_REWARDS[level]) or 0)
    return await reward_if(i, cfg, amount)


class TriviaView(discord.ui.View):
    def __init__(self, owner_id, answer, options, cfg, level="easy", bet=0):
        super().__init__(timeout=10 if level == "impossible" else 20)
        self.owner_id, self.answer, self.cfg, self.message, self.level, self.bet = owner_id, answer, cfg, None, level, bet
        for opt in options:
            b = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.secondary)
            b.callback = self.make_cb(opt)
            self.add_item(b)

    def make_cb(self, opt):
        async def cb(i: discord.Interaction):
            if i.user.id != self.owner_id:
                return await i.response.send_message("This isn't your question! Start your own with /trivia 💭", ephemeral=True)
            for b in self.children:
                b.disabled = True
                b.style = discord.ButtonStyle.success if b.label == self.answer[:80] else (
                    discord.ButtonStyle.danger if b.label == opt[:80] else discord.ButtonStyle.secondary)
            self.stop()
            if opt == self.answer:
                text = f"✅ Correct, **{i.user.display_name}**!" + await trivia_reward(i, self.cfg, self.level)
                if self.bet:
                    await add_coins(i.guild_id, i.user.id, self.bet * 2)
                    text += f"\n🎲 Your bet doubled — you won **{money(self.cfg, self.bet * 2)}**!"
            else:
                text = f"❌ Nope! The answer was **{self.answer}**." + (f"\n🎲 You lost your bet of **{money(self.cfg, self.bet)}**." if self.bet else "")
            await i.response.edit_message(content=text, view=self)
        return cb

    async def on_timeout(self):
        for b in self.children:
            b.disabled = True
        if self.message:
            try:
                await self.message.edit(content=f"⏰ Time's up! The answer was **{self.answer}**." + (f"\n🎲 The bet of **{money(self.cfg, self.bet)}** was lost." if self.bet else ""), view=self)
            except discord.HTTPException:
                pass


class MathQuiz(discord.ui.View):
    def __init__(self, owner_id, question, answer, choices, cfg):
        super().__init__(timeout=25)
        self.owner_id, self.question, self.answer, self.cfg, self.message = owner_id, question, answer, cfg, None
        for choice in choices:
            button = discord.ui.Button(label=str(choice), style=discord.ButtonStyle.secondary)
            button.callback = self.make_cb(choice)
            self.add_item(button)

    def make_cb(self, choice):
        async def cb(i: discord.Interaction):
            if i.user.id != self.owner_id:
                return await i.response.send_message("Start your own quiz with /quickmath!", ephemeral=True)
            for button in self.children:
                button.disabled = True
                if int(button.label) == self.answer:
                    button.style = discord.ButtonStyle.success
                elif int(button.label) == choice:
                    button.style = discord.ButtonStyle.danger
            self.stop()
            if choice == self.answer:
                prize = await reward_if(i, self.cfg, 20)
                text = f"✅ Correct! **{self.question} = {self.answer}**{prize}"
            else:
                text = f"❌ Not quite! **{self.question} = {self.answer}**"
            await i.response.edit_message(content=text, view=self)
        return cb

    async def on_timeout(self):
        for button in self.children:
            button.disabled = True
        if self.message:
            try:
                await self.message.edit(content=f"⏰ Time! **{self.question} = {self.answer}**", view=self)
            except discord.HTTPException:
                pass


LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]


class TicTacToe(discord.ui.View):
    def __init__(self, x: discord.Member, o: discord.Member, cfg):
        super().__init__(timeout=180)
        self.players, self.turn, self.board, self.cfg, self.message = [x, o], 0, [None] * 9, cfg, None
        for idx in range(9):
            b = discord.ui.Button(label="\u200b", style=discord.ButtonStyle.secondary, row=idx // 3)
            b.callback = self.make_cb(idx)
            self.add_item(b)

    def status(self):
        p = self.players[self.turn]
        return f"❌ {self.players[0].mention} vs ⭕ {self.players[1].mention}\nIt's **{p.display_name}**'s turn ({'❌' if self.turn == 0 else '⭕'})"

    def winner(self):
        for a, b, c in LINES:
            if self.board[a] is not None and self.board[a] == self.board[b] == self.board[c]:
                return self.board[a]
        return "draw" if all(v is not None for v in self.board) else None

    def make_cb(self, idx):
        async def cb(i: discord.Interaction):
            if i.user.id not in (p.id for p in self.players):
                return await i.response.send_message("You're not playing this game!", ephemeral=True)
            if i.user.id != self.players[self.turn].id:
                return await i.response.send_message("Wait for your turn! ⏳", ephemeral=True)
            if self.board[idx] is not None:
                return await i.response.send_message("That spot is taken.", ephemeral=True)
            self.board[idx] = self.turn
            btn = self.children[idx]
            btn.label, btn.disabled = ("X", True) if self.turn == 0 else ("O", True)
            btn.style = discord.ButtonStyle.danger if self.turn == 0 else discord.ButtonStyle.primary
            w = self.winner()
            if w is None:
                self.turn = 1 - self.turn
                return await i.response.edit_message(content=self.status(), view=self)
            for b in self.children:
                b.disabled = True
            self.stop()
            if w == "draw":
                text = f"🤝 It's a draw between {self.players[0].mention} and {self.players[1].mention}!"
            else:
                text = f"🏆 **{self.players[w].display_name}** wins tic-tac-toe!" + await reward_if(i, self.cfg, 30)
            await i.response.edit_message(content=text, view=self)
        return cb

    async def on_timeout(self):
        for b in self.children:
            b.disabled = True
        if self.message:
            try:
                await self.message.edit(content="⏰ The game timed out.", view=self)
            except discord.HTTPException:
                pass


class Games(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild or not state.authorized(msg.guild.id):
            return
        cfg = await get_config(msg.guild.id)
        if not cfg["features"].get("levels"):
            return
        lv = cfg["levels"]
        need = ival(lv.get("xp_role")) if lv.get("xp_role") else None
        if need and not any(r.id == need for r in msg.author.roles):
            return
        here = {str(msg.channel.id), str(getattr(msg.channel, "parent_id", "") or "")}
        if here & set(lv.get("no_xp_channels") or []):
            return
        lo, hi = int(lv.get("xp_min", 15)), int(lv.get("xp_max", 25))
        roles = {str(r.id) for r in msg.author.roles}
        mult = max([float(m.get("multiplier", 1) or 1) for m in lv.get("multipliers") or [] if str(m.get("role_id")) in roles] or [1.0])
        gain = int(random.randint(min(lo, hi), max(lo, hi)) * mult)
        awarded = await award_message_xp(msg.guild.id, msg.author.id, msg.author.display_name, gain, int(lv.get("cooldown", 60)))
        if not awarded:
            return
        old_lvl, new_lvl = awarded
        if new_lvl > old_lvl:
            await self.level_up(msg, cfg, new_lvl)
        from .profiles import level_role_name, sync_level_role
        expected_role = level_role_name(new_lvl, cfg)
        has_expected_role = expected_role is None or any(r.name == expected_role and r.colour.value == 0 for r in msg.author.roles)
        if new_lvl != old_lvl or not has_expected_role:
            await sync_level_role(msg.author, new_lvl, cfg)

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        if m.bot or not state.authorized(m.guild.id):
            return
        cfg = await get_config(m.guild.id)
        if cfg["features"].get("levels"):
            from .profiles import sync_level_role
            await sync_level_role(m, 1, cfg)

    async def level_up(self, msg, cfg, lvl):
        lv = cfg["levels"]
        generated_ids = {str(role_id) for role_id in (lv.get("generated_roles") or {}).values()}
        earned = sorted([r for r in lv.get("rewards", []) if str(r.get("role_id", "")).isdigit()
                         and str(r.get("role_id")) not in generated_ids and int(r.get("level", 0)) <= lvl],
                        key=lambda r: int(r["level"]))
        keep = earned if lv.get("stack_rewards", True) else earned[-1:]
        for r in earned:
            role = msg.guild.get_role(int(r["role_id"]))
            if not role:
                continue
            try:
                if r in keep and role not in msg.author.roles:
                    await msg.author.add_roles(role, reason=f"Level {r.get('level')} reward")
                elif r not in keep and role in msg.author.roles:
                    await msg.author.remove_roles(role, reason="Replaced by a higher level reward")
            except discord.HTTPException:
                pass
        if lv.get("dm_levelup"):
            try:
                await msg.author.send(f"🎉 You reached **level {lvl}** in **{msg.guild.name}**!")
            except discord.HTTPException:
                pass
        if not lv.get("announce", True):
            return
        ch = msg.guild.get_channel(int(cfg["channels"]["levelup"])) if str(cfg["channels"].get("levelup", "")).isdigit() else None
        text = (lv.get("message") or "🎉 {member} reached **level {level}**!").replace(
            "{member}", msg.author.mention).replace("{level}", str(lvl)).replace("{name}", msg.author.display_name)
        try:
            await (ch or msg.channel).send(text, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        except discord.HTTPException as e:
            log.warning("level-up announce failed: %s", e)

    @app_commands.command(description="Show your level card")
    @app_commands.rename(member_="member")
    async def rank(self, i: discord.Interaction, member_: Optional[discord.Member] = None):
        cfg = await feature_on(i, "levels", "Levels")
        if not cfg:
            return
        m = member_ or i.user
        await i.response.defer()
        doc = await member(i.guild_id, m.id)
        lvl, into, need = level_from(doc.get("xp", 0))
        pos = await db.members.count_documents({"guild_id": str(i.guild_id), "xp": {"$gt": doc.get("xp", 0)}}) + 1
        avatar = await fetch(m.display_avatar.replace(size=256, format="png").url)
        img = await render_rank(avatar, m.display_name, lvl, into, need, pos, doc.get("coins", 0), cfg["economy"].get("currency", "taffies"))
        await i.followup.send(file=discord.File(io.BytesIO(img), filename="rank.png"))

    @app_commands.command(description="Top members by level or coins")
    async def leaderboard(self, i: discord.Interaction, board: Literal["levels", "coins"] = "levels"):
        cfg = await feature_on(i, "levels" if board == "levels" else "economy", "Levels" if board == "levels" else "The economy")
        if not cfg:
            return
        field = "xp" if board == "levels" else "coins"
        docs = await db.members.find({"guild_id": str(i.guild_id), field: {"$gt": 0}}, {"_id": 0}).sort(field, -1).to_list(10)
        medals = ["🥇", "🥈", "🥉"]
        lines = [f"{medals[n] if n < 3 else f'`#{n + 1}`'} <@{d['user_id']}> — " +
                 (f"Level **{level_from(d['xp'])[0]}** · {d['xp']:,} XP" if field == "xp" else money(cfg, d.get("coins", 0)))
                 for n, d in enumerate(docs)]
        e = discord.Embed(title=f"🏆 {i.guild.name} — {'Levels' if field == 'xp' else 'Richest members'}",
                          description="\n".join(lines) or "Nobody here yet — start chatting!", color=0xFFD1DC)
        await i.response.send_message(embed=e, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Spin the slot machine")
    async def slots(self, i: discord.Interaction, bet: app_commands.Range[int, 1, 100_000]):
        if not await fun_enabled(i, "slots"):
            return
        cfg = await feature_on(i, "economy", "The economy")
        if not cfg:
            return
        res = await db.members.update_one({"guild_id": str(i.guild_id), "user_id": str(i.user.id), "coins": {"$gte": bet}},
                                          {"$inc": {"coins": -bet}})
        if not res.modified_count:
            return await temp_reply(i, "You don't have enough coins for that bet. Try /collect!")
        reels = random.choices(SLOTS, weights=[30, 25, 20, 13, 8, 4], k=3)
        mult = {"💎": 15, "⭐": 8, "🍬": 5}.get(reels[0], 3) if len(set(reels)) == 1 else (1.5 if len(set(reels)) == 2 else 0)
        win = int(bet * mult)
        if win:
            await add_coins(i.guild_id, i.user.id, win)
            result = f"🎉 Winner! You won **{money(cfg, win)}** (x{mult:g} your bet)!"
        else:
            result = f"😿 You lost {money(cfg, bet)}."
        await i.response.send_message(f"🎰 **[ {' | '.join(reels)} ]**\n{result}")

    @everywhere
    @app_commands.command(description="Flip a coin (optionally bet on it)")
    async def coinflip(self, i: discord.Interaction, call: Optional[Literal["heads", "tails"]] = None,
                       bet: Optional[app_commands.Range[int, 1, 100_000]] = None):
        if not await fun_enabled(i, "coinflip"):
            return
        side = random.choice(["heads", "tails"])
        text = f"🪙 The coin landed on **{side}**!"
        if call and bet:
            from .access import personal
            if personal(i):
                return await temp_reply(i, "Bets only work inside servers with Overseer's coins.")
            cfg = await feature_on(i, "economy", "The economy")
            if not cfg:
                return
            res = await db.members.update_one({"guild_id": str(i.guild_id), "user_id": str(i.user.id), "coins": {"$gte": bet}},
                                              {"$inc": {"coins": -bet}})
            if not res.modified_count:
                return await temp_reply(i, "You don't have enough coins for that bet.")
            if call == side:
                await add_coins(i.guild_id, i.user.id, bet * 2)
                text += f" You won **{money(cfg, bet * 2)}** — your bet doubled!"
            else:
                text += f" You lost {money(cfg, bet)}."
        elif call:
            text += " You called it! 🎉" if call == side else " Better luck next time!"
        await i.response.send_message(text)

    @everywhere
    @app_commands.command(description="Roll a die")
    async def roll(self, i: discord.Interaction, sides: app_commands.Range[int, 2, 1000] = 6,
                   dice: app_commands.Range[int, 1, 10] = 1):
        if await fun_enabled(i, "roll"):
            rolls = [random.randint(1, sides) for _ in range(dice)]
            extra = f" → total **{sum(rolls)}**" if dice > 1 else ""
            await i.response.send_message(f"🎲 You rolled {', '.join(f'**{r}**' for r in rolls)} (d{sides}){extra}")

    @app_commands.command(description="Rock, paper, scissors against the bot")
    async def rps(self, i: discord.Interaction, choice: Literal["rock", "paper", "scissors"]):
        if not await fun_enabled(i, "rps"):
            return
        icons = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
        bot = random.choice(list(icons))
        beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
        if bot == choice:
            res = "It's a tie! 🤝"
        elif beats[choice] == bot:
            res = "You win! 🎉" + await reward_if(i, await get_config(i.guild_id), 5)
        else:
            res = "I win! 😼"
        await i.response.send_message(f"You chose {icons[choice]} · I chose {icons[bot]}\n**{res}**")

    @app_commands.command(description="Rock, paper, scissors, lizard, Spock!")
    async def rpsls(self, i: discord.Interaction, choice: Literal["rock", "paper", "scissors", "lizard", "spock"]):
        if not await fun_enabled(i, "rpsls"):
            return
        icons = {"rock": "🪨", "paper": "📄", "scissors": "✂️", "lizard": "🦎", "spock": "🖖"}
        beats = {"rock": {"scissors", "lizard"}, "paper": {"rock", "spock"}, "scissors": {"paper", "lizard"},
                 "lizard": {"paper", "spock"}, "spock": {"rock", "scissors"}}
        opponent = random.choice(list(icons))
        if choice == opponent:
            result = "It's a tie! 🤝"
        elif opponent in beats[choice]:
            result = "You win! 🎉" + await reward_if(i, await get_config(i.guild_id), 10)
        else:
            result = "I win! 😼"
        await i.response.send_message(f"You chose {icons[choice]} · I chose {icons[opponent]}\n**{result}**")

    @app_commands.command(description="Guess whether two dice add up to an odd or even number")
    async def diceguess(self, i: discord.Interaction, parity: Literal["odd", "even"]):
        if not await fun_enabled(i, "diceguess"):
            return
        dice = [random.randint(1, 6), random.randint(1, 6)]
        total = sum(dice)
        result = "You guessed right! 🎉" + await reward_if(i, await get_config(i.guild_id), 10) if total % 2 == (parity == "odd") else "Not this time."
        await i.response.send_message(f"🎲 **{dice[0]} + {dice[1]} = {total}** ({'odd' if total % 2 else 'even'}). {result}")

    @app_commands.command(description="Draw a higher card than the bot to win coins")
    async def highcard(self, i: discord.Interaction):
        if not await fun_enabled(i, "highcard"):
            return
        ranks = {11: "J", 12: "Q", 13: "K", 14: "A"}
        suits = ["♣️", "♦️", "♥️", "♠️"]
        player, opponent = random.randint(2, 14), random.randint(2, 14)
        player_card, opponent_card = f"{ranks.get(player, player)}{random.choice(suits)}", f"{ranks.get(opponent, opponent)}{random.choice(suits)}"
        if player > opponent:
            result = "You win! 🎉" + await reward_if(i, await get_config(i.guild_id), 12)
        elif player == opponent:
            result = "It's a tie! 🤝"
        else:
            result = "The bot wins this round."
        await i.response.send_message(f"🃏 Your card: **{player_card}** · My card: **{opponent_card}**\n{result}")

    @app_commands.command(description="Guess the number from 1 to 10 for a coin reward")
    async def luckyguess(self, i: discord.Interaction, guess: app_commands.Range[int, 1, 10]):
        if not await fun_enabled(i, "luckyguess"):
            return
        number = random.randint(1, 10)
        result = "🎯 You got it!" + await reward_if(i, await get_config(i.guild_id), 15) if guess == number else "Nope, try again next round."
        await i.response.send_message(f"I picked **{number}**. {result}")

    @app_commands.command(description="Solve a quick arithmetic question before the timer runs out")
    async def quickmath(self, i: discord.Interaction):
        if not await fun_enabled(i, "quickmath"):
            return
        operation = random.choice(("+", "−", "×"))
        first = random.randint(4, 20)
        second = random.randint(2, 12) if operation == "×" else random.randint(1, first - 1) if operation == "−" else random.randint(4, 20)
        answer = first + second if operation == "+" else first - second if operation == "−" else first * second
        choices = {answer}
        while len(choices) < 4:
            choices.add(max(0, answer + random.choice((-12, -8, -5, 5, 8, 12))))
        choices = list(choices)
        random.shuffle(choices)
        question = f"{first} {operation} {second}"
        view = MathQuiz(i.user.id, question, answer, choices, await get_config(i.guild_id))
        await i.response.send_message(f"🧮 **{question} = ?** Choose the answer within 25 seconds!", view=view, ephemeral=True)
        view.message = await i.original_response()

    @app_commands.command(description="How compatible are two people?")
    async def ship(self, i: discord.Interaction, first: discord.Member, second: Optional[discord.Member] = None):
        if not await fun_enabled(i, "ship"):
            return
        a, b = (first, second) if second else (i.user, first)
        pct = random.Random(f"{min(a.id, b.id)}-{max(a.id, b.id)}").randint(0, 100)
        bar = "💗" * (pct // 10) + "🤍" * (10 - pct // 10)
        verdict = ("Soulmates! 💍" if pct > 90 else "A perfect match! 💞" if pct > 70 else "There's something there 😳"
                   if pct > 50 else "Could be friends 🤝" if pct > 25 else "Yikes... 😬")
        name = a.display_name[: len(a.display_name) // 2 + 1] + b.display_name[len(b.display_name) // 2:]
        await i.response.send_message(f"💘 **{a.display_name}** × **{b.display_name}** = **{name}**\n{bar} **{pct}%**\n{verdict}")

    @app_commands.command(description="Rate anything out of 10")
    async def rate(self, i: discord.Interaction, thing: str):
        if await fun_enabled(i, "rate"):
            score = random.Random(thing.lower().strip()).randint(0, 10)
            await i.response.send_message(f"🤔 I rate **{thing[:200]}** a **{score}/10** {'⭐' * (score // 2)}",
                                          allowed_mentions=discord.AllowedMentions.none())

    @everywhere
    @app_commands.command(description="Answer a trivia question — pick a category, a difficulty and maybe place a bet!")
    @app_commands.describe(category="What kind of question", difficulty="How hard? Harder questions pay more",
                           bet="Optional: bet coins, doubled if you're right (one bet every 6 hours)")
    @app_commands.choices(category=[app_commands.Choice(name="🎲 Anything", value="any")] + [app_commands.Choice(name=v, value=k) for k, v in CATEGORIES.items()])
    async def trivia(self, i: discord.Interaction, category: str = "any", difficulty: Literal["easy", "medium", "hard", "extreme", "impossible"] = "easy",
                     bet: app_commands.Range[int, 1, MAX_BET] | None = None):
        if not await fun_enabled(i, "trivia"):
            return
        from .access import personal
        if personal(i) and bet:
            return await temp_reply(i, "Bets only work inside servers with Overseer's coins.")
        cfg = await get_config(i.guild_id) if not personal(i) else {**state.default_config("personal"), "features": {"economy": False}}
        if bet:
            if not cfg["features"].get("economy"):
                return await temp_reply(i, "Coins are turned off here, so you can't bet.")
            if err := await take_bet(i.guild_id, i.user.id, int(bet)):
                return await i.response.send_message(err, ephemeral=True)
        q, ans, wrong = await pick_question(i.user.id, difficulty, category)
        opts = [ans, *wrong]
        random.shuffle(opts)
        view = TriviaView(i.user.id, ans, opts, cfg, difficulty, int(bet or 0))
        badge = {"easy": "🟢 Easy", "medium": "🟡 Medium", "hard": "🟠 Hard", "extreme": "🔴 Extreme", "impossible": "💀 Impossible"}[difficulty]
        cat = CATEGORIES.get(category, "🎲 Anything")
        wager = f" · 🎲 Bet: **{money(cfg, int(bet))}**" if bet else ""
        await i.response.send_message(f"🧠 **Trivia for {i.user.display_name}** · {cat} · {badge}{wager} — you have {10 if difficulty == 'impossible' else 20} seconds!\n{q}", view=view)
        view.message = await i.original_response()

    @everywhere
    @app_commands.command(description="Would you rather...?")
    async def wyr(self, i: discord.Interaction):
        if await fun_enabled(i, "wyr"):
            await i.response.send_message(f"🤷 **Would you rather** {random.choice(WYR)}")

    @app_commands.command(description="Get a truth question")
    async def truth(self, i: discord.Interaction):
        if await fun_enabled(i, "truth"):
            await i.response.send_message(f"🫣 **Truth:** {random.choice(TRUTH)}")

    @app_commands.command(description="Get a (safe) dare")
    async def dare(self, i: discord.Interaction):
        if await fun_enabled(i, "dare"):
            await i.response.send_message(f"😈 **Dare:** {random.choice(DARE)}")

    @app_commands.command(description="Challenge someone to tic-tac-toe")
    async def tictactoe(self, i: discord.Interaction, opponent: discord.Member):
        if not await fun_enabled(i, "tictactoe"):
            return
        if opponent.bot or opponent.id == i.user.id:
            return await temp_reply(i, "Pick another (human) member to play against.")
        view = TicTacToe(i.user, opponent, await get_config(i.guild_id))
        await i.response.send_message(view.status(), view=view, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        view.message = await i.original_response()


async def setup(bot):
    await bot.add_cog(Games(bot))
