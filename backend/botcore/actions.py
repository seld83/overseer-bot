from datetime import timedelta

import discord

from . import state
from .state import (MUZZLES, chan, db, get_config, human, ival, log, log_embed, modlog, new_id, now,
                    role, set_cfg)
from .tickets import appeal_view, close_ticket, create_ticket

SIX_MONTHS = timedelta(days=182)
RESTRICT = dict(send_messages=False, add_reactions=False, speak=False, create_public_threads=False,
                create_private_threads=False, send_messages_in_threads=False)


async def restrict_role(guild, r):
    for ch in guild.channels:
        try:
            await ch.set_permissions(r, **RESTRICT, reason="Taffy restriction role")
        except discord.HTTPException:
            pass


async def get_or_create_role(guild, key, default_name, restrict=True):
    cfg = await get_config(guild.id)
    r = role(guild, cfg, key) or discord.utils.get(guild.roles, name=default_name)
    if not r:
        r = await guild.create_role(name=default_name, reason="Taffy setup")
        if restrict:
            await restrict_role(guild, r)
    if cfg["roles"].get(key) != str(r.id):
        await set_cfg(guild.id, f"roles.{key}", str(r.id))
    return r


async def offense_summary(gid, uid):
    docs = await db.warnings.find({"guild_id": str(gid), "user_id": str(uid), "offense_word": {"$nin": [None, ""]}},
                                  {"_id": 0}).sort("created_at", 1).to_list(200)
    return ", ".join(f"{d['offense_word']} on {d['created_at'][:10]}" for d in docs) or "none"


async def active_count(gid, uid):
    since = (now() - SIX_MONTHS).isoformat()
    return await db.warnings.count_documents({"guild_id": str(gid), "user_id": str(uid), "removed": False,
                                              "counted": True, "created_at": {"$gte": since}})


async def apply_warning(guild, member, reason, offense=None, slur=False, moderator=None, channel=None, source="manual"):
    cfg = await get_config(guild.id)
    since = (now() - SIX_MONTHS).isoformat()
    base = {"guild_id": str(guild.id), "user_id": str(member.id), "removed": False, "created_at": {"$gte": since}}
    recent = await db.warnings.count_documents(base)
    active = await db.warnings.count_documents({**base, "counted": True})
    counted = recent > 0
    n = active + 1 if counted else 0
    wid = new_id()
    await db.warnings.insert_one({
        "id": wid, "guild_id": str(guild.id), "user_id": str(member.id), "user_name": str(member),
        "moderator_id": str(moderator.id) if moderator else "automod", "moderator_name": str(moderator) if moderator else "AutoMod",
        "reason": reason, "offense_word": offense or "", "slur": slur, "counted": counted, "number": n,
        "source": source, "removed": False, "created_at": now().isoformat()})
    action = ""
    exempt = member.id == guild.owner_id
    if counted and not exempt and n <= 3 and member.guild_permissions.administrator:
        action = "not timed out (Discord can't time out administrators)"
    elif counted and not exempt:
        try:
            if n == 1:
                d = timedelta(hours=1) if slur else timedelta(minutes=10)
                await member.timeout(d, reason=f"Warning 1/5: {reason}")
                action = f"timed out for {human(d)}"
            elif n in (2, 3):
                d = timedelta(hours=24) if slur else timedelta(hours=2)
                await member.timeout(d, reason=f"Warning {n}/5: {reason}")
                action = f"timed out for {human(d)}"
            elif n == 4:
                await muzzle_member(guild, member, f"Auto-muzzle at 4 warnings: {reason}", guild.me)
                action = "muzzled pending investigation"
            else:
                await guild.ban(member, reason=f"Auto-ban at 5 warnings: {reason}", delete_message_days=0)
                action = "banned"
        except discord.HTTPException as e:
            log.warning("ladder action failed: %s", e)
            action = "(action failed: missing permissions)"
    if counted:
        text = f"{member.mention} ⚠️ You have received a warning (**{n}/5**). Reason: {reason}."
        if action:
            text += f" You have been {action}."
    else:
        text = (f"{member.mention} ⚠️ This is a **formal warning**. Reason: {reason}. "
                f"Further offenses will count toward your warnings.")
    target = chan(guild, cfg, "warnlog") or channel
    if target and cfg["features"].get("warnings"):
        try:
            await target.send(text, view=appeal_view(wid), allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        except discord.HTTPException:
            pass
    total = await active_count(guild.id, member.id)
    summary = await offense_summary(guild.id, member.id)
    await modlog(guild, log_embed("⚠️ Warning issued", f"{member.mention} Warnings: {total} | Offenses: {summary}",
                                  color=0xFFD166, Reason=reason, By=str(moderator) if moderator else "AutoMod",
                                  Type="counted" if counted else "formal (not counted)", Action=action or "—"))
    return n, action


async def muzzle_member(guild, member, reason, by):
    if member.id == guild.owner_id:
        return "I can't muzzle the owner."
    if await db.muzzles.find_one({"guild_id": str(guild.id), "user_id": str(member.id), "active": True}):
        return f"{member} is already muzzled."
    cfg = await get_config(guild.id)
    mrole = await get_or_create_role(guild, "muzzle_role", "Muzzled")
    keep_ids = {ival(x) for x in cfg["roles"].get("muzzle_keep", [])}
    top = guild.me.top_role
    keep, backup = [], []
    for r in member.roles[1:]:
        if r.id == mrole.id:
            continue
        (keep if (r.managed or r.id in keep_ids or r >= top) else backup).append(r)
    keep.append(mrole)
    MUZZLES[(guild.id, member.id)] = {r.id for r in keep}
    await member.edit(roles=keep, reason=f"Muzzled: {reason}")
    ch = await create_ticket(guild, by, "investigation", subject=member, reason=reason)
    await db.muzzles.update_one({"guild_id": str(guild.id), "user_id": str(member.id)}, {"$set": {
        "active": True, "backup": [str(r.id) for r in backup], "expected": [str(r.id) for r in keep],
        "channel_id": str(ch.id), "reason": reason, "by": str(by), "created_at": now().isoformat()}}, upsert=True)
    await modlog(guild, log_embed("🤐 Member muzzled", member.mention, color=0xFF8FA3, Reason=reason, By=str(by),
                                  Backed_up_roles=", ".join(r.name for r in backup) or "none"))
    return f"🤐 {member.mention} has been muzzled. Investigation: {ch.mention}"


async def unmuzzle_member(guild, member, by):
    doc = await db.muzzles.find_one({"guild_id": str(guild.id), "user_id": str(member.id), "active": True}, {"_id": 0})
    if not doc:
        return f"{member} isn't muzzled."
    MUZZLES.pop((guild.id, member.id), None)
    cfg = await get_config(guild.id)
    ch = guild.get_channel(ival(doc.get("channel_id")))
    if ch:
        await close_ticket(ch, by, "Unmuzzled")
    mrole = role(guild, cfg, "muzzle_role")
    restored = [guild.get_role(ival(i)) for i in doc.get("backup", [])]
    restored = [r for r in restored if r and r < guild.me.top_role]
    current = [r for r in member.roles[1:] if not mrole or r.id != mrole.id]
    await member.edit(roles=list({r.id: r for r in current + restored}.values()), reason=f"Unmuzzled by {by}")
    await db.muzzles.update_one({"guild_id": str(guild.id), "user_id": str(member.id)},
                                {"$set": {"active": False, "released_at": now().isoformat(), "released_by": str(by)}})
    await modlog(guild, log_embed("🔓 Member unmuzzled", member.mention, color=0x95D5B2, By=str(by),
                                  Restored_roles=", ".join(r.name for r in restored) or "none"))
    return f"🔓 {member.mention} has been unmuzzled and their roles restored."


async def load_muzzles():
    MUZZLES.clear()
    async for d in db.muzzles.find({"active": True}, {"_id": 0}):
        MUZZLES[(int(d["guild_id"]), int(d["user_id"]))] = {int(i) for i in d.get("expected", [])}


async def lock_server(guild, by):
    lr = await get_or_create_role(guild, "lock_role", "Server Locked")
    await restrict_role(guild, lr)
    await set_cfg(guild.id, "locked", True)
    cfg = await get_config(guild.id)
    top, count = guild.me.top_role, 0
    for m in guild.members:
        if m.bot or state.is_staff(m, cfg) or m.id == guild.owner_id:
            continue
        if MUZZLES.get((guild.id, m.id)) is not None:
            continue
        keep = [r for r in m.roles[1:] if r.managed or r >= top]
        backup = [r for r in m.roles[1:] if r not in keep and r != lr]
        try:
            await db.lock_backups.update_one({"guild_id": str(guild.id), "user_id": str(m.id)},
                                             {"$set": {"roles": [str(r.id) for r in backup]}}, upsert=True)
            await m.edit(roles=keep + [lr], reason=f"Server locked by {by}")
            count += 1
        except discord.HTTPException:
            pass
    await modlog(guild, log_embed("🔒 Server locked", f"Locked {count} members (roles backed up)", color=0xFF8FA3, By=str(by)))
    return count


async def unlock_server(guild, by):
    cfg = await get_config(guild.id)
    await set_cfg(guild.id, "locked", False)
    lr = role(guild, cfg, "lock_role")
    count = 0
    async for d in db.lock_backups.find({"guild_id": str(guild.id)}, {"_id": 0}):
        m = guild.get_member(int(d["user_id"]))
        if m:
            restored = [r for r in (guild.get_role(ival(x)) for x in d.get("roles", [])) if r and r < guild.me.top_role]
            current = [r for r in m.roles[1:] if not lr or r.id != lr.id]
            try:
                await m.edit(roles=list({r.id: r for r in current + restored}.values()), reason=f"Server unlocked by {by}")
                count += 1
            except discord.HTTPException:
                pass
    await db.lock_backups.delete_many({"guild_id": str(guild.id)})
    if lr:
        for m in list(lr.members):
            try:
                await m.remove_roles(lr, reason=f"Server unlocked by {by}")
            except discord.HTTPException:
                pass
    await modlog(guild, log_embed("🔓 Server unlocked", f"Restored roles for {count} members", color=0x95D5B2, By=str(by)))
    return count
