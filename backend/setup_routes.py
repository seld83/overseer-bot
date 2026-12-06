import discord
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from api_routes import cap_dep, guild_or_404
from botcore import quicksetup as qs
from botcore.state import get_config, set_cfg

router = APIRouter(prefix="/api/guilds/{gid}/quicksetup")
manage = cap_dep("manage")


def item_or_404(key: str):
    if key not in qs.BY_KEY:
        raise HTTPException(status_code=404, detail="Unknown setup item")
    return qs.BY_KEY[key]


async def discord_call(coro):
    try:
        return await coro
    except discord.Forbidden:
        raise HTTPException(status_code=400, detail="Discord refused: Overseer needs Manage Roles and Manage Channels, and its role must be above the roles it changes")
    except discord.HTTPException as e:
        raise HTTPException(status_code=400, detail=f"Discord refused: {e.text or e}")


@router.get("")
async def get_setup(gid: str, _g=Depends(manage)):
    g = guild_or_404(gid)
    cfg = await get_config(gid, fresh=True)
    me = g.me.guild_permissions
    return {"items": qs.overview(g, cfg), "presets": qs.PRESETS,
            "bot": {"manage_roles": me.manage_roles, "manage_channels": me.manage_channels, "administrator": me.administrator, "top_role": g.me.top_role.name}}


class ExtraRole(BaseModel):
    name: str = Field(max_length=90)
    color: str = ""
    hoist: bool = False
    members: list[str] = Field(default_factory=list, max_length=500)


class ChannelOpts(BaseModel):
    topic: str = Field(default="", max_length=1024)
    preset: str = ""
    roles: list[str] = Field(default_factory=list)


class RunIn(BaseModel):
    names: dict[str, str] = Field(default_factory=dict)
    channels: dict[str, ChannelOpts] = Field(default_factory=dict)
    extra_roles: list[ExtraRole] = Field(default_factory=list)


@router.post("/run")
async def run_setup(gid: str, body: RunIn, request: Request, _g=Depends(manage)):
    g = guild_or_404(gid)
    names = {k: v.strip()[:90] for k, v in body.names.items() if (k in qs.BY_KEY or k in ("_staff_category", "_public_category")) and v.strip()}
    chans = {k: v.model_dump() for k, v in body.channels.items() if k in qs.BY_KEY}
    res = await discord_call(qs.run_all(g, names, chans, [x.model_dump() for x in body.extra_roles]))
    request.state.audit_detail = f"Automatic setup: created {len(res['created'])}"
    return res


class NameIn(BaseModel):
    name: str = ""


@router.post("/{key}/create")
async def create_one(gid: str, key: str, body: NameIn, _g=Depends(manage)):
    item_or_404(key)
    g = guild_or_404(gid)
    obj = await discord_call(qs.create_item(g, key, body.name or None))
    if qs.BY_KEY[key]["kind"] == qs.ROLE:
        await discord_call(qs.sort_roles(g, await get_config(gid, fresh=True)))
    return {"id": str(obj.id), "name": obj.name}


class PickIn(BaseModel):
    id: str = ""


@router.post("/{key}/set")
async def set_one(gid: str, key: str, body: PickIn, _g=Depends(manage)):
    it = item_or_404(key)
    g = guild_or_404(gid)
    if body.id:
        obj = (g.get_role(int(body.id)) if it["kind"] == qs.ROLE else g.get_channel(int(body.id))) if body.id.isdigit() else None
        ok = obj and (isinstance(obj, discord.Role) if it["kind"] == qs.ROLE else
                      isinstance(obj, discord.CategoryChannel) if it["kind"] == qs.CAT else isinstance(obj, discord.TextChannel))
        if not ok:
            raise HTTPException(status_code=400, detail="That isn't the right kind of role or channel")
        if it["kind"] == qs.ROLE and (obj.managed or obj >= g.me.top_role or obj.is_default()):
            raise HTTPException(status_code=400, detail="Overseer can't manage that role (it's above Overseer's own role or belongs to a bot)")
    await set_cfg(gid, key, body.id)
    return {"ok": True}


class PresetIn(BaseModel):
    preset: str


@router.post("/{key}/perms")
async def fix_perms(gid: str, key: str, body: PresetIn, _g=Depends(manage)):
    it = item_or_404(key)
    if it["kind"] == qs.ROLE or body.preset not in qs.PRESETS:
        raise HTTPException(status_code=400, detail="Pick a permission preset for a channel")
    g = guild_or_404(gid)
    cfg = await get_config(gid, fresh=True)
    ch = qs.resolve(g, it, cfg)
    if not ch:
        raise HTTPException(status_code=400, detail="Pick or create the channel first")
    await discord_call(qs.apply_preset(g, cfg, ch, body.preset))
    return {"ok": True, "staff_roles": [r.name for r in qs.staff_roles(g, cfg)]}


class UsersIn(BaseModel):
    user_ids: list[str] = Field(default_factory=list, max_length=100)
    remove: bool = False


@router.post("/{key}/members")
async def set_members(gid: str, key: str, body: UsersIn, _g=Depends(manage)):
    """Roles: give/take the role. Channels: let these people see the channel (or remove that)."""
    it = item_or_404(key)
    g = guild_or_404(gid)
    obj = qs.resolve(g, it, await get_config(gid, fresh=True))
    if not obj:
        raise HTTPException(status_code=400, detail="Pick or create it first")
    members = [m for m in (g.get_member(int(u)) for u in body.user_ids if u.isdigit()) if m]
    for m in members:
        if it["kind"] == qs.ROLE:
            await discord_call(m.remove_roles(obj, reason="Overseer quick set up") if body.remove else m.add_roles(obj, reason="Overseer quick set up"))
        else:
            ow = None if body.remove else discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
            await discord_call(obj.set_permissions(m, overwrite=ow, reason="Overseer quick set up"))
    return {"done": [m.display_name for m in members]}


@router.get("/{key}/members")
async def list_members(gid: str, key: str, _g=Depends(manage)):
    it = item_or_404(key)
    g = guild_or_404(gid)
    obj = qs.resolve(g, it, await get_config(gid, fresh=True))
    if not obj:
        return []
    people = obj.members if it["kind"] == qs.ROLE else [t for t in obj.overwrites if isinstance(t, discord.Member)]
    return [{"id": str(m.id), "name": m.display_name, "username": m.name} for m in people[:200]]


members_router = APIRouter(prefix="/api/guilds/{gid}")


@members_router.get("/member-search")
async def member_search(gid: str, q: str = "", _g=Depends(manage)):
    g = guild_or_404(gid)
    t = q.strip().lower()
    if not t:
        return []
    hits = [m for m in g.members if not m.bot and (t == str(m.id) or t in m.name.lower() or t in m.display_name.lower()
                                                  or t in (m.global_name or "").lower())]
    hits.sort(key=lambda m: (not m.name.lower().startswith(t), m.display_name.lower()))
    return [{"id": str(m.id), "name": m.display_name, "username": m.name, "avatar": m.display_avatar.replace(size=64).url} for m in hits[:20]]
