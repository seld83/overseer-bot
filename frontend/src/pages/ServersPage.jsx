import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Users, Settings2, Bot, ExternalLink } from "lucide-react";
import { useApi, useMe, errMsg } from "@/lib/api";
import { Badge, Empty } from "@/components/kit";
import { startDiscordConnect } from "@/components/Gates";

export function BotStatusCard({ status }) {
  if (!status) return null;
  return (
    <div data-testid="bot-status-card" className="taffy-card p-6 flex flex-wrap items-center gap-5 fade-up">
      {status.avatar ? <img src={status.avatar} alt="" className="h-14 w-14 rounded-2xl border-2 border-[#E8E6F2]" />
        : <div className="h-14 w-14 rounded-2xl bg-[#EFE9FB] grid place-items-center"><Bot className="text-[#B19CD9]" /></div>}
      <div className="flex-1 min-w-[200px]">
        <div className="flex items-center gap-2">
          <span className={`h-3 w-3 rounded-full ${status.online ? "bg-[#95D5B2]" : "bg-[#F4A261]"}`} />
          <span className="font-fredoka text-lg" data-testid="bot-status-text">{status.online ? `${status.name} is online${status.preview_mode ? " · preview (read-only)" : ""}` : "Bot is offline"}</span>
        </div>
        <p className="text-sm text-[#8A87A1] mt-0.5">
          {status.online && status.preview_mode ? "Preview copy (read-only): you see live data here, but nothing is posted to Discord and the bot never answers from the preview. Your live bot at overseerbot.xyz does the talking."
            : status.online ? `${status.guild_count} servers · ${status.latency_ms}ms ping`
            : status.token_configured ? "The bot token is set but the bot couldn't connect. Check the token and enable the Members + Message Content intents."
              : "Add your Discord bot token to bring Taffy online."}
        </p>
      </div>
      {status.invite_url && (
        <a data-testid="bot-invite-link" href={status.invite_url} target="_blank" rel="noreferrer" className="taffy-btn btn-mint">
          <ExternalLink size={16} /> Invite to a server
        </a>
      )}
    </div>
  );
}

export default function ServersPage() {
  const api = useApi();
  const me = useMe();
  const [status, setStatus] = useState(null);
  const [guilds, setGuilds] = useState(null);

  const load = () => {
    api.get("/bot/status").then((r) => setStatus(r.data)).catch(() => {});
    api.get("/guilds").then((r) => setGuilds(r.data)).catch((e) => toast.error(errMsg(e)));
  };
  useEffect(load, [api]); // eslint-disable-line react-hooks/exhaustive-deps


  return (
    <div className="space-y-8">
      <div className="fade-up">
        <p className="label-tiny">Overview</p>
        <h1 className="font-fredoka text-4xl sm:text-5xl font-semibold tracking-tight mt-1">Your servers</h1>
        <p className="text-[#8A87A1] mt-1">Servers you're in that have Overseer.</p>
      </div>
      <BotStatusCard status={status} />
      {!me.discord_id && (
        <div data-testid="connect-discord-banner" className="taffy-card p-6 flex flex-wrap items-center gap-4 border-[#5865F2]">
          <div className="flex-1 min-w-[240px]">
            <div className="font-fredoka text-lg">Connect Discord to manage the servers you own</div>
            <p className="text-sm text-[#8A87A1]">Server access comes from Discord. Once connected, Taffy's Corner (and any server you own) shows up below with full controls.</p>
          </div>
          <button data-testid="connect-discord-banner-btn" onClick={startDiscordConnect} className="taffy-btn text-white" style={{ background: "#5865F2" }}>Connect Discord</button>
        </div>
      )}
      {guilds && guilds.length === 0 && me.role !== "owner" && <Empty>No servers to show yet. You'll see the servers you're in that have Overseer. If you own one, you get full control of it here.</Empty>}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        {(guilds || []).map((g, i) => (
          <div key={g.id} data-testid={`server-card-${g.id}`} className="taffy-card p-6 flex flex-col gap-5 fade-up" style={{ animationDelay: `${i * 60}ms` }}>
            <div className="flex items-center gap-4">
              {g.icon ? <img src={g.icon} alt="" className="h-14 w-14 rounded-2xl" />
                : <div className="h-14 w-14 rounded-2xl bg-[#FFD1DC] grid place-items-center font-fredoka text-xl">{g.name[0]}</div>}
              <div className="min-w-0">
                <div className="font-fredoka text-lg truncate">{g.name}</div>
                <div className="flex items-center gap-1.5 text-sm text-[#8A87A1]"><Users size={14} />{g.member_count} members</div>
              </div>
            </div>
            <div className="flex gap-2 mt-auto">
              <Link to={["owner", "edit", "mod"].includes(g.access) ? `/servers/${g.id}` : `/community/${g.id}`} data-testid={`manage-server-${g.id}`} className="taffy-btn btn-primary flex-1 justify-center">
                <Settings2 size={16} /> {{ owner: "Manage", edit: "Manage", mod: "Moderate", setup: "View server", community: "View server" }[g.access]}
              </Link>
            </div>
          </div>
        ))}
      </div>
      
    </div>
  );
}
