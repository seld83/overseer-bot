# Overseer

Overseer is an all-in-one Discord bot (moderation, AutoMod, tickets, leveling, coins, games, birthdays, applications, 18+ ID verification and secret messages) with a web dashboard.

* `backend/` — FastAPI dashboard API and the Discord bot (`backend/botcore`), MongoDB storage
* `frontend/` — React dashboard

This repository is public **for viewing and verification only** — see [LICENSE](LICENSE). To report a security problem, see [SECURITY.md](SECURITY.md).

## Security model — what is and isn't protected

Security does not depend on anything secret in this code. All secrets (bot token, database URL, JWT secret, encryption key, OAuth secrets) come from environment variables; see `backend/.env.example`.

### ID images (18+ verification tickets) and `/upload` secret messages

What Overseer does:

* The member's original message with the file is deleted as soon as the bot has downloaded its own copy.
* Files are checked by their **content** (not the file name). ID images must be PNG, JPEG, GIF or WEBP, max 10 MB, and are re-saved by the bot, which strips EXIF metadata including GPS location.
* The bot's copy is stored **encrypted** (Fernet, key from the `ADULT_IMAGE_KEY` environment variable). The Discord attachment URL is never stored or logged.
* Images are only ever shown in an **ephemeral** reply (visible to one person) — never posted in a channel.
* Every button press checks permission on the server, inside the bot. Hiding a button is never relied on.
* For ID images, one admin can open an image **once**; the claim is a single atomic database operation, so two fast clicks can't both get it. The uploader can re-open their own image.
* Expiry times are stored in the database and a cleanup job deletes data on time, even after a restart. The button message is removed afterwards.
* Button IDs are random and contain no names or user IDs. Presses without a matching record do nothing useful.
* ID images are never included in ticket transcripts, logs or backups.

What Overseer **cannot** protect against:

* **Discord can see the images.** They are uploaded to Discord by the member and shown back through Discord, so Discord (and anyone who can read Discord's systems) can access them.
* **Screenshots, screen recording, "save image" and phone cameras cannot be blocked.** Discord does not let bots prevent this. A watermark with the viewer's name, a single view and a short time limit are the strongest deterrents available.
* The original upload exists on Discord's servers for the moment before the bot deletes it, and Discord's CDN may keep cached copies for a while afterwards.
* An ephemeral message can be dismissed by the viewer at any time; Overseer can't detect when someone looks away or closes the app. Deleting the ephemeral message relies on Discord's 15-minute interaction token, so if the bot restarts during a view, that one view may stay until the viewer dismisses it.
* Anyone with server Administrator permission, the server owner and the bot operator can access these features by design.
* Someone with access to the server running the bot (and its environment variables) could decrypt stored files.

### The rest of the bot

* Every command and button checks permissions on the server, every time (admin / staff / owner checks inside the bot, plus per-command limits set by the owner).
* Moderation and AutoMod never act on the server owner, admins, bots, or anyone at/above the bot's top role.
* Ticket channels are visible only to the ticket owner and staff.
* Leveling has a per-user XP cooldown; only admins can change XP or coins.
* Bot messages never let user text trigger `@everyone`, `@here` or role pings unless the feature needs a ping.
* All commands, buttons and forms are rate limited per user.
* Dashboard access comes from the member's real Discord permissions; sensitive settings are server-owner-only.

### Personal app (added to someone's own Discord account)

* `/upload`, `/trivia`, `/jeopardy`, `/remind`, `/capsule`, `/duel`, `/time`, `/settime`, `/todo`, `/palette`, `/purge`, `/8ball`, `/coinflip`, `/roll` and `/wyr` work in DMs, group chats and servers Overseer isn't in. Coins and XP only count inside servers Overseer is in.
* Outside servers Overseer is in, Discord only lets an app answer the commands people use — it can't read chat, see members or roles, or delete other people's messages. So there `/upload` targets people (and roles picked from the @ list), Jeopardy answers go through an **Answer** button, and `/purge` only works in servers Overseer is in (Manage Messages required) or in your own DM with Overseer, where it deletes Overseer's messages.
* `/purge` stores nothing: matching messages are deleted and a transcript (plus attached files up to 8 MB) is DMed to the person who ran it.
* Trials and bans (owner only, off by default): a new server or new personal user can get a timed trial; servers Overseer was already in, and their members, are never timed. Bans apply immediately everywhere; banning a server owner makes Overseer leave their servers and leave again if re-added.

## What Overseer stores (and what it doesn't)

Overseer is built to keep as little as possible. Everything below lives in the operator's own MongoDB database and nowhere else.

* **Stored, because features need it:** server settings, levels/XP and coins, warnings and moderation logs a server turns on, tickets and their text transcripts, birthdays you add, reminders/time capsules/to-dos you create, your time zone if you set one, and trial/ban records.
* **Stored briefly, encrypted:** ID images (deleted after one view or 23 hours) and `/upload` secret messages (deleted when all views are used, when the sender deletes them, or after 7 days).
* **Never stored:** ID images in transcripts or backups, full birth dates from ID checks, Discord attachment links of ID images, `/purge`d messages (the transcript only goes to the person who ran it), passwords in plain text, or Discord tokens.
* Dashboard accounts store a username, an optional email and a hashed password. Discord login saves only your Discord ID, name, avatar and the list of servers you're in (to show which ones you can manage). The Discord login token is used once and never saved.

## Running it

You need Python 3.11, Node 20, MongoDB and a Discord application. Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env`, fill in your own values, then run the backend with `uvicorn server:app` and the frontend with `yarn start`.
