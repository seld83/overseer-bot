import asyncio
import hashlib
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from urllib.parse import urlencode

import bcrypt
import httpx
import jwt
import requests
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from audit import account_actor, audit
from pydantic import BaseModel

from botcore import state
from botcore.state import db, get_config
from emailer import code_email, reset_email, send_email

JWT_SECRET = os.environ["JWT_SECRET"]
ROLES = ["owner", "viewer"]
RoleName = Literal["owner", "viewer"]
LEVELS = {"community": 1, "setup": 2, "mod": 3, "edit": 4, "owner": 5}
USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
_storage_key = None

auth_router = APIRouter(prefix="/api")


def now():
    return datetime.now(timezone.utc)


def admin_emails():
    return {e.strip().lower() for e in os.environ.get("ADMIN_EMAIL", "").split(",") if e.strip()}


def hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_pw(pw: str, h: str) -> bool:
    return bool(h) and bcrypt.checkpw(pw.encode(), h.encode())


def make_token(user_id: str) -> str:
    return jwt.encode({"sub": user_id, "exp": now() + timedelta(days=7), "iat": int(now().timestamp()), "ms": int(now().timestamp() * 1000)}, JWT_SECRET, algorithm="HS256")


def validate_password(pw: str, confirm: str):
    if pw != confirm:
        raise HTTPException(status_code=400, detail="The two passwords don't match")
    if len(pw) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")


def public_user(u: dict) -> dict:
    return {k: u.get(k) for k in ("user_id", "username", "email", "email_verified", "role", "discord_id",
                                  "discord_name", "discord_avatar", "has_avatar", "created_at")} | {"has_password": bool(u.get("password_hash"))}


async def get_user(request: Request) -> dict:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Not signed in")
    try:
        payload = jwt.decode(auth[7:], JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Session expired, please sign in again")
    user = await db.users.find_one({"user_id": payload["sub"]}, {"_id": 0})
    if not user or not user.get("password_hash"):
        raise HTTPException(status_code=401, detail="Account not found")
    if user.get("disabled"):
        raise HTTPException(status_code=401, detail="This account has been disabled")
    if int(payload.get("ms", payload.get("iat", 0) * 1000)) <= int(user.get("tokens_after", 0)):
        raise HTTPException(status_code=401, detail="You were signed out, please sign in again")
    request.state.audit_user = user
    return user


async def ready_user(user: dict = Depends(get_user)) -> dict:
    if user.get("email") and not user.get("email_verified"):
        raise HTTPException(status_code=403, detail="verify_email")
    if user["role"] == "owner" and not user.get("email_verified"):
        raise HTTPException(status_code=403, detail="verify_email")
    return user


async def admin_user(user: dict = Depends(ready_user)) -> dict:
    if user["role"] != "owner":
        raise HTTPException(status_code=403, detail="Only the Overseer can do this")
    return user


def guild_access(user: dict, guild) -> Optional[str]:
    """Per-server access, read live from Discord: owner > admin perms > mod perms > member (read-only)."""
    did = int(user["discord_id"]) if user.get("discord_id") else None
    if not did:
        return None
    if did == guild.owner_id:
        return "owner"
    m = guild.get_member(did)
    if not m:
        return None
    cfg = state._cfg_cache.get(str(guild.id)) or state.default_config(str(guild.id))
    return auto_level(m, cfg)


def auto_level(member, cfg) -> str:
    override = (cfg.get("dashboard_perms") or {}).get(str(member.id))
    if override in ("admin", "mod"):
        return {"admin": "edit", "mod": "mod"}[override]
    if override == "viewer":
        return "setup"
    p = member.guild_permissions
    roles = {str(r.id) for r in member.roles}
    if p.administrator or p.manage_guild or str(cfg["roles"].get("admin_role")) in roles:
        return "edit"
    return "mod" if member_caps(member, cfg) else "setup"


def member_caps(member, cfg) -> set:
    """What a moderator may edit, from their real Discord permissions."""
    p = member.guild_permissions
    caps = set()
    if p.moderate_members or p.kick_members or p.ban_members:
        caps.add("moderate")
    if p.manage_messages:
        caps.add("messages")
    if p.manage_roles:
        caps.add("roles")
    if p.manage_channels:
        caps.add("channels")
    roles = {str(r.id) for r in member.roles}
    if str(cfg["roles"].get("mod_role")) in roles or (cfg.get("dashboard_perms") or {}).get(str(member.id)) == "mod":
        caps |= {"moderate", "messages"}
    return caps


def user_caps(user: dict, guild) -> set:
    level = guild_access(user, guild)
    if level in ("owner", "edit"):
        return {"moderate", "messages", "roles", "channels", "manage"}
    m = guild.get_member(int(user["discord_id"])) if user.get("discord_id") else None
    if level == "mod" and m:
        return member_caps(m, state._cfg_cache.get(str(guild.id)) or state.default_config(str(guild.id)))
    return set()


async def require_guild(gid: str, user: dict, need: str):
    b = state.BOT
    if not b or not b.is_ready():
        raise HTTPException(status_code=503, detail="Bot is offline")
    g = b.get_guild(int(gid)) if gid.isdigit() else None
    if not g:
        raise HTTPException(status_code=404, detail="Server not found")
    await get_config(gid)
    access = guild_access(user, g)
    if not access or LEVELS[access] < LEVELS[need]:
        raise HTTPException(status_code=403 if access else 404, detail="No access to this server")
    return g


async def find_by_identifier(ident: str):
    ident = ident.strip().lower()
    return await db.users.find_one({"$or": [{"username": ident}, {"email": ident}]}, {"_id": 0})


async def send_code(user: dict):
    code = f"{secrets.randbelow(1_000_000):06d}"
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {
        "email_code_hash": hashlib.sha256(code.encode()).hexdigest(),
        "email_code_expires": (now() + timedelta(minutes=15)).isoformat(), "email_code_attempts": 0}})
    subject, html = code_email(code)
    await send_email(to=user["email"], subject=subject, html=html)


def check_identity_fields(username: Optional[str], email: Optional[str]):
    username = (username or "").strip().lower() or None
    email = (email or "").strip().lower() or None
    if not username and not email:
        raise HTTPException(status_code=400, detail="Give a username or an email")
    if username and not USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="Username: 3-32 letters, numbers, _ or .")
    if email and not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="That email doesn't look right")
    return username, email


async def ensure_unique(username, email, exclude=None):
    q = [x for x in ({"username": username} if username else None, {"email": email} if email else None) if x]
    other = await db.users.find_one({"$or": q, "user_id": {"$ne": exclude}}) if q else None
    if other:
        raise HTTPException(status_code=409, detail="That username or email is already taken")


class RegisterIn(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    password: str
    confirm: str


@auth_router.post("/auth/register")
async def register(body: RegisterIn):
    username, email = check_identity_fields(body.username, body.email)
    validate_password(body.password, body.confirm)
    await ensure_unique(username, email)
    user = {"user_id": uuid.uuid4().hex[:10], "username": username, "email": email, "email_verified": False,
            "password_hash": hash_pw(body.password), "role": "viewer", "created_at": now().isoformat()}
    await db.users.insert_one(user.copy())
    if email:
        await send_code(user)
    await audit("account", "Created an account", account_actor(user), detail=email or "")
    return {"token": make_token(user["user_id"]), "user": public_user(user)}


class LoginIn(BaseModel):
    identifier: str
    password: str


@auth_router.post("/auth/login")
async def login(body: LoginIn, request: Request):
    user = await find_by_identifier(body.identifier)
    if user and user.get("disabled"):
        raise HTTPException(status_code=403, detail="This account has been disabled. Contact seld83.")
    if user and user.get("locked_until") and user["locked_until"] > now().isoformat():
        raise HTTPException(status_code=401, detail="Wrong username/email or password (or too many attempts — wait 15 minutes)")
    if not user or not check_pw(body.password, user.get("password_hash", "")):
        if user:
            fails = user.get("failed_logins", 0) + 1
            upd = {"failed_logins": 0, "locked_until": (now() + timedelta(minutes=15)).isoformat()} if fails >= 5 else {"failed_logins": fails}
            await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
            await audit("account", "Failed login", account_actor(user), request=request, detail="locked for 15 min" if fails >= 5 else f"attempt {fails}")
        raise HTTPException(status_code=401, detail="Wrong username/email or password")
    upd = {"failed_logins": 0, "locked_until": None}
    if user.get("email_verified") and (user.get("email") or "").lower() in admin_emails():
        upd["role"] = user["role"] = "owner"
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
    await audit("account", "Logged in", account_actor(user), request=request)
    return {"token": make_token(user["user_id"]), "user": public_user(user)}


@auth_router.get("/auth/me")
async def me(user: dict = Depends(get_user)):
    out = public_user(user)
    if user["role"] == "owner":
        out["show_logins"] = bool(user.get("show_logins")) or state.ALLOW.get("enabled", True)
        out["show_logins_pref"] = bool(user.get("show_logins"))
        out["approval_required"] = state.ALLOW.get("enabled", True)
    return out


class PrefsIn(BaseModel):
    show_logins: bool


@auth_router.put("/auth/me/prefs")
async def set_prefs(body: PrefsIn, user: dict = Depends(admin_user)):
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"show_logins": body.show_logins}})
    return await me(user | {"show_logins": body.show_logins})


class CodeIn(BaseModel):
    code: str


@auth_router.post("/auth/verify-email")
async def verify_email(body: CodeIn, user: dict = Depends(get_user)):
    if not user.get("email"):
        raise HTTPException(status_code=400, detail="No email on this account")
    if user.get("email_code_attempts", 0) >= 5 or not user.get("email_code_expires") or user["email_code_expires"] < now().isoformat():
        raise HTTPException(status_code=400, detail="Code expired. Send a new one.")
    if hashlib.sha256(body.code.strip().encode()).hexdigest() != user.get("email_code_hash"):
        await db.users.update_one({"user_id": user["user_id"]}, {"$inc": {"email_code_attempts": 1}})
        raise HTTPException(status_code=400, detail="That code isn't right")
    upd = {"email_verified": True, "email_code_hash": None}
    if user["email"].lower() in admin_emails():
        upd["role"] = "owner"
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
    return public_user({**user, **upd})


@auth_router.post("/auth/resend-code")
async def resend_code(user: dict = Depends(get_user)):
    if not user.get("email") or user.get("email_verified"):
        raise HTTPException(status_code=400, detail="Nothing to verify")
    last = user.get("email_code_expires")
    if last and (datetime.fromisoformat(last) - timedelta(minutes=14)) > now():
        raise HTTPException(status_code=429, detail="Wait a minute before asking for another code")
    await send_code(user)
    return {"ok": True}


class ProfileIn(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None


@auth_router.patch("/auth/profile")
async def update_profile(body: ProfileIn, user: dict = Depends(get_user)):
    username = user.get("username") if body.username is None else body.username
    email = user.get("email") if body.email is None else body.email
    username, email = check_identity_fields(username, email)
    if not email and user["role"] != "viewer":
        raise HTTPException(status_code=400, detail="Staff accounts must keep an email")
    await ensure_unique(username, email, exclude=user["user_id"])
    upd = {"username": username, "email": email}
    if email != user.get("email"):
        upd["email_verified"] = False
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
    fresh = {**user, **upd}
    if email and email != user.get("email"):
        await send_code(fresh)
    return public_user(fresh)


class PasswordIn(BaseModel):
    current: str
    new: str
    confirm: str


@auth_router.post("/auth/password")
async def change_password(body: PasswordIn, user: dict = Depends(get_user)):
    if not check_pw(body.current, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is wrong")
    validate_password(body.new, body.confirm)
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"password_hash": hash_pw(body.new)}})
    return {"ok": True}


def _storage_init():
    global _storage_key
    if not _storage_key:
        r = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ["EMERGENT_LLM_KEY"]}, timeout=30)
        r.raise_for_status()
        _storage_key = r.json()["storage_key"]
    return _storage_key


def _put(path, data, ctype):
    r = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": _storage_init(), "Content-Type": ctype}, data=data, timeout=60)
    r.raise_for_status()
    return r.json()["path"]


def _get(path):
    r = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": _storage_init()}, timeout=60)
    r.raise_for_status()
    return r.content, r.headers.get("Content-Type", "image/png")


@auth_router.post("/auth/avatar")
async def upload_avatar(file: UploadFile = File(...), user: dict = Depends(get_user)):
    ctype = file.content_type or ""
    if ctype not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
        raise HTTPException(status_code=400, detail="Use a PNG, JPG, WEBP or GIF image")
    data = await file.read()
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image must be under 3 MB")
    path = await asyncio.to_thread(_put, f"overseer/avatars/{user['user_id']}/{uuid.uuid4().hex}.{ctype.split('/')[1]}", data, ctype)
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"avatar_path": path, "avatar_type": ctype, "has_avatar": True}})
    return {"ok": True}


@auth_router.get("/avatars/{user_id}")
async def get_avatar(user_id: str):
    u = await db.users.find_one({"user_id": user_id}, {"avatar_path": 1, "avatar_type": 1})
    if not u or not u.get("avatar_path"):
        raise HTTPException(status_code=404, detail="No avatar")
    data, _ = await asyncio.to_thread(_get, u["avatar_path"])
    return Response(content=data, media_type=u.get("avatar_type", "image/png"), headers={"Cache-Control": "max-age=300"})


def public_url() -> str:
    return os.environ["PUBLIC_APP_URL"].rstrip("/")


FORGOT_LIMITS = (("id", 3), ("ip", 10))


async def forgot_allowed(ident: str, ip: str) -> bool:
    since = (now() - timedelta(hours=1)).isoformat()
    keys = [("id", ident), ("ip", ip)]
    for (kind, limit), (_, val) in zip(FORGOT_LIMITS, keys):
        if val and await db.forgot_attempts.count_documents({"kind": kind, "key": val, "at": {"$gt": since}}) >= limit:
            return False
    await db.forgot_attempts.insert_many([{"kind": k, "key": v, "at": now().isoformat()} for k, v in keys if v])
    await db.forgot_attempts.delete_many({"at": {"$lt": since}})
    return True


# Setup links: the owner creates a login, the person sets their own password.
class ForgotIn(BaseModel):
    identifier: str


@auth_router.post("/auth/forgot")
async def forgot_password(body: ForgotIn, request: Request):
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")).split(",")[0].strip()
    if not await forgot_allowed(body.identifier.strip().lower(), ip):
        raise HTTPException(status_code=429, detail="Too many reset requests. Please wait an hour and try again.")
    u = await find_by_identifier(body.identifier)
    if u and u.get("email") and u.get("password_hash"):
        token = secrets.token_urlsafe(32)
        await db.users.update_one({"user_id": u["user_id"]}, {"$set": {
            "reset_hash": hashlib.sha256(token.encode()).hexdigest(), "reset_expires": (now() + timedelta(hours=1)).isoformat()}})
        subject, html = reset_email(f"{public_url()}/reset/{token}")
        await send_email(to=u["email"], subject=subject, html=html)
        await audit("account", "Requested password reset", account_actor(u))
    return {"ok": True, "message": "If that account has an email, a reset link is on its way."}


class ResetIn(BaseModel):
    token: str
    password: str
    confirm: str


@auth_router.post("/auth/reset")
async def reset_password(body: ResetIn):
    u = await db.users.find_one({"reset_hash": hashlib.sha256(body.token.encode()).hexdigest()}, {"_id": 0})
    if not u or u.get("reset_expires", "") < now().isoformat():
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired")
    validate_password(body.password, body.confirm)
    await db.users.update_one({"user_id": u["user_id"]}, {"$set": {
        "password_hash": hash_pw(body.password), "reset_hash": None, "failed_logins": 0, "locked_until": None}})
    await audit("account", "Reset password", account_actor(u))
    return {"ok": True}


class InviteIn(BaseModel):
    username: str
    account_type: Literal["server_owner"] = "server_owner"


@auth_router.post("/invites")
async def create_invite(body: InviteIn, request: Request, admin: dict = Depends(admin_user)):
    username, _ = check_identity_fields(body.username, None)
    await ensure_unique(username, None)
    token = secrets.token_urlsafe(32)
    uid = uuid.uuid4().hex[:10]
    await db.users.insert_one({"user_id": uid, "username": username, "email": None, "email_verified": False,
                               "password_hash": "", "role": "viewer", "account_type": body.account_type, "created_at": now().isoformat(),
                               "setup_hash": hashlib.sha256(token.encode()).hexdigest(),
                               "setup_expires": (now() + timedelta(minutes=5)).isoformat(), "invited_by": admin["user_id"]})
    await audit("team", "Created login link", account_actor(admin), target=username, detail=body.account_type, request=request)
    return {"user_id": uid, "url": f"{public_url()}/setup/{token}", "expires_in_minutes": 5}


@auth_router.get("/invites")
async def list_invites(admin: dict = Depends(admin_user)):
    docs = await db.users.find({"password_hash": "", "setup_hash": {"$ne": None}}, {"_id": 0}).to_list(200)
    return [{"user_id": d["user_id"], "username": d.get("username"), "email": d.get("email"), "role": d.get("account_type") or d["role"],
             "expires": d.get("setup_expires"), "expired": d.get("setup_expires", "") < now().isoformat()} for d in docs]


@auth_router.delete("/invites/{user_id}")
async def revoke_invite(user_id: str, admin: dict = Depends(admin_user)):
    if not (await db.users.delete_one({"user_id": user_id, "password_hash": ""})).deleted_count:
        raise HTTPException(status_code=404, detail="Link not found")
    return {"ok": True}


async def _setup_user(token: str):
    u = await db.users.find_one({"setup_hash": hashlib.sha256(token.encode()).hexdigest(), "password_hash": ""}, {"_id": 0})
    if not u or u.get("setup_expires", "") < now().isoformat():
        raise HTTPException(status_code=404, detail="This link is invalid or has expired")
    return u


@auth_router.get("/auth/setup/{token}")
async def setup_info(token: str):
    u = await _setup_user(token)
    return {"username": u.get("username"), "role": u.get("account_type") or u["role"]}


class SetupIn(BaseModel):
    token: str
    password: str
    confirm: str
    email: Optional[str] = None


@auth_router.post("/auth/setup")
async def setup_password(body: SetupIn):
    u = await _setup_user(body.token)
    validate_password(body.password, body.confirm)
    _, email = check_identity_fields(u["username"], body.email)
    if email:
        await ensure_unique(None, email, exclude=u["user_id"])
    res = await db.users.update_one({"user_id": u["user_id"], "setup_hash": u["setup_hash"]},
                                    {"$set": {"password_hash": hash_pw(body.password), "setup_hash": None, "email": email}})
    if not res.modified_count:
        raise HTTPException(status_code=404, detail="This link was already used")
    u["email"] = email
    if email:
        await send_code(u)
    await audit("account", "Finished login setup", account_actor(u), detail=u["role"])
    return {"token": make_token(u["user_id"])}


# Discord connect (identify only; the bot already knows which servers they're in)
def _client_id():
    return os.environ.get("DISCORD_CLIENT_ID") or (str(state.BOT.application_id) if state.BOT and state.BOT.application_id else "")


class DiscordUrlIn(BaseModel):
    redirect_uri: str


@auth_router.post("/discord/authorize-url")
async def discord_url(body: DiscordUrlIn, user: dict = Depends(get_user)):
    if not os.environ.get("DISCORD_CLIENT_SECRET") or not _client_id():
        raise HTTPException(status_code=503, detail="Discord connect isn't set up yet")
    st = jwt.encode({"sub": user["user_id"], "exp": now() + timedelta(minutes=10), "p": "discord"}, JWT_SECRET, algorithm="HS256")
    q = urlencode({"client_id": _client_id(), "response_type": "code", "redirect_uri": body.redirect_uri,
                   "scope": "identify guilds", "state": st, "prompt": "consent"})
    return {"url": f"https://discord.com/oauth2/authorize?{q}"}


class DiscordCbIn(BaseModel):
    code: str
    state: str
    redirect_uri: str


@auth_router.post("/discord/callback")
async def discord_callback(body: DiscordCbIn, user: dict = Depends(get_user)):
    try:
        st = jwt.decode(body.state, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=400, detail="Connect link expired, try again")
    if st.get("sub") != user["user_id"] or st.get("p") != "discord":
        raise HTTPException(status_code=400, detail="This connect link belongs to another account")
    async with httpx.AsyncClient(timeout=20) as c:
        tok = await c.post("https://discord.com/api/oauth2/token", data={
            "client_id": _client_id(), "client_secret": os.environ["DISCORD_CLIENT_SECRET"],
            "grant_type": "authorization_code", "code": body.code, "redirect_uri": body.redirect_uri})
        if tok.status_code != 200:
            raise HTTPException(status_code=400, detail="Discord didn't accept the connection. Try again.")
        bearer = {"Authorization": f"Bearer {tok.json()['access_token']}"}
        me_ = (await c.get("https://discord.com/api/users/@me", headers=bearer)).json()
        gr = await c.get("https://discord.com/api/users/@me/guilds", headers=bearer)
        guild_ids = [g["id"] for g in gr.json()] if gr.status_code == 200 else []
    avatar = f"https://cdn.discordapp.com/avatars/{me_['id']}/{me_['avatar']}.png" if me_.get("avatar") else ""
    upd = {"discord_id": me_["id"], "discord_name": me_.get("global_name") or me_["username"], "discord_avatar": avatar,
           "discord_guilds": guild_ids}
    taken = await db.users.find_one({"discord_id": me_["id"], "user_id": {"$ne": user["user_id"]}}, {"_id": 0})
    if taken and (taken.get("email") or "").lower() in admin_emails():
        raise HTTPException(status_code=409, detail="That Discord account is connected to the Overseer account. Sign in there and disconnect it first.")
    if taken:
        name = taken.get("username") or "account"
        claim = jwt.encode({"sub": user["user_id"], "other": taken["user_id"], "upd": upd, "p": "discord-claim",
                            "exp": now() + timedelta(minutes=15)}, JWT_SECRET, algorithm="HS256")
        raise HTTPException(status_code=409, detail={"message": "That Discord account is already connected to another Overseer account.",
                                                     "masked": name[0] + "*" * (len(name) - 1), "claim": claim})
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
    return public_user({**user, **upd})


class ClaimIn(BaseModel):
    claim: str
    password: str


@auth_router.post("/discord/claim")
async def discord_claim(body: ClaimIn, request: Request, user: dict = Depends(get_user)):
    try:
        st = jwt.decode(body.claim, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=400, detail="This took too long. Connect Discord again.")
    if st.get("p") != "discord-claim" or st.get("sub") != user["user_id"]:
        raise HTTPException(status_code=400, detail="This link belongs to another account")
    since = (now() - timedelta(minutes=15)).isoformat()
    if await db.auth_attempts.count_documents({"kind": "claim", "user_id": user["user_id"], "at": {"$gte": since}}) >= 5:
        raise HTTPException(status_code=429, detail="Too many tries. Wait 15 minutes and try again.")
    await db.auth_attempts.insert_one({"kind": "claim", "user_id": user["user_id"], "at": now().isoformat()})
    other = await db.users.find_one({"user_id": st["other"]}, {"_id": 0})
    if not other or other.get("discord_id") != st["upd"]["discord_id"]:
        raise HTTPException(status_code=409, detail="That account changed. Connect Discord again.")
    if (other.get("email") or "").lower() in admin_emails():
        raise HTTPException(status_code=403, detail="Discord can't be moved off the Overseer account. Sign in there and disconnect it first.")
    if not check_pw(body.password, other.get("password_hash") or ""):
        raise HTTPException(status_code=401, detail="That password doesn't match the other account")
    await db.users.update_one({"user_id": other["user_id"]}, {"$set": {"discord_id": None, "discord_name": None, "discord_avatar": None, "discord_guilds": []}})
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": st["upd"]})
    await audit("account", "Moved Discord to this account", account_actor(user), target=other.get("username") or other["user_id"], request=request)
    return public_user({**user, **st["upd"]})


class DeleteMeIn(BaseModel):
    password: str = ""
    confirm: str = ""


@auth_router.post("/auth/me/delete")
async def delete_me(body: DeleteMeIn, request: Request, user: dict = Depends(get_user)):
    full = await db.users.find_one({"user_id": user["user_id"]}, {"_id": 0})
    if full.get("role") == "owner" or (full.get("email") or "").lower() in admin_emails():
        raise HTTPException(status_code=409, detail="The Overseer account can't be deleted")
    if full.get("password_hash"):
        if not check_pw(body.password, full["password_hash"]):
            raise HTTPException(status_code=401, detail="Wrong password")
    elif body.confirm != "DELETE":
        raise HTTPException(status_code=400, detail="Type DELETE to confirm")
    await db.users.delete_one({"user_id": user["user_id"]})
    await audit("account", "Deleted their own account", account_actor(full), target=full.get("username") or user["user_id"], request=request)
    return {"ok": True}


@auth_router.delete("/discord")
async def discord_disconnect(request: Request, user: dict = Depends(get_user)):
    await audit("account", "Disconnected Discord", account_actor(user), target=user.get("discord_name") or "", request=request)
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"discord_id": None, "discord_name": None, "discord_avatar": None, "discord_guilds": []}})
    return {"ok": True}


# Team management
@auth_router.get("/users")
async def list_users(q: str = "", admin: dict = Depends(admin_user)):
    filt = {"password_hash": {"$ne": ""}}
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$or"] = [{"user_id": q.strip()}, {"username": rx}, {"email": rx}, {"discord_name": rx}]
    docs = await db.users.find(filt, {"_id": 0}).sort("created_at", -1).to_list(200)
    return {"roles": ROLES, "users": [public_user(d) | {"disabled": bool(d.get("disabled")), "account_type": d.get("account_type", "")} for d in docs]}


class RoleIn(BaseModel):
    role: RoleName


@auth_router.patch("/users/{user_id}/role")
async def set_role(user_id: str, body: RoleIn, admin: dict = Depends(admin_user)):
    target = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="Not found")
    if target["role"] == "owner" and body.role != "owner" and await db.users.count_documents({"role": "owner", "password_hash": {"$ne": ""}}) <= 1:
        raise HTTPException(status_code=409, detail="Keep at least one owner")
    if (target.get("email") or "").lower() in admin_emails() and body.role != "owner":
        raise HTTPException(status_code=409, detail="The master owner can't be changed")
    await db.users.update_one({"user_id": user_id}, {"$set": {"role": body.role}})
    await audit("team", "Changed a user's role", account_actor(admin), target=target.get("username") or target.get("email") or user_id,
                detail=f"{target['role']} → {body.role}")
    return {"user_id": user_id, "role": body.role}


# Overseer-only account tools
@auth_router.delete("/users/{user_id}")
async def delete_user(user_id: str, request: Request, admin: dict = Depends(admin_user)):
    target = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="Account not found")
    if target["role"] == "owner" or (target.get("email") or "").lower() in admin_emails():
        raise HTTPException(status_code=409, detail="The Overseer account can't be deleted")
    await db.users.delete_one({"user_id": user_id})
    await audit("team", "Deleted an account", account_actor(admin), target=target.get("username") or target.get("email") or user_id, request=request)
    return {"ok": True}


@auth_router.post("/users/{user_id}/reset-link")
async def make_reset_link(user_id: str, request: Request, admin: dict = Depends(admin_user)):
    target = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not target or not target.get("password_hash"):
        raise HTTPException(status_code=404, detail="Account not found (or they haven't finished setting it up)")
    token = secrets.token_urlsafe(32)
    await db.users.update_one({"user_id": user_id}, {"$set": {"reset_hash": hashlib.sha256(token.encode()).hexdigest(),
                                                             "reset_expires": (now() + timedelta(minutes=30)).isoformat()}})
    await audit("team", "Made a password reset link", account_actor(admin), target=target.get("username") or user_id, request=request)
    return {"url": f"{public_url()}/reset/{token}", "expires_in_minutes": 30}


class FlagIn(BaseModel):
    disabled: bool


@auth_router.post("/users/{user_id}/disable")
async def disable_user(user_id: str, body: FlagIn, request: Request, admin: dict = Depends(admin_user)):
    target = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not target or target["role"] == "owner":
        raise HTTPException(status_code=409, detail="That account can't be disabled")
    await db.users.update_one({"user_id": user_id}, {"$set": {"disabled": body.disabled, "tokens_after": int(now().timestamp() * 1000)}})
    await audit("team", "Disabled an account" if body.disabled else "Re-enabled an account", account_actor(admin),
                target=target.get("username") or user_id, request=request)
    return {"ok": True}


@auth_router.post("/users/{user_id}/signout")
async def signout_user(user_id: str, request: Request, admin: dict = Depends(admin_user)):
    target = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="Account not found")
    await db.users.update_one({"user_id": user_id}, {"$set": {"tokens_after": int(now().timestamp() * 1000)}})
    await audit("team", "Signed an account out everywhere", account_actor(admin), target=target.get("username") or user_id, request=request)
    return {"ok": True}
