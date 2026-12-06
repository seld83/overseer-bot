import { NavLink, Navigate, useParams } from "react-router-dom";
import { Crown } from "lucide-react";
import { useAuth } from "@/lib/api";
import AllowlistCard from "@/pages/AllowlistCard";
import OverseerServers from "@/pages/OverseerServers";
import TeamPage from "@/pages/TeamPage";
import SettingsPage from "@/pages/SettingsPage";
import ActivityPage from "@/pages/ActivityPage";
import OverseerInboxPage from "@/pages/OverseerInboxPage";

const Approval = () => <div className="space-y-6"><AllowlistCard /><OverseerServers /></div>;
const SECTIONS = [
  ["servers", "Servers & approval", Approval], ["inbox", "Inbox", OverseerInboxPage], ["logins", "Logins", TeamPage, true],
  ["activity", "Login activity", ActivityPage], ["settings", "Bot settings", SettingsPage],
];

export default function OwnerPage() {
  const { section = "servers" } = useParams();
  const { user: me } = useAuth();
  if (me.role !== "owner") return <Navigate to="/" replace />;
  const items = SECTIONS.filter((s) => !s[3] || me.show_logins);
  const cur = items.find((s) => s[0] === section) || items[0];
  const Comp = cur[2];
  return (
    <div className="space-y-6">
      <div className="fade-up">
        <p className="label-tiny flex items-center gap-1"><Crown size={12} /> Overseer only</p>
        <h1 className="font-fredoka text-4xl sm:text-5xl font-semibold tracking-tight">Owner</h1>
      </div>
      <nav data-testid="owner-menu" className="flex flex-wrap gap-1.5 bg-white border-2 border-[#E8E6F2] rounded-3xl p-1.5 w-fit">
        {items.map(([k, label]) => (
          <NavLink key={k} to={`/owner/${k}`} data-testid={`owner-tab-${k}`}
            className={`rounded-full px-4 py-2 font-fredoka text-[14px] transition-colors duration-200 ${cur[0] === k ? "bg-[#FFD1DC] text-[#2D2A3E]" : "text-[#5D5A72] hover:bg-[#F4F1FC]"}`}>{label}</NavLink>
        ))}
      </nav>
      <section key={cur[0]} className="fade-up"><Comp /></section>
    </div>
  );
}
