import copy

import discord

from .state import db, get_config, log, new_id, now, save_config

KINDS = {discord.ChannelType.text: "text", discord.ChannelType.voice: "voice", discord.ChannelType.category: "category",
         discord.ChannelType.news: "text", discord.ChannelType.stage_voice: "stage", discord.ChannelType.forum: "forum"}
SKIP_CFG = ("rev", "guild_id", "_id")


def overwrites_of(ch) -> list:
    out = []
    for target, ow in ch.overwrites.items():
        allow, deny = ow.pair()
        if isinstance(target, discord.Role):
            out.append({"kind": "role", "name": "@everyone" if target.is_default() else target.name, "allow": allow.value, "deny": deny.value})
        else:
            out.append({"kind": "member", "id": str(target.id), "allow": allow.value, "deny": deny.value})
    return out


async def snapshot(guild: discord.Guild, by: str, trim: bool = True) -> dict:
    cfg = await get_config(guild.id)
    roles = [{"name": r.name, "color": r.colour.value, "hoist": r.hoist, "mentionable": r.mentionable,
              "permissions": r.permissions.value, "position": r.position}
             for r in guild.roles if not r.is_default() and not r.managed]
    chans = []
    for c in sorted(guild.channels, key=lambda c: (c.position, c.id)):
        kind = KINDS.get(c.type)
        if not kind:
            continue
        chans.append({"name": c.name, "kind": kind, "position": c.position, "parent": c.category.name if c.category else "",
                      "topic": getattr(c, "topic", None) or "", "nsfw": getattr(c, "nsfw", False),
                      "slowmode": getattr(c, "slowmode_delay", 0) or 0, "overwrites": overwrites_of(c)})
    doc = {"id": new_id(), "guild_id": str(guild.id), "created_at": now().isoformat(), "by": by,
           "everyone_permissions": guild.default_role.permissions.value, "roles": roles, "channels": chans,
           "config": {k: copy.deepcopy(v) for k, v in cfg.items() if k not in SKIP_CFG}, "restore_status": ""}
    await db.backups.insert_one(dict(doc))
    old = await db.backups.find({"guild_id": str(guild.id), "undo": {"$exists": False}}, {"_id": 0, "id": 1}).sort("created_at", -1).skip(10).to_list(100)
    if old and trim:
        await db.backups.delete_many({"id": {"$in": [o["id"] for o in old]}})
    return summary(doc)


def summary(doc) -> dict:
    return {"id": doc["id"], "created_at": doc["created_at"], "by": doc.get("by", ""), "roles": len(doc["roles"]),
            "channels": len(doc["channels"]), "restore_status": doc.get("restore_status", ""), "can_undo": bool(doc.get("undo"))}


async def undo_restore(guild: discord.Guild, bid: str):
    doc = await db.backups.find_one({"id": bid, "guild_id": str(guild.id)}, {"_id": 0})
    u = (doc or {}).get("undo")
    if not u:
        return
    await db.backups.update_one({"id": bid}, {"$set": {"restore_status": "undoing"}})
    for cid in u["channels"]:
        ch = guild.get_channel(int(cid))
        if ch:
            try:
                await ch.delete(reason="Undo backup restore")
            except discord.HTTPException:
                pass
    for rid in u["roles"]:
        r = guild.get_role(int(rid))
        if r:
            try:
                await r.delete(reason="Undo backup restore")
            except discord.HTTPException:
                pass
    await restore(guild, u["pre_id"], True, True, undoable=False)
    await db.backups.update_one({"id": bid}, {"$unset": {"undo": ""}, "$set": {"restore_status": f"restore undone ({now().strftime('%b %d %H:%M UTC')})"}})


def build_overwrites(guild, items) -> dict:
    out = {}
    for o in items:
        target = (guild.default_role if o.get("name") == "@everyone" else discord.utils.get(guild.roles, name=o.get("name"))) \
            if o["kind"] == "role" else guild.get_member(int(o["id"]))
        if target:
            out[target] = discord.PermissionOverwrite.from_pair(discord.Permissions(o["allow"]), discord.Permissions(o["deny"]))
    return out


async def restore(guild: discord.Guild, bid: str, structure: bool, settings: bool, undoable: bool = True):
    doc = await db.backups.find_one({"id": bid, "guild_id": str(guild.id)}, {"_id": 0})
    if not doc:
        return
    made = {"roles": 0, "channels": 0, "errors": 0}
    created_roles, created_channels = [], []
    pre = await snapshot(guild, "auto (before restore)", trim=False) if undoable else None

    async def status(text):
        await db.backups.update_one({"id": bid}, {"$set": {"restore_status": text}})

    await status("running")
    try:
        if structure:
            try:
                await guild.default_role.edit(permissions=discord.Permissions(doc["everyone_permissions"]), reason="Backup restore")
            except discord.HTTPException:
                made["errors"] += 1
            for r in sorted(doc["roles"], key=lambda r: -r["position"]):
                ex = discord.utils.get(guild.roles, name=r["name"])
                kw = dict(permissions=discord.Permissions(r["permissions"]), colour=discord.Colour(r["color"]),
                          hoist=r["hoist"], mentionable=r["mentionable"], reason="Backup restore")
                try:
                    if not ex:
                        nr = await guild.create_role(name=r["name"], **kw)
                        created_roles.append(str(nr.id))
                        made["roles"] += 1
                    elif ex.is_assignable():
                        await ex.edit(**kw)
                except discord.HTTPException:
                    made["errors"] += 1
            for c in [c for c in doc["channels"] if c["kind"] == "category"] + [c for c in doc["channels"] if c["kind"] != "category"]:
                ow = build_overwrites(guild, c["overwrites"])
                parent = discord.utils.get(guild.categories, name=c["parent"]) if c["parent"] else None
                existing = next((x for x in guild.channels if x.name == c["name"] and KINDS.get(x.type) == c["kind"]), None)
                try:
                    if existing:
                        await existing.edit(overwrites=ow, reason="Backup restore")
                    else:
                        if c["kind"] == "category":
                            nc = await guild.create_category(c["name"], overwrites=ow, reason="Backup restore")
                        elif c["kind"] in ("voice", "stage"):
                            nc = await guild.create_voice_channel(c["name"], category=parent, overwrites=ow, reason="Backup restore")
                        elif c["kind"] == "forum":
                            nc = await guild.create_forum(c["name"], category=parent, overwrites=ow, reason="Backup restore")
                        else:
                            nc = await guild.create_text_channel(c["name"], category=parent, overwrites=ow, topic=c["topic"] or None,
                                                                 nsfw=c["nsfw"], slowmode_delay=c["slowmode"], reason="Backup restore")
                        created_channels.append(str(nc.id))
                        made["channels"] += 1
                except discord.HTTPException:
                    made["errors"] += 1
        if settings:
            cur = await get_config(guild.id)
            await save_config(guild.id, {**doc["config"], "rev": cur.get("rev", 0)})
        await status(f"done: {made['roles']} roles and {made['channels']} channels recreated, {made['errors']} skipped"
                     f"{', settings restored' if settings else ''} ({now().strftime('%b %d %H:%M UTC')})")
        if pre:
            await db.backups.update_one({"id": bid}, {"$set": {"undo": {"pre_id": pre["id"], "roles": created_roles,
                                                                         "channels": created_channels, "at": now().isoformat()}}})
    except Exception as e:
        log.exception("backup restore failed")
        await status(f"failed: {e}")
