import time

from fastapi import APIRouter

from botcore import state
from botcore.state import db

router = APIRouter(prefix="/api/public")
_cache = {"at": 0.0, "data": None}


async def bump_commands():
    await db.stats.update_one({"id": "global"}, {"$inc": {"commands": 1}}, upsert=True)


async def mark_online():
    await db.stats.update_one({"id": "global"}, {"$set": {"online_since": time.time()}}, upsert=True)


@router.get("/stats")
async def public_stats():
    """No login needed: lets anyone see that Overseer is up and in use."""
    if _cache["data"] and time.monotonic() - _cache["at"] < 30:
        return _cache["data"]
    doc = await db.stats.find_one({"id": "global"}, {"_id": 0}) or {}
    if "commands" not in doc:
        seed = await db.audit_log.count_documents({"category": "command"})
        await db.stats.update_one({"id": "global"}, {"$max": {"commands": seed}}, upsert=True)
        doc["commands"] = seed
    b = state.BOT
    ready = bool(b and b.is_ready())
    since = doc.get("online_since")
    data = {"online": ready, "servers": len(b.guilds) if ready else None,
            "members": sum(g.member_count or 0 for g in b.guilds) if ready else None,
            "commands_run": int(doc.get("commands") or 0), "online_since": since if ready else None,
            "uptime_seconds": int(time.time() - since) if ready and since else None, "checked_at": time.time()}
    _cache.update(at=time.monotonic(), data=data)
    return data
