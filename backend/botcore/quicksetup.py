"""Quick Bot Set Up: every role and channel Overseer needs, with one-click creation and permission presets."""
import re

import discord

from .state import get_config, set_cfg

ROLE, TEXT, CAT = "role", "text", "category"
STAFF_KEYS = ("roles.admin_role", "roles.mod_role", "adult.trial_role")
ADMIN_PERMS = discord.Permissions(manage_guild=True, manage_roles=True, manage_channels=True, kick_members=True, ban_members=True,
                                  moderate_members=True, manage_messages=True, view_audit_log=True, manage_nicknames=True, mention_everyone=True)
MOD_PERMS = discord.Permissions(kick_members=True, moderate_members=True, manage_messages=True, view_audit_log=True, manage_nicknames=True)
TRIAL_PERMS = discord.Permissions(moderate_members=True, manage_messages=True)

# key = config path. Order = how roles are sorted (highest first) and channels are created.
ITEMS = [
    {"key": "roles.admin_role", "kind": ROLE, "name": "Admin", "perms": ADMIN_PERMS, "color": 0xE76F51, "hoist": True,
     "why": "Full access to Overseer's staff commands and the dashboard."},
    {"key": "roles.mod_role", "kind": ROLE, "name": "Moderator", "perms": MOD_PERMS, "color": 0x8B6FC6, "hoist": True,
     "why": "Moderation commands, tickets and warnings."},
    {"key": "adult.trial_role", "kind": ROLE, "name": "Trial Mod", "perms": TRIAL_PERMS, "color": 0xB19CD9, "hoist": True,
     "why": "Helps in tickets and ID checks with limited powers."},
    {"key": "adult.grant_role", "kind": ROLE, "name": "ID-Verified", "perms": discord.Permissions.none(), "color": 0x52B788,
     "why": "Given after a passed 18+ ID check; unlocks 18+ channels."},
    {"key": "verification.add_role", "kind": ROLE, "name": "Verified", "perms": discord.Permissions.none(), "color": 0xB8E0D2,
     "why": "Given when someone passes the verify button; earns XP."},
    {"key": "birthdays.role_id", "kind": ROLE, "name": "Birthday", "perms": discord.Permissions.none(), "color": 0xFFD166, "hoist": True,
     "why": "Worn for the day on someone's birthday."},
    {"key": "roles.muted_role", "kind": ROLE, "name": "Muted", "perms": discord.Permissions.none(), "color": 0x8A87A1,
     "why": "Can't send messages, react or speak anywhere.", "muted": True},
    {"key": "channels.ticket_category", "kind": CAT, "name": "Support Tickets", "preset": "staff", "why": "Private support tickets are opened here."},
    {"key": "adult.category", "kind": CAT, "name": "ID Tickets", "preset": "staff", "why": "Private 18+ ID check tickets are opened here."},
    {"key": "verification.panel_channel", "topic": "Press the button to verify and unlock the server.", "kind": TEXT, "name": "verify", "preset": "read_only", "why": "The verify button lives here."},
    {"key": "adult.panel_channel", "topic": "18+ ID verification — press the button to open a private ticket.", "kind": TEXT, "name": "id-verification", "preset": "read_only", "why": "The 18+ ID check button lives here."},
    {"key": "applications.panel_channel", "topic": "Want to join the team? Apply here.", "kind": TEXT, "name": "apply", "preset": "read_only", "why": "Staff application button."},
    {"key": "channels.roles_channel", "topic": "Pick your roles with the buttons below.", "kind": TEXT, "name": "roles", "preset": "read_only", "why": "Reaction role panels."},
    {"key": "channels.welcome", "topic": "Say hi to our newest members!", "kind": TEXT, "name": "welcome", "preset": "read_only", "why": "Welcome cards for new members."},
    {"key": "starboard.channel", "topic": "The best messages, as voted by ⭐ reactions.", "kind": TEXT, "name": "starboard", "preset": "read_only", "why": "Messages with enough ⭐ get reposted here."},
    {"key": "channels.levelup", "topic": "Level-up shout-outs.", "kind": TEXT, "name": "level-ups", "preset": "read_only", "why": "Level-up announcements."},
    {"key": "levels.leaderboard_channel", "topic": "Who's chatting the most? The live XP leaderboard.", "kind": TEXT, "name": "leaderboard", "preset": "read_only", "why": "The live XP leaderboard."},
    {"key": "channels.birthdays", "topic": "Happy birthday! 🎂", "kind": TEXT, "name": "birthdays", "preset": "read_only", "why": "Birthday shout-outs."},
    {"key": "channels.suggest", "topic": "Share your ideas with /suggest.", "kind": TEXT, "name": "suggestions", "preset": "public", "why": "Where /suggest posts go."},
    {"key": "channels.modlog", "topic": "Every moderation action, logged by Overseer.", "kind": TEXT, "name": "mod-log", "preset": "staff", "why": "Every moderation action is logged here."},
    {"key": "channels.warnlog", "topic": "Warnings, logged by Overseer.", "kind": TEXT, "name": "warn-log", "preset": "staff", "why": "Warnings are logged here."},
    {"key": "channels.transcripts", "topic": "Transcripts of closed tickets.", "kind": TEXT, "name": "transcripts", "preset": "admin", "why": "Closed ticket transcripts."},
]
BY_KEY = {i["key"]: i for i in ITEMS}
PRESETS = {"admin": "Admin only", "staff": "Admins & mods only", "read_only": "Everyone can read, only staff can post", "public": "Everyone can read and post"}


def get_path(cfg, path):
    a, b = path.split(".")
    return (cfg.get(a) or {}).get(b) or ""


def resolve(g: discord.Guild, item, cfg):
    raw = str(get_path(cfg, item["key"]))
    obj = (g.get_role(int(raw)) if item["kind"] == ROLE else g.get_channel(int(raw))) if raw.isdigit() else None
    return obj


def overview(g: discord.Guild, cfg) -> list[dict]:
    out = []
    for it in ITEMS:
        obj = resolve(g, it, cfg)
        out.append({"key": it["key"], "kind": it["kind"], "default_name": it["name"], "why": it["why"], "preset": it.get("preset"), "topic": it.get("topic", ""),
                    "id": str(obj.id) if obj else "", "name": obj.name if obj else "", "missing_saved": bool(get_path(cfg, it["key"])) and not obj})
    return out


def staff_roles(g, cfg):
    return [r for r in (g.get_role(int(x)) for x in (str(get_path(cfg, k)) for k in STAFF_KEYS) if x.isdigit()) if r]


def overwrites(g: discord.Guild, cfg, preset: str) -> dict:
    """Permission overwrites for a preset. Staff roles are taken from the saved Admin / Moderator / Trial Mod roles."""
    me, everyone = g.me, g.default_role
    bot = discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, attach_files=True, manage_messages=True,
                                      manage_channels=True, read_message_history=True, manage_permissions=True)
    staff = staff_roles(g, cfg)
    admin = [r for r in staff if str(r.id) == str(get_path(cfg, "roles.admin_role"))]
    allow = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
    ow = {me: bot}
    if preset in ("admin", "staff"):
        ow[everyone] = discord.PermissionOverwrite(view_channel=False)
        for r in (admin if preset == "admin" else staff):
            ow[r] = allow
    elif preset == "read_only":
        ow[everyone] = discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=True, read_message_history=True)
        for r in staff:
            ow[r] = allow
    else:
        ow[everyone] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
    return ow


async def apply_preset(g, cfg, ch, preset: str):
    ow = overwrites(g, cfg, preset)
    for target, o in ow.items():
        await ch.set_permissions(target, overwrite=o, reason="Overseer quick set up")


async def mute_everywhere(g: discord.Guild, role: discord.Role):
    deny = discord.PermissionOverwrite(send_messages=False, add_reactions=False, speak=False, send_messages_in_threads=False, create_public_threads=False)
    for c in g.categories + [c for c in g.channels if not isinstance(c, discord.CategoryChannel) and c.category is None]:
        try:
            await c.set_permissions(role, overwrite=deny, reason="Overseer quick set up: Muted role")
        except discord.HTTPException:
            pass


async def sort_roles(g: discord.Guild, cfg, extra: list | None = None):
    """Puts Overseer's roles directly under the bot's own role, in ITEMS order (staff first, Muted last), extras just above Muted."""
    ours = [r for r in (resolve(g, it, cfg) for it in ITEMS if it["kind"] == ROLE) if r and not r.managed and r < g.me.top_role]
    if extra and ours:
        ours = ours[:-1] + list(extra) + ours[-1:]
    if not ours:
        return
    top = g.me.top_role.position - 1
    await g.edit_role_positions({r: max(1, top - n) for n, r in enumerate(ours)}, reason="Overseer quick set up: sort roles")


async def create_item(g: discord.Guild, key: str, name: str | None = None, parents: dict | None = None, opts: dict | None = None):
    it = BY_KEY[key]
    cfg = await get_config(g.id, fresh=True)
    name = (name or it["name"]).strip()[:90] or it["name"]
    if it["kind"] == ROLE:
        obj = await g.create_role(name=name, permissions=it["perms"], colour=discord.Colour(it["color"]), hoist=it.get("hoist", False),
                                  mentionable=False, reason="Overseer quick set up")
        if it.get("muted"):
            await mute_everywhere(g, obj)
    elif it["kind"] == CAT:
        obj = await g.create_category(name, overwrites=overwrites(g, cfg, it["preset"]), reason="Overseer quick set up")
    else:
        o = opts or {}
        preset = o.get("preset") if o.get("preset") in PRESETS else it["preset"]
        parent = (parents or {}).get("staff" if preset in ("staff", "admin") else "public")
        ow = overwrites(g, cfg, preset)
        for r in o.get("roles") or []:
            ow[r] = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=preset == "public" or None)
        obj = await g.create_text_channel(name.replace(" ", "-").lower(), category=parent, overwrites=ow, topic=(o.get("topic", it.get("topic", "")) or "")[:1024],
                                          reason="Overseer quick set up")
    await set_cfg(g.id, key, str(obj.id))
    return obj


async def run_all(g: discord.Guild, names: dict, channels: dict | None = None, extra_roles: list | None = None) -> dict:
    """Creates everything that's missing (roles first so channel permissions can use them), plus any extra roles, then sorts roles.
    channels: {key: {"topic", "preset", "roles": [role id or "new:<extra role name>"]}}; extra_roles: [{"name", "color", "hoist", "members"}]."""
    cfg = await get_config(g.id, fresh=True)
    made, kept, extras = [], [], {}
    for it in [i for i in ITEMS if i["kind"] == ROLE]:
        if resolve(g, it, cfg):
            kept.append(it["key"])
            continue
        made.append((await create_item(g, it["key"], names.get(it["key"]))).name)
    for x in extra_roles or []:
        nm = (x.get("name") or "").strip()[:90]
        if not nm or nm.lower() in extras:
            continue
        col = int(x["color"][1:], 16) if re.fullmatch(r"#[0-9a-fA-F]{6}", x.get("color") or "") else 0
        r = await g.create_role(name=nm, colour=discord.Colour(col), hoist=bool(x.get("hoist")), mentionable=False, reason="Overseer quick set up")
        extras[nm.lower()] = r
        made.append(r.name)
        for uid in x.get("members") or []:
            m = g.get_member(int(uid)) if str(uid).isdigit() else None
            if m:
                await m.add_roles(r, reason="Overseer quick set up")
    cfg = await get_config(g.id, fresh=True)
    await sort_roles(g, cfg, list(extras.values()))
    todo = [i for i in ITEMS if i["kind"] != ROLE and not resolve(g, i, cfg)]
    chans = channels or {}

    def preset_of(i):
        p = (chans.get(i["key"]) or {}).get("preset")
        return p if p in PRESETS else i.get("preset")

    def roles_of(key):
        out = []
        for ref in (chans.get(key) or {}).get("roles") or []:
            ref = str(ref)
            r = extras.get(ref[4:].strip().lower()) if ref.startswith("new:") else g.get_role(int(ref)) if ref.isdigit() else None
            if r and r != g.default_role:
                out.append(r)
        return out
    parents = {}
    if any(i["kind"] == TEXT and preset_of(i) in ("staff", "admin") for i in todo):
        parents["staff"] = await g.create_category(names.get("_staff_category") or "Staff", overwrites=overwrites(g, cfg, "staff"), reason="Overseer quick set up")
    if any(i["kind"] == TEXT and preset_of(i) not in ("staff", "admin") for i in todo):
        parents["public"] = await g.create_category(names.get("_public_category") or "Overseer", reason="Overseer quick set up")
    for it in ITEMS:
        if it["kind"] == ROLE:
            continue
        if it in todo:
            c = chans.get(it["key"]) or {}
            opts = {"topic": c.get("topic", it.get("topic", "")), "preset": preset_of(it), "roles": roles_of(it["key"])}
            made.append((await create_item(g, it["key"], names.get(it["key"]), parents, opts)).name)
        else:
            kept.append(it["key"])
    return {"created": made, "kept": kept}
