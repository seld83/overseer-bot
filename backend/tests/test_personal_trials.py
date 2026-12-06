"""Personal app, trials/bans, /purge filters and time parsing. Run: cd /app/backend && python -m pytest tests/test_personal_trials.py -q"""
import asyncio
import os
import time
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import discord
import pytest
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
LOOP = asyncio.get_event_loop_policy().get_event_loop()
asyncio.set_event_loop(LOOP)

import server  # noqa: E402,F401
from botcore import access, jeopardy, purge, secretmsg, state  # noqa: E402
from botcore.bot import GatedTree  # noqa: E402
from botcore.timeparse import clock, duration, moment, time_range  # noqa: E402

UID, GID = "990000000000000111", "990000000000000222"


def run(c):
    return LOOP.run_until_complete(c)


@pytest.fixture(autouse=True)
def clean():
    snap = {**access.CACHE, "recs": dict(access.CACHE["recs"]), "off": set(access.CACHE["off"])}
    yield
    run(state.db.access.delete_many({"id": {"$in": [UID, GID]}}))
    run(state.db.secret_msgs.delete_many({"sender_id": UID}))
    access.CACHE.clear()
    access.CACHE.update(snap)


# ---------- time parsing ----------
def test_clock_detects_12_and_24_hour():
    assert clock("12:30 PM") == (12, 30, 0) and clock("12:00 am") == (0, 0, 0) and clock("9pm") == (21, 0, 0)
    assert clock("14:05") == (14, 5, 0) and clock("13 pm") is None and clock("25:00") is None


def test_durations_and_moments():
    assert duration("2h 30m") == 9000 and duration("in 1 week") == 604800 and duration("lunch") is None
    base = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
    ny = ZoneInfo("America/New_York")
    assert moment("in 10m", ny, base) == datetime(2026, 12, 6, 15, 10, tzinfo=timezone.utc)
    assert moment("tomorrow 9am", ny, base) == datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)
    assert moment("2027-01-01 10:00", ny, base) == datetime(2027, 1, 1, 15, 0, tzinfo=timezone.utc)
    assert moment("9am", ny, base).day == 7


def test_purge_time_range_12_to_1230():
    base = datetime(2026, 12, 6, 18, 0, tzinfo=timezone.utc)
    a, b = time_range("12:00", "12:30 PM", ZoneInfo("UTC"), base)
    assert a == datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc) and b == datetime(2026, 12, 6, 12, 30, tzinfo=timezone.utc)


# ---------- /purge filters ----------
def msg(content="", author=1, attachments=(), stickers=(), embeds=()):
    return NS(content=content, author=NS(id=author), attachments=list(attachments), stickers=list(stickers), embeds=list(embeds))


def test_purge_filters():
    w = purge.terms('love, "good night"')
    assert purge.matches(msg("I love you"), w, None, "anything", None)
    assert not purge.matches(msg("lovely day"), w, None, "anything", None)
    assert purge.matches(msg("Good Night all"), w, None, "anything", None)
    assert purge.matches(msg("*hugs tightly*"), [], "*", "anything", None)
    assert not purge.matches(msg("*hugs"), [], "*", "anything", None)
    assert purge.matches(msg("hi <:UA_Eyes:1234567890123456789>"), [], None, "emotes", None)
    assert purge.matches(msg("yay 🎉"), [], None, "emotes", None)
    img = NS(content_type="image/png", filename="a.png", url="u", size=1)
    assert purge.matches(msg("", attachments=[img]), [], None, "images", None)
    assert purge.matches(msg("", stickers=[NS(name="s")]), [], None, "stickers", None)
    assert purge.matches(msg("see https://x.y"), [], None, "links", None)
    assert not purge.matches(msg("hi", author=2), [], None, "anything", 1)


# ---------- trials & bans ----------
def set_trials(enabled, length):
    access.CACHE.update(enabled=enabled, length=length, at=time.monotonic())


def test_new_user_free_when_trials_off_and_trial_when_on():
    set_trials(False, 0)
    assert run(access.ensure("user", UID))["status"] == "free"
    run(state.db.access.delete_many({"id": UID}))
    access.CACHE["recs"].pop(("user", UID), None)
    set_trials(True, 60)
    r = run(access.ensure("user", UID))
    assert r["status"] == "trial" and 55 < r["ends"] - time.time() <= 60 and not access.locked("user", UID)


def test_trial_time_add_remove_end_free():
    set_trials(True, 60)
    run(access.ensure("user", UID))
    r = run(access.grant("user", UID, 3600))
    assert r["ends"] - time.time() > 3600
    run(access.grant("user", UID, -7200))
    assert access.locked("user", UID)
    run(access.make_free("user", UID))
    assert not access.locked("user", UID)
    run(access.end_now("user", UID))
    assert access.locked("user", UID)


def test_guild_trial_controls_authorization():
    set_trials(True, 60)
    run(access.ensure("guild", GID, "Test"))
    assert state.authorized(GID)
    run(access.end_now("guild", GID))
    assert not state.authorized(GID)
    run(access.grant("guild", GID, 100))
    run(access.set_ban("guild", GID, True))
    assert not state.authorized(GID)


class FakeResp:
    def __init__(self):
        self.texts = []

    def is_done(self):
        return bool(self.texts)

    async def send_message(self, t, **k):
        self.texts.append(t)


def inter(gid=None, cmd="remind", uid=UID):
    client = NS(silent=False, get_guild=lambda g: None)
    return NS(client=client, user=NS(id=int(uid)), guild_id=gid, response=FakeResp(),
              command=NS(name=cmd, root_parent=None))


def check(i):
    tree = object.__new__(GatedTree)
    return run(GatedTree.interaction_check(tree, i))


def test_personal_command_gates(monkeypatch):
    monkeypatch.setattr(access, "fresh", lambda *a: asyncio.sleep(0))
    set_trials(False, 0)
    access.CACHE["off"] = set()
    i = inter()
    assert check(i)
    access.CACHE["off"] = {"remind"}
    i = inter()
    assert not check(i) and "turned off" in i.response.texts[0]
    access.CACHE["off"] = set()
    run(access.end_now("user", UID))
    i = inter()
    assert not check(i) and "trial has ended" in i.response.texts[0]
    run(access.set_ban("user", UID, True))
    i = inter(gid=123)
    assert not check(i) and "banned" in i.response.texts[0]


# ---------- /upload in DMs ----------
class Followup:
    def __init__(self):
        self.sent = []

    async def send(self, *a, **kw):
        self.sent.append((a, kw))
        return NS(id=4242)


class Resp(FakeResp):
    async def defer(self, **k):
        pass


def test_upload_in_dm_posts_with_pings_outside_embed(monkeypatch):
    friend = "990000000000000333"
    i = NS(guild_id=None, guild=None, channel_id=5, user=NS(id=int(UID), display_name="me", mention=f"<@{UID}>"),
           client=NS(get_guild=lambda g: None, user=NS(id=9)), response=Resp(), followup=Followup())
    cog = object.__new__(secretmsg.SecretMsgs)
    run(secretmsg.SecretMsgs.upload.callback(cog, i, members=f"<@{friend}>", text="secret"))
    public = [kw for a, kw in i.followup.sent if kw.get("view")]
    assert public and f"<@{friend}>" in public[0]["content"] and f"<@{friend}>" in public[0]["embed"].description
    doc = run(state.db.secret_msgs.find_one({"sender_id": UID}))
    assert doc["members"] == [friend] and doc["guild_id"] == ""


def test_upload_roles_refused_in_dm():
    i = NS(guild_id=None, guild=None, channel_id=5, user=NS(id=int(UID)), client=NS(get_guild=lambda g: None, user=NS(id=9)),
           response=FakeResp(), followup=Followup())
    cog = object.__new__(secretmsg.SecretMsgs)
    run(secretmsg.SecretMsgs.upload.callback(cog, i, roles="<@&123456789012345678>", text="x"))
    assert "no roles" in i.response.texts[0]


def test_dm_viewer_rules():
    doc = {"sender_id": UID, "members": ["2"], "role_ids": []}
    dm = lambda uid: NS(user=NS(id=uid), guild_id=None, permissions=discord.Permissions())  # noqa: E731
    assert secretmsg.may_open(dm(int(UID)), doc, None) and secretmsg.may_open(dm(2), doc, None) and not secretmsg.may_open(dm(3), doc, None)


# ---------- Jeopardy where Overseer can't read chat ----------
def test_jeopardy_personal_answers_via_button():
    async def go():
        board = NS(personal=True, members={1: "a"})
        av = jeopardy.AnswerView({1: "a"}, 5)
        av.answers[1] = ("a", "What is Paris?")
        av.done.set()
        got = await jeopardy.collect(board, None, 0, 5, False, av)
        assert got == {1: ("a", "What is Paris?")}
    run(go())


# ---------- trial ending warning ----------
def test_warning_timing():
    t = 1_000_000.0
    assert access.due_warning({"status": "trial", "started": t - 6 * 86400, "ends": t + 3600}, t)
    assert not access.due_warning({"status": "trial", "started": t - 6 * 86400, "ends": t + 2 * 86400}, t)
    assert not access.due_warning({"status": "trial", "started": t - 6 * 86400, "ends": t + 3600, "warned_for": t + 3600}, t)
    assert not access.due_warning({"status": "trial", "banned": True, "started": t, "ends": t + 3600}, t)
    assert not access.due_warning({"status": "free", "ends": None}, t)
    assert access.due_warning({"status": "trial", "started": t - 3600, "ends": t + 3000}, t)
    assert not access.due_warning({"status": "trial", "started": t - 600, "ends": t + 3000}, t)


class DMUser:
    def __init__(self, uid):
        self.id, self.sent = uid, []

    def __str__(self):
        return f"user{self.id}"

    async def send(self, *a, **kw):
        self.sent.append((a, kw))


def test_warn_once_with_button_then_request_reaches_owner(monkeypatch):
    monkeypatch.setattr(access, "fresh", lambda *a: asyncio.sleep(0))
    users = {int(UID): DMUser(int(UID)), 42: DMUser(42)}
    bot = NS(get_user=lambda u: users.get(u))
    monkeypatch.setattr(state, "OWNER_IDS", {42})
    set_trials(True, 7 * 86400)
    run(access.ensure("user", UID))
    run(access._put("user", UID, {"started": time.time() - 6 * 86400, "ends": time.time() + 3600}))
    run(access.warn_trials(bot))
    run(access.warn_trials(bot))
    sent = users[int(UID)].sent
    assert len(sent) == 1 and sent[0][1]["view"].children[0].custom_id == f"{access.EXT_PREFIX}user:{UID}"
    stranger = NS(user=DMUser(7), client=bot, response=FakeResp())
    run(access.request_extension(stranger, "user", UID))
    assert "isn't for you" in stranger.response.texts[0] and not users[42].sent
    me = NS(user=users[int(UID)], client=bot, response=FakeResp())
    run(access.request_extension(me, "user", UID))
    run(access.request_extension(NS(user=users[int(UID)], client=bot, response=FakeResp()), "user", UID))
    assert len(users[42].sent) == 1 and "asked for more trial time" in users[42].sent[0][0][0]
    run(access.grant("user", UID, 86400))
    assert not access.due_warning(access.rec("user", UID), time.time()) or access.rec("user", UID)["warned_for"] != access.rec("user", UID)["ends"]


# ---------- repeating reminders ----------
from botcore import personal  # noqa: E402
import personal_routes  # noqa: E402


def test_parse_repeat_phrases():
    ny = ZoneInfo("America/New_York")
    due, rep = personal.parse_repeat("every day at 9am", "none", ny)
    assert rep == "daily" and due.astimezone(ny).hour == 9
    due, rep = personal.parse_repeat("every friday 6pm", "none", ny)
    assert rep == "weekly" and due.astimezone(ny).weekday() == 4 and due.astimezone(ny).hour == 18 and due.timestamp() > time.time()
    due, rep = personal.parse_repeat("12:30 PM", "weekly", ny)
    assert rep == "weekly" and due.astimezone(ny).minute == 30
    assert personal.parse_repeat("in 2h", "none", ny)[1] is None


def test_next_due_keeps_clock_time_across_dst():
    d = {"due": datetime(2026, 3, 7, 14, 0, tzinfo=timezone.utc).timestamp(), "repeat": "daily", "tz": "America/New_York"}
    nxt = datetime.fromtimestamp(personal.next_due(d), timezone.utc).astimezone(ZoneInfo("America/New_York"))
    assert nxt.hour == 9 and nxt.minute == 0 and nxt.timestamp() > time.time()


def test_repeating_reminder_reschedules_after_delivery():
    rid = "test-rep-" + os.urandom(3).hex()
    d = {"id": rid, "user_id": UID, "user_name": "me", "kind": "remind", "text": "drink water", "to_id": UID, "to_name": "me",
         "due": time.time() - 5, "sent": False, "created": time.time(), "repeat": "daily", "tz": "UTC"}
    run(state.db.reminders.insert_one(dict(d)))
    u = DMUser(int(UID))
    try:
        run(personal.deliver(NS(get_user=lambda x: u), d))
        doc = run(state.db.reminders.find_one({"id": rid}))
        assert u.sent and doc["sent"] is False and 86000 < doc["due"] - time.time() <= 86400 and "Repeats every day" in u.sent[0][1]["embed"].footer.text
    finally:
        run(state.db.reminders.delete_one({"id": rid}))


# ---------- request inbox ----------
def test_request_inbox_add_time_dms_and_dismiss(monkeypatch):
    monkeypatch.setattr(access, "fresh", lambda *a: asyncio.sleep(0))
    u = DMUser(int(UID))
    monkeypatch.setattr(state, "BOT", NS(is_ready=lambda: True, get_user=lambda x: u))
    monkeypatch.setattr(state, "PREVIEW_READONLY", False)
    set_trials(True, 86400)
    r = run(access.ensure("user", UID))
    run(access._put("user", UID, {"ext_requested_for": r["ends"], "ext_requested_at": time.time()}))
    assert personal_routes.pending(access.rec("user", UID))
    run(personal_routes.trial_time("user", UID, personal_routes.TimeIn(seconds=604800), {}))
    assert not personal_routes.pending(access.rec("user", UID)) and "added more time" in u.sent[0][0][0]
    r = access.rec("user", UID)
    run(access._put("user", UID, {"ext_requested_for": r["ends"]}))
    run(personal_routes.dismiss_request("user", UID, {}))
    assert not personal_routes.pending(access.rec("user", UID))
    me = NS(user=u, client=NS(get_user=lambda x: None), response=FakeResp())
    run(access.request_extension(me, "user", UID))
    assert "already asked" in me.response.texts[0]
