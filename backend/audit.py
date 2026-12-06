from botcore import state
from botcore.state import db, new_id, now

CATEGORIES = ["account", "team", "dashboard", "server", "command"]

ENDPOINT_ACTIONS = {
    "leave_guild": ("server", "Removed bot from server"), "dm_guild_owner": ("server", "Messaged a server owner"),
    "send_inbox": ("dashboard", "Messaged a member"), "reset_settings": ("dashboard", "Reset bot settings to defaults"),
    "broadcast_owners": ("server", "Messaged a server owner"), "undo_restore": ("dashboard", "Undid a backup restore"), "create_backup": ("dashboard", "Created a server backup"),
    "restore_backup": ("dashboard", "Restored a server backup"), "delete_backup": ("dashboard", "Deleted a server backup"), "put_guild_config": ("dashboard", "Changed server settings"),
    "publish": ("dashboard", "Published reaction-role card"), "import_roles": ("dashboard", "Imported roles"),
    "add_words": ("dashboard", "Added blocked words"), "patch_word": ("dashboard", "Edited blocked word"),
    "delete_word": ("dashboard", "Deleted blocked word"), "remove_warning": ("dashboard", "Removed a warning"),
    "put_gifs": ("dashboard", "Edited GIF lists"), "put_settings": ("dashboard", "Changed bot settings"),
    "send_dm": ("dashboard", "Sent a DM as the bot"), "sync_mod_role": ("dashboard", "Synced moderator role"),
    "set_member_perm": ("dashboard", "Changed member dashboard access"), "put_allowlist": ("server", "Changed server allowlist"), "allowlist_bulk": ("server", "Changed server allowlist"),
    "adjust_coins": ("dashboard", "Adjusted member coins"), "update_purchase": ("dashboard", "Updated shop purchase"),
    "shop_starter": ("dashboard", "Added starter shop items"), "shop_board": ("dashboard", "Posted coin shop board"), "delete_birthday": ("dashboard", "Deleted a birthday"), "birthday_setup": ("dashboard", "Ran birthday setup"),
    "verify_email": ("account", "Verified email"), "update_profile": ("account", "Changed profile"),
    "change_password": ("account", "Changed password"), "upload_avatar": ("account", "Changed avatar"),
    "revoke_invite": ("team", "Revoked login link"),
    "decide_application": ("dashboard", "Reviewed an application"), "apply_panel": ("dashboard", "Posted the applications panel"), "verify_panel": ("dashboard", "Posted the verification panel"), "use_preset": ("dashboard", "Applied a server preset"), "create_thing": ("dashboard", "Created a channel or role"),
    "discord_callback": ("account", "Connected Discord"), "discord_disconnect": ("account", "Disconnected Discord"),
}


def account_actor(u: dict | None) -> dict:
    if not u:
        return {"actor_id": "", "actor_name": "someone", "actor_kind": "account"}
    return {"actor_id": u["user_id"], "actor_name": u.get("username") or u.get("email") or u["user_id"], "actor_kind": "account"}


def discord_actor(user) -> dict:
    return {"actor_id": str(user.id), "actor_name": f"{user.display_name} (@{user.name})", "actor_kind": "discord"}


def guild_name(gid) -> str:
    g = state.BOT and gid and str(gid).isdigit() and state.BOT.get_guild(int(gid))
    return g.name if g else ""


def client_ip(request) -> str:
    import ipaddress
    fwd = request.headers.get("x-forwarded-for", "")
    ip = (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else ""))[:64]
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return ""


_geo: dict = {}


async def locate(ip: str) -> str:
    if not ip or ip.startswith(("10.", "127.", "192.168.", "172.")):
        return ""
    if ip in _geo:
        return _geo[ip]
    import httpx
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            d = (await c.get(f"https://ipwho.is/{ip}")).json()
        loc = ", ".join(x for x in (d.get("city"), d.get("region"), d.get("country")) if x) if d.get("success") else ""
    except Exception:
        loc = ""
    if len(_geo) > 5000:
        _geo.clear()
    _geo[ip] = loc
    return loc


async def audit(category: str, action: str, actor: dict, *, guild_id="", target="", detail="", request=None):
    ip = client_ip(request) if request is not None else ""
    await db.audit_log.insert_one({"id": new_id(), "at": now().isoformat(), "category": category, "action": action, **actor,
                                   "guild_id": str(guild_id or ""), "guild_name": guild_name(guild_id),
                                   "target": str(target)[:200], "detail": str(detail)[:500],
                                   "ip": ip, "location": await locate(ip) if ip else ""})


async def target_label(params: dict) -> str:
    did = params.get("member_id") or params.get("uid")
    g = did and str(did).isdigit() and state.BOT and str(params.get("gid", "")).isdigit() and state.BOT.get_guild(int(params["gid"]))
    m = g and g.get_member(int(did))
    if m:
        return f"{m.display_name} (@{m.name})"
    uid = params.get("user_id")
    if uid:
        u = await db.users.find_one({"user_id": uid}, {"_id": 0, "username": 1, "email": 1})
        return (u or {}).get("username") or (u or {}).get("email") or uid
    return params.get("member_id") or params.get("uid") or params.get("wid") or params.get("pid") or params.get("idx") or ""


async def audit_middleware(request, call_next):
    response = await call_next(request)
    if request.method in ("GET", "HEAD", "OPTIONS") or response.status_code >= 400:
        return response
    ep = request.scope.get("endpoint")
    spec = ENDPOINT_ACTIONS.get(getattr(ep, "__name__", ""))
    user = getattr(request.state, "audit_user", None)
    if spec and user:
        params = request.scope.get("path_params", {})
        await audit(spec[0], spec[1], account_actor(user), guild_id=params.get("gid", ""),
                    target=await target_label(params), detail=getattr(request.state, "audit_detail", ""), request=request)
    return response
