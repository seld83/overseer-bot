"""Personal app commands: work from anyone's own account in DMs, group chats and any server."""
import asyncio
import io
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from PIL import Image, ImageDraw

from . import access
from .access import everywhere
from .cards import font
from .state import db, temp_reply
from .timeparse import ZONES, moment, user_tz, zone

log = logging.getLogger("overseer.personal")
MAX_ACTIVE, MAX_TODO = 25, 100


async def tz_of(uid):
    return zone(await user_tz(uid))


REPEAT = re.compile(r"^(?:(every\s*day|daily)|(every\s*week|weekly)|every\s+(mon|tues|wednes|thurs|fri|satur|sun)day)\b\s*(?:at\s+)?(.*)$", re.I)
WEEKDAYS = ["mon", "tues", "wednes", "thurs", "fri", "satur", "sun"]
STEP = {"daily": 1, "weekly": 7}


def parse_repeat(when: str, repeat: str | None, tz):
    """'every day at 9am' / 'every friday 6pm' / 'weekly 10:00', or a normal time plus the repeat option. Returns (due, repeat)."""
    m = REPEAT.match(" ".join((when or "").split()))
    day = None
    if m:
        repeat = "daily" if m[1] else "weekly"
        day = WEEKDAYS.index(m[3].lower()) if m[3] else None
        when = m[4] or "09:00"
    due = moment(when, tz)
    if due and day is not None:
        local = due.astimezone(tz)
        local += timedelta(days=(day - local.weekday()) % 7)
        due = local.astimezone(timezone.utc)
    return due, (repeat if repeat in STEP else None)


def next_due(d) -> float:
    """Next time for a repeating reminder, keeping the same clock time in the user's zone (DST-safe), skipping missed ones."""
    tz = zone(d.get("tz"))
    t = datetime.fromtimestamp(d["due"], timezone.utc).astimezone(tz)
    while True:
        t = (t.replace(tzinfo=None) + timedelta(days=STEP[d["repeat"]])).replace(tzinfo=tz)
        if t.timestamp() > time.time():
            return t.timestamp()


async def schedule(i, kind, when: str, text: str, to: discord.abc.User | None = None, repeat: str | None = None):
    tz = await tz_of(i.user.id)
    due, repeat = parse_repeat(when, repeat, tz) if kind == "remind" else (moment(when, tz), None)
    if not due or due.timestamp() <= time.time() + 5:
        return await temp_reply(i, "I couldn't read that time. Try **in 2h**, **tomorrow 9am**, **12:30 PM** or **2027-01-01 10:00**.", 12)
    if due.timestamp() > time.time() + 5 * 31536000:
        return await temp_reply(i, "That's more than 5 years away — pick something sooner.")
    if await db.reminders.count_documents({"user_id": str(i.user.id), "sent": False}) >= MAX_ACTIVE:
        return await temp_reply(i, f"You already have {MAX_ACTIVE} waiting. Delete some on the dashboard first.")
    doc = {"id": secrets.token_urlsafe(9), "user_id": str(i.user.id), "user_name": str(i.user), "kind": kind, "text": text[:1500],
           "to_id": str(to.id) if to else str(i.user.id), "to_name": str(to or i.user), "due": due.timestamp(), "sent": False, "created": time.time(),
           "repeat": repeat, "tz": getattr(tz, "key", "UTC")}
    await db.reminders.insert_one(dict(doc))
    stamp = f"<t:{int(due.timestamp())}:F> (<t:{int(due.timestamp())}:R>)"
    every = {"daily": "every day", "weekly": "every week"}.get(repeat)
    msg = (f"⏰ Got it! I'll DM you {stamp}" + (f", then **{every}** at that time." if every else ".") if kind == "remind" else
           f"💌 Time capsule sealed! {'I' if not to or to.id == i.user.id else f'{to.mention} will'} get it {stamp}.")
    await i.response.send_message(msg + "\n-# Manage it any time under **My Overseer** on the dashboard.", ephemeral=True)


async def deliver(bot, d):
    try:
        u = bot.get_user(int(d["to_id"])) or await bot.fetch_user(int(d["to_id"]))
        if d["kind"] == "remind":
            e = discord.Embed(title="⏰ Reminder", description=d["text"], color=0xB19CD9)
            if d.get("repeat"):
                e.set_footer(text=f"Repeats {'every day' if d['repeat'] == 'daily' else 'every week'} · stop it on My Overseer on the dashboard")
        else:
            e = discord.Embed(title="💌 A time capsule just opened!", description=d["text"], color=0xFFD1DC)
            e.set_footer(text=f"Sealed by {d['user_name']} on {datetime.fromtimestamp(d['created'], timezone.utc):%B %d, %Y}")
        await u.send(embed=e, view=snooze_view(d["id"]) if d["kind"] == "remind" else None)
        if d.get("repeat"):
            await db.reminders.update_one({"id": d["id"], "sent": False}, {"$set": {"due": next_due(d), "last_sent": time.time()}})
        else:
            await db.reminders.update_one({"id": d["id"]}, {"$set": {"sent": True, "sent_at": time.time()}})
    except discord.HTTPException as e:
        await db.reminders.update_one({"id": d["id"]}, {"$set": {"sent": True, "failed": f"Couldn't DM ({e.status})"}})


SNOOZE = "taffy:snooze:"
SNOOZES = [("10 min", 600), ("1 hour", 3600)]


def snooze_view(rid, done: str | None = None):
    v = discord.ui.View(timeout=None)
    for label, secs in SNOOZES:
        v.add_item(discord.ui.Button(label=f"Snooze {label}", emoji="💤", style=discord.ButtonStyle.secondary, custom_id=f"{SNOOZE}{rid}:{secs}", disabled=bool(done)))
    return v


async def snooze(i: discord.Interaction, rid: str, secs: int):
    d = await db.reminders.find_one({"id": rid, "to_id": str(i.user.id), "kind": "remind"}, {"_id": 0})
    if not d or secs not in dict((s, s) for _, s in SNOOZES):
        return await i.response.send_message("I can't snooze that reminder.", ephemeral=True)
    if await db.reminders.count_documents({"user_id": d["user_id"], "sent": False}) >= MAX_ACTIVE:
        return await i.response.send_message(f"You already have {MAX_ACTIVE} reminders waiting.", ephemeral=True)
    due = time.time() + secs
    await db.reminders.insert_one({**{k: v for k, v in d.items() if k not in ("sent_at", "last_sent", "failed", "cancelled")},
                                   "id": secrets.token_urlsafe(9), "due": due, "sent": False, "repeat": None, "snoozed_from": rid, "created": time.time()})
    label = next(lbl for lbl, s in SNOOZES if s == secs)
    await i.response.edit_message(view=snooze_view(rid, done=label))
    await i.followup.send(f"💤 Snoozed for {label} — I'll remind you again <t:{int(due)}:R>.", ephemeral=True)


class TTT(discord.ui.View):
    LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]

    def __init__(self, a, b):
        super().__init__(timeout=300)
        self.p, self.turn, self.cells = [a, b], 0, [None] * 9
        for n in range(9):
            btn = discord.ui.Button(label="\u200b", style=discord.ButtonStyle.secondary, row=n // 3, custom_id=f"ttt-{n}-{id(self)}")
            btn.callback = self.make(n)
            self.add_item(btn)

    def status(self, note=""):
        return f"❌ {self.p[0].mention} vs ⭕ {self.p[1].mention}\n" + (note or f"Your move, {self.p[self.turn].mention}!")

    def make(self, n):
        async def cb(i: discord.Interaction):
            if i.user.id != self.p[self.turn].id:
                return await i.response.send_message("It's not your turn!" if i.user.id in (self.p[0].id, self.p[1].id) else "This isn't your game!", ephemeral=True)
            if self.cells[n] is not None:
                return await i.response.send_message("That square is taken.", ephemeral=True)
            self.cells[n] = self.turn
            b = self.children[n]
            b.label, b.style, b.disabled = ("❌", discord.ButtonStyle.danger, True) if self.turn == 0 else ("⭕", discord.ButtonStyle.primary, True)
            won = any(all(self.cells[c] == self.turn for c in line) for line in self.LINES)
            note = ""
            if won or None not in self.cells:
                note = f"🏆 {self.p[self.turn].mention} wins!" if won else "🤝 It's a draw!"
                for c in self.children:
                    c.disabled = True
                self.stop()
            else:
                self.turn ^= 1
            await i.response.edit_message(content=self.status(note), view=self, allowed_mentions=discord.AllowedMentions.none())
        return cb


class C4(discord.ui.View):
    W, H = 7, 6

    def __init__(self, a, b):
        super().__init__(timeout=600)
        self.p, self.turn, self.grid = [a, b], 0, [[None] * self.W for _ in range(self.H)]
        for c in range(self.W):
            btn = discord.ui.Button(label=str(c + 1), style=discord.ButtonStyle.secondary, row=c // 4, custom_id=f"c4-{c}-{id(self)}")
            btn.callback = self.make(c)
            self.add_item(btn)

    def board(self):
        rows = ["".join("🔴" if v == 0 else "🟡" if v == 1 else "⚫" for v in row) for row in self.grid]
        return "\n".join(rows) + "\n" + "".join(f"{n}\ufe0f\u20e3" for n in range(1, 8))

    def status(self, note=""):
        return f"🔴 {self.p[0].mention} vs 🟡 {self.p[1].mention}\n{self.board()}\n" + (note or f"Your move, {self.p[self.turn].mention}!")

    def won(self, r, c):
        me = self.turn
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            n = 1
            for s in (1, -1):
                rr, cc = r + dr * s, c + dc * s
                while 0 <= rr < self.H and 0 <= cc < self.W and self.grid[rr][cc] == me:
                    n, rr, cc = n + 1, rr + dr * s, cc + dc * s
            if n >= 4:
                return True
        return False

    def make(self, c):
        async def cb(i: discord.Interaction):
            if i.user.id != self.p[self.turn].id:
                return await i.response.send_message("It's not your turn!" if i.user.id in (self.p[0].id, self.p[1].id) else "This isn't your game!", ephemeral=True)
            r = next((r for r in range(self.H - 1, -1, -1) if self.grid[r][c] is None), None)
            if r is None:
                return await i.response.send_message("That column is full.", ephemeral=True)
            self.grid[r][c] = self.turn
            note = ""
            if self.won(r, c) or all(v is not None for v in self.grid[0]):
                note = f"🏆 {self.p[self.turn].mention} wins!" if self.won(r, c) else "🤝 It's a draw!"
                for b in self.children:
                    b.disabled = True
                self.stop()
            else:
                self.turn ^= 1
            if self.grid[0][c] is not None:
                self.children[c].disabled = True
            await i.response.edit_message(content=self.status(note), view=self, allowed_mentions=discord.AllowedMentions.none())
        return cb


class RPS(discord.ui.View):
    ICONS = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}

    def __init__(self, a, b):
        super().__init__(timeout=120)
        self.p, self.picks = [a, b], {}
        for k, icon in self.ICONS.items():
            btn = discord.ui.Button(label=k.title(), emoji=icon, style=discord.ButtonStyle.primary, custom_id=f"rps-{k}-{id(self)}")
            btn.callback = self.make(k)
            self.add_item(btn)

    def status(self, note=""):
        done = " · ".join(f"{m.display_name} {'✅' if m.id in self.picks else '🤔'}" for m in self.p)
        return f"🪨📄✂️ {self.p[0].mention} vs {self.p[1].mention} — pick in secret!\n{done}" + (f"\n{note}" if note else "")

    def make(self, k):
        async def cb(i: discord.Interaction):
            if i.user.id not in (self.p[0].id, self.p[1].id):
                return await i.response.send_message("This isn't your game!", ephemeral=True)
            if i.user.id in self.picks:
                return await i.response.send_message("You already picked!", ephemeral=True)
            self.picks[i.user.id] = k
            note = ""
            if len(self.picks) == 2:
                a, b = self.picks[self.p[0].id], self.picks[self.p[1].id]
                beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
                res = "🤝 It's a tie!" if a == b else f"🏆 {(self.p[0] if beats[a] == b else self.p[1]).mention} wins!"
                note = f"{self.p[0].display_name} {self.ICONS[a]} vs {self.ICONS[b]} {self.p[1].display_name} — {res}"
                for btn in self.children:
                    btn.disabled = True
                self.stop()
            await i.response.edit_message(content=self.status(note), view=self, allowed_mentions=discord.AllowedMentions.none())
        return cb


class Accept(discord.ui.View):
    def __init__(self, game, a, b):
        super().__init__(timeout=120)
        self.game, self.a, self.b = game, a, b

    @discord.ui.button(label="Accept", emoji="⚔️", style=discord.ButtonStyle.success)
    async def accept(self, i: discord.Interaction, _b):
        if i.user.id != self.b.id:
            return await i.response.send_message("Only the challenged player can accept.", ephemeral=True)
        view = {"tictactoe": TTT, "connect4": C4, "rps": RPS}[self.game](self.a, self.b)
        self.stop()
        await i.response.edit_message(content=view.status(), view=view, allowed_mentions=discord.AllowedMentions.none())

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.secondary)
    async def decline(self, i: discord.Interaction, _b):
        if i.user.id not in (self.a.id, self.b.id):
            return await i.response.send_message("This isn't your challenge.", ephemeral=True)
        self.stop()
        await i.response.edit_message(content=f"🏳️ {i.user.display_name} called off the duel.", view=None)


def palette_card(raw: bytes, name: str) -> tuple[bytes, list[str]]:
    with Image.open(io.BytesIO(raw)) as im:
        small = im.convert("RGB").resize((96, 96))
    q = small.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:18]
    counts = sorted(q.getcolors(), reverse=True)
    cols = [tuple(pal[n * 3:n * 3 + 3]) for _, n in counts][:6]
    W, H = 900, 300
    card = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(card)
    av = small.resize((180, 180))
    card.paste(av, (30, 60))
    d.text((30, 18), f"{name}'s palette", font=font("Fredoka", 30, "SemiBold"), fill=(45, 42, 62))
    sw = (W - 240 - 30) // max(1, len(cols))
    hexes = []
    for n, c in enumerate(cols):
        x = 240 + n * sw
        d.rounded_rectangle([x, 60, x + sw - 12, 220], 18, fill=c)
        h = "#%02X%02X%02X" % c
        hexes.append(h)
        d.text((x + 6, 232), h, font=font("Nunito", 22, "Bold"), fill=(93, 90, 114))
    buf = io.BytesIO()
    card.save(buf, "PNG")
    return buf.getvalue(), hexes


async def zone_auto(_i, current: str):
    cur = current.lower().replace(" ", "_")
    return [app_commands.Choice(name=z, value=z) for z in ZONES if cur in z.lower()][:25]


class Personal(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.tick.start()

    def cog_unload(self):
        self.tick.cancel()

    @tasks.loop(seconds=20)
    async def tick(self):
        try:
            async for d in db.reminders.find({"sent": False, "due": {"$lte": time.time()}}, {"_id": 0}).limit(50):
                await deliver(self.bot, d)
            await access.warn_trials(self.bot)
        except Exception:
            log.exception("reminder tick failed")

    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id", "") if i.type == discord.InteractionType.component else ""
        if cid.startswith(SNOOZE):
            rid, secs = cid[len(SNOOZE):].rsplit(":", 1)
            return await snooze(i, rid, int(secs) if secs.isdigit() else 0)
        if cid.startswith(access.EXT_PREFIX):
            await access.fresh(0)
            kind, oid = cid[len(access.EXT_PREFIX):].split(":", 1)
            await access.request_extension(i, kind, oid)

    @tick.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    @everywhere
    @app_commands.command(description="Get a DM reminder later — e.g. in 2h, tomorrow 9am, 12:30 PM")
    @app_commands.describe(when="e.g. in 2h, 12:30 PM, every day at 9am, every friday 6pm (uses your /settime zone)",
                           what="What to remind you about", repeat="Repeat it (or write 'every day…' in when)")
    @app_commands.choices(repeat=[app_commands.Choice(name="Don't repeat", value="none"), app_commands.Choice(name="Every day", value="daily"),
                                  app_commands.Choice(name="Every week", value="weekly")])
    async def remind(self, i: discord.Interaction, when: str, what: app_commands.Range[str, 1, 1000], repeat: str = "none"):
        await schedule(i, "remind", when, what, repeat=repeat)

    @everywhere
    @app_commands.command(description="Seal a time capsule message that Overseer DMs on a future date")
    @app_commands.describe(when="When it opens, e.g. 2027-01-01 or in 1 year", message="Your message to the future", to="Send it to a friend instead of yourself")
    async def capsule(self, i: discord.Interaction, when: str, message: app_commands.Range[str, 1, 1500], to: discord.User | None = None):
        if to and to.bot:
            return await temp_reply(i, "Bots can't receive time capsules.")
        await schedule(i, "capsule", when, message, to)

    @everywhere
    @app_commands.command(description="Set your time zone so times and reminders match your clock")
    @app_commands.autocomplete(zone=zone_auto)
    async def settime(self, i: discord.Interaction, zone: str):
        if zone not in ZONES:
            return await temp_reply(i, "Pick a time zone from the list, e.g. America/New_York or Europe/London.")
        await db.user_prefs.update_one({"user_id": str(i.user.id)}, {"$set": {"user_id": str(i.user.id), "tz": zone}}, upsert=True)
        await i.response.send_message(f"🕰️ Time zone set to **{zone}** — it's **{datetime.now(timezone.utc).astimezone(globals()['zone'](zone)):%I:%M %p}** there.", ephemeral=True)

    @everywhere
    @app_commands.command(description="Show your local time, or a friend's")
    async def time(self, i: discord.Interaction, member: discord.User | None = None):
        who = member or i.user
        tz = await user_tz(who.id)
        if not tz:
            msg = ("You haven't set a time zone yet — use **/settime**." if who.id == i.user.id else
                   f"**{who.display_name}** hasn't set a time zone yet (they can use **/settime**).")
            return await i.response.send_message(msg, ephemeral=True)
        t = datetime.now(timezone.utc).astimezone(zone(tz))
        await i.response.send_message(f"🕰️ It's **{t:%I:%M %p}** on **{t:%A, %B %d}** for **{who.display_name}** ({tz}).", allowed_mentions=discord.AllowedMentions.none())

    @everywhere
    @app_commands.command(description="Make a colour palette card from someone's profile picture")
    async def palette(self, i: discord.Interaction, member: discord.User | None = None):
        who = member or i.user
        await i.response.defer(thinking=True)
        async with aiohttp.ClientSession() as s, s.get(who.display_avatar.replace(size=256, format="png").url) as r:
            raw = await r.read()
        png, hexes = await asyncio.to_thread(palette_card, raw, who.display_name[:24])
        await i.followup.send(" ".join(f"`{h}`" for h in hexes), file=discord.File(io.BytesIO(png), filename="palette.png"))

    @everywhere
    @app_commands.command(description="Challenge someone to tic-tac-toe, connect four or rock-paper-scissors")
    @app_commands.choices(game=[app_commands.Choice(name="Tic-tac-toe", value="tictactoe"), app_commands.Choice(name="Connect four", value="connect4"),
                                app_commands.Choice(name="Rock, paper, scissors", value="rps")])
    async def duel(self, i: discord.Interaction, game: str, opponent: discord.User):
        if opponent.bot or opponent.id == i.user.id:
            return await temp_reply(i, "Pick another person to duel!")
        names = {"tictactoe": "tic-tac-toe", "connect4": "connect four", "rps": "rock, paper, scissors"}
        await i.response.send_message(f"⚔️ {opponent.mention}, **{i.user.display_name}** challenges you to **{names[game]}**!",
                                      view=Accept(game, i.user, opponent), allowed_mentions=discord.AllowedMentions(users=[opponent]))

    todo = app_commands.Group(name="todo", description="Your private to-do list",
                              allowed_installs=app_commands.AppInstallationType(guild=True, user=True),
                              allowed_contexts=app_commands.AppCommandContext(guild=True, dm_channel=True, private_channel=True))

    @todo.command(name="add", description="Add something to your to-do list")
    async def todo_add(self, i: discord.Interaction, item: app_commands.Range[str, 1, 300]):
        if await db.todos.count_documents({"user_id": str(i.user.id)}) >= MAX_TODO:
            return await temp_reply(i, f"Your list is full ({MAX_TODO}). Finish or remove some first.")
        await db.todos.insert_one({"id": secrets.token_urlsafe(6), "user_id": str(i.user.id), "text": item, "done": False, "created": time.time()})
        await i.response.send_message(f"📝 Added: **{item}**", ephemeral=True)

    @todo.command(name="list", description="Show your to-do list")
    async def todo_list(self, i: discord.Interaction):
        items = await db.todos.find({"user_id": str(i.user.id)}, {"_id": 0}).sort("created", 1).to_list(MAX_TODO)
        if not items:
            return await i.response.send_message("📝 Your list is empty! Add something with **/todo add**.", ephemeral=True)
        lines = [f"`{n}` {'✅' if t['done'] else '⬜'} {'~~' + t['text'] + '~~' if t['done'] else t['text']}" for n, t in enumerate(items, 1)]
        await i.response.send_message(embed=discord.Embed(title="📝 Your to-do list", description="\n".join(lines)[:4000], color=0xB8E0D2), ephemeral=True)

    async def _nth(self, i, number):
        items = await db.todos.find({"user_id": str(i.user.id)}, {"_id": 0}).sort("created", 1).to_list(MAX_TODO)
        return items[number - 1] if 1 <= number <= len(items) else None

    @todo.command(name="done", description="Tick off an item (number from /todo list)")
    async def todo_done(self, i: discord.Interaction, number: app_commands.Range[int, 1, MAX_TODO]):
        t = await self._nth(i, number)
        if not t:
            return await temp_reply(i, "There's no item with that number.")
        await db.todos.update_one({"id": t["id"]}, {"$set": {"done": not t["done"]}})
        await i.response.send_message(f"{'✅ Done' if not t['done'] else '⬜ Not done'}: **{t['text']}**", ephemeral=True)

    @todo.command(name="remove", description="Remove an item (number from /todo list)")
    async def todo_remove(self, i: discord.Interaction, number: app_commands.Range[int, 1, MAX_TODO]):
        t = await self._nth(i, number)
        if not t:
            return await temp_reply(i, "There's no item with that number.")
        await db.todos.delete_one({"id": t["id"], "user_id": str(i.user.id)})
        await i.response.send_message(f"🗑️ Removed: **{t['text']}**", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Personal(bot))
