import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { S, Footer } from "@/pages/TosPage";

export default function PrivacyPage() {
  return (
    <div className="min-h-screen bg-[#F9F8FF] p-6 sm:p-12">
      <div className="max-w-3xl mx-auto taffy-card p-8 sm:p-12 space-y-6 fade-up" data-testid="privacy-page">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-[#8A87A1]"><ArrowLeft size={15} /> Back</Link>
        <h1 className="font-fredoka text-4xl font-semibold">Privacy Policy</h1>
        <p className="text-xs text-[#8A87A1]">Last updated June 2026</p>
        <S t="1. Who we are">Overseer is a Discord bot and dashboard run by seld83. This page explains what Overseer stores, why, who can see it and how long it's kept.</S>
        <S t="2. Dashboard accounts">
          <p>We store your login name, an optional email (only for password resets and sign-in codes) and your password as a one-way bcrypt hash — nobody, including the bot owner, can read your password.</p>
          <p>When you press "Connect to Discord" we receive your Discord user ID, name, avatar and the list of servers you're in (Discord scopes <b>identify</b> and <b>guilds</b>). We never get your Discord password, email or messages.</p>
          <p>Each login records the time, IP address and an approximate location (city/country) so account takeovers and abuse can be spotted. Only the bot owner sees this login log.</p>
        </S>
        <S t="3. What the bot stores about server members">
          <p><b>Per server:</b> message count, coins, streaks, XP (if the server turns levels on), birthday month and day (only if you save one), shop purchases and warnings the bot or staff gave you.</p>
          <p><b>Automod:</b> the bot reads messages only to check them against the server's blocked words and spam rules. Message text is not stored in our database. When a message is removed, the server's own mod-log channel shows it behind a spoiler so that server's staff can review it.</p>
          <p><b>Tickets:</b> when a ticket closes, its transcript is saved for that server and posted in its private transcript channel. Only that server's owner can read transcripts in the dashboard.</p>
          <p><b>Purge backups:</b> messages removed with /purge are kept for 4 weeks so staff can undo mistakes, then deleted automatically.</p>
          <p><b>Server backups:</b> roles, channels, permissions and bot settings (never messages). Only the server owner can see or restore them.</p>
          <p><b>DMs to the bot:</b> if you DM Overseer, your message (and any files) is delivered to the owner and admins of the server you choose, so they can reply.</p>
        </S>
        <S t="4. Who can see what">
          <p>A server's settings, members, warnings, transcripts, backups, DMs and activity are visible only to that server's owner and the helpers the owner picks. The bot owner cannot read other servers' data — they can only see that a server uses the bot, message its owner and remove the bot.</p>
          <p>We don't sell or share your data, and we don't use it for ads.</p>
        </S>
        <S t="5. How long we keep it">Account data stays until the account is deleted. Server stats events are deleted after 1 year and purge backups after 4 weeks. Everything else stays while the bot is in the server; ask the server owner or the bot owner to delete it sooner.</S>
        <S t="6. Your choices">You can disconnect Discord or remove your email from your account page at any time, and remove your birthday with /birthday remove. To delete your account or the data about you in a server, contact seld83 on Discord.</S>
        <Footer />
      </div>
    </div>
  );
}
