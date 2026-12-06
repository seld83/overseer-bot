"""Security tests for ID images (18+ tickets), /upload secret messages and permission checks.
Run: cd /app/backend && python -m pytest tests/test_security_ids.py -q"""
import asyncio
import io
import os
from datetime import timedelta

import discord
import pytest
import requests
from dotenv import load_dotenv
from PIL import Image

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
LOOP = asyncio.get_event_loop_policy().get_event_loop()
asyncio.set_event_loop(LOOP)

from botcore import adult, secretmsg, state  # noqa: E402
from botcore.economy import admin_only  # noqa: E402
from botcore.moderation import protected, staff_only  # noqa: E402
import server  # noqa: E402
from botcore import applications, bot as botmod, jeopardy  # noqa: E402,F401

GID, CH = 990000000000000001, 990000000000000002


def run(coro):
    return LOOP.run_until_complete(coro)


class Role:
    def __init__(self, rid, pos, name="role"):
        self.id, self.position, self.name, self.managed = rid, pos, name, False

    def __ge__(self, o):
        return self.position >= o.position

    def is_default(self):
        return self.id == GID


class Guild:
    def __init__(self):
        self.id, self.owner_id, self.name = GID, 1, "Test"
        self.admin = Role(500, 50, "Grand Corner Guard")
        self.botrole = Role(600, 90, "Overseer")
        self.roles = [self.admin, self.botrole]
        self.me = Member(9, [self.botrole], self, bot=True)

    def get_role(self, rid):
        return {500: self.admin, 600: self.botrole}.get(rid)

    def get_member(self, _):
        return None


class Member:
    def __init__(self, uid, roles, guild, admin=False, bot=False):
        self.id, self.roles, self.guild, self.bot = uid, roles, guild, bot
        self.name = self.display_name = f"user{uid}"
        self.guild_permissions = discord.Permissions(administrator=admin)
        self.top_role = max(roles, key=lambda r: r.position) if roles else Role(GID, 0)
        self.mention = f"<@{uid}>"

    def __str__(self):
        return self.name


class Msg:
    _n = 1000

    def __init__(self):
        Msg._n += 1
        self.id, self.deleted, self.edits = Msg._n, False, []

    async def delete(self):
        self.deleted = True

    async def edit(self, **kw):
        self.edits.append(kw)


class Response:
    def __init__(self):
        self.done, self.texts = False, []

    def is_done(self):
        return self.done

    async def send_message(self, text=None, **kw):
        self.done = True
        self.texts.append(text)

    async def defer(self, **kw):
        self.done = True


class Followup:
    def __init__(self):
        self.sent = []

    async def send(self, *a, **kw):
        self.sent.append(kw)
        return Msg()


class Channel:
    def __init__(self):
        self.id, self.sent, self.partials = CH, [], {}

    async def send(self, *a, **kw):
        self.sent.append(kw)
        return Msg()

    def get_partial_message(self, mid):
        return self.partials.setdefault(mid, Msg())


class Bot:
    def __init__(self, ch, guild=None):
        self.ch, self.guild = ch, guild
        self.user = type("U", (), {"id": 9})()

    def get_channel(self, _):
        return self.ch

    def get_guild(self, gid):
        return self.guild if self.guild and self.guild.id == gid else None


class Inter:
    def __init__(self, user, guild):
        self.user, self.guild, self.guild_id, self.channel_id = user, guild, guild.id, CH
        self.response, self.followup, self.message, self.client = Response(), Followup(), Msg(), Bot(Channel(), guild)
        self.permissions = discord.Permissions(administrator=getattr(user, "guild_permissions", discord.Permissions()).administrator)


def got_file(i):
    return any(kw.get("file") or kw.get("files") for kw in i.followup.sent)


def jpeg():
    b = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 100, 50)).save(b, "JPEG")
    return b.getvalue()


AC = {"admin_role": "500", "viewer_roles": [], "view_seconds": 30}


@pytest.fixture(autouse=True)
def patch(monkeypatch):
    monkeypatch.setattr(discord, "Member", Member)
    monkeypatch.setattr(secretmsg, "VIEW_SECONDS", 0)
    state.authorized = lambda gid: True
    yield
    run(state.db.adult_images.delete_many({"guild_id": str(GID)}))
    run(state.db.secret_msgs.delete_many({"guild_id": str(GID)}))


def add_image(**extra):
    doc = {"id": os.urandom(8).hex(), "guild_id": str(GID), "channel_id": str(CH), "uploader_id": "77",
           "data": adult.fernet().encrypt(jpeg()), "viewed_by": None, "created": state.now(), "expires_at": state.now() + timedelta(hours=1),
           "done": False, "lock_message_id": "4242", **extra}
    run(state.db.adult_images.insert_one(dict(doc)))
    return doc


def test_two_admins_same_moment_only_one_gets_image():
    g = Guild()
    doc = add_image()
    a, b = Inter(Member(11, [g.admin], g), g), Inter(Member(12, [g.admin], g), g)

    async def both():
        await asyncio.gather(adult.view_image(a, doc["id"], AC), adult.view_image(b, doc["id"], AC))
    run(both())
    assert [got_file(a), got_file(b)].count(True) == 1


def test_non_admin_cannot_open_ticket_image():
    g = Guild()
    doc = add_image()
    i = Inter(Member(20, [], g), g)
    run(adult.view_image(i, doc["id"], AC))
    assert not got_file(i) and "Only admins" in i.response.texts[0]


def test_uploader_can_reopen_and_does_not_use_the_admin_view():
    g = Guild()
    doc = add_image()
    up = Inter(Member(77, [], g), g)
    run(adult.view_image(up, doc["id"], AC))
    up2 = Inter(Member(77, [], g), g)
    run(adult.view_image(up2, doc["id"], AC))
    adm = Inter(Member(11, [g.admin], g), g)
    run(adult.view_image(adm, doc["id"], AC))
    assert got_file(up) and got_file(up2) and got_file(adm)


def test_click_after_expiry_gets_nothing_and_button_is_removed():
    g = Guild()
    ch = Channel()
    doc = add_image(viewed_by="someone", view_expires=state.now() - timedelta(seconds=1))
    run(adult.expire_images(Bot(ch)))
    saved = run(state.db.adult_images.find_one({"id": doc["id"]}))
    assert "data" not in saved and saved["done"] is True and ch.partials[4242].deleted
    i = Inter(Member(13, [g.admin], g), g)
    run(adult.view_image(i, doc["id"], AC))
    assert not got_file(i)


def test_restart_before_expiry_still_deletes_on_time():
    ch = Channel()
    doc = add_image(expires_at=state.now() - timedelta(seconds=1))
    # a fresh process only has the database: the cleanup job alone must find and delete it
    run(adult.expire_images(Bot(ch)))
    saved = run(state.db.adult_images.find_one({"id": doc["id"]}))
    assert "data" not in saved and ch.partials[4242].deleted


def test_original_ticket_message_is_deleted_and_url_never_stored():
    g = Guild()
    ch = Channel()

    class Att:
        size, filename, url = 2000, "id.jpg", "https://cdn.discordapp.com/attachments/secret/id.jpg"

        async def read(self):
            return jpeg()

    class M(Msg):
        def __init__(self):
            super().__init__()
            self.guild, self.channel, self.author, self.content = g, ch, Member(77, [], g), ""
            self.attachments, self.message_snapshots = [Att()], []
    state.ADULT_CHANNELS.add(CH)
    m = M()
    cog = adult.Adult.__new__(adult.Adult)
    run(adult.Adult.on_message(cog, m))
    assert m.deleted
    saved = run(state.db.adult_images.find_one({"channel_id": str(CH), "uploader_id": "77"}))
    assert saved and saved["data"] and Att.url not in str(saved) and "cdn.discordapp" not in str(saved)


def add_secret(uses=None, members=("31",)):
    tok = os.urandom(8).hex()
    run(state.db.secret_msgs.insert_one({"id": tok, "guild_id": str(GID), "channel_id": str(CH), "sender_id": "30", "sender_name": "s",
                                         "members": list(members), "role_ids": [], "role_id": "", "uses_left": uses, "kind": None, "file": None,
                                         "text": adult.fernet().encrypt(b"hi"), "opened_by": [], "created": state.now(),
                                         "expires_at": state.now() + timedelta(days=1), "done": False}))
    return tok


CFG = {"roles": {"admin_role": "500"}, "verification": {"add_role": ""}}


@pytest.fixture
def cfg(monkeypatch):
    async def fake(_):
        return CFG
    monkeypatch.setattr(secretmsg, "get_config", fake)
    monkeypatch.setattr("botcore.economy.is_bot_owner", lambda _: False)


def test_upload_member_not_on_list_is_refused(cfg):
    g = Guild()
    tok = add_secret()
    i = Inter(Member(99, [], g), g)
    run(secretmsg.open_secret(i, tok))
    assert not i.followup.sent and "isn't for you" in i.response.texts[0]


def test_upload_allowed_member_clicking_twice_uses_count(cfg):
    g = Guild()
    tok = add_secret(uses=1)
    first, second = Inter(Member(31, [], g), g), Inter(Member(31, [], g), g)
    run(secretmsg.open_secret(first, tok))
    run(secretmsg.open_secret(second, tok))
    assert first.followup.sent and not second.followup.sent
    tok2 = add_secret(uses=None)
    a, b = Inter(Member(31, [], g), g), Inter(Member(31, [], g), g)
    run(secretmsg.open_secret(a, tok2))
    run(secretmsg.open_secret(b, tok2))
    assert a.followup.sent and b.followup.sent


def test_upload_admin_always_can_open(cfg):
    g = Guild()
    tok = add_secret(uses=1)
    run(state.db.secret_msgs.update_one({"id": tok}, {"$set": {"uses_left": 0}}))
    i = Inter(Member(11, [g.admin], g), g)
    run(secretmsg.open_secret(i, tok))
    assert i.followup.sent


def check_pred(deco):
    holder = deco(lambda: None)
    return holder.__discord_app_commands_checks__[0]


def test_regular_member_cannot_run_admin_or_staff_commands(monkeypatch):
    g = Guild()

    async def fake_cfg(_):
        return {"roles": {"admin_role": "500", "staff_roles": []}, "staff_roles": []}
    monkeypatch.setattr("botcore.economy.get_config", fake_cfg)
    monkeypatch.setattr("botcore.moderation.get_config", fake_cfg)
    monkeypatch.setattr("botcore.economy.is_bot_owner", lambda _: False)
    i = Inter(Member(50, [], g), g)
    for deco in (admin_only(), staff_only()):
        with pytest.raises(discord.app_commands.CheckFailure):
            run(check_pred(deco)(i))


def test_moderation_never_targets_owner_bots_admins_or_higher_roles():
    g = Guild()
    mod = Member(60, [Role(700, 40)], g)
    assert protected(Member(1, [], g), mod)
    assert protected(Member(61, [], g, bot=True), mod)
    assert protected(Member(62, [g.admin], g), mod)
    assert protected(Member(63, [], g, admin=True), mod)
    assert protected(Member(64, [Role(701, 40)], g), mod)
    assert protected(Member(65, [Role(702, 10)], g), mod) is None


def api():
    url = open(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", ".env")).read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip('"')
    return url + "/api"


def login(u):
    r = requests.post(f"{api()}/auth/login", json={"identifier": u, "password": os.environ["TEST_PASSWORD"]}, timeout=20)
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.mark.skipif(not os.environ.get("TEST_GUILD_ID"), reason="set TEST_GUILD_ID, TEST_OWNER_USER, TEST_MEMBER_USER, TEST_PASSWORD")
def test_regular_member_cannot_change_automod_settings():
    gid = os.environ["TEST_GUILD_ID"]
    owner, member = login(os.environ["TEST_OWNER_USER"]), login(os.environ["TEST_MEMBER_USER"])
    before = requests.get(f"{api()}/guilds/{gid}/config", headers=owner, timeout=20).json()
    body = {**before, "automod": {**before["automod"], "block_words": not before["automod"].get("block_words")}}
    r = requests.put(f"{api()}/guilds/{gid}/config", json=body, headers=member, timeout=20)
    after = requests.get(f"{api()}/guilds/{gid}/config", headers=owner, timeout=20).json()
    assert r.status_code in (401, 403) and after["automod"] == before["automod"]


# ---- Dec 2026: single bot copy, /upload recipients, Final Jeopardy ----
class Guild2(Guild):
    def __init__(self):
        super().__init__()
        self.mods = Role(700, 10, "Mods")
        self.dwellers = Role(701, 9, "meow corner dweller")
        for r in (self.mods, self.dwellers):
            r.mention = f"<@&{r.id}>"
        self.roles += [self.mods, self.dwellers]
        self.people = {}

    def get_role(self, rid):
        return {r.id: r for r in self.roles}.get(rid)

    def get_member(self, uid):
        return self.people.setdefault(uid, Member(uid, [], self))


def upload(i, **kw):
    cog = object.__new__(secretmsg.SecretMsgs)
    return run(secretmsg.SecretMsgs.upload.callback(cog, i, text="hi", **kw))


def test_upload_role_only_by_name_and_mention_pings_outside_embed(monkeypatch):
    monkeypatch.setattr(secretmsg, "is_admin", lambda *a: True)
    g = Guild2()
    i = Inter(Member(5, [], g), g)
    i.channel = Channel()
    upload(i, roles="<@&700>, meow corner dweller")
    sent = i.channel.sent[0]
    assert "<@&700>" in sent["content"] and "<@&701>" in sent["content"]
    assert "<@&700>" not in sent["embed"].description
    doc = run(state.db.secret_msgs.find_one({"guild_id": str(GID)}))
    assert doc["members"] == [] and set(doc["role_ids"]) == {"700", "701"} and doc["uses_left"] is None


def test_upload_unknown_role_name_is_refused(monkeypatch):
    monkeypatch.setattr(secretmsg, "is_admin", lambda *a: True)
    g = Guild2()
    i = Inter(Member(5, [], g), g)
    i.channel = Channel()
    upload(i, roles="Nope Role")
    assert "couldn't find" in i.response.texts[0] and not i.channel.sent


def test_upload_many_members_no_limit(monkeypatch):
    monkeypatch.setattr(secretmsg, "is_admin", lambda *a: True)
    g = Guild2()
    i = Inter(Member(5, [], g), g)
    i.channel = Channel()
    upload(i, members=" ".join(f"<@{100000000000000000 + n}>" for n in range(40)))
    doc = run(state.db.secret_msgs.find_one({"guild_id": str(GID)}))
    assert len(doc["members"]) == 40 and i.channel.sent[0]["content"].count("<@1") == 40


def test_standby_bot_ignores_events_and_interactions(monkeypatch):
    from botcore.bot import TaffyBot

    async def go():
        bot = TaffyBot(silent=True)
        await bot._async_setup_hook()
        monkeypatch.setattr(bot, "load_cogs", lambda: asyncio.sleep(0))
        calls = []
        bot._connection.parsers["INTERACTION_CREATE"] = lambda data: calls.append(data)
        await bot.setup_hook()
        hits = []

        async def on_message(m):
            hits.append(m)
        bot.add_listener(on_message)
        assert bot._connection.parsers["INTERACTION_CREATE"]({"type": 3}) is None and not calls
        bot.dispatch("message", "x")
        await asyncio.sleep(0.01)
        assert not hits
        bot.silent = False
        bot._connection.parsers["INTERACTION_CREATE"]({"type": 3})
        bot.dispatch("message", "y")
        await asyncio.sleep(0.01)
        assert calls and hits == ["y"]
        await bot.close()
    run(go())


def test_only_one_replica_holds_the_bot_lease(monkeypatch):
    monkeypatch.setattr(server, "LEASE_ID", "test_lease_" + os.urandom(4).hex())
    try:
        monkeypatch.setattr(server, "POD_ID", "pod-a")
        assert run(server.take_lease())
        monkeypatch.setattr(server, "POD_ID", "pod-b")
        assert not run(server.take_lease())
        from datetime import datetime, timezone
        run(state.db.locks.update_one({"_id": server.LEASE_ID}, {"$set": {"until": datetime.fromtimestamp(0, timezone.utc)}}))
        assert run(server.take_lease())
        monkeypatch.setattr(server, "POD_ID", "pod-a")
        assert not run(server.take_lease())
    finally:
        run(state.db.locks.delete_one({"_id": server.LEASE_ID}))


def test_apply_button_sees_a_form_opened_on_the_other_replica(monkeypatch):
    try:
        run(state.db.guild_configs.replace_one({"guild_id": str(GID)}, {"guild_id": str(GID), "applications": {"enabled": False, "forms": []}}, upsert=True))
        state._cfg_cache.pop(str(GID), None)
        run(state.get_config(GID))
        run(state.db.guild_configs.update_one({"guild_id": str(GID)}, {"$set": {"applications.enabled": True,
                                              "applications.forms": [{"name": "Moderator", "open": True, "questions": ["Why?"]}]}}))
        started = []

        async def fake_start(i, form):
            started.append(form["name"])
        monkeypatch.setattr(applications, "start", fake_start)
        g = Guild()
        run(applications.open_menu(Inter(Member(5, [], g), g)))
        assert started == ["Moderator"]
    finally:
        run(state.db.guild_configs.delete_one({"guild_id": str(GID)}))
        state._cfg_cache.pop(str(GID), None)


def make_board(g):
    p1, p2 = Member(1, [], g), Member(2, [], g)
    b = jeopardy.Board(p1, {}, team=True)
    b.members = {1: p1, 2: p2}
    b.message = Msg()
    return jeopardy, b, p1, p2


def test_final_jeopardy_wagers_and_scoring(monkeypatch):
    g = Guild()

    async def go():
        _, b, p1, p2 = make_board(g)
        b.score = 1000
        real = jeopardy.FinalView

        def prefilled(board, cap):
            v = real(board, cap)
            assert cap == 500
            v.wagers.update({1: 500, 2: 200})
            v.ready.set()
            return v
        monkeypatch.setattr(jeopardy, "FinalView", prefilled)

        async def clue(*a):
            return 0, ("This city is the capital of France.", "Paris", [])
        monkeypatch.setattr(jeopardy, "pick_clue", clue)
        done = []

        async def fin(self, note):
            done.append((note, self.score))
        monkeypatch.setattr(jeopardy.Board, "finish", fin)

        class M:
            def __init__(self, a, c):
                self.author, self.content, self.channel = a, c, type("C", (), {"id": CH})

        queue = [M(p1, "What is Paris?"), M(p2, "London")]

        class Client:
            async def wait_for(self, _e, timeout, check):
                while queue:
                    m = queue.pop(0)
                    if check(m):
                        return m
                raise TimeoutError
        await b.final_round("last clue", Client(), CH)
        assert done and done[0][1] == 1300 and "+$500" in done[0][0] and "−$200" in done[0][0]
    run(go())


def test_final_jeopardy_skipped_with_no_points(monkeypatch):
    g = Guild()

    async def go():
        _, b, *_ = make_board(g)
        b.score = -200
        done = []

        async def fin(self, note):
            done.append(note)
        monkeypatch.setattr(jeopardy.Board, "finish", fin)
        await b.final_round("x", None, CH)
        assert "needs a score above" in done[0]
    run(go())


def test_only_host_or_admin_can_end_jeopardy(monkeypatch):
    g = Guild()

    async def go():
        _, b, p1, p2 = make_board(g)
        ended = []

        async def fin(self, note):
            ended.append(note)
        monkeypatch.setattr(jeopardy.Board, "finish", fin)
        i = Inter(p2, g)
        await b.end_btn(i)
        assert not ended and "host" in i.response.texts[0]
        await b.end_btn(Inter(p1, g))
        assert ended
    run(go())
