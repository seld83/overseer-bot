import asyncio
import uuid
import logging
import os
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pymongo import ASCENDING, DESCENDING, IndexModel
from starlette.middleware.cors import CORSMiddleware

from botcore import state
from botcore.state import db, client
from botcore.bot import PreviewBlocked

from auth import auth_router
from api_routes import api
from personal_routes import router as personal_router
from public_routes import router as public_router
from setup_routes import router as setup_router, members_router
from audit import audit_middleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

INDEXES: dict[str, list[IndexModel]] = {
    "guild_configs": [IndexModel([("guild_id", ASCENDING)], name="guild_id", unique=True)],
    "blocked_words": [IndexModel([("guild_id", ASCENDING), ("word", ASCENDING)], name="guild_word"),
                      IndexModel([("id", ASCENDING)], name="id")],
    "warnings": [IndexModel([("guild_id", ASCENDING), ("user_id", ASCENDING), ("created_at", DESCENDING)], name="gu_created"),
                 IndexModel([("id", ASCENDING)], name="id")],
    "tickets": [IndexModel([("channel_id", ASCENDING), ("status", ASCENDING)], name="chan_status"),
                IndexModel([("guild_id", ASCENDING), ("created_at", DESCENDING)], name="g_created")],
    "purge_backups": [IndexModel([("purged_at", ASCENDING)], name="ttl_4w", expireAfterSeconds=28 * 86400),
                      IndexModel([("guild_id", ASCENDING), ("created_at", DESCENDING)], name="g_created")],
    "muzzles": [IndexModel([("guild_id", ASCENDING), ("user_id", ASCENDING)], name="gu")],
    "giveaways": [IndexModel([("ended", ASCENDING), ("ends_at", ASCENDING)], name="due"), IndexModel([("id", ASCENDING)], name="id")],
    "polls": [IndexModel([("ended", ASCENDING), ("ends_at", ASCENDING)], name="due"), IndexModel([("id", ASCENDING)], name="id")],
    "users": [IndexModel([("user_id", ASCENDING)], name="user_id", unique=True),
              IndexModel([("username", ASCENDING)], name="username"), IndexModel([("email", ASCENDING)], name="email"),
              IndexModel([("discord_id", ASCENDING)], name="discord_id"), IndexModel([("setup_hash", ASCENDING)], name="setup_hash")],
    "lock_backups": [IndexModel([("guild_id", ASCENDING), ("user_id", ASCENDING)], name="gu")],
    "timed_mutes": [IndexModel([("until", ASCENDING)], name="until")],
    "gifs": [IndexModel([("action", ASCENDING)], name="action", unique=True)],
    "events": [IndexModel([("guild_id", ASCENDING), ("at", DESCENDING)], name="g_at"),
               IndexModel([("at", ASCENDING)], name="ttl_1y", expireAfterSeconds=365 * 86400)],
    "event_guards": [IndexModel([("expires_at", ASCENDING)], name="ttl_event_guards", expireAfterSeconds=0)],
    "audit_log": [IndexModel([("at", DESCENDING)], name="at"), IndexModel([("actor_id", ASCENDING)], name="actor"),
                  IndexModel([("category", ASCENDING), ("action", ASCENDING)], name="cat_action")],
    "members": [IndexModel([("guild_id", ASCENDING), ("user_id", ASCENDING)], name="gu", unique=True),
                IndexModel([("guild_id", ASCENDING), ("coins", DESCENDING)], name="g_coins")],
    "birthdays": [IndexModel([("guild_id", ASCENDING), ("user_id", ASCENDING)], name="gu", unique=True)],
    "purchases": [IndexModel([("guild_id", ASCENDING), ("at", DESCENDING)], name="g_at")],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                logger.error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)


@asynccontextmanager
async def lifespan(_app):
    await startup()
    yield
    await shutdown()


app = FastAPI(debug=False, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.get("/api/")
async def root():
    return {"message": "Taffy's Corner API"}


app.middleware("http")(audit_middleware)
app.include_router(auth_router)
app.include_router(api)
app.include_router(personal_router)
app.include_router(public_router)
app.include_router(setup_router)
app.include_router(members_router)


@app.exception_handler(PreviewBlocked)
async def preview_blocked(_req, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})
app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=[o.strip() for o in os.environ["CORS_ORIGINS"].split(",") if o.strip() and o.strip() != "*"],
                   allow_methods=["*"], allow_headers=["*"])


LEASE_ID, LEASE_SECS = "discord_bot_leader", 30
POD_ID = uuid.uuid4().hex


async def take_lease() -> bool:
    from datetime import datetime, timedelta, timezone
    from pymongo.errors import DuplicateKeyError
    t = datetime.now(timezone.utc)
    try:
        doc = await db.locks.find_one_and_update({"_id": LEASE_ID, "$or": [{"owner": POD_ID}, {"until": {"$lt": t}}]},
                                                 {"$set": {"owner": POD_ID, "until": t + timedelta(seconds=LEASE_SECS)}}, upsert=True, return_document=True)
    except DuplicateKeyError:
        return False
    return bool(doc and doc.get("owner") == POD_ID)


async def lease_keeper(bot):
    """Only one replica may run the bot's commands and listeners; the others stay on standby for dashboard reads."""
    while True:
        await asyncio.sleep(10)
        try:
            mine = await take_lease()
        except Exception:
            logger.exception("bot lease check failed")
            continue
        if mine and bot.silent:
            await bot.activate()
        elif not mine and not bot.silent:
            logger.error("Lost the Discord bot lease to another replica; restarting to avoid double replies")
            os._exit(1)


async def run_bot(token: str, readonly: bool):
    from botcore.bot import TaffyBot
    leader = False if readonly else await take_lease()
    bot = TaffyBot(silent=not leader, readonly=readonly)
    state.BOT = bot
    if not readonly:
        asyncio.create_task(lease_keeper(bot))
        logger.info("Discord bot starting as %s", "ACTIVE" if leader else "STANDBY")
    try:
        await bot.start(token)
    except Exception:
        logger.exception("Discord bot stopped")


async def startup():
    app.state.index_task = asyncio.create_task(ensure_indexes())
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    silent = state.PREVIEW_READONLY
    app.state.bot_task = asyncio.create_task(run_bot(token, silent)) if token else None
    if silent and token:
        logger.warning("Preview environment: bot connects read-only so it never answers twice next to production")
    elif not token:
        logger.warning("DISCORD_BOT_TOKEN not set: bot is offline, dashboard still works")


async def shutdown():
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    if state.BOT:
        await state.BOT.close()
    with suppress(Exception):
        from datetime import datetime, timezone
        await db.locks.update_one({"_id": LEASE_ID, "owner": POD_ID}, {"$set": {"until": datetime.fromtimestamp(0, timezone.utc)}})
    client.close()
