import discord

PRESETS = {
    "cozy": {"name": "Cozy community", "roles": [("Member", "#FFD1DC"), ("Regular", "#C8A2C8"), ("Helper", "#95D5B2")],
             "layout": [("📌 Info", ["rules", "announcements", "get-ur-roles"]), ("💬 Chat", ["general", "media", "memes", "bot-commands"]), ("🔊 Voice", ["#Lounge", "#Chill vc"])]},
    "gaming": {"name": "Gaming squad", "roles": [("Gamer", "#7BC8F6"), ("LFG", "#FFD166"), ("Streamer", "#B19CD9")],
               "layout": [("📌 Info", ["rules", "announcements"]), ("🎮 Games", ["general", "looking-for-group", "clips", "game-news"]), ("🔊 Voice", ["#Squad 1", "#Squad 2", "#AFK"])]},
    "art": {"name": "Art & music", "roles": [("Artist", "#FF8FA3"), ("Musician", "#95D5B2"), ("Commissions open", "#FFD166")],
            "layout": [("📌 Info", ["rules", "announcements"]), ("🎨 Studio", ["your-art", "your-music", "wips", "feedback", "commissions"]), ("🔊 Voice", ["#Drawing stream"])]},
    "study": {"name": "Study group", "roles": [("Student", "#A0D7FF"), ("Tutor", "#95D5B2")],
              "layout": [("📌 Info", ["rules", "resources"]), ("📚 Study", ["homework-help", "notes", "focus-goals", "off-topic"]), ("🔊 Voice", ["#Study room 1", "#Study room 2"])]},
    "events": {"name": "Events & giveaways", "roles": [("Events ping", "#FFD166"), ("Giveaway ping", "#FF8FA3")],
               "layout": [("📌 Info", ["rules", "announcements"]), ("🎉 Events", ["events", "giveaways", "event-chat", "suggestions"]), ("🔊 Voice", ["#Event stage"])]},
}


async def apply_preset(guild: discord.Guild, key: str) -> dict:
    p = PRESETS[key]
    made = {"roles": [], "channels": []}
    for name, color in p["roles"]:
        if not discord.utils.get(guild.roles, name=name):
            await guild.create_role(name=name, colour=discord.Colour(int(color[1:], 16)), reason=f"Overseer preset: {p['name']}")
            made["roles"].append(name)
    for cat_name, chans in p["layout"]:
        cat = discord.utils.get(guild.categories, name=cat_name) or await guild.create_category(cat_name, reason="Overseer preset")
        for c in chans:
            voice = c.startswith("#")
            name = c[1:] if voice else c
            pool = cat.voice_channels if voice else cat.text_channels
            if any(x.name.lower() == name.lower() for x in pool) or (not voice and discord.utils.get(guild.text_channels, name=name)):
                continue
            await (cat.create_voice_channel(name) if voice else cat.create_text_channel(name))
            made["channels"].append(("🔊 " if voice else "#") + name)
    return made
