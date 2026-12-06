import time
from typing import Literal

import discord
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import admin_user as owner_only, ready_user
from botcore import access, state
from botcore.state import db
from botcore.timeparse import ZONES

router = APIRouter(prefix="/api", dependencies=[Depends(ready_user)])
PERSONAL_CMDS = ["upload", "trivia", "jeopardy", "remind", "capsule", "duel", "time", "settime", "todo", "palette", "purge", "8ball", "coinflip", "roll", "wyr"]
Kind = Literal["user", "guild"]


def bot_user_id():
    b = state.BOT
    return b.user.id if b and b.is_ready() else None


@router.get("/personal/info")
async def personal_info(user: dict = Depends(ready_user)):
    await access.fresh(0)
    bid = bot_user_id()
    tz = (await db.user_prefs.find_one({"user_id": str(user.get("discord_id") or "-")}, {"_id": 0, "tz": 1}) or {}).get("tz", "")
    return {"install_url": f"https://discord.com/oauth2/authorize?client_id={bid}&integration_type=1&scope=applications.commands" if bid else "",
            "commands": [{"name": c, "on": c not in access.CACHE["off"]} for c in PERSONAL_CMDS],
            "discord_linked": bool(user.get("discord_id")), "tz": tz}


class CmdsIn(BaseModel):
    off: list[str]


@router.put("/personal/commands")
async def set_personal_cmds(body: CmdsIn, _: dict = Depends(owner_only)):
    off = sorted({c for c in body.off if c in PERSONAL_CMDS})
    await db.settings.update_one({"id": "personal_cmds"}, {"$set": {"id": "personal_cmds", "off": off}}, upsert=True)
    await access.load()
    return {"off": off}


class TzIn(BaseModel):
    tz: str


@router.put("/personal/timezone")
async def set_tz(body: TzIn, user: dict = Depends(ready_user)):
    if body.tz not in ZONES:
        raise HTTPException(status_code=400, detail="Unknown time zone")
    if not user.get("discord_id"):
        return {"ok": False}
    did = str(user["discord_id"])
    await db.user_prefs.update_one({"user_id": did}, {"$set": {"user_id": did, "tz": body.tz}}, upsert=True)
    return {"ok": True}


def mine(user):
    if not user.get("discord_id"):
        raise HTTPException(status_code=400, detail="Connect Discord on My account first")
    return str(user["discord_id"])


@router.get("/personal/mine")
async def my_items(user: dict = Depends(ready_user)):
    did = mine(user)
    rem = await db.reminders.find({"user_id": did}, {"_id": 0}).sort("due", 1).to_list(200)
    todos = await db.todos.find({"user_id": did}, {"_id": 0}).sort("created", 1).to_list(200)
    return {"reminders": rem, "todos": todos}


@router.delete("/personal/reminders/{rid}")
async def cancel_reminder(rid: str, user: dict = Depends(ready_user)):
    r = await db.reminders.update_one({"id": rid, "user_id": mine(user), "sent": False}, {"$set": {"sent": True, "cancelled": True}})
    if not r.modified_count:
        raise HTTPException(status_code=404, detail="Not found or already sent")
    return {"ok": True}


class TodoIn(BaseModel):
    done: bool


@router.patch("/personal/todos/{tid}")
async def tick_todo(tid: str, body: TodoIn, user: dict = Depends(ready_user)):
    r = await db.todos.update_one({"id": tid, "user_id": mine(user)}, {"$set": {"done": body.done}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


@router.delete("/personal/todos/{tid}")
async def remove_todo(tid: str, user: dict = Depends(ready_user)):
    r = await db.todos.delete_one({"id": tid, "user_id": mine(user)})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


def label(kind, oid, saved=""):
    b = state.BOT
    if b and b.is_ready():
        obj = b.get_guild(int(oid)) if kind == "guild" else b.get_user(int(oid))
        if obj:
            return obj.name
    return saved or oid


@router.get("/overseer/trials")
async def list_trials(_: dict = Depends(owner_only)):
    await access.load()
    t = time.time()
    rows = [{**d, "name": label(d["kind"], d["id"], d.get("name", "")), "left": max(0, int((d.get("ends") or 0) - t)) if d.get("status") == "trial" else None,
             "locked": d.get("status") == "trial" and (d.get("ends") or 0) <= t, "requested": pending(d)}
            for d in access.CACHE["recs"].values() if d.get("banned") or d.get("status") == "trial"]
    rows.sort(key=lambda r: (not r["banned"], r["left"] is None, r["left"] or 0))
    return {"enabled": access.CACHE["enabled"], "length_seconds": access.CACHE["length"], "records": rows}


class TrialSettingsIn(BaseModel):
    enabled: bool
    length_seconds: int = Field(ge=0, le=100 * 31536000)


@router.put("/overseer/trials/settings")
async def trial_settings(body: TrialSettingsIn, _: dict = Depends(owner_only)):
    if body.enabled and body.length_seconds <= 0:
        raise HTTPException(status_code=400, detail="Set how long a trial lasts first")
    await db.settings.update_one({"id": "trials"}, {"$set": {"id": "trials", "enabled": body.enabled, "length_seconds": body.length_seconds}}, upsert=True)
    await access.load()
    return {"ok": True}


class TimeIn(BaseModel):
    seconds: int = Field(ge=-100 * 31536000, le=100 * 31536000)


def check_id(oid: str):
    if not oid.isdigit() or not 15 <= len(oid) <= 21:
        raise HTTPException(status_code=400, detail="That's not a Discord ID")


def pending(r) -> bool:
    return bool(r and r.get("status") == "trial" and r.get("ext_requested_for") and r.get("ext_requested_for") == r.get("ends"))


async def tell_granted(r, seconds: int):
    """DMs whoever asked for more time once the owner adds it."""
    b = state.BOT
    uid = r["id"] if r["kind"] == "user" else r.get("owner_id")
    if not (b and b.is_ready() and uid) or state.PREVIEW_READONLY:
        return
    what = "your personal Overseer trial" if r["kind"] == "user" else f"Overseer's trial in **{r.get('name') or 'your server'}**"
    try:
        u = b.get_user(int(uid)) or await b.fetch_user(int(uid))
        await u.send(f"🎉 Good news! The bot owner added more time to {what}. It now ends <t:{int(r['ends'])}:R> (<t:{int(r['ends'])}:f>).")
    except discord.HTTPException:
        pass


@router.post("/overseer/trials/{kind}/{oid}/time")
async def trial_time(kind: Kind, oid: str, body: TimeIn, _: dict = Depends(owner_only)):
    check_id(oid)
    await access.fresh(0)
    asked = pending(access.rec(kind, oid))
    doc = await access.grant(kind, oid, body.seconds)
    if asked and body.seconds > 0:
        await tell_granted(doc, body.seconds)
    return doc


@router.post("/overseer/trials/{kind}/{oid}/dismiss")
async def dismiss_request(kind: Kind, oid: str, _: dict = Depends(owner_only)):
    check_id(oid)
    await access.fresh(0)
    if not pending(access.rec(kind, oid)):
        raise HTTPException(status_code=404, detail="No open request")
    return await access._put(kind, oid, {"ext_requested_for": None, "ext_dismissed_for": access.rec(kind, oid).get("ends"), "ext_dismissed_at": time.time()})


@router.post("/overseer/trials/{kind}/{oid}/end")
async def trial_end(kind: Kind, oid: str, _: dict = Depends(owner_only)):
    check_id(oid)
    await access.fresh(0)
    return await access.end_now(kind, oid)


@router.post("/overseer/trials/{kind}/{oid}/free")
async def trial_free(kind: Kind, oid: str, _: dict = Depends(owner_only)):
    check_id(oid)
    await access.fresh(0)
    return await access.make_free(kind, oid)


class BanIn(BaseModel):
    banned: bool


@router.post("/overseer/trials/{kind}/{oid}/ban")
async def trial_ban(kind: Kind, oid: str, body: BanIn, _: dict = Depends(owner_only)):
    check_id(oid)
    if body.banned and int(oid) in state.OWNER_IDS:
        raise HTTPException(status_code=400, detail="You can't ban yourself")
    await access.fresh(0)
    doc = await access.set_ban(kind, oid, body.banned, label(kind, oid))
    left = []
    b = state.BOT
    if body.banned and b and b.is_ready() and not state.PREVIEW_READONLY:
        for g in list(b.guilds):
            if (kind == "guild" and str(g.id) == oid) or (kind == "user" and str(g.owner_id) == oid):
                await access.set_ban("guild", g.id, True, g.name)
                try:
                    await g.leave()
                    left.append(g.name)
                except discord.HTTPException:
                    pass
    return {**doc, "left_servers": left}
