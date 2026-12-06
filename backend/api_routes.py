import logging
import asyncio
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import discord
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel

from auth import admin_user as admin_only, guild_access, ready_user, require_guild, user_caps
from botcore import state
from botcore.cards import fetch, render_panel, render_welcome
from botcore.community import publish_panel
from botcore.state import GIF_ACTIONS, db, get_config, invalidate_words, new_id, now, save_config

log = logging.getLogger("overseer.api")
BOT_PERMISSIONS = discord.Permissions(
    view_channel=True, send_messages=True, send_messages_in_threads=True, embed_links=True, attach_files=True, read_message_history=True,
    add_reactions=True, use_external_emojis=True, manage_messages=True, manage_channels=True, manage_roles=True, manage_nicknames=True,
    change_nickname=True, kick_members=True, ban_members=True, moderate_members=True, manage_guild=True, view_audit_log=True,
    mention_everyone=True, manage_threads=True)
api = APIRouter(prefix="/api", dependencies=[Depends(ready_user)])


async def guild_edit(gid: str, user: dict = Depends(ready_user)):
    return await require_guild(gid, user, "edit")


async def guild_mod(gid: str, user: dict = Depends(ready_user)):
    return await require_guild(gid, user, "mod")


async def guild_owner(gid: str, user: dict = Depends(ready_user)):
    return await require_guild(gid, user, "owner")


def cap_dep(cap: str):
    async def dep(gid: str, user: dict = Depends(ready_user)):
        g = await require_guild(gid, user, "mod")
        if cap not in user_caps(user, g):
            raise HTTPException(status_code=403, detail="Your Discord permissions don't allow this")
        return g
    return dep


def bot_or_503():
    b = state.BOT
    if not b or not b.is_ready():
        raise HTTPException(status_code=503, detail="Bot is offline")
    return b


def guild_or_404(gid: str) -> discord.Guild:
    g = bot_or_503().get_guild(int(gid)) if gid.isdigit() else None
    if not g:
        raise HTTPException(status_code=404, detail="Server not found")
    return g


@api.get("/bot/status")
async def bot_status():
    b = state.BOT
    ready = bool(b and b.is_ready())
    return {"token_configured": bool(b), "preview_mode": state.PREVIEW_READONLY, "online": ready,
            "name": str(b.user) if ready else "", "avatar": b.user.display_avatar.url if ready else "",
            "guild_count": len(b.guilds) if ready else 0, "latency_ms": round(b.latency * 1000) if ready else None,
            "invite_url": discord.utils.oauth_url(b.user.id, permissions=BOT_PERMISSIONS,
                                                  scopes=("bot", "applications.commands")) if ready else ""}


@api.get("/guilds")
async def list_guilds(user: dict = Depends(ready_user)):
    b = state.BOT
    if not b or not b.is_ready():
        return []
    out = []
    for g in b.guilds:
        await get_config(g.id)
        access = guild_access(user, g)
        if access:
            out.append({"id": str(g.id), "name": g.name, "icon": g.icon.url if g.icon else "",
                        "member_count": g.member_count, "access": access})
    return out


@api.get("/view/guilds/{gid}")
async def view_guild(gid: str, user: dict = Depends(ready_user)):
    """Read-only setup overview: names only, no members, warnings, tickets or logs."""
    g = await require_guild(gid, user, "setup")
    cfg = await get_config(gid)
    cn = lambda i: (g.get_channel(int(i)).name if i and str(i).isdigit() and g.get_channel(int(i)) else None)  # noqa: E731
    rn = lambda i: (g.get_role(int(i)).name if i and str(i).isdigit() and g.get_role(int(i)) else None)  # noqa: E731
    am = {k: v for k, v in cfg["automod"].items() if k != "link_allowlist"}
    return {"id": gid, "name": g.name, "icon": g.icon.url if g.icon else "", "member_count": g.member_count,
            "features": cfg["features"], "locked": cfg.get("locked", False),
            "channels": {k: cn(v) for k, v in cfg["channels"].items()},
            "roles": {k: rn(v) for k, v in cfg["roles"].items() if isinstance(v, str)},
            "automod": am, "link_allowlist": cfg["automod"].get("link_allowlist", []),
            "ignored": {r: [cn(i) for i in ids if cn(i)] for r, ids in cfg["ignored"].items()},
            "adult_channels": [cn(i) for i in cfg.get("adult_channels", []) if cn(i)],
            "fun": cfg["fun"], "welcome": {k: v for k, v in cfg["welcome"].items()},
            "reaction_panels": [{"title": p["title"], "enabled": p["enabled"], "exclusive": p.get("exclusive", False),
                                 "roles": [{"name": r["name"], "emoji": r["emoji"], "color": r.get("color", "")} for r in p["roles"]]}
                                for p in cfg["reaction_panels"]],
            "blocked_word_count": await db.blocked_words.count_documents({"guild_id": gid})}


class ReasonIn(BaseModel):
    reason: str = ""


@api.post("/overseer/guilds/{gid}/remove")
async def leave_guild(gid: str, body: ReasonIn, request: Request, _: dict = Depends(admin_only)):
    g = guild_or_404(gid)
    reason = body.reason.strip()[:1500] or "No reason given."
    try:
        owner = g.owner or await g.fetch_member(g.owner_id)
        await owner.send(embed=discord.Embed(title=f"👋 Overseer left {g.name}", color=0xFF8FA3,
                                             description=f"The bot owner removed Overseer from your server.\n\n**Reason:** {reason}"))
    except discord.HTTPException:
        pass
    request.state.audit_detail = f"{g.name} — {reason}"
    await g.leave()
    return {"ok": True}


class OwnerDMIn(BaseModel):
    message: str


@api.post("/overseer/guilds/{gid}/dm-owner")
async def dm_guild_owner(gid: str, body: OwnerDMIn, request: Request, user: dict = Depends(admin_only)):
    from botcore.inbox import send_staff_dm
    g = guild_or_404(gid)
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Write a message first")
    await send_staff_dm("overseer", g.owner_id, body.message, [], user, header=f"📨 **Message from the Overseer** (bot owner) about **{g.name}**")
    request.state.audit_detail = g.name
    return {"ok": True}


@api.get("/overseer/guilds")
async def overseer_guilds(_: dict = Depends(admin_only)):
    b = bot_or_503()
    pend = {d["guild_id"]: d.get("at") for d in await db.settings.find({"id": "unauth_notified"}, {"_id": 0}).to_list(500)}
    out = []
    for g in b.guilds:
        owner = g.owner
        out.append({"id": str(g.id), "name": g.name, "icon": g.icon.url if g.icon else "", "member_count": g.member_count,
                    "owner_id": str(g.owner_id), "owner_name": f"{owner.display_name} (@{owner.name})" if owner else str(g.owner_id),
                    "approved": state.authorized(g.id), "pending_since": pend.get(str(g.id)),
                    "backups": await db.backups.count_documents({"guild_id": str(g.id)}),
                    "transcripts": await db.tickets.count_documents({"guild_id": str(g.id), "status": "closed"})})
    return sorted(out, key=lambda x: (x["approved"], x["name"].lower()))


@api.get("/guilds/{gid}/meta")
async def guild_meta(gid: str, user: dict = Depends(ready_user), _g=Depends(guild_mod)):
    g = guild_or_404(gid)
    access = guild_access(user, g)
    kind = lambda c: "category" if isinstance(c, discord.CategoryChannel) else ("voice" if isinstance(c, (discord.VoiceChannel, discord.StageChannel)) else "text")  # noqa: E731
    can_perms = access == "owner"
    caps = sorted(user_caps(user, g))
    return {"id": gid, "name": g.name, "icon": g.icon.url if g.icon else "", "member_count": g.member_count, "access": access, "caps": caps,
            "can_manage_perms": can_perms,
            "channels": [{"id": str(c.id), "name": c.name, "type": kind(c)} for c in sorted(g.channels, key=lambda c: c.position)],
            "roles": [{"id": str(r.id), "name": r.name, "color": str(r.colour) if r.colour.value else "", "assignable": r.is_assignable()}
                      for r in reversed(g.roles) if not r.is_default() and not r.managed],
            "members": sorted([{"id": str(m.id), "name": f"{m.display_name} (@{m.name})"} for m in g.members if not m.bot],
                              key=lambda m: m["name"].lower())[:2000]}


@api.get("/guilds/{gid}/stats")
async def guild_stats(gid: str, weeks: int = Query(8, ge=1, le=26), _g=Depends(guild_mod)):
    guild_or_404(gid)
    start = now() - timedelta(weeks=weeks)
    buckets = []
    for k in range(weeks):
        s = start + timedelta(weeks=k)
        buckets.append({"week": s.strftime("%b %d"), "start": s, "warnings": 0, "joins": 0, "leaves": 0, "automod": 0})

    def slot(dt):
        idx = int((dt - start).total_seconds() // (7 * 86400))
        return buckets[idx] if 0 <= idx < weeks else None

    async for w in db.warnings.find({"guild_id": gid, "created_at": {"$gte": start.isoformat()}}, {"created_at": 1}):
        b = slot(datetime.fromisoformat(w["created_at"]))
        if b:
            b["warnings"] += 1
    rules: dict = {}
    async for e in db.events.find({"guild_id": gid, "at": {"$gte": start}}, {"type": 1, "at": 1, "detail": 1}):
        at = e["at"] if e["at"].tzinfo else e["at"].replace(tzinfo=timezone.utc)
        b = slot(at)
        key = {"join": "joins", "leave": "leaves", "automod": "automod"}.get(e["type"])
        if b and key:
            b[key] += 1
        if e["type"] == "automod":
            rules[e.get("detail") or "other"] = rules.get(e.get("detail") or "other", 0) + 1
    for b in buckets:
        b.pop("start")
    totals = {k: sum(b[k] for b in buckets) for k in ("warnings", "joins", "leaves", "automod")}
    return {"weeks": buckets, "totals": totals, "automod_by_rule": rules}


@api.get("/guilds/{gid}/config")
async def get_guild_config(gid: str, _g=Depends(guild_mod)):
    guild_or_404(gid)
    return await get_config(gid)


MAX_COINS = 9_000_000_000_000_000_000


def to_int(v, default, lo=0, hi=1_000_000):
    try:
        n = int(v) if isinstance(v, int) or (isinstance(v, str) and v.strip().lstrip("-").isdigit()) else int(float(v))
        return max(lo, min(hi, n))
    except (TypeError, ValueError):
        return default


def clean_shop(body: dict, current: dict):
    shop = {**current["shop"], **(body.get("shop") or {})}
    items = []
    for it in shop.get("items") or []:
        if not isinstance(it, dict):
            continue
        kind = "role" if it.get("kind") == "role" else "custom"
        items.append({"id": str(it.get("id") or new_id()), "name": str(it.get("name") or "")[:80], "emoji": str(it.get("emoji") or "")[:16],
                      "description": str(it.get("description") or "")[:200], "kind": kind,
                      "role_id": str(it.get("role_id") or "") if kind == "role" else "",
                      "price": to_int(it.get("price"), 100, hi=MAX_COINS), "stock": to_int(it.get("stock"), -1, lo=-1, hi=MAX_COINS),
                      "enabled": bool(it.get("enabled", True))})
    body["shop"] = {**shop, "items": items}
    bd = {**current["birthdays"], **(body.get("birthdays") or {})}
    bd["hour"] = to_int(bd.get("hour"), 9, hi=23)
    bd["gift"] = to_int(bd.get("gift"), 100, hi=MAX_COINS)
    body["birthdays"] = bd


OWNER_ONLY_KEYS = ("antiraid", "schedules", "command_perms", "dashboard_perms", "backups_auto", "adult")


def clean_systems(body: dict, current: dict):
    sb = {**current["starboard"], **(body.get("starboard") or {})}
    sb["threshold"] = to_int(sb.get("threshold"), 3, lo=1, hi=1000)
    sb["emoji"] = str(sb.get("emoji") or "⭐")[:32]
    sb["channel"] = str(sb.get("channel") or "")
    body["starboard"] = sb
    body["autoresponders"] = [{"trigger": str(a.get("trigger") or "")[:100], "response": str(a.get("response") or "")[:1500],
                               "match": a.get("match") if a.get("match") in ("contains", "exact", "starts") else "contains"}
                              for a in (body.get("autoresponders") or [])[:50] if isinstance(a, dict)]
    ar = {**current["antiraid"], **(body.get("antiraid") or {})}
    ar["joins"] = to_int(ar.get("joins"), 8, lo=2, hi=500)
    ar["seconds"] = to_int(ar.get("seconds"), 15, lo=2, hi=3600)
    ar["min_account_days"] = to_int(ar.get("min_account_days"), 0, hi=3650)
    ar["action"] = "alert" if ar.get("action") == "alert" else "lock"
    body["antiraid"] = ar
    old = {s.get("id"): s for s in current.get("schedules") or []}
    body["schedules"] = [{"id": str(s.get("id") or new_id()), "channel": str(s.get("channel") or ""), "message": str(s.get("message") or "")[:1900],
                          "every_hours": to_int(s.get("every_hours"), 24, lo=1, hi=24 * 90), "enabled": bool(s.get("enabled", True)),
                          "last_sent": old.get(s.get("id"), {}).get("last_sent", "")}
                         for s in (body.get("schedules") or [])[:20] if isinstance(s, dict)]


def clean_numbers(body: dict, current: dict):
    lv = {**current["levels"], **(body.get("levels") or {})}
    for k, d in (("xp_min", 15), ("xp_max", 25), ("cooldown", 60)):
        lv[k] = to_int(lv.get(k), current["levels"].get(k, d), hi=100_000)
    lv["xp_min"], lv["xp_max"] = sorted((lv["xp_min"], lv["xp_max"]))
    mults = []
    for m in lv.get("multipliers") or []:
        try:
            mults.append({"role_id": str(m.get("role_id") or ""), "multiplier": max(0.0, min(10.0, round(float(m.get("multiplier") or 1), 2)))})
        except (TypeError, ValueError, AttributeError):
            continue
    lv["multipliers"] = mults
    generated = {}
    for level, role_id in (lv.get("generated_roles") or {}).items():
        level = to_int(level, 0, lo=1, hi=100)
        role_id = str(role_id or "")
        if level and role_id.isdigit():
            generated[str(level)] = role_id
    lv["generated_roles"] = generated
    lv["level_roles"] = bool(lv.get("level_roles", True))
    lv["xp_role"] = str(lv.get("xp_role") or "") if str(lv.get("xp_role") or "").isdigit() else ""
    lv["no_xp_channels"] = [str(c) for c in lv.get("no_xp_channels") or [] if str(c).isdigit()]
    lv["stack_rewards"], lv["dm_levelup"] = bool(lv.get("stack_rewards", True)), bool(lv.get("dm_levelup"))
    cu = {**current["custom"], **(body.get("custom") or {})}
    for k in ("join_dm_text", "goodbye_text", "bot_nick", "suggest_up", "suggest_down"):
        cu[k] = str(cu.get(k) or "")[:1500 if k.endswith("text") else 32]
    body["custom"] = cu
    names = {c.name for c in state.BOT.tree.get_commands()} if state.BOT else set()
    body["command_perms"] = {str(k): v for k, v in (body.get("command_perms") or {}).items()
                             if v in ("everyone", "mod", "admin", "owner", "off") and (not names or k in names)}
    lv["rewards"] = [{"level": to_int(r.get("level"), 1, lo=1, hi=1000), "role_id": str(r.get("role_id") or "")}
                     for r in lv.get("rewards") or [] if isinstance(r, dict)]
    ec = {**current["economy"], **(body.get("economy") or {})}
    ec["daily"] = to_int(ec.get("daily"), current["economy"].get("daily", 150), hi=MAX_COINS)
    ec["streak_bonus"] = to_int(ec.get("streak_bonus"), 10)
    ec["streak_max"] = to_int(ec.get("streak_max"), 10, hi=365)
    ec["chat_coins"] = to_int(ec.get("chat_coins"), 5, hi=MAX_COINS)
    ec["streak_bonus"] = to_int(ec.get("streak_bonus"), 10, hi=MAX_COINS)
    ec["chat_cooldown"] = to_int(ec.get("chat_cooldown"), 600, lo=10)
    ec["board_channels"] = [str(c) for c in ec.get("board_channels") or [] if str(c).isdigit()]
    clean_shop(body, current)
    clean_systems(body, current)
    tv = {**current["trivia"], **(body.get("trivia") or {})}
    tv["rewards"] = {k: to_int((tv.get("rewards") or {}).get(k), current["trivia"]["rewards"].get(k, 500), hi=MAX_COINS) for k in ("easy", "medium", "hard", "extreme", "impossible")}
    tv["cooldown_hours"] = 1
    art = {**current["art"], **(body.get("art") or {})}
    art["channels"] = [str(c) for c in art.get("channels") or [] if str(c).isdigit()]
    art["emoji"] = str(art.get("emoji") or "⭐")[:32]
    if isinstance(body.get("verification"), dict):
        vc = {**current["verification"], **body["verification"]}
        for k in ("panel_channel", "category", "remove_role", "add_role"):
            vc[k] = str(vc.get(k) or "") if str(vc.get(k) or "").isdigit() else ""
        for k, n in (("questions", 3500), ("panel_text", 2000), ("accept_message", 1500), ("deny_message", 1500)):
            vc[k] = str(vc.get(k) or "")[:n]
        vc["enabled"] = bool(vc.get("enabled"))
        body["verification"] = vc
    if isinstance(body.get("adult"), dict):
        from botcore.adult import acfg
        ac = {**acfg(current), **body["adult"]}
        for k in ("panel_channel", "category", "grant_role", "admin_role", "mod_role", "trial_role"):
            ac[k] = str(ac.get(k) or "") if str(ac.get(k) or "").isdigit() else ""
        ac["viewer_roles"] = [str(r) for r in ac.get("viewer_roles") or [] if str(r).isdigit()][:10]
        ac["panel_text"] = str(ac.get("panel_text") or "")[:3500]
        ac["gif_url"] = str(ac.get("gif_url") or "")[:500] if str(ac.get("gif_url") or "").startswith("https://") else ""
        ac["view_seconds"] = to_int(ac.get("view_seconds"), 120, 30, 300)
        ac["enabled"] = bool(ac.get("enabled"))
        ac["panel_message_id"] = (current.get("adult") or {}).get("panel_message_id", "")
        body["adult"] = ac
    body["levels"], body["economy"], body["trivia"], body["art"] = lv, ec, tv, art


async def apply_gif_perm(g, cfg):
    role = g.get_role(int(cfg["verification"].get("add_role") or 0)) or g.default_role
    on = bool(cfg["features"].get("gifs"))
    try:
        perms = discord.Permissions(role.permissions.value)
        perms.embed_links = on
        await role.edit(permissions=perms, reason=f"Allow GIFs turned {'on' if on else 'off'} in the dashboard")
    except discord.DiscordException as e:
        log.warning("gif permission change failed in %s: %s", g.id, e)


async def refresh_apply_panel(g):
    from botcore.applications import publish_apply_panel
    try:
        await publish_apply_panel(g)
    except (ValueError, discord.DiscordException) as e:
        log.info("apply panel refresh skipped: %s", e)


async def set_nick(g, nick: str):
    try:
        await g.me.edit(nick=nick or None)
    except discord.DiscordException:
        pass


@api.get("/guilds/{gid}/commands")
async def list_commands(gid: str, _g=Depends(guild_owner)):
    b = bot_or_503()
    return sorted([{"name": c.name, "description": c.description} for c in b.tree.get_commands()], key=lambda c: c["name"])


@api.get("/guilds/{gid}/export")
async def export_data(gid: str, request: Request, _g=Depends(guild_owner)):
    cfg = await get_config(gid)
    out = {"server": {"id": gid, "name": _g.name}, "exported_at": now().isoformat(), "settings": cfg}
    for col in ("warnings", "members", "birthdays", "purchases", "mod_notes"):
        out[col] = await db[col].find({"guild_id": gid}, {"_id": 0}).to_list(20000)
    request.state.audit_detail = "full export"
    await audit_log_export(request, gid)
    return out


async def audit_log_export(request, gid):
    from audit import account_actor, audit
    await audit("dashboard", "Exported server data", account_actor(getattr(request.state, "audit_user", None)), guild_id=gid, request=request)


@api.post("/guilds/{gid}/reset-settings")
async def reset_settings(gid: str, _g=Depends(guild_owner)):
    from botcore.backups import snapshot
    from botcore.state import default_config
    await snapshot(_g, "auto (before settings reset)")
    cur = await get_config(gid)
    keep = {k: cur[k] for k in ("dashboard_perms", "reaction_panels") if k in cur}
    await save_config(gid, {**default_config(gid), **keep, "rev": cur.get("rev", 0)})
    return await get_config(gid)


class BroadcastIn(BaseModel):
    message: str


@api.post("/overseer/broadcast")
async def broadcast_owners(body: BroadcastIn, request: Request, user: dict = Depends(admin_only)):
    from botcore.inbox import send_staff_dm
    b = bot_or_503()
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Write a message first")
    sent, owners = 0, {g.owner_id for g in b.guilds if state.authorized(g.id)}
    for oid in owners:
        try:
            await send_staff_dm("overseer", oid, body.message, [], user, header="📢 **Announcement from the Overseer** (bot owner)")
            sent += 1
        except Exception:
            pass
    request.state.audit_detail = f"sent to {sent} owner(s)"
    return {"sent": sent}


KEY_CAPS = {"automod": "messages", "ignored": "messages", "adult_channels": "messages", "starboard": "messages",
            "autoresponders": "messages", "art": "messages", "welcome": "channels", "channels": "channels", "ticket_users": "channels"}


@api.put("/guilds/{gid}/config")
async def put_guild_config(gid: str, body: dict, request: Request, user: dict = Depends(ready_user), _g=Depends(guild_mod)):
    guild_or_404(gid)
    current = await get_config(gid)
    caps = user_caps(user, _g)
    if "manage" not in caps:
        bad = [k for k in body if k not in ("guild_id", "rev") and body.get(k) != current.get(k) and KEY_CAPS.get(k) not in caps]
        if bad:
            raise HTTPException(status_code=403, detail=f"Your Discord permissions don't let you change: {', '.join(sorted(bad))}")
    if guild_access(user, _g) != "owner":
        for k in OWNER_ONLY_KEYS:
            body[k] = current.get(k)
    if body.get("rev") is None or int(body["rev"]) != int(current.get("rev") or 0):
        raise HTTPException(status_code=409, detail="These settings were changed somewhere else (another tab, person or the bot). Reload to get the latest, then redo your edit.")
    body = {**current, **{k: v for k, v in body.items() if k in current or k == "rev"}}
    if isinstance(body.get("welcome"), dict):
        from botcore.cards import BACKGROUNDS, FONTS
        w, cw = body["welcome"], current["welcome"]
        owner = guild_access(user, _g) == "owner"
        w["bg_path"] = "" if owner and not w.get("bg_path") else cw.get("bg_path", "")
        if not owner:
            w["card_style"], w["allow_custom_card"] = cw.get("card_style", {}), cw.get("allow_custom_card", False)
        st = w.get("card_style") or {}
        w["card_style"] = {k: v for k, v in {
            "bg": st.get("bg") if st.get("bg") in (*BACKGROUNDS, "custom") else None, "sparkles": bool(st.get("sparkles", True)),
            **{f: st.get(f) for f in ("title_font", "name_font", "sub_font") if st.get(f) in FONTS},
            **{n: to_int(st.get(n), 50, 12, 140) for n in ("title_size", "name_size", "sub_size") if n in st},
            "layout": st.get("layout") if st.get("layout") in ("side", "center") else None,
            "position": st.get("position") if st.get("position") in ("top", "middle", "bottom") else None,
            **{c: st.get(c) for c in ("title_color", "name_color", "sub_color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(st.get(c) or ""))}}.items() if v is not None}
        w["allow_custom_card"] = bool(w.get("allow_custom_card"))
    if isinstance(body.get("levels"), dict):
        body["levels"]["leaderboard_message_id"] = current["levels"].get("leaderboard_message_id", "")
    changed = [k for k in body if k not in ("guild_id", "rev") and body.get(k) != current.get(k)]
    old_board = (current["channels"].get("coin_shop"), current["shop"].get("board_message_id"))
    if old_board[1] and (body.get("channels") or {}).get("coin_shop") != old_board[0]:
        body.setdefault("shop", {})["board_message_id"] = ""
        asyncio.create_task(delete_message(_g, old_board[0], old_board[1]))
    request.state.audit_detail = ", ".join(changed) or "no changes"
    for p_old, p_new in zip(current["reaction_panels"], body.get("reaction_panels", [])):
        p_new.setdefault("message_id", p_old.get("message_id", ""))
    old_panels = [dict(p) for p in current["reaction_panels"]]
    clean_numbers(body, current)
    if isinstance(body.get("applications"), dict):
        forms = []
        for f in body["applications"].get("forms") or []:
            if not isinstance(f, dict):
                continue
            forms.append({"id": str(f.get("id") or new_id()), "name": str(f.get("name") or "")[:80], "description": str(f.get("description") or "")[:100],
                          "open": f.get("open") is not False, "cooldown_days": to_int(f.get("cooldown_days"), 7, hi=365),
                          **{k: str(f.get(k) or "") if str(f.get(k) or "").isdigit() else "" for k in ("review_channel", "accept_role", "ping_role")},
                          "questions": [str(q).strip()[:300] for q in f.get("questions") or [] if str(q).strip()][:5]})
        body["applications"]["forms"] = forms
    await save_config(gid, body)
    from botcore.community import refresh_panel_image
    from botcore.economy import publish_board
    new = await get_config(gid)
    if any(k in changed for k in ("shop", "economy", "features", "channels")):
        asyncio.create_task(publish_board(_g, create=False))
    if bool(new["features"].get("gifs")) != bool(current["features"].get("gifs")):
        asyncio.create_task(apply_gif_perm(_g, new))
    if "applications" in changed and new["applications"].get("panel_message_id"):
        asyncio.create_task(refresh_apply_panel(_g))
    if (body.get("custom") or {}).get("bot_nick", "") != current["custom"].get("bot_nick", ""):
        asyncio.create_task(set_nick(_g, body["custom"]["bot_nick"]))
    for idx, (o, n) in enumerate(zip(old_panels, new["reaction_panels"])):
        if n.get("message_id") and (o["title"], o["roles"], o.get("exclusive")) != (n["title"], n["roles"], n.get("exclusive")):
            asyncio.create_task(refresh_panel_image(_g, idx))
    return new


@api.post("/guilds/{gid}/panels/{idx}/publish")
async def publish(gid: str, idx: int, _g=Depends(guild_edit)):
    g = guild_or_404(gid)
    if not 0 <= idx < len((await get_config(gid))["reaction_panels"]):
        raise HTTPException(status_code=400, detail="That card doesn't exist")
    result = await publish_panel(g, idx)
    if result.startswith("No roles"):
        raise HTTPException(status_code=400, detail="Set the roles channel first (Channels & Roles tab)")
    if result == "not ready":
        raise HTTPException(status_code=400, detail="Turn this card on and add at least one role before posting it")
    if result.startswith("error: "):
        raise HTTPException(status_code=400, detail=result[7:].capitalize())
    return {"result": result, "config": await get_config(gid)}


class PanelPreview(BaseModel):
    title: str
    roles: list
    seed: int = 0
    exclusive: bool = False


@api.post("/preview/panel")
async def preview_panel(body: PanelPreview, _: dict = Depends(ready_user)):
    return Response(await render_panel(body.title, body.roles, body.seed, body.exclusive), media_type="image/png")


class WelcomePreview(BaseModel):
    title: str = "Welcome!"
    subtitle: str = ""
    name: str = "new friend"
    style: dict = {}
    guild_id: str = ""


@api.post("/preview/welcome")
async def preview_welcome(body: WelcomePreview, user: dict = Depends(ready_user)):
    avatar, bg = None, None
    b = state.BOT
    if b and b.is_ready():
        avatar = await fetch(b.user.display_avatar.replace(size=256, format="png").url)
    if body.guild_id and body.style.get("bg") == "custom":
        await require_guild(body.guild_id, user, "setup")
        bg = await state.card_bg(await get_config(body.guild_id))
    return Response(await render_welcome(avatar, body.name[:40], body.title[:60], body.subtitle[:80], 42, body.style, bg), media_type="image/png")


@api.post("/preview/card")
async def preview_card(body: WelcomePreview, user: dict = Depends(ready_user)):
    from botcore.cards import render_profile
    b = state.BOT
    avatar = await fetch(b.user.display_avatar.replace(size=256, format="png").url) if b and b.is_ready() else None
    rows = [("Level", "7"), ("Messages", "1,234"), ("Reactions", "321"), ("Coins", "500 taffies"), ("Roles", "meow (corner dweller)"), ("Joined", "Mar 03, 2025")]
    return Response(await render_profile(avatar, body.name[:40], rows, body.style), media_type="image/png")


@api.post("/guilds/{gid}/welcome-bg")
async def upload_welcome_bg(gid: str, file: UploadFile = File(...), _g=Depends(guild_owner)):
    from auth import _put
    limit = float((await state.global_settings()).get("max_upload_mb", 5)) * 1024 * 1024
    data = await file.read()
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"That image is too big (max {limit / 1048576:g} MB)")
    if (file.content_type or "") not in ("image/png", "image/jpeg", "image/webp"):
        raise HTTPException(status_code=400, detail="Use a PNG, JPG or WEBP image")
    from PIL import Image
    import io as _io
    try:
        Image.open(_io.BytesIO(data)).verify()
        w_, h_ = Image.open(_io.BytesIO(data)).size
    except Exception:
        raise HTTPException(status_code=400, detail="That file isn't a valid image")
    if w_ * h_ > 4000 * 4000:
        raise HTTPException(status_code=400, detail="That image is too large (max 4000×4000 pixels)")
    path = f"overseer/cards/{gid}/{new_id()}.{file.content_type.split('/')[1]}"
    stored = await asyncio.to_thread(_put, path, data, file.content_type)
    await state.set_cfg(gid, "welcome.bg_path", stored)
    return await get_config(gid)


@api.post("/guilds/{gid}/import-roles")
async def import_roles(gid: str, _g=Depends(guild_edit)):
    """Match each panel's roles to existing server roles by name (keeps colors from the server)."""
    g = guild_or_404(gid)
    cfg = await get_config(gid)
    matched = 0
    for p in cfg["reaction_panels"]:
        for r in p["roles"]:
            dr = discord.utils.find(lambda x: x.name.lower() == r["name"].lower(), g.roles)
            if dr:
                r["role_id"] = str(dr.id)
                if dr.colour.value:
                    r["color"] = str(dr.colour)
                matched += 1
    await save_config(gid, cfg)
    return {"matched": matched, "config": await get_config(gid)}


# Blocked words
Category = Literal["slur", "nsfw", "profanity", "custom"]
Severity = Literal["mild", "severe"]


class WordIn(BaseModel):
    words: str
    category: Category = "custom"
    severity: Severity = "mild"


class WordPatch(BaseModel):
    category: Optional[Category] = None
    severity: Optional[Severity] = None


@api.get("/guilds/{gid}/words")
async def list_words(gid: str, _g=Depends(guild_mod)):
    await get_config(gid)
    return await db.blocked_words.find({"guild_id": gid}, {"_id": 0}).sort("word", 1).to_list(5000)


@api.post("/guilds/{gid}/words")
async def add_words(gid: str, body: WordIn, _g=Depends(cap_dep("moderate"))):
    existing = {d["word"] for d in await db.blocked_words.find({"guild_id": gid}, {"word": 1}).to_list(5000)}
    new = [w.strip().lower() for w in body.words.replace("\n", ",").split(",") if w.strip()]
    docs = [{"id": new_id(), "guild_id": gid, "word": w, "category": body.category, "severity": body.severity,
             "created_at": now().isoformat()} for w in dict.fromkeys(new) if w not in existing]
    if docs:
        await db.blocked_words.insert_many([d.copy() for d in docs])
    invalidate_words(gid)
    return docs


@api.patch("/guilds/{gid}/words/{wid}")
async def patch_word(gid: str, wid: str, body: WordPatch, _g=Depends(cap_dep("moderate"))):
    upd = {k: v for k, v in body.model_dump().items() if v}
    await db.blocked_words.update_one({"guild_id": gid, "id": wid}, {"$set": upd})
    invalidate_words(gid)
    return {"ok": True}


@api.delete("/guilds/{gid}/words/{wid}")
async def delete_word(gid: str, wid: str, _g=Depends(cap_dep("moderate"))):
    await db.blocked_words.delete_one({"guild_id": gid, "id": wid})
    invalidate_words(gid)
    return {"ok": True}


# Warnings / tickets / purges
@api.get("/guilds/{gid}/leaderboard")
async def leaderboard(gid: str, board: Literal["xp", "coins"] = "xp", _g=Depends(guild_mod)):
    from botcore.games import level_from
    g = guild_or_404(gid)
    docs = await db.members.find({"guild_id": gid, board: {"$gt": 0}}, {"_id": 0}).sort(board, -1).to_list(25)
    out = []
    for d in docs:
        m = g.get_member(int(d["user_id"]))
        lvl = level_from(d.get("xp", 0))[0]
        out.append({"user_id": d["user_id"], "name": m.display_name if m else d.get("name", d["user_id"]),
                    "avatar": m.display_avatar.url if m else "", "xp": d.get("xp", 0), "level": lvl, "coins": d.get("coins", 0)})
    return out


async def level_role_status(gid: str, guild) -> dict:
    from botcore.games import level_from
    cfg = await get_config(gid)
    available = set()
    for role in guild.roles:
        match = re.fullmatch(r"Level (\d+)", role.name)
        if match and role.colour.value == 0:
            available.add(int(match.group(1)))
    created_through = 0
    while created_through + 1 in available:
        created_through += 1
    generated = cfg["levels"].get("generated_roles") or {}
    reward_pairs = {(int(r.get("level", 0)), str(r.get("role_id") or ""))
                    for r in cfg["levels"].get("rewards") or [] if isinstance(r, dict)}
    mapped = set()
    for level, role_id in generated.items():
        try:
            level_num = int(level)
            role = guild.get_role(int(role_id))
        except (TypeError, ValueError):
            continue
        if (role and role.name == f"Level {level_num}" and role.colour.value == 0
                and (level_num, str(role_id)) in reward_pairs):
            mapped.add(level_num)
    mapped_through = 0
    while mapped_through + 1 in mapped:
        mapped_through += 1
    max_level = 0
    cursor = db.members.find({"guild_id": gid, "xp": {"$gt": 0}}, {"user_id": 1, "xp": 1}).sort("xp", -1)
    async for doc in cursor:
        try:
            if guild.get_member(int(doc["user_id"])):
                max_level = level_from(int(doc.get("xp") or 0))[0]
                break
        except (KeyError, TypeError, ValueError):
            continue
    return {"max_level": max_level, "created_through": min(created_through, 100),
            "mapped_through": min(mapped_through, 100)}


@api.get("/guilds/{gid}/levels/role-status")
async def get_level_role_status(gid: str, _g=Depends(guild_mod)):
    return await level_role_status(gid, _g)


@api.post("/guilds/{gid}/levels/roles")
async def create_level_roles(gid: str, request: Request, _g=Depends(cap_dep("roles"))):
    status = await level_role_status(gid, _g)
    if status["mapped_through"] < 50:
        first, last = 1, 50
    elif status["mapped_through"] < 100:
        if status["max_level"] < 50:
            raise HTTPException(status_code=409, detail="A member must reach level 50 before creating the next 50 roles")
        first, last = 51, 100
    else:
        return {"created": 0, "status": status, "config": await get_config(gid)}

    created = 0
    batch_roles = {}
    try:
        for level in range(first, last + 1):
            name = f"Level {level}"
            role = next((r for r in _g.roles if r.name == name and r.colour.value == 0), None)
            if not role:
                role = await _g.create_role(name=name, colour=discord.Colour.default(), hoist=False, mentionable=False,
                                            reason="Create automatic level role batch")
                created += 1
            batch_roles[str(level)] = str(role.id)
    except discord.Forbidden as e:
        raise HTTPException(status_code=403, detail="The bot needs Manage Roles and a high enough role to create level roles") from e
    except discord.HTTPException as e:
        raise HTTPException(status_code=502, detail="Discord couldn't create the level roles; retry to finish the batch") from e

    cfg = await get_config(gid)
    levels = cfg["levels"]
    changed = False
    generated = {str(k): str(v) for k, v in (levels.get("generated_roles") or {}).items()}
    generated.update(batch_roles)
    generated_ids = set(generated.values())
    rewards = [r for r in levels.get("rewards") or [] if str(r.get("role_id") or "") not in generated_ids]
    rewards.extend({"level": int(level), "role_id": role_id} for level, role_id in generated.items())
    rewards.sort(key=lambda r: int(r.get("level") or 0))
    if levels.get("generated_roles") != generated or levels.get("rewards") != rewards:
        levels["generated_roles"] = generated
        levels["rewards"] = rewards
        changed = True
    if not cfg["features"].get("levels"):
        cfg["features"]["levels"] = True
        changed = True
    if not cfg["levels"].get("level_roles", True):
        cfg["levels"]["level_roles"] = True
        changed = True
    if changed:
        await state.save_config(gid, cfg)
    request.state.audit_detail = f"Created level roles {first}-{last} ({created} new)"
    return {"created": created, "status": await level_role_status(gid, _g), "config": await get_config(gid)}


class CoinsIn(BaseModel):
    user_id: str
    amount: int


@api.post("/guilds/{gid}/coins")
async def adjust_coins(gid: str, body: CoinsIn, request: Request, _g=Depends(guild_edit)):
    from botcore.economy import remove_coins_floor
    from botcore.games import add_coins, member
    g = guild_or_404(gid)
    m = g.get_member(int(body.user_id)) if body.user_id.isdigit() else None
    if not m:
        raise HTTPException(status_code=404, detail="Member not found")
    if abs(body.amount) > MAX_COINS:
        raise HTTPException(status_code=400, detail="That's more coins than the bank can hold (max 9 quintillion)")
    if body.amount >= 0:
        await add_coins(gid, m.id, body.amount)
    else:
        await remove_coins_floor(gid, m.id, -body.amount)
    await db.members.update_one({"guild_id": gid, "user_id": str(m.id)}, {"$set": {"name": m.display_name}})
    request.state.audit_detail = f"{'+' if body.amount >= 0 else ''}{body.amount} → {m.display_name}"
    return {"user_id": str(m.id), "coins": (await member(gid, m.id)).get("coins", 0)}


async def delete_message(g: discord.Guild, cid, mid):
    ch = g.get_channel(int(cid)) if str(cid or "").isdigit() else None
    try:
        if ch:
            await (await ch.fetch_message(int(mid))).delete()
    except discord.HTTPException:
        pass


async def place_below_bot(g: discord.Guild, ours: list):
    top = g.me.top_role.position
    rest = [r for r in sorted(g.roles, key=lambda r: r.position) if 0 < r.position < top and r not in ours]
    order = rest + [r for r in ours if r.position < top]
    await g.edit_role_positions({r: n + 1 for n, r in enumerate(order)}, reason="Shop colours just below the bot")


@api.post("/guilds/{gid}/shop/starter")
async def shop_starter(gid: str, _g=Depends(guild_edit)):
    from botcore.economy import STARTER
    g = guild_or_404(gid)
    cfg = await get_config(gid)
    items = list(cfg["shop"].get("items", []))
    have = {it["name"] for it in items} | {g.get_role(int(it["role_id"])).name for it in items
                                           if str(it.get("role_id", "")).isdigit() and g.get_role(int(it["role_id"]))}
    specs = [(n, e, c, 500, False) for n, e, c in STARTER] + [("VIP", "👑", 0xF7D774, 100_000, True)]
    created = []
    try:
        for name, emoji, color, price, hoist in specs:
            if name in have:
                continue
            r = discord.utils.get(g.roles, name=name)
            if not r:
                r = await g.create_role(name=name, colour=discord.Colour(color), hoist=hoist, reason="Coin shop starter items")
                created.append(r)
            items.append({"id": new_id(), "name": name, "emoji": emoji, "kind": "role", "role_id": str(r.id), "price": price,
                          "stock": -1, "enabled": True,
                          "description": "Shiny VIP status + a gold name 👑" if hoist else f"A premium pastel {name.lower()} name colour"})
        if created:
            names = [x[0] for x in specs]
            ours = sorted([r for r in g.roles if r.name in names], key=lambda r: -names.index(r.name))
            await place_below_bot(g, ours)
    except discord.HTTPException as e:
        raise HTTPException(status_code=400, detail=f"Discord refused: {e}")
    finally:
        await save_config(gid, {**cfg, "shop": {**cfg["shop"], "items": items}})
    from botcore.economy import publish_board
    await publish_board(g, create=False)
    return await get_config(gid)


@api.post("/guilds/{gid}/shop/board")
async def shop_board(gid: str, _g=Depends(guild_edit)):
    from botcore.economy import publish_board
    err = await publish_board(guild_or_404(gid))
    if err:
        raise HTTPException(status_code=400, detail=f"Discord refused: {err}")
    return await get_config(gid)


@api.get("/guilds/{gid}/purchases")
async def list_purchases(gid: str, _g=Depends(guild_mod)):
    return await db.purchases.find({"guild_id": gid}, {"_id": 0}).sort("at", -1).to_list(300)


class PurchasePatch(BaseModel):
    status: Literal["pending", "done", "refunded"]


@api.patch("/guilds/{gid}/purchases/{pid}")
async def update_purchase(gid: str, pid: str, body: PurchasePatch, request: Request, _g=Depends(cap_dep("manage"))):
    from pymongo import ReturnDocument
    from botcore.games import add_coins
    doc = await db.purchases.find_one_and_update({"guild_id": gid, "id": pid, "status": {"$ne": "refunded"}},
                                                 {"$set": {"status": body.status}}, {"_id": 0}, return_document=ReturnDocument.BEFORE)
    if not doc:
        raise HTTPException(status_code=409, detail="Purchase not found or already refunded")
    if body.status == "refunded":
        await add_coins(gid, doc["user_id"], doc["price"])
        g = state.BOT and state.BOT.get_guild(int(gid))
        m = g and g.get_member(int(doc["user_id"]))
        rid = str(doc.get("role_id") or "")
        r = g.get_role(int(rid)) if g and rid.isdigit() else None
        if m and r and r in m.roles:
            try:
                await m.remove_roles(r, reason="Shop purchase refunded")
            except discord.HTTPException:
                pass
    request.state.audit_detail = f"{doc['item']} for {doc.get('name')} → {body.status}"
    return {**doc, "status": body.status}


@api.get("/guilds/{gid}/birthdays")
async def list_birthdays(gid: str, _g=Depends(guild_mod)):
    g = guild_or_404(gid)
    out = []
    for d in await db.birthdays.find({"guild_id": gid}, {"_id": 0}).to_list(3000):
        m = g.get_member(int(d["user_id"]))
        out.append({**d, "name": m.display_name if m else d.get("name", d["user_id"]), "avatar": m.display_avatar.url if m else "",
                    "in_server": bool(m)})
    return sorted(out, key=lambda d: (int(d["month"]), int(d["day"])))


@api.delete("/guilds/{gid}/birthdays/{uid}")
async def delete_birthday(gid: str, uid: str, _g=Depends(cap_dep("manage"))):
    await db.birthdays.delete_one({"guild_id": gid, "user_id": uid})
    return {"ok": True}


@api.post("/guilds/{gid}/birthdays/setup")
async def birthday_setup(gid: str, _g=Depends(guild_edit)):
    from botcore.birthdays import ensure_birthday_setup
    err = await ensure_birthday_setup(guild_or_404(gid), force=True)
    if err:
        raise HTTPException(status_code=400, detail=f"Discord refused: {err}")
    return await get_config(gid)


GLOBAL_AUDIT = {"$or": [{"category": {"$in": ["account", "team"]}, "guild_id": ""}, {"category": "server", "action": {"$in": [
    "Added bot to server", "Bot left / was removed from server", "Removed bot from server", "Changed server allowlist",
    "Messaged a server owner", "Bot left an unapproved server"]}}]}


@api.get("/guilds/{gid}/audit")
async def guild_audit(gid: str, category: str = "", action: str = "", q: str = "", before: str = "",
                      limit: int = Query(100, le=500), _g=Depends(guild_owner)):
    return await query_audit({"guild_id": gid}, category, action, q, before, limit)


@api.get("/guilds/{gid}/audit/facets")
async def guild_audit_facets(gid: str, _g=Depends(guild_owner)):
    from audit import CATEGORIES
    return {"categories": [c for c in CATEGORIES if c not in ("account", "team")],
            "actions": sorted(await db.audit_log.distinct("action", {"guild_id": gid})), "guilds": []}


async def query_audit(base: dict, category, action, q, before, limit):
    filt: dict = dict(base)
    if category:
        filt["category"] = category
    if action:
        filt["action"] = action
    if before:
        filt["at"] = {"$lt": before}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$and"] = [{"$or": [{"actor_name": rx}, {"actor_id": q.strip()}, {"target": rx}, {"ip": q.strip()}]}]
    return await db.audit_log.find(filt, {"_id": 0}).sort("at", -1).to_list(limit)


@api.get("/audit")
async def list_audit(category: str = "", action: str = "", q: str = "", guild: str = "", before: str = "",
                     limit: int = Query(100, le=500), _: dict = Depends(admin_only)):
    return await query_audit(GLOBAL_AUDIT, category, action, q, before, limit)


@api.get("/audit/facets")
async def audit_facets(_: dict = Depends(admin_only)):
    return {"categories": ["account", "team", "server"], "actions": sorted(await db.audit_log.distinct("action", GLOBAL_AUDIT)), "guilds": []}


@api.get("/guilds/{gid}/warnings")
async def list_warnings(gid: str, q: str = "", limit: int = Query(300, le=1000), _g=Depends(guild_mod)):
    filt = {"guild_id": gid}
    if q:
        filt["$or"] = [{"user_name": {"$regex": re.escape(q), "$options": "i"}}, {"user_id": q}]
    docs = await db.warnings.find(filt, {"_id": 0}).sort("created_at", -1).to_list(limit)
    since = (now().replace(microsecond=0) - __import__("datetime").timedelta(days=182)).isoformat()
    for d in docs:
        d["status"] = "removed" if d.get("removed") else ("expired" if d.get("created_at", "") < since else
                                                          ("counted" if d.get("counted") else "formal"))
    return docs


@api.delete("/guilds/{gid}/warnings/{wid}")
async def remove_warning(gid: str, wid: str, member: dict = Depends(ready_user), _g=Depends(cap_dep("moderate"))):
    await db.warnings.update_one({"guild_id": gid, "id": wid}, {"$set": {
        "removed": True, "removed_by": member.get("username") or member.get("email") or "dashboard", "removed_at": now().isoformat()}})
    return {"ok": True}


@api.get("/guilds/{gid}/tickets")
async def list_tickets(gid: str, q: str = "", _g=Depends(guild_owner)):
    filt = {"guild_id": gid}
    if q:
        filt["$or"] = [{"opener_name": {"$regex": re.escape(q), "$options": "i"}}, {"subject_name": {"$regex": re.escape(q), "$options": "i"}},
                       {"subject_id": q}, {"opener_id": q}]
    return await db.tickets.find(filt, {"_id": 0}).sort("created_at", -1).to_list(300)


@api.get("/guilds/{gid}/purges")
async def list_purges(gid: str, user: str = "", channel: str = "", date: str = "", _g=Depends(guild_mod)):
    filt = {"guild_id": gid}
    if user:
        filt["$or"] = [{"author_name": {"$regex": re.escape(user), "$options": "i"}}, {"author_id": user}]
    if channel:
        filt["channel_name"] = {"$regex": re.escape(channel), "$options": "i"}
    if date:
        filt["created_at"] = {"$regex": f"^{re.escape(date)}"}
    docs = await db.purge_backups.find(filt, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        d["purged_at"] = d["purged_at"].isoformat() if hasattr(d.get("purged_at"), "isoformat") else d.get("purged_at")
    return docs


# GIFs + global settings
@api.get("/gifs")
async def get_gifs():
    docs = {d["action"]: d.get("urls", []) for d in await db.gifs.find({}, {"_id": 0}).to_list(50)}
    return {a: docs.get(a, []) for a in GIF_ACTIONS}


@api.put("/gifs")
async def put_gifs(body: dict[str, list[str]], _: dict = Depends(admin_only)):
    for a in GIF_ACTIONS:
        if a in body:
            urls = [u.strip() for u in body[a] if u.strip().startswith("http")]
            await db.gifs.update_one({"action": a}, {"$set": {"urls": urls}}, upsert=True)
    return await get_gifs()


class SettingsIn(BaseModel):
    owner_discord_ids: list[str] = []
    max_upload_mb: float = 5


@api.get("/settings")
async def get_settings(_: dict = Depends(admin_only)):
    doc = await db.settings.find_one({"id": "global"}, {"_id": 0}) or {}
    return {"owner_discord_ids": doc.get("owner_discord_ids", []), "detected_owner_ids": [str(x) for x in state.OWNER_IDS],
            "max_upload_mb": doc.get("max_upload_mb", 5)}


@api.put("/settings")
async def put_settings(body: SettingsIn, _: dict = Depends(admin_only)):
    ids = [x.strip() for x in body.owner_discord_ids if x.strip().isdigit()]
    await db.settings.update_one({"id": "global"}, {"$set": {"owner_discord_ids": ids, "max_upload_mb": max(0.5, min(body.max_upload_mb, 25))}}, upsert=True)
    if state.BOT and state.BOT.is_ready():
        await state.BOT.refresh_owners()
    return await get_settings()


MOD_PERMS = dict(kick_members=True, moderate_members=True, manage_messages=True, manage_nicknames=True,
                 view_audit_log=True, mute_members=True, move_members=True, manage_threads=True)


@api.post("/guilds/{gid}/sync-mod-role")
async def sync_mod_role(gid: str, _g=Depends(guild_edit)):
    cfg = await get_config(gid)
    r = _g.get_role(int(cfg["roles"]["mod_role"])) if str(cfg["roles"].get("mod_role", "")).isdigit() else None
    if not r:
        raise HTTPException(status_code=400, detail="Pick the Moderator role in Channels & Roles first")
    perms = r.permissions
    perms.update(**MOD_PERMS)
    try:
        await r.edit(permissions=perms, reason="Overseer: moderator permissions")
    except discord.HTTPException as e:
        raise HTTPException(status_code=400, detail=f"Couldn't edit the role: {e}")
    return {"role": r.name, "granted": list(MOD_PERMS)}


@api.get("/community/guilds/{gid}")
async def community(gid: str, user: dict = Depends(ready_user)):
    """Member-facing info only: member count and recent joins/leaves."""
    g = await require_guild(gid, user, "community")
    events = await db.events.find({"guild_id": gid, "type": {"$in": ["join", "leave"]}}, {"_id": 0, "type": 1, "name": 1, "at": 1}) \
        .sort("at", -1).to_list(40)
    since = now() - timedelta(days=7)
    week = {"joins": 0, "leaves": 0}
    async for e in db.events.find({"guild_id": gid, "type": {"$in": ["join", "leave"]}, "at": {"$gte": since}}, {"type": 1}):
        week["joins" if e["type"] == "join" else "leaves"] += 1
    return {"id": gid, "name": g.name, "icon": g.icon.url if g.icon else "", "member_count": g.member_count,
            "created": g.created_at.isoformat(), "boosts": g.premium_subscription_count, "week": week,
            "access": guild_access(user, g), "me": await my_info(gid, user),
            "recent": [{"type": e["type"], "name": e.get("name") or "a member", "at": e["at"].isoformat()} for e in events]}


async def my_info(gid: str, user: dict) -> dict:
    did = str(user.get("discord_id") or "")
    m = await db.members.find_one({"guild_id": gid, "user_id": did}, {"_id": 0}) or {}
    warns = await db.warnings.find({"guild_id": gid, "user_id": did, "removed": False},
                                   {"_id": 0, "reason": 1, "created_at": 1, "number": 1, "moderator_name": 1}).sort("created_at", -1).to_list(50)
    b = await db.birthdays.find_one({"guild_id": gid, "user_id": did}, {"_id": 0, "month": 1, "day": 1})
    from botcore.games import level_from
    prefs = await db.card_prefs.find_one({"guild_id": gid, "user_id": did}, {"_id": 0}) or {}
    return {"messages": int(m.get("messages", 0)) + int(m.get("messages_hist", 0)), "reactions": m.get("reactions", 0),
            "coins": m.get("coins", 0), "level": level_from(m.get("xp", 0))[0], "warnings": warns, "birthday": b,
            "card": {"hidden": prefs.get("hidden", []), "style": prefs.get("style", {})}}


@api.get("/presets")
async def list_presets(_: dict = Depends(ready_user)):
    from botcore.presets import PRESETS
    return [{"key": k, "name": p["name"], "roles": [r[0] for r in p["roles"]], "layout": p["layout"]} for k, p in PRESETS.items()]


@api.post("/guilds/{gid}/presets/{key}")
async def use_preset(gid: str, key: str, request: Request, _g=Depends(guild_owner)):
    from botcore.presets import PRESETS, apply_preset
    if key not in PRESETS:
        raise HTTPException(status_code=404, detail="Unknown preset")
    request.state.audit_detail = key
    try:
        return await apply_preset(_g, key)
    except discord.HTTPException as e:
        raise HTTPException(status_code=400, detail=f"Discord refused: {e.text or e}")


class CreateIn(BaseModel):
    kind: Literal["text", "voice", "category", "role"]
    name: str
    parent: str = ""
    color: str = ""


@api.post("/guilds/{gid}/create")
async def create_thing(gid: str, body: CreateIn, request: Request, _g=Depends(guild_owner)):
    name = body.name.strip()[:90]
    if not name:
        raise HTTPException(status_code=400, detail="Give it a name")
    request.state.audit_detail = f"{body.kind}: {name}"
    try:
        if body.kind == "role":
            col = discord.Colour(int(body.color[1:], 16)) if re.fullmatch(r"#[0-9a-fA-F]{6}", body.color) else discord.Colour.default()
            await _g.create_role(name=name, colour=col, reason="Created from the Overseer dashboard")
        elif body.kind == "category":
            await _g.create_category(name)
        else:
            cat = _g.get_channel(int(body.parent)) if body.parent.isdigit() else None
            cat = cat if isinstance(cat, discord.CategoryChannel) else None
            await (_g.create_voice_channel(name, category=cat) if body.kind == "voice" else _g.create_text_channel(name.replace(" ", "-").lower(), category=cat))
    except discord.HTTPException as e:
        raise HTTPException(status_code=400, detail=f"Discord refused: {e.text or e}")
    return {"ok": True}


@api.get("/guilds/{gid}/invites")
async def guild_invites(gid: str, _g=Depends(cap_dep("moderate"))):
    joins = await db.invite_joins.find({"guild_id": gid}, {"_id": 0}).sort("at", -1).to_list(2000)
    by: dict = {}
    for j in joins:
        k = j["inviter_id"] or j["inviter_name"]
        by.setdefault(k, {"inviter_id": j["inviter_id"], "inviter_name": j["inviter_name"], "count": 0, "members": []})
        by[k]["count"] += 1
        by[k]["members"].append({"id": j["member_id"], "name": j["member_name"], "at": j["at"], "code": j["code"]})
    return sorted(by.values(), key=lambda x: -x["count"])


@api.get("/guilds/{gid}/me")
async def guild_me(gid: str, user: dict = Depends(ready_user)):
    g = await require_guild(gid, user, "setup")
    did = str(user.get("discord_id") or "")
    cfg = await get_config(gid)
    bf = await db.settings.find_one({"id": "msg_backfill", "guild_id": gid}, {"_id": 0, "status": 1, "done": 1, "total_channels": 1}) or {}
    dms = await db.dm_messages.find({"guild_id": gid, "user_id": did}, {"_id": 0, "dir": 1, "text": 1, "at": 1, "by": 1, "files.name": 1}).sort("at", -1).to_list(50)
    logs = await db.audit_log.find({"guild_id": gid, "actor_id": {"$in": [did, user["user_id"]]}}, {"_id": 0, "action": 1, "at": 1, "target": 1, "category": 1}).sort("at", -1).to_list(50)
    return {**await my_info(gid, user), "dms": dms[::-1], "logs": logs, "allow_custom_card": bool(cfg["welcome"].get("allow_custom_card")),
            "backfill": {"status": bf.get("status", "waiting"), "done": len(bf.get("done", [])), "total": bf.get("total_channels", 0)},
            "access": guild_access(user, g)}


class CardPrefsIn(BaseModel):
    hidden: list[str] = []
    style: dict = {}


def clean_card_prefs(body: CardPrefsIn, cfg: dict):
    from botcore.cards import BACKGROUNDS, FONTS
    hidden = [h for h in body.hidden if h in ("level", "messages", "reactions", "coins", "roles", "past_roles", "joined", "birthday")]
    style = {}
    if cfg["welcome"].get("allow_custom_card"):
        st = body.style
        style = {k: v for k, v in {"bg": st.get("bg") if st.get("bg") in BACKGROUNDS else None,
                                   "name_font": st.get("name_font") if st.get("name_font") in FONTS else None,
                                   "title_font": st.get("title_font") if st.get("title_font") in FONTS else None,
                                   **{c: st.get(c) for c in ("name_color", "title_color", "sub_color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(st.get(c) or ""))},
                                   "sparkles": bool(st.get("sparkles", True))}.items() if v is not None}
    return hidden, style


def card_member(g, user):
    m = g.get_member(int(user["discord_id"])) if str(user.get("discord_id") or "").isdigit() else None
    if not m:
        raise HTTPException(status_code=400, detail="Connect the Discord account you use in this server first")
    return m


@api.post("/guilds/{gid}/me/card/preview")
async def preview_my_card(gid: str, body: CardPrefsIn, user: dict = Depends(ready_user)):
    from botcore.profiles import member_card
    g = await require_guild(gid, user, "setup")
    hidden, style = clean_card_prefs(body, await get_config(gid))
    return Response(await member_card(g, card_member(g, user), {"hidden": hidden, "style": style}), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@api.put("/guilds/{gid}/me/card")
async def set_card_prefs(gid: str, body: CardPrefsIn, user: dict = Depends(ready_user)):
    g = await require_guild(gid, user, "setup")
    card_member(g, user)
    hidden, style = clean_card_prefs(body, await get_config(gid))
    await db.card_prefs.update_one({"guild_id": gid, "user_id": str(user.get("discord_id") or "")}, {"$set": {"hidden": hidden, "style": style}}, upsert=True)
    return {"hidden": hidden, "style": style}


# DM inbox (server owner + admins; "overseer" inbox for the bot owner)
async def inbox_threads(gid: str):
    return await db.dm_threads.find({"guild_id": gid}, {"_id": 0}).sort("last_at", -1).to_list(300)


def inbox_sender_query(user: dict) -> list[dict]:
    owners = []
    if user.get("user_id"):
        owners.append({"by_id": user["user_id"]})
    if user.get("discord_id"):
        owners.append({"by_discord_id": str(user["discord_id"])})
    for key in ("username", "email"):
        if user.get(key):
            owners.append({"by": user[key]})
    return owners


async def inbox_messages(gid: str, uid: str, user: dict):
    await db.dm_threads.update_one({"guild_id": gid, "user_id": uid}, {"$set": {"unread": 0}})
    messages = await db.dm_messages.find({"guild_id": gid, "user_id": uid}, {"_id": 0}).sort("at", 1).to_list(1000)
    owners = inbox_sender_query(user)
    for message in messages:
        message["can_delete"] = message.get("dir") == "out" and any(
            message.get(k) == v for owner in owners for k, v in owner.items())
        message["can_delete_discord"] = bool(message.get("discord_message_id"))
        message.pop("by_id", None)
        message.pop("by_discord_id", None)
        message.pop("discord_message_id", None)
    return messages


async def delete_inbox_message(gid: str, uid: str, mid: str, user: dict):
    owners = inbox_sender_query(user)
    if not owners:
        raise HTTPException(status_code=403, detail="You can only delete messages you sent")
    query = {"guild_id": gid, "user_id": uid, "id": mid, "dir": "out", "$or": owners}
    message = await db.dm_messages.find_one(query, {"_id": 0})
    if not message:
        raise HTTPException(status_code=404, detail="Message not found or you can't delete it")

    discord_message_id = message.get("discord_message_id")
    if discord_message_id:
        bot = bot_or_503()
        try:
            recipient = bot.get_user(int(uid)) or await bot.fetch_user(int(uid))
            channel = recipient.dm_channel or await recipient.create_dm()
            sent = await channel.fetch_message(int(discord_message_id))
            await sent.delete()
        except discord.NotFound:
            pass
        except discord.HTTPException:
            raise HTTPException(status_code=502, detail="Discord couldn't delete that DM")

    await db.dm_messages.delete_one(query)
    latest = await db.dm_messages.find({"guild_id": gid, "user_id": uid}, {"_id": 0}).sort("at", -1).limit(1).to_list(1)
    thread_query = {"guild_id": gid, "user_id": uid}
    if latest:
        last = latest[0]
        preview = last.get("text", "")[:120] or (f"📎 {last['files'][0]['name']}" if last.get("files") else "")
        await db.dm_threads.update_one(thread_query, {"$set": {"last_at": last["at"], "last_text": preview,
                                                                "last_dir": last["dir"]}})
    else:
        await db.dm_threads.delete_one(thread_query)
    return {"ok": True}


async def inbox_send(gid: str, uid: str, text: str, files: list, user: dict):
    from botcore.inbox import MAX_FILE, send_staff_dm
    payload = []
    for f in files[:5]:
        data = await f.read()
        if len(data) > MAX_FILE:
            raise HTTPException(status_code=400, detail=f"{f.filename} is bigger than 10 MB")
        payload.append((f.filename or "file", data, f.content_type or "application/octet-stream"))
    if not text.strip() and not payload:
        raise HTTPException(status_code=400, detail="Write a message or attach a file")
    try:
        await send_staff_dm(gid, uid, text.strip(), payload, user)
    except (discord.HTTPException, ValueError):
        raise HTTPException(status_code=400, detail="Discord wouldn't deliver it (they may have DMs from server members turned off)")
    return {"ok": True}


async def inbox_file(gid: str, mid: str, idx: int):
    from auth import _get
    m = await db.dm_messages.find_one({"guild_id": gid, "id": mid}, {"_id": 0})
    if not m or idx >= len(m.get("files", [])):
        raise HTTPException(status_code=404, detail="File not found")
    f = m["files"][idx]
    data, _ = await asyncio.to_thread(_get, f["path"])
    safe = f["type"] if f["type"] in SAFE_INLINE else "application/octet-stream"
    name = re.sub(r'[^\w.\- ]', "_", f["name"])[:120] or "file"
    return Response(content=data, media_type=safe, headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff"})


SAFE_INLINE = {"image/png", "image/jpeg", "image/gif", "image/webp", "audio/mpeg", "audio/ogg", "audio/wav", "video/mp4", "video/webm"}


@api.get("/guilds/{gid}/inbox")
async def guild_inbox(gid: str, _g=Depends(guild_edit)):
    return await inbox_threads(gid)


@api.get("/guilds/{gid}/inbox/{uid}")
async def guild_inbox_thread(gid: str, uid: str, user: dict = Depends(ready_user), _g=Depends(guild_edit)):
    return await inbox_messages(gid, uid, user)


@api.post("/guilds/{gid}/inbox/{uid}")
async def send_inbox(gid: str, uid: str, request: Request, text: str = Form(""), files: list[UploadFile] = File(default=[]),
                     user: dict = Depends(ready_user), _g=Depends(guild_edit)):
    if not (uid.isdigit() and _g.get_member(int(uid))):
        raise HTTPException(status_code=404, detail="That person isn't in this server")
    request.state.audit_detail = text[:200]
    return await inbox_send(gid, uid, text, files, user)


@api.delete("/guilds/{gid}/inbox/{uid}/{mid}")
async def delete_guild_inbox_message(gid: str, uid: str, mid: str, request: Request,
                                     user: dict = Depends(ready_user), _g=Depends(guild_edit)):
    request.state.audit_detail = f"Deleted inbox message {mid}"
    return await delete_inbox_message(gid, uid, mid, user)


@api.get("/guilds/{gid}/inbox-file/{mid}/{idx}")
async def guild_inbox_file(gid: str, mid: str, idx: int, _g=Depends(guild_edit)):
    return await inbox_file(gid, mid, idx)


@api.get("/overseer/inbox")
async def overseer_inbox(_: dict = Depends(admin_only)):
    return await inbox_threads("overseer")


@api.get("/overseer/inbox/{uid}")
async def overseer_inbox_thread(uid: str, user: dict = Depends(admin_only)):
    return await inbox_messages("overseer", uid, user)


@api.post("/overseer/inbox/{uid}")
async def overseer_inbox_send(uid: str, text: str = Form(""), files: list[UploadFile] = File(default=[]), user: dict = Depends(admin_only)):
    if not await db.dm_threads.find_one({"guild_id": "overseer", "user_id": uid}):
        raise HTTPException(status_code=404, detail="You can only reply to server owners who have messaged you")
    return await inbox_send("overseer", uid, text, files, user)


@api.delete("/overseer/inbox/{uid}/{mid}")
async def delete_overseer_inbox_message(uid: str, mid: str, request: Request, user: dict = Depends(admin_only)):
    request.state.audit_detail = f"Deleted inbox message {mid}"
    return await delete_inbox_message("overseer", uid, mid, user)


@api.get("/overseer/inbox-file/{mid}/{idx}")
async def overseer_inbox_file(mid: str, idx: int, _: dict = Depends(admin_only)):
    return await inbox_file("overseer", mid, idx)


@api.get("/inbox/unread")
async def unread_counts(user: dict = Depends(ready_user)):
    b = state.BOT
    out = {}
    if user["role"] == "owner":
        out["overseer"] = sum(t.get("unread", 0) for t in await inbox_threads("overseer"))
    if b and b.is_ready():
        for g in b.guilds:
            if guild_access(user, g) in ("edit", "owner"):
                n = sum(t.get("unread", 0) for t in await db.dm_threads.find({"guild_id": str(g.id), "unread": {"$gt": 0}}, {"unread": 1}).to_list(300))
                if n:
                    out[str(g.id)] = n
    return out


# Backups + transcripts (server owner only)
@api.get("/guilds/{gid}/backups")
async def list_backups(gid: str, _g=Depends(guild_owner)):
    from botcore.backups import summary
    return [summary(d) for d in await db.backups.find({"guild_id": gid}, {"_id": 0}).sort("created_at", -1).to_list(20)]


@api.post("/guilds/{gid}/backups")
async def create_backup(gid: str, user: dict = Depends(ready_user), _g=Depends(guild_owner)):
    from botcore.backups import snapshot
    return await snapshot(_g, user.get("username") or user.get("email") or "owner")


class RestoreIn(BaseModel):
    structure: bool = True
    settings: bool = True


@api.post("/guilds/{gid}/backups/{bid}/restore")
async def restore_backup(gid: str, bid: str, body: RestoreIn, request: Request, _g=Depends(guild_owner)):
    from botcore.backups import restore
    if not await db.backups.find_one({"id": bid, "guild_id": gid}):
        raise HTTPException(status_code=404, detail="Backup not found")
    request.state.audit_detail = f"structure={body.structure}, settings={body.settings}"
    asyncio.create_task(restore(_g, bid, body.structure, body.settings))
    return {"ok": True, "status": "running"}


@api.post("/guilds/{gid}/backups/{bid}/undo")
async def undo_restore(gid: str, bid: str, _g=Depends(guild_owner)):
    from botcore.backups import undo_restore as undo
    doc = await db.backups.find_one({"id": bid, "guild_id": gid}, {"_id": 0, "undo": 1})
    if not doc or not doc.get("undo"):
        raise HTTPException(status_code=404, detail="Nothing to undo for this backup")
    asyncio.create_task(undo(_g, bid))
    return {"ok": True, "status": "undoing"}


@api.delete("/guilds/{gid}/backups/{bid}")
async def delete_backup(gid: str, bid: str, _g=Depends(guild_owner)):
    await db.backups.delete_one({"id": bid, "guild_id": gid})
    return {"ok": True}


def perms_guard(user, g):
    if str(user.get("discord_id")) != str(g.owner_id):
        raise HTTPException(status_code=403, detail="Only the server owner can change dashboard permissions")


@api.get("/guilds/{gid}/member-perms")
async def member_perms(gid: str, q: str = "", user: dict = Depends(ready_user)):
    g = await require_guild(gid, user, "community")
    perms_guard(user, g)
    cfg = await get_config(gid)
    overrides = cfg.get("dashboard_perms") or {}
    linked = {d["discord_id"]: d for d in await db.users.find({"discord_id": {"$ne": None}}, {"_id": 0, "discord_id": 1, "username": 1, "email": 1}).to_list(5000)}
    out = []
    for m in g.members:
        if m.bot or (q and q.lower() not in f"{m.display_name} {m.name} {m.id}".lower()):
            continue
        acc = linked.get(str(m.id))
        out.append({"id": str(m.id), "name": m.display_name, "username": m.name, "avatar": m.display_avatar.replace(size=64).url,
                    "auto": "viewer", "override": overrides.get(str(m.id), "auto"),
                    "is_owner": m.id == g.owner_id, "dashboard_account": (acc.get("username") or acc.get("email")) if acc else None})
    out.sort(key=lambda x: (x["dashboard_account"] is None, x["name"].lower()))
    return out


class PermIn(BaseModel):
    perm: Literal["auto", "admin", "mod", "viewer"]


@api.put("/guilds/{gid}/member-perms/{member_id}")
async def set_member_perm(gid: str, member_id: str, body: PermIn, user: dict = Depends(ready_user)):
    g = await require_guild(gid, user, "community")
    perms_guard(user, g)
    if not member_id.isdigit() or not g.get_member(int(member_id)):
        raise HTTPException(status_code=404, detail="Member not found")
    cfg = await get_config(gid)
    perms = dict(cfg.get("dashboard_perms") or {})
    if body.perm == "auto":
        perms.pop(member_id, None)
    else:
        perms[member_id] = body.perm
    await state.set_cfg(gid, "dashboard_perms", perms)
    return {"id": member_id, "perm": body.perm}


class AllowIn(BaseModel):
    enabled: bool
    servers: list[dict]


@api.get("/allowlist")
async def get_allowlist(_: dict = Depends(admin_only)):
    doc = await state.load_allowlist()
    b = state.BOT
    joined = [{"id": str(g.id), "name": g.name, "authorized": state.authorized(g.id)} for g in b.guilds] if b and b.is_ready() else []
    return {"enabled": doc.get("enabled", True), "servers": doc.get("servers", []), "joined": joined}


@api.put("/allowlist")
async def put_allowlist(body: AllowIn, request: Request, _: dict = Depends(admin_only)):
    from botcore.bot import welcome_owner
    servers = [{"id": str(s.get("id", "")).strip(), "note": str(s.get("note", ""))[:80]} for s in body.servers
               if str(s.get("id", "")).strip().isdigit()]
    before = {s["id"] for s in ((await db.settings.find_one({"id": "allowlist"}, {"_id": 0})) or {}).get("servers", [])}
    b = state.BOT
    for s_ in servers:
        g = b and s_["id"] not in before and b.get_guild(int(s_["id"]))
        if g:
            asyncio.create_task(welcome_owner(b, g, os.environ["PUBLIC_APP_URL"].rstrip("/")))
    await db.settings.update_one({"id": "allowlist"}, {"$set": {"enabled": body.enabled, "servers": servers}}, upsert=True)
    await db.settings.delete_many({"id": "unauth_notified", "guild_id": {"$in": [s["id"] for s in servers]}})
    return await get_allowlist(_)


class BulkIn(BaseModel):
    action: Literal["activate", "deactivate", "apply_all"]
    ids: list[str] = []


@api.post("/allowlist/bulk")
async def allowlist_bulk(body: BulkIn, request: Request, _: dict = Depends(admin_only)):
    from botcore.bot import welcome_owner
    b = bot_or_503()
    names = {str(g.id): g.name for g in b.guilds}
    if body.action == "apply_all":
        need = state.ALLOW["enabled"]
        ids = [str(g.id) for g in b.guilds if not (need and g.owner_id in state.OWNER_IDS)]
        active = not need
    else:
        ids, active = body.ids, body.action == "activate"
    added = await state.set_active(ids, active, names)
    for gid in added:
        if (g := b.get_guild(int(gid))):
            asyncio.create_task(welcome_owner(b, g, os.environ["PUBLIC_APP_URL"].rstrip("/")))
    request.state.audit_detail = f"{body.action}: {len(ids)} server(s)"
    return await get_allowlist(_)


@api.post("/guilds/{gid}/verification-panel")
async def verify_panel(gid: str, _g=Depends(guild_edit)):
    from botcore.verification import publish_verify_panel
    try:
        return {"result": await publish_verify_panel(_g), "config": await get_config(gid)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@api.post("/guilds/{gid}/adult-panel")
async def adult_panel(gid: str, _g=Depends(guild_owner)):
    from botcore.adult import publish_adult_panel
    try:
        return {"result": await publish_adult_panel(_g), "config": await get_config(gid)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except discord.HTTPException as e:
        raise HTTPException(status_code=400, detail=f"Discord refused: {e.text or e.status}")


@api.get("/guilds/{gid}/applications")
async def list_applications(gid: str, status: str = "", _g=Depends(guild_edit)):
    q = {"guild_id": gid, **({"status": status} if status in ("pending", "accepted", "denied") else {})}
    return await db.applications.find(q, {"_id": 0}).sort("at", -1).to_list(300)


class DecideIn(BaseModel):
    decision: Literal["accepted", "denied"]
    reason: str = ""


@api.post("/guilds/{gid}/applications/{aid}/decide")
async def decide_application(gid: str, aid: str, body: DecideIn, request: Request, user: dict = Depends(ready_user), _g=Depends(guild_edit)):
    from botcore.applications import decide
    request.state.audit_detail = f"{body.decision} {aid}"
    try:
        return await decide(_g, aid, body.decision, user.get("username") or "dashboard", body.reason)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@api.post("/guilds/{gid}/applications-panel")
async def apply_panel(gid: str, _g=Depends(guild_edit)):
    from botcore.applications import publish_apply_panel
    try:
        return {"result": await publish_apply_panel(_g), "config": await get_config(gid)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
