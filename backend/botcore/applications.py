from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .state import db, get_config, ival, is_staff, log, new_id, now, temp_reply

OPEN_ID = "apps:open"
PREFIX = "apps:"
COLORS = {"pending": 0xFFD166, "accepted": 0x7ED9A8, "denied": 0xF28B9B}


def open_forms(cfg) -> list:
    ap = cfg.get("applications") or {}
    if not ap.get("enabled"):
        return []
    return [f for f in ap.get("forms") or [] if f.get("open", True) and f.get("name") and f.get("questions")]


def review_embed(doc: dict) -> discord.Embed:
    st = doc["status"]
    e = discord.Embed(title=f"📝 {doc['form_name']} application", color=COLORS[st], timestamp=datetime.fromisoformat(doc["at"]))
    e.description = f"From <@{doc['user_id']}> ({doc['user_name']})"
    for qa in doc["answers"]:
        e.add_field(name=qa["q"][:256], value=(qa["a"] or "—")[:1024], inline=False)
    label = {"pending": "⏳ Waiting for review", "accepted": "✅ Accepted", "denied": "❌ Denied"}[st]
    if st != "pending":
        label += f" by {doc.get('reviewer') or 'staff'}" + (f" — {doc['reason']}" if doc.get("reason") else "")
    e.add_field(name="Status", value=label[:1024], inline=False)
    e.set_footer(text=f"Application {doc['id']}")
    return e


def review_view(doc: dict) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    done = doc["status"] != "pending"
    v.add_item(discord.ui.Button(label="Accept", emoji="✅", style=discord.ButtonStyle.success, custom_id=f"{PREFIX}acc:{doc['id']}", disabled=done))
    v.add_item(discord.ui.Button(label="Deny", emoji="❌", style=discord.ButtonStyle.danger, custom_id=f"{PREFIX}deny:{doc['id']}", disabled=done))
    return v


async def decide(guild: discord.Guild, app_id: str, decision: str, reviewer: str, reason: str = "") -> dict:
    doc = await db.applications.find_one({"id": app_id, "guild_id": str(guild.id)}, {"_id": 0})
    if not doc:
        raise ValueError("Application not found")
    if doc["status"] != "pending":
        raise ValueError(f"Already {doc['status']}")
    doc.update(status=decision, reviewer=reviewer, reason=reason[:500], decided_at=now().isoformat())
    res = await db.applications.update_one({"id": app_id, "status": "pending"}, {"$set": {k: doc[k] for k in ("status", "reviewer", "reason", "decided_at")}})
    if not res.modified_count:
        raise ValueError("Already reviewed")
    cfg = await get_config(guild.id)
    form = next((f for f in cfg["applications"].get("forms") or [] if f.get("id") == doc["form_id"]), {})
    member = guild.get_member(int(doc["user_id"]))
    note = ""
    if decision == "accepted" and member and (r := guild.get_role(ival(form.get("accept_role")) or 0)):
        try:
            await member.add_roles(r, reason=f"Application accepted by {reviewer}")
            note = f"\nYou got the **{r.name}** role!"
        except discord.HTTPException:
            pass
    msg = (f"🎉 Your **{doc['form_name']}** application in **{guild.name}** was **accepted**!{note}" if decision == "accepted"
           else f"💌 Your **{doc['form_name']}** application in **{guild.name}** wasn't accepted this time.")
    if reason:
        msg += f"\n> {reason[:500]}"
    try:
        user = member or await state.BOT.fetch_user(int(doc["user_id"]))
        await user.send(msg)
    except discord.HTTPException:
        pass
    if doc.get("channel_id") and doc.get("message_id"):
        ch = guild.get_channel(int(doc["channel_id"]))
        try:
            m = await ch.fetch_message(int(doc["message_id"]))
            await m.edit(embed=review_embed(doc), view=review_view(doc))
        except (discord.HTTPException, AttributeError):
            pass
    return doc


class ApplyModal(discord.ui.Modal):
    def __init__(self, form: dict):
        super().__init__(title=f"Apply: {form['name']}"[:45], timeout=900)
        self.form = form
        self.inputs = []
        for q in form["questions"][:5]:
            t = discord.ui.TextInput(label=q[:45], style=discord.TextStyle.paragraph, max_length=1000, placeholder=q[:100] if len(q) > 45 else None)
            self.inputs.append((q, t))
            self.add_item(t)

    async def on_submit(self, i: discord.Interaction):
        g, f = i.guild, self.form
        doc = {"id": new_id(), "guild_id": str(g.id), "form_id": f["id"], "form_name": f["name"], "user_id": str(i.user.id),
               "user_name": f"{i.user.display_name} (@{i.user.name})", "avatar": i.user.display_avatar.replace(size=64).url,
               "answers": [{"q": q, "a": t.value} for q, t in self.inputs], "status": "pending", "at": now().isoformat()}
        ch = g.get_channel(ival(f.get("review_channel")) or 0)
        if ch:
            ping = g.get_role(ival(f.get("ping_role")) or 0)
            try:
                m = await ch.send(content=ping.mention if ping else None, embed=review_embed(doc), view=review_view(doc),
                                  allowed_mentions=discord.AllowedMentions(everyone=False, roles=True, users=False))
                doc.update(channel_id=str(ch.id), message_id=str(m.id))
            except discord.HTTPException as e:
                log.warning("application post failed: %s", e)
        await db.applications.insert_one(dict(doc))
        await i.response.send_message(f"📨 Your **{f['name']}** application was sent! Staff will review it and I'll DM you the result.", ephemeral=True)


async def can_apply(i: discord.Interaction, form: dict) -> str:
    key = {"guild_id": str(i.guild_id), "form_id": form["id"], "user_id": str(i.user.id)}
    if await db.applications.find_one({**key, "status": "pending"}, {"_id": 1}):
        return "You already have an application waiting for review. Hang tight! ⏳"
    days = state.ival(form.get("cooldown_days")) or 0
    last = await db.applications.find_one(key, {"_id": 0, "at": 1}, sort=[("at", -1)])
    if days and last and now() - datetime.fromisoformat(last["at"]) < timedelta(days=days):
        return f"You can apply for **{form['name']}** again {days} day(s) after your last try."
    return ""


async def start(i: discord.Interaction, form: dict):
    if err := await can_apply(i, form):
        return await temp_reply(i, err, 10)
    await i.response.send_modal(ApplyModal(form))


class PickForm(discord.ui.View):
    def __init__(self, forms: list):
        super().__init__(timeout=300)
        self.forms = {f["id"]: f for f in forms}
        sel = discord.ui.Select(placeholder="What are you applying for?",
                                options=[discord.SelectOption(label=f["name"][:100], value=f["id"], description=(f.get("description") or "")[:100] or None) for f in forms[:25]])
        sel.callback = self.chosen
        self.add_item(sel)

    async def chosen(self, i: discord.Interaction):
        await start(i, self.forms[i.data["values"][0]])


async def open_menu(i: discord.Interaction, name: str = ""):
    if not state.authorized(i.guild_id):
        return
    cfg = await get_config(i.guild_id, fresh=True)
    forms = open_forms(cfg)
    if not forms:
        ap = cfg.get("applications") or {}
        why = ("Applications are turned off in this server." if not ap.get("enabled") else
               "There's nothing to apply for right now. Check back later! 💌" if not ap.get("forms") else
               "No form is open right now — staff need to switch a form to Open and give it at least one question.")
        return await temp_reply(i, why, 10)
    pick = next((f for f in forms if f["name"].lower() == name.lower().strip()), None) if name else None
    if pick or len(forms) == 1:
        return await start(i, pick or forms[0])
    await i.response.send_message("📝 Pick what you'd like to apply for:", view=PickForm(forms), ephemeral=True)


class DenyModal(discord.ui.Modal, title="Deny application"):
    reason = discord.ui.TextInput(label="Reason (sent to them, optional)", style=discord.TextStyle.paragraph, required=False, max_length=500)

    def __init__(self, app_id: str):
        super().__init__()
        self.app_id = app_id

    async def on_submit(self, i: discord.Interaction):
        await review(i, self.app_id, "denied", self.reason.value or "")


async def review(i: discord.Interaction, app_id: str, decision: str, reason: str = ""):
    try:
        await decide(i.guild, app_id, decision, i.user.display_name, reason)
    except ValueError as e:
        return await temp_reply(i, str(e))
    await temp_reply(i, f"Done — application {decision}.", 6)


async def publish_apply_panel(guild: discord.Guild) -> str:
    cfg = await get_config(guild.id, fresh=True)
    ap = cfg["applications"]
    ch = guild.get_channel(ival(ap.get("panel_channel")) or 0)
    if not ch:
        raise ValueError("Pick a panel channel first")
    forms = open_forms(cfg)
    e = discord.Embed(title="📝 Applications are open!", color=0xC8A2C8,
                      description="Want to help out? Press **Apply** below and fill in a quick form.\n\n" +
                      ("\n".join(f"• **{f['name']}**" + (f" — {f['description']}" if f.get("description") else "") for f in forms) or "_Nothing open right now._"))
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Apply", emoji="📝", style=discord.ButtonStyle.primary, custom_id=OPEN_ID))
    if ap.get("panel_message_id"):
        try:
            m = await ch.fetch_message(int(ap["panel_message_id"]))
            await m.edit(embed=e, view=v)
            return "Panel updated"
        except discord.HTTPException:
            pass
    m = await ch.send(embed=e, view=v)
    await state.set_cfg(guild.id, "applications.panel_message_id", str(m.id))
    return "Panel posted"


class Applications(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(description="Apply for a staff role or team in this server")
    @app_commands.describe(form="What you're applying for")
    async def apply(self, i: discord.Interaction, form: str = ""):
        await open_menu(i, form)

    @apply.autocomplete("form")
    async def form_auto(self, i: discord.Interaction, current: str):
        forms = open_forms(await get_config(i.guild_id, fresh=True))
        return [app_commands.Choice(name=f["name"][:100], value=f["name"][:100]) for f in forms if current.lower() in f["name"].lower()][:25]

    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id", "") if i.type == discord.InteractionType.component else ""
        if not cid.startswith(PREFIX) or not i.guild:
            return
        if cid == OPEN_ID:
            return await open_menu(i)
        if not is_staff(i.user, await get_config(i.guild_id)):
            return await temp_reply(i, "Only staff can review applications.")
        kind, app_id = cid[len(PREFIX):].split(":", 1)
        if kind == "deny":
            return await i.response.send_modal(DenyModal(app_id))
        await review(i, app_id, "accepted")


async def setup(bot):
    await bot.add_cog(Applications(bot))
