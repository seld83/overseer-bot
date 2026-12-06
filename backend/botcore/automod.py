import re
import time
from collections import defaultdict
from urllib.parse import urlparse

import discord
from discord.ext import commands

from .actions import apply_warning
from .state import authorized, get_config, get_words, log_embed, modlog, track
from .wordlist import find_hit

INVITE_RE = re.compile(r"(discord\.gg|discord(?:app)?\.com/invite)/\w+", re.I)
URL_RE = re.compile(r"https?://[^\s<>]+", re.I)
CUSTOM_EMOJI = re.compile(r"<a?:\w+:\d+>")
UNICODE_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\U0001F1E6-\U0001F1FF]")
STRIKES: dict = defaultdict(list)


def add_strike(key) -> int:
    t = time.time()
    STRIKES[key] = [x for x in STRIKES[key] if t - x < 3600] + [t]
    return len(STRIKES[key])


def max_run(tokens):
    best, run = 0, 0
    for a, b in zip([None] + tokens, tokens):
        run = run + 1 if a == b else 1
        best = max(best, run)
    return best


async def safe_delete(msg, rule=""):
    if rule:
        await track(msg.guild.id, "automod", rule)
    try:
        await msg.delete()
    except discord.HTTPException:
        pass


CUSTOM_EMOJI_RE = re.compile(r"<a?:\w{2,32}:\d{15,21}>")
UNICODE_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B50\U00002B55\U0000203C\U00002049\U00003030\U0000303D\U00003297\U00003299]")
GIF_HOSTS = ["tenor.com", "giphy.com", "klipy.com", "media.discordapp.net", "cdn.discordapp.com", "imgur.com"]


class AutoMod(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def notice(self, msg, text, secs):
        try:
            await msg.channel.send(f"{msg.author.mention} {text}", delete_after=secs,
                                   allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild or not isinstance(msg.author, discord.Member) or not authorized(msg.guild.id):
            return
        cfg = await get_config(msg.guild.id)
        if not cfg["features"].get("automod"):
            return
        a, me = msg.author, msg.guild.me
        if a.id == msg.guild.owner_id or a.guild_permissions.administrator or (me and a.top_role >= me.top_role) \
                or str(cfg["roles"].get("admin_role") or "-") in {str(r.id) for r in a.roles}:
            return
        am = cfg["automod"]
        here = {str(msg.channel.id), str(getattr(msg.channel, "category_id", "") or ""),
                str(getattr(msg.channel, "parent_id", "") or "")} - {""}
        ign = lambda rule: bool(here & set(cfg["ignored"].get(rule, [])))  # noqa: E731
        secs = int(am.get("notice_delete_seconds", 10))
        text = msg.content or ""
        g, author = msg.guild, msg.author

        if am.get("block_stickers") and not ign("stickers") and msg.stickers:
            await safe_delete(msg, "stickers")
            return await self.notice(msg, "stickers aren't allowed here.", secs)
        if am.get("block_emojis") and not ign("emojis") and (CUSTOM_EMOJI_RE.search(text) or UNICODE_EMOJI_RE.search(text)):
            await safe_delete(msg, "emojis")
            return await self.notice(msg, "emotes aren't allowed here.", secs)

        if am.get("block_words") and not ign("words") and text:
            adult = bool(here & set(cfg.get("adult_channels", [])))
            plain = re.sub(r"\d{15,21}", " ", CUSTOM_EMOJI_RE.sub(" ", re.sub(r"<(?:@[!&]?|#)\d{15,21}>|<t:\d+(?::\w)?>", " ", text)))
            hit = find_hit(plain, await get_words(g.id), adult) if plain.strip() else None
            if hit:
                await safe_delete(msg, "words")
                await modlog(g, log_embed("🚫 Blocked word", f"{author.mention} in {msg.channel.mention}", color=0xFF8FA3,
                                          Word=f"||{hit['word']}||", Category=hit.get("category", ""),
                                          Message=f"||{text[:900]}||"))
                await apply_warning(g, author, "Use of a blocked word", offense=hit["word"],
                                    slur=hit.get("category") == "slur", channel=msg.channel, source="automod")
                return

        if am.get("mass_ping") and not ign("mass_ping"):
            protected = set(cfg["roles"].get("ping_protected", []))
            pinged = msg.mention_everyone or "@everyone" in text or "@here" in text \
                or any(str(r) in protected for r in msg.raw_role_mentions)
            p = author.guild_permissions
            admin_ids = {cfg["roles"].get("admin_role")} - {""}
            is_admin = p.administrator or any(str(r.id) in admin_ids for r in author.roles)
            if pinged and not is_admin:
                await safe_delete(msg, "mass_ping")
                await self.notice(msg, "only the owner and admins can ping everyone.", secs)
                return await modlog(g, log_embed("📢 Mass ping blocked", f"{author.mention} in {msg.channel.mention}",
                                                 Message=text[:900]))

        if am.get("invites") and not ign("invites") and INVITE_RE.search(text):
            await safe_delete(msg, "invites")
            await self.notice(msg, "invite links aren't allowed here.", secs)
            return await modlog(g, log_embed("🔗 Invite blocked", f"{author.mention} in {msg.channel.mention}"))

        if am.get("links") and not ign("links"):
            allow = [d.lower() for d in am.get("link_allowlist", [])]
            if cfg["features"].get("gifs"):
                allow += GIF_HOSTS
            for u in URL_RE.findall(text):
                host = (urlparse(u).hostname or "").lower()
                if not any(host == d or host.endswith("." + d) for d in allow):
                    await safe_delete(msg, "links")
                    await self.notice(msg, "links aren't allowed here.", secs)
                    return await modlog(g, log_embed("🔗 Link blocked", f"{author.mention} in {msg.channel.mention}",
                                                     Link=u[:200]))

        if am.get("mentions") and not ign("mentions"):
            allow = set(cfg["roles"].get("mention_allowlist", []))
            if not any(str(r.id) in allow for r in author.roles) and str(author.id) not in allow:
                count = len(set(msg.raw_mentions)) + len(set(msg.raw_role_mentions)) + (5 if msg.mention_everyone else 0)
                if count >= int(am.get("mention_limit", 5)):
                    await safe_delete(msg, "mentions")
                    await apply_warning(g, author, "Mass mentions", channel=msg.channel, source="automod")
                    return

        if am.get("spam") and not ign("spam") and text:
            key = (g.id, author.id)
            letters = int(am.get("letter_repeat", 25))
            stripped = UNICODE_EMOJI.sub("", CUSTOM_EMOJI.sub("", text)).strip()
            longest = max((len(t) for t in text.split()), default=0)
            limit = int(am.get("spam_char_limit", 100))
            if re.search(rf"(\S)(?:\s*\1){{{letters - 1},}}", text, re.I):
                await safe_delete(msg)
                await self.notice(msg, "no spamming", secs)
                return await self._after_strike(msg, key, am, deleted=True)
            if len(text) >= limit and (not stripped or longest >= limit):
                await safe_delete(msg)
                await self.notice(msg, "no spamming", secs)
                return await self._after_strike(msg, key, am, deleted=True)
            tokens = [t.lower() for t in re.findall(r"\S+", text)]
            if max_run(tokens) >= int(am.get("word_repeat", 5)):
                await self.notice(msg, "no spamming.", secs)
                return await self._after_strike(msg, key, am, deleted=False)

        if am.get("caps") and not ign("caps"):
            letters_only = [c for c in CUSTOM_EMOJI.sub("", text) if c.isalpha()]
            if len(letters_only) >= int(am.get("caps_min_length", 12)):
                pct = 100 * sum(c.isupper() for c in letters_only) / len(letters_only)
                if pct >= int(am.get("caps_percent", 70)):
                    await safe_delete(msg, "caps")
                    await self.notice(msg, "please don't use excessive caps.", secs)

    async def _after_strike(self, msg, key, am, deleted):
        await track(msg.guild.id, "automod", "spam")
        n = add_strike(key)
        if not deleted and n >= int(am.get("spam_delete_after", 6)):
            await safe_delete(msg)
        if n >= int(am.get("spam_warn_after", 10)):
            STRIKES.pop(key, None)
            await apply_warning(msg.guild, msg.author, "Repeated spamming", channel=msg.channel, source="automod")
        await modlog(msg.guild, log_embed("🧹 Spam", f"{msg.author.mention} in {msg.channel.mention}",
                                          Strikes=n, Deleted="yes" if deleted or n >= int(am.get("spam_delete_after", 6)) else "no"))


async def setup(bot):
    await bot.add_cog(AutoMod(bot))
