import asyncio
import io
import random
import re
import textwrap
from difflib import SequenceMatcher

import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image

from .richtext import RichDraw

from . import state
from .cards import font
from .community import fun_enabled
from .games import money, reward_for
from .access import everywhere
from .state import db, get_config, temp_reply
from .trivia_cats import CATEGORIES


def _bank():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent / "data" / "jeopardy_bank.json").read_text())


JBANK = _bank()


async def pick_clue(uids, cat, value, taken: set):
    """Picks a clue none of the players has seen; starts over for a player once they've seen them all."""
    pool = JBANK[cat][str(value)]
    seen = set()
    for uid in uids:
        d = await db.jeopardy_seen.find_one({"user_id": str(uid), "key": f"{cat}:{value}"}, {"_id": 0, "seen": 1}) or {}
        s = set(d.get("seen") or [])
        if len(s) >= len(pool):
            await db.jeopardy_seen.update_one({"user_id": str(uid), "key": f"{cat}:{value}"}, {"$set": {"seen": []}})
            s = set()
        seen |= s
    free = [n for n in range(len(pool)) if n not in seen and n not in taken] or [n for n in range(len(pool)) if n not in taken] or list(range(len(pool)))
    n = random.choice(free)
    for uid in uids:
        await db.jeopardy_seen.update_one({"user_id": str(uid), "key": f"{cat}:{value}"}, {"$addToSet": {"seen": n}}, upsert=True)
    return n, pool[n]

VALUES = [200, 400, 600, 800, 1000]
ROW_LEVEL = ["easy", "easy", "medium", "hard", "extreme"]
BLUE, DEEP, GOLD = (16, 32, 160), (6, 12, 90), (255, 204, 51)
PREFIX = re.compile(r"^\s*(?:(?:what|who|where|when|which)\s*(?:is|are|was|were|'s|’s)\b|whats|whos|wheres|whens)\s*", re.I)
GAMES: dict[int, "Board"] = {}
FINAL_WAGER_SECS, FINAL_ANSWER_SECS = 45, 30


class WagerModal(discord.ui.Modal, title="Final Jeopardy wager"):
    amount = discord.ui.TextInput(label="Your wager", max_length=9)

    def __init__(self, final):
        super().__init__()
        self.final = final
        self.amount.placeholder = f"0 – {final.cap}"

    async def on_submit(self, i: discord.Interaction):
        v = self.amount.value.replace("$", "").replace(",", "").strip()
        if self.final.is_finished():
            return await i.response.send_message("Too late — the clue is already up!", ephemeral=True)
        if not v.isdigit() or int(v) > self.final.cap:
            return await i.response.send_message(f"Enter a whole number from 0 to {self.final.cap:,}.", ephemeral=True)
        self.final.wagers[i.user.id] = int(v)
        await i.response.send_message(f"🔒 Wager locked in: **${int(v):,}**", ephemeral=True)
        if len(self.final.wagers) >= len(self.final.board.members):
            self.final.ready.set()


class FinalView(discord.ui.View):
    def __init__(self, board, cap):
        super().__init__(timeout=FINAL_WAGER_SECS + 5)
        self.board, self.cap, self.wagers, self.ready = board, cap, {}, asyncio.Event()

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id not in self.board.members:
            await i.response.send_message("Only players on this board can wager.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Place wager", emoji="💰", style=discord.ButtonStyle.success)
    async def wager(self, i: discord.Interaction, _b):
        if i.user.id in self.wagers:
            return await i.response.send_message("Your wager is already locked in.", ephemeral=True)
        await i.response.send_modal(WagerModal(self))


def norm(t: str) -> str:
    t = re.sub(r"[^a-z0-9 ]", " ", t.lower().replace("&", " and "))
    t = re.sub(r"\b(a|an|the)\b", " ", t)
    return " ".join(t.split())


def is_right(guess: str, answer: str, alts=()) -> bool:
    return any(_match(guess, x) for x in [answer, *alts] if x)


def _match(guess: str, answer: str) -> bool:
    g, a = norm(PREFIX.sub("", guess)), norm(answer)
    if not g or not a:
        return False
    if g == a or (len(a) >= 4 and a in g) or (len(g) >= 4 and g in a and len(g) >= len(a) * 0.6):
        return True
    return SequenceMatcher(None, g, a).ratio() >= 0.82


def center(d, box, text, f, fill, spacing=6):
    x0, y0, x1, y1 = box
    bb = d.multiline_textbbox((0, 0), text, font=f, spacing=spacing, align="center")
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    d.multiline_text(((x0 + x1 - w) / 2, (y0 + y1 - h) / 2 - bb[1]), text, font=f, fill=fill, spacing=spacing, align="center")


def render_board(cats, taken, score, name) -> bytes:
    W, H, top = 1100, 700, 70
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = RichDraw(im)
    head, val, small = font("BebasNeue", 30), font("BebasNeue", 58), font("Fredoka", 26, "SemiBold")
    d.text((20, 18), f"{name}'s JEOPARDY!", font=small, fill=GOLD)
    s = f"Score: ${score:,}"
    d.text((W - 20 - d.textlength(s, font=small), 18), s, font=small, fill=(255, 255, 255))
    cw, ch = (W - 6 * 6) / 5, (H - top - 7 * 6) / 6
    for c, key in enumerate(cats):
        x = 6 + c * (cw + 6)
        d.rectangle([x, top, x + cw, top + ch], fill=BLUE)
        label = CATEGORIES[key].split(" ", 1)[1].upper()
        center(d, (x, top, x + cw, top + ch), "\n".join(textwrap.wrap(label, 12)), head, (255, 255, 255))
        for r, v in enumerate(VALUES):
            y = top + (r + 1) * (ch + 6)
            d.rectangle([x, y, x + cw, y + ch], fill=BLUE if (c, r) not in taken else DEEP)
            if (c, r) not in taken:
                center(d, (x, y, x + cw, y + ch), f"${v}", val, GOLD)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def render_clue(cat, value, clue, daily=False) -> bytes:
    W, H = 1100, 620
    im = Image.new("RGB", (W, H), BLUE)
    d = RichDraw(im)
    d.rectangle([12, 12, W - 12, H - 12], outline=GOLD, width=4)
    top = font("BebasNeue", 40)
    head = f"{CATEGORIES[cat].split(' ', 1)[1].upper()}  ·  " + (f"${value}" if isinstance(value, int) else str(value)) + ("  ·  DAILY DOUBLE!" if daily else "")
    center(d, (0, 20, W, 90), head, top, GOLD)
    size = 64 if len(clue) < 70 else 54 if len(clue) < 110 else 46
    f = font("BebasNeue", size)
    center(d, (60, 100, W - 60, H - 40), "\n".join(textwrap.wrap(clue.upper(), int(1900 / size))), f, (255, 255, 255), 10)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class AnswerModal(discord.ui.Modal, title="Your answer"):
    text = discord.ui.TextInput(label="Phrase it as a question", placeholder="What is …?", max_length=200)

    def __init__(self, view):
        super().__init__()
        self.view = view

    async def on_submit(self, i: discord.Interaction):
        if self.view.is_finished() or i.user.id in self.view.answers:
            return await i.response.send_message("Too late — answers are closed!", ephemeral=True)
        self.view.answers[i.user.id] = (i.user, self.text.value)
        await i.response.send_message("🔒 Answer locked in!", ephemeral=True)
        if not self.view.multi or len(self.view.answers) >= len(self.view.players):
            self.view.done.set()


class AnswerView(discord.ui.View):
    """Used where Overseer can't read chat (DMs, group chats, servers it isn't in)."""
    def __init__(self, players, secs, multi=False):
        super().__init__(timeout=secs + 5)
        self.players, self.multi, self.answers, self.done = players, multi, {}, asyncio.Event()

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id not in self.players:
            await i.response.send_message("Only players on this board can answer.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Answer", emoji="✍️", style=discord.ButtonStyle.primary)
    async def answer(self, i: discord.Interaction, _b):
        if i.user.id in self.answers:
            return await i.response.send_message("You already answered.", ephemeral=True)
        await i.response.send_modal(AnswerModal(self))


async def collect(board, client, channel_id, secs, multi, view=None):
    """Returns {user_id: (user, text)}: chat replies where Overseer can see chat, the Answer button elsewhere."""
    if board.personal:
        try:
            await asyncio.wait_for(view.done.wait(), secs)
        except TimeoutError:
            pass
        view.stop()
        return view.answers if multi else dict(list(view.answers.items())[:1])
    answers, end = {}, asyncio.get_running_loop().time() + secs
    while (left := end - asyncio.get_running_loop().time()) > 0 and (multi and len(answers) < len(board.members) or not multi and not answers):
        try:
            m = await client.wait_for("message", timeout=left, check=lambda m: m.author.id in board.members and m.author.id not in answers
                                      and m.channel.id == channel_id)
        except TimeoutError:
            break
        answers[m.author.id] = (m.author, m.content)
    return answers


class Board(discord.ui.View):
    def __init__(self, player: discord.Member, cfg, team=False, personal=False):
        super().__init__(timeout=300)
        self.player, self.cfg, self.score, self.taken, self.message, self.busy = player, cfg, 0, set(), None, False
        self.personal, self.last_i = personal, None
        self.team, self.members = team, {player.id: player}
        self.cats = random.sample([c for c in JBANK if all(JBANK[c].get(str(v)) for v in VALUES)], 5)
        self.used = {}
        self.daily = random.choice([(c, r) for c in range(5) for r in range(2, 5)])
        self.refresh()

    def refresh(self):
        self.clear_items()
        opts = [discord.SelectOption(label=f"{CATEGORIES[k].split(' ', 1)[1]} — ${VALUES[r]}", value=f"{c}:{r}", emoji=CATEGORIES[k].split(" ")[0])
                for c, k in enumerate(self.cats) for r in range(5) if (c, r) not in self.taken][:25]
        if opts:
            sel = discord.ui.Select(placeholder="Pick a category and value…", options=opts)
            sel.callback = self.pick
            self.add_item(sel)
        if self.team:
            join = discord.ui.Button(label=f"Join team ({len(self.members)}/6)", emoji="🙋", style=discord.ButtonStyle.success, disabled=len(self.members) >= 6,
                                     custom_id=f"jeo-join-{id(self)}")
            join.callback = self.join_btn
            self.add_item(join)
        end = discord.ui.Button(label="End game", emoji="🏁", style=discord.ButtonStyle.secondary)
        end.callback = self.end_btn
        self.add_item(end)

    def board_file(self):
        return discord.File(io.BytesIO(render_board(self.cats, self.taken, self.score, self.player.display_name[:20])), filename="board.png")

    async def join_btn(self, i: discord.Interaction):
        if i.user.id in self.members:
            return await i.response.send_message("You're already on the team!", ephemeral=True)
        if len(self.members) >= 6:
            return await i.response.send_message("The team is full (6 players).", ephemeral=True)
        self.members[i.user.id] = i.user
        self.refresh()
        await i.response.edit_message(view=self)
        await i.followup.send(f"🙋 {i.user.mention} joined the team!", allowed_mentions=discord.AllowedMentions.none())

    async def interaction_check(self, i: discord.Interaction) -> bool:
        is_join = self.team and (i.data or {}).get("custom_id") == f"jeo-join-{id(self)}"
        if i.user.id not in self.members and not is_join:
            msg = "Press **Join team** to play on this board!" if self.team else "This is someone else's board! Start your own with /jeopardy 🎤"
            await i.response.send_message(msg, ephemeral=True)
            return False
        if self.busy:
            await i.response.send_message("Answer the current clue first!", ephemeral=True)
            return False
        return True

    async def pick(self, i: discord.Interaction):
        c, r = map(int, i.data["values"][0].split(":"))
        if (c, r) in self.taken:
            return await i.response.send_message("That one's gone already.", ephemeral=True)
        self.busy = True
        self.taken.add((c, r))
        key = (self.cats[c], VALUES[r])
        n, (q, ans, alts) = await pick_clue(list(self.members), *key, self.used.setdefault(key, set()))
        self.used[key].add(n)
        daily = (c, r) == self.daily
        value = VALUES[r] * (2 if daily else 1)
        e = discord.Embed(color=0x1020A0, description=(f"💰 **Daily Double!** This clue is worth **${value}**.\n" if daily else "") +
                          f"{'Team' if self.team else self.player.mention}, {'press **Answer**' if self.personal else 'reply in this channel'} within **30 seconds**" +
                          (" — first teammate to answer counts" if self.team else "") + ".\nPhrase it as a question: **What is …?** / **Who is …?**")
        e.set_image(url="attachment://clue.png")
        self.last_i = i
        av = AnswerView(self.members, 30) if self.personal else None
        await i.response.edit_message(embed=e, attachments=[discord.File(io.BytesIO(render_clue(self.cats[c], value, q, daily)), filename="clue.png")], view=av)
        got = await collect(self, i.client, i.channel_id, 30, False, av)
        author, content = next(iter(got.values()), (None, ""))
        msg = type("Reply", (), {"author": author, "content": content})() if author else None
        if msg is None:
            note = f"⏰ Time's up! Correct response: **What is {ans}?**"
        elif not PREFIX.match(msg.content):
            self.score -= value
            note = f"❌ Remember to phrase it as a question! Correct response: **What is {ans}?** (−${value})"
        elif is_right(msg.content, ans, alts):
            self.score += value
            note = f"✅ Correct{f', {msg.author.display_name}' if self.team else ''}! **+${value}**"
        else:
            self.score -= value
            note = f"❌ Sorry, the correct response is **What is {ans}?** (−${value})"
        self.busy = False
        if len(self.taken) == 25:
            return await self.final_round(note, i.client, i.channel_id)
        self.refresh()
        e = discord.Embed(color=0x1020A0, description=note)
        e.set_image(url="attachment://board.png")
        await self.show(embed=e, attachments=[self.board_file()], view=self)

    async def show(self, **kw):
        """Edits the board through the latest click where possible (works in DMs, where old message tokens expire)."""
        if self.last_i:
            return await self.last_i.edit_original_response(**kw)
        await self.message.edit(**kw)

    async def end_btn(self, i: discord.Interaction):
        if i.user.id != self.player.id and not i.user.guild_permissions.manage_guild:
            return await i.response.send_message(f"Only {self.player.display_name} (the host) can end this game.", ephemeral=True)
        await i.response.defer()
        await self.finish("🏁 Game ended.")

    async def finish(self, note):
        self.stop()
        for uid in self.members:
            GAMES.pop(uid, None)
        prize = 0 if self.personal else max(0, self.score) // 10 // len(self.members)
        won = []
        for m in self.members.values():
            extra = await reward_for(m.guild.id, m.id, self.cfg, prize) if prize else ""
            won.append(f"{m.display_name}{extra}")
        who = "Team " + ", ".join(m.display_name for m in self.members.values()) if self.team else f"**{self.player.display_name}**"
        e = discord.Embed(title="🏆 Final score", color=0xFFCC33,
                          description=f"{note}\n\n{who} finished with **${self.score:,}**" +
                          (f"\nEach player's share: **{money(self.cfg, prize)}**\n" + "\n".join(f"• {w}" for w in won) if prize else ""))
        e.set_image(url="attachment://board.png")
        try:
            await self.show(embed=e, attachments=[self.board_file()], view=None)
        except discord.HTTPException:
            pass

    async def final_round(self, note, client, channel_id):
        if self.score <= 0:
            return await self.finish(note + "\n-# Final Jeopardy needs a score above $0.")
        self.stop()
        cat = random.choice([c for c in JBANK if c not in self.cats] or list(JBANK))
        label = CATEGORIES[cat].split(" ", 1)[1]
        fv = FinalView(self, self.score // len(self.members))
        e = discord.Embed(title="🎼 Final Jeopardy!", color=0xFFCC33, description=(
            f"{note}\n\nCategory: **{label}**\nPress **Place wager** and bet from $0 to **${fv.cap:,}**" +
            (" (your share of the team score)" if self.team else "") +
            f". The clue appears in **{FINAL_WAGER_SECS} seconds**, or as soon as everyone has wagered."))
        e.set_image(url="attachment://board.png")
        await self.show(embed=e, attachments=[self.board_file()], view=fv)
        try:
            await asyncio.wait_for(fv.ready.wait(), FINAL_WAGER_SECS)
        except TimeoutError:
            pass
        fv.stop()
        _, (q, ans, alts) = await pick_clue(list(self.members), cat, 1000, set())
        how = "presses **Answer**" if self.personal else "replies in chat"
        e = discord.Embed(color=0x1020A0, description=f"🎼 **Final Jeopardy!** Everyone {how} within **{FINAL_ANSWER_SECS} seconds** — "
                                                      "your first answer counts. Phrase it as a question!")
        e.set_image(url="attachment://clue.png")
        av = AnswerView(self.members, FINAL_ANSWER_SECS, multi=True) if self.personal else None
        await self.show(embed=e, attachments=[discord.File(io.BytesIO(render_clue(cat, "FINAL", q)), filename="clue.png")], view=av)
        answers = await collect(self, client, channel_id, FINAL_ANSWER_SECS, True, av)
        lines = []
        for uid, m in self.members.items():
            w, a = fv.wagers.get(uid, 0), answers.get(uid, (None, ""))[1]
            ok = bool(a) and bool(PREFIX.match(a)) and is_right(a, ans, alts)
            self.score += w if ok else -w
            lines.append(f"{'✅' if ok else '❌'} {m.display_name}: {'+' if ok else '−'}${w:,}" + ("" if a else " (no answer)"))
        await self.finish(f"🎼 Final Jeopardy! Correct response: **What is {ans}?**\n" + "\n".join(lines))

    async def on_timeout(self):
        if self.player.id in GAMES and not self.busy:
            await self.finish("⏰ The board went quiet for 5 minutes.")


class Jeopardy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @everywhere
    @app_commands.command(description="Play a Jeopardy! board — answer with “What is …?”")
    @app_commands.describe(mode="Play alone, or let up to 6 people join your team")
    @app_commands.choices(mode=[app_commands.Choice(name="Solo", value="solo"), app_commands.Choice(name="Team (others can join)", value="team")])
    async def jeopardy(self, i: discord.Interaction, mode: str = "solo"):
        from .access import personal
        alone = personal(i)
        if not alone and (not state.authorized(i.guild_id) or not await fun_enabled(i, "trivia")):
            return
        if (old := GAMES.get(i.user.id)) and not old.is_finished():
            return await temp_reply(i, "You already have a board going! Finish it or press **End game** first.")
        board = Board(i.user, {} if alone else await get_config(i.guild_id), team=mode == "team", personal=alone)
        GAMES[i.user.id] = board
        e = discord.Embed(title="🎤 This is… JEOPARDY!", color=0x1020A0,
                          description="Pick a tile from the menu. Each clue gives you **30 seconds** to " + ("press **Answer**" if alone else "reply in chat") +
                                      " — and it must be a question, like **What is Paris?**\n"
                                      "Right answers add the value, wrong ones take it away. One tile hides a **Daily Double** 💰 and a cleared board ends with **Final Jeopardy** 🎼\n"
                                      ("-# Just for fun here — coins only count inside servers with Overseer." if alone else
                                       "-# Your final score ÷ 10 turns into coins (split between teammates; game reward cooldown applies).") +
                                      ("\n🙋 **Team mode:** press **Join team** to play together (up to 6)!" if mode == "team" else ""))
        e.set_image(url="attachment://board.png")
        await i.response.send_message(embed=e, file=board.board_file(), view=board)
        board.message = await i.original_response()


async def setup(bot):
    await bot.add_cog(Jeopardy(bot))
