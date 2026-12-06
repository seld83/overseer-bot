import os
import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from . import state
from .birthdays import ensure_birthday_setup
from .economy import publish_board
from .state import autodetect, db, get_config, log, temp_reply


async def on_tree_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        return await temp_reply(interaction, "🚫 You don't have permission to use this command.")
    original = getattr(error, "original", error)
    log.exception("command error", exc_info=original)
    msg = "I'm missing permissions for that." if isinstance(original, discord.Forbidden) else f"Something went wrong: {original}"
    await temp_reply(interaction, msg, 10)


class GatedTree(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if getattr(interaction.client, "silent", False):
            return False
        from . import access
        await access.fresh()
        uid, gid = interaction.user.id, interaction.guild_id
        owner = state.is_bot_owner(uid)
        if access.banned("user", uid) and not owner:
            await interaction.response.send_message("🚫 You've been banned from using Overseer.", ephemeral=True)
            return False
        if access.personal(interaction):
            root = interaction.command.root_parent.name if interaction.command and interaction.command.root_parent else getattr(interaction.command, "name", "")
            if owner:
                return True
            if root in access.CACHE["off"]:
                await interaction.response.send_message(f"/{root} is turned off for personal use right now.", ephemeral=True)
                return False
            await access.ensure("user", uid, str(interaction.user))
            if access.locked("user", uid):
                await interaction.response.send_message("⏳ Your Overseer trial has ended, so personal commands are locked. Ask the bot owner for more time.", ephemeral=True)
                return False
            return True
        if access.locked("guild", gid):
            await interaction.response.send_message("⏳ This server's Overseer trial has ended, so Overseer is locked here. The server owner can ask the bot owner for more time.", ephemeral=True)
            return False
        if gid and not state.authorized(gid):
            await interaction.response.send_message(await unauthorized_text(interaction.client, interaction.guild), ephemeral=True)
            return False
        from .extras import check_command_perm
        err = await check_command_perm(interaction)
        if err:
            await interaction.response.send_message(f"🔒 {err}", ephemeral=True)
            return False
        return True


async def unauthorized_text(bot, guild) -> str:
    owner = next(iter(state.OWNER_IDS), None)
    who = await bot.fetch_user(owner) if owner else None
    contact = f"**{who.name}** (user ID `{who.id}`)" if who else "the bot owner"
    return (f"🔒 Overseer isn't authorized for **{guild.name}** (server ID `{guild.id}`) yet. "
            f"Please contact {contact} for permission to use this bot.")


async def notify_unauthorized(bot, guild):
    if await db.settings.find_one({"id": "unauth_notified", "guild_id": str(guild.id)}):
        return
    try:
        owner = guild.owner or await bot.fetch_user(guild.owner_id)
        await owner.send(f"⏳ Overseer was added to **{guild.name}**, but this server isn't approved yet, so the bot is inactive there.\n"
                         "Overseer will leave in 7 days if it stays inactive. Contact **seld83** for approval "
                         f"(send them your server ID: `{guild.id}`).")
    except discord.HTTPException:
        pass
    await db.settings.insert_one({"id": "unauth_notified", "guild_id": str(guild.id), "at": discord.utils.utcnow().isoformat()})


async def weekly_backups(bot):
    from datetime import timedelta
    from .backups import snapshot
    cutoff = (discord.utils.utcnow() - timedelta(days=7)).isoformat()
    for g in list(bot.guilds):
        if not state.authorized(g.id) or not (await get_config(g.id)).get("backups_auto", True):
            continue
        last = await db.backups.find_one({"guild_id": str(g.id)}, {"_id": 0, "created_at": 1}, sort=[("created_at", -1)])
        if not last or last["created_at"] < cutoff:
            try:
                await snapshot(g, "auto (weekly)")
            except Exception:
                log.exception("weekly backup failed for %s", g.id)


async def welcome_owner(bot, guild, origin: str = ""):
    if await db.settings.find_one({"id": "owner_welcomed", "guild_id": str(guild.id)}):
        return
    url = origin or os.environ.get("DASHBOARD_URL", "")
    e = discord.Embed(title=f"🎉 {guild.name} is approved — welcome to Overseer!", color=0xFFD1DC, description=(
        "Hi! I'm all set up in your server. Here's how to run things from the dashboard:\n\n"
        f"**1.** Open the dashboard{f' at {url}' if url else ''} and create an account (or use the login link you were sent).\n"
        "**2.** Press **Connect Discord** — because you own this server, you get full control of it automatically.\n"
        "**3.** Pick your mod-log, welcome and ticket channels in **Channels**, then turn features on or off in **Features**.\n"
        "**4.** Set up blocked words, the coin shop, birthdays and reaction roles in their tabs.\n"
        "**5.** In **Dashboard access**, choose who can help you as Admin or Mod. In **Commands**, decide who can use each command.\n"
        "**6.** Backups are saved weekly — you can restore (and undo a restore) any time in **Backups**.\n\n"
        "Members can DM me and pick your server — those messages land in your **Inbox** tab. Questions? Contact **seld83** 💖"))
    try:
        owner = guild.owner or await bot.fetch_user(guild.owner_id)
        await owner.send(embed=e)
        await db.settings.insert_one({"id": "owner_welcomed", "guild_id": str(guild.id), "at": discord.utils.utcnow().isoformat()})
    except discord.DiscordException:
        pass


async def leave_stale_unapproved(bot):
    from datetime import timedelta
    from audit import audit
    cutoff = (discord.utils.utcnow() - timedelta(days=7)).isoformat()
    if not state.ALLOW["enabled"]:
        return
    for g in list(bot.guilds):
        if state.authorized(g.id):
            continue
        doc = await db.settings.find_one({"id": "unauth_notified", "guild_id": str(g.id)}, {"_id": 0})
        if doc and not doc.get("at"):
            await db.settings.update_one({"id": "unauth_notified", "guild_id": str(g.id)}, {"$set": {"at": discord.utils.utcnow().isoformat()}})
        elif doc and doc["at"] < cutoff:
            try:
                owner = g.owner or await bot.fetch_user(g.owner_id)
                await owner.send(f"👋 Overseer left **{g.name}** because it wasn't approved within 7 days. Contact **seld83** if you'd like to use it.")
            except discord.HTTPException:
                pass
            await audit("server", "Bot left an unapproved server", {"actor_id": "", "actor_name": "Overseer bot", "actor_kind": "discord"},
                        target=f"{g.name} ({g.id})")
            await db.settings.delete_one({"id": "unauth_notified", "guild_id": str(g.id)})
            await g.leave()


class PreviewBlocked(discord.DiscordException):
    pass


STANDBY_EVENTS = {"ready", "connect", "disconnect", "resumed", "shard_ready", "shard_connect", "shard_disconnect", "shard_resumed"}


class TaffyBot(commands.Bot):
    def __init__(self, silent: bool = False, readonly: bool = False):
        self.silent, self.readonly = silent, readonly
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents, help_command=None, tree_cls=GatedTree,
                         allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True, replied_user=True),
                         activity=discord.CustomActivity(name="♡ watching over the server!"),
                         allowed_contexts=app_commands.AppCommandContext(guild=True, dm_channel=False, private_channel=False))

    def dispatch(self, event_name, /, *args, **kwargs):
        if self.silent and event_name not in STANDBY_EVENTS:
            return
        super().dispatch(event_name, *args, **kwargs)

    async def setup_hook(self):
        real_parse = self._connection.parsers["INTERACTION_CREATE"]
        self._connection.parsers["INTERACTION_CREATE"] = lambda data: None if self.silent else real_parse(data)
        if self.silent:
            if self.readonly:
                real = self.http.request

                async def guarded(route, **kw):
                    if route.method != "GET":
                        raise PreviewBlocked("Preview mode: nothing is sent to Discord from the preview. Use your live site (overseerbot.xyz) to post changes.")
                    return await real(route, **kw)
                self.http.request = guarded
            await self.load_cogs()
            from discord.ext import tasks
            for cog in self.cogs.values():
                for v in vars(cog).values():
                    if isinstance(v, tasks.Loop):
                        v.cancel()
                for name in dir(type(cog)):
                    if isinstance(getattr(cog, name, None), tasks.Loop):
                        getattr(cog, name).cancel()
            self.extra_events.clear()
            self._connection._command_tree = None
            log.info("Standby mode: connected for dashboard data only (no replies, no commands)")
            return
        await self.go_live()

    async def activate(self):
        """Standby -> active, used when this replica wins the bot lease."""
        for name in list(self.cogs):
            await self.remove_cog(name)
        self.extra_events.clear()
        self.silent = False
        self._connection._command_tree = self.tree
        await self.go_live()
        if self.is_ready():
            await self.on_ready()
        log.info("This replica is now the active Discord bot")

    def install_rate_limit(self, per=8, window=10.0):
        """Every slash command, button, menu and form goes through here: max `per` per user per `window` seconds."""
        import time
        if getattr(self, "_rate_limited", False):
            return
        self._rate_limited = True
        conn, hits = self._connection, {}
        original = conn.parsers["INTERACTION_CREATE"]

        def limited(data):
            uid = int(((data.get("member") or {}).get("user") or data.get("user") or {}).get("id", 0))
            t = time.monotonic()
            recent = [x for x in hits.get(uid, []) if t - x < window]
            if len(recent) >= per:
                hits[uid] = recent
                if data.get("type") != 4:
                    inter = discord.Interaction(data=data, state=conn)
                    self.loop.create_task(inter.response.send_message("⏳ Slow down a little — try again in a few seconds.", ephemeral=True))
                return None
            recent.append(t)
            hits[uid] = recent
            if len(hits) > 5000:
                hits.clear()
            return original(data)
        conn.parsers["INTERACTION_CREATE"] = limited

    async def go_live(self):
        self.install_rate_limit()
        await self.load_cogs()
        from .tickets import CloseView
        self.add_view(CloseView())
        from .economy import BoardView
        self.add_view(BoardView())
        self.tree.on_error = on_tree_error
        await self.sync_if_changed()
        await self.enable_user_install()
        self.loop.create_task(self.scheduler())

    async def enable_user_install(self):
        """Turns on 'add to my apps' for Overseer's Discord application, keeping the server install as it is."""
        from discord.http import Route
        try:
            app = await self.http.request(Route("GET", "/applications/@me"))
            cfg = app.get("integration_types_config") or {}
            if "1" in cfg:
                return
            cfg["1"] = {"oauth2_install_params": {"scopes": ["applications.commands"], "permissions": "0"}}
            await self.http.request(Route("PATCH", "/applications/@me"), json={"integration_types_config": cfg})
            log.info("Enabled user installs for Overseer")
        except Exception as e:
            log.warning("Couldn't enable user installs automatically: %s", e)

    async def load_cogs(self):
        from . import adult, jeopardy, secretmsg, applications, automod, verification, profiles, invites, birthdays, community, economy, extras, games, inbox, moderation, modlog, systems, personal, purge
        for mod in (moderation, automod, community, games, jeopardy, economy, birthdays, inbox, extras, systems, applications, verification, adult, secretmsg, profiles, invites, modlog, personal, purge):
            await mod.setup(self)

    async def sync_if_changed(self):
        import hashlib
        import json
        payload = json.dumps([c.to_dict(self.tree) for c in self.tree.get_commands()], sort_keys=True, default=str)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        doc = await db.settings.find_one({"id": "command_hash"}) or {}
        if doc.get("hash") != digest:
            await self.tree.sync()
            await db.settings.update_one({"id": "command_hash"}, {"$set": {"hash": digest}}, upsert=True)
            log.info("Slash commands synced")

    async def refresh_owners(self):
        info = await self.application_info()
        ids = {m.id for m in info.team.members} if info.team else {info.owner.id}
        settings = await db.settings.find_one({"id": "global"}, {"_id": 0}) or {}
        ids |= {int(x) for x in settings.get("owner_discord_ids", []) if str(x).isdigit()}
        state.OWNER_IDS.clear()
        state.OWNER_IDS.update(ids)

    async def on_ready(self):
        from .actions import load_muzzles
        await self.refresh_owners()
        await state.load_allowlist()
        if self.silent:
            return
        from public_routes import mark_online
        await mark_online()
        from . import access
        await access.load()
        await access.seed_existing(self)
        await access.enforce_bans(self)
        await load_muzzles()
        for g in self.guilds:
            if not state.authorized(g.id):
                await notify_unauthorized(self, g)
        for g in self.guilds:
            await get_config(g.id)
            await autodetect(g)
            await ensure_birthday_setup(g)
            await publish_board(g)
        log.info("Taffy bot ready as %s in %d guilds", self.user, len(self.guilds))

    async def on_app_command_completion(self, interaction: discord.Interaction, command):
        if self.silent:
            return
        from audit import audit, discord_actor
        from public_routes import bump_commands
        await bump_commands()
        opts = " ".join(f"{o['name']}={o.get('value', '')}" for o in (interaction.data or {}).get("options", []) if "value" in o)
        await audit("command", f"/{command.qualified_name}", discord_actor(interaction.user), guild_id=interaction.guild_id or "",
                    detail=opts[:300])

    async def on_guild_remove(self, guild: discord.Guild):
        if self.silent:
            return
        from audit import audit
        await audit("server", "Bot left / was removed from server", {"actor_id": "", "actor_name": "Discord", "actor_kind": "discord"},
                    target=f"{guild.name} ({guild.id})")

    async def on_guild_join(self, guild: discord.Guild):
        if self.silent:
            return
        from . import access
        await access.fresh(0)
        if access.banned("guild", guild.id) or access.banned("user", guild.owner_id):
            await access.set_ban("guild", guild.id, True, guild.name)
            log.info("Banned server %s re-added me; leaving", guild.id)
            return await guild.leave()
        await access.ensure("guild", guild.id, guild.name, guild.owner_id)
        from audit import audit, discord_actor
        adder = None
        try:
            async for e in guild.audit_logs(limit=5, action=discord.AuditLogAction.bot_add):
                if e.target and e.target.id == self.user.id:
                    adder = e.user
                    break
        except discord.HTTPException:
            pass
        await audit("server", "Added bot to server", discord_actor(adder) if adder else {"actor_id": "", "actor_name": "unknown", "actor_kind": "discord"},
                    guild_id=guild.id, target=f"{guild.name} ({guild.id})", detail=f"{guild.member_count} members")
        if not state.authorized(guild.id) and not state.ALLOW["enabled"]:
            await state.set_active([guild.id], True, {str(guild.id): guild.name})
        if not state.authorized(guild.id):
            await notify_unauthorized(self, guild)
        else:
            await welcome_owner(self, guild, os.environ["PUBLIC_APP_URL"].rstrip("/"))
        await get_config(guild.id)
        await autodetect(guild)
        await ensure_birthday_setup(guild)
        for oid in state.OWNER_IDS:
            try:
                u = await self.fetch_user(oid)
                note = "" if state.authorized(guild.id) else " ⚠️ It is NOT on your authorized list, so I'm inactive there until you add its ID."
                await u.send(f"💌 I just joined a new server: **{guild.name}** (`{guild.id}`), {guild.member_count} members.{note}")
            except discord.HTTPException:
                pass

    async def scheduler(self):
        from .community import end_due
        from .birthdays import tick as birthday_tick
        from .moderation import expire_mutes
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                await end_due(self)
                await expire_mutes(self)
                await birthday_tick(self)
                from .systems import run_schedules
                await run_schedules(self)
                if int(asyncio.get_running_loop().time()) % 600 < 15:
                    await leave_stale_unapproved(self)
                    await weekly_backups(self)
            except Exception:
                log.exception("scheduler tick failed")
            await asyncio.sleep(15)
