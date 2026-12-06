import { useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { Server, Crown, Heart, UserCircle, LogOut, Sparkles, Hourglass } from "lucide-react";
import { MeContext, useAuth, avatarUrl, displayName, http } from "@/lib/api";
import { VerifyEmailGate } from "@/components/Gates";
import { Footer } from "@/pages/TosPage";

const NAV = [
  { to: "/", label: "Servers", icon: Server, testid: "nav-servers" },
  { to: "/me", label: "My Overseer", icon: Sparkles, testid: "nav-my-overseer" },
  { to: "/trials", label: "Trials", icon: Hourglass, testid: "nav-trials", owner: true },
  { to: "/owner", label: "Owner", icon: Crown, testid: "nav-owner", owner: true },
  { to: "/account", label: "My account", icon: UserCircle, testid: "nav-account" },
];

const Brand = () => (
  <div className="flex items-center gap-3">
    <div className="h-11 w-11 rounded-2xl bg-[#FFD1DC] border-2 border-[#F5B8C8] grid place-items-center">
      <Heart size={20} className="text-[#C2405E]" fill="#FF8FA3" />
    </div>
    <div>
      <div className="font-fredoka font-semibold text-lg leading-tight">Overseer</div>
      <div className="text-[11px] text-[#8A87A1] font-bold tracking-wider uppercase">bot dashboard</div>
    </div>
  </div>
);

export const Avatar = ({ user, size = 36 }) => {
  const src = avatarUrl(user);
  return src ? <img src={src} alt="" style={{ width: size, height: size }} className="rounded-full object-cover border-2 border-[#E8E6F2]" />
    : <div style={{ width: size, height: size }} className="rounded-full bg-[#EFE9FB] grid place-items-center font-fredoka text-[#8B6FC6]">{displayName(user)[0]?.toUpperCase()}</div>;
};

function NavItems({ me }) {
  return NAV.filter((n) => !n.owner || me.role === "owner").map(({ to, label, icon: Icon, testid }) => (
    <NavLink key={to} to={to} end={to === "/"} data-testid={testid}
      className={({ isActive }) => `flex items-center gap-3 rounded-full px-4 py-2.5 font-fredoka text-[15px] whitespace-nowrap transition-colors duration-200 ${isActive ? "bg-[#FFD1DC] text-[#2D2A3E] font-semibold shadow-[0_3px_0_0_#F5B8C8]" : "text-[#5D5A72] hover:bg-[#F4F1FC]"}`}>
      <Icon size={18} />{label}
    </NavLink>
  ));
}

export default function Layout() {
  const { user: me, signOut } = useAuth();
  const needsVerify = (me.email && !me.email_verified) || (me.role === "owner" && !me.email_verified);
  useEffect(() => {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (me.discord_id && tz && sessionStorage.getItem("overseer_tz") !== tz) {
      http.put("/personal/timezone", { tz }).then(() => sessionStorage.setItem("overseer_tz", tz)).catch(() => {});
    }
  }, [me.discord_id]);
  if (needsVerify) return <VerifyEmailGate />;

  return (
    <MeContext.Provider value={me}>
      <div className="min-h-screen">
        <aside className="hidden md:flex fixed inset-y-0 left-0 w-64 flex-col bg-white border-r-2 border-[#E8E6F2] p-6 gap-8">
          <Brand />
          <nav className="flex flex-col gap-1.5"><NavItems me={me} /></nav>
          <div className="mt-auto flex items-center gap-3 rounded-2xl border-2 border-[#E8E6F2] p-3">
            <Avatar user={me} />
            <div className="min-w-0 flex-1">
              <div className="text-sm font-bold truncate" data-testid="me-name">{displayName(me)}</div>
              <div className="text-[11px] uppercase tracking-wider text-[#8A87A1] font-bold" data-testid="me-role">{me.role === "owner" ? "👑 Overseer" : "member"}</div>
            </div>
            <button data-testid="signout-btn" onClick={signOut} title="Sign out" className="text-[#8A87A1] hover:text-[#C2405E]"><LogOut size={16} /></button>
          </div>
        </aside>
        <header className="md:hidden sticky top-0 z-30 bg-white border-b-2 border-[#E8E6F2] px-4 py-3 space-y-3">
          <div className="flex items-center justify-between"><Brand /><button onClick={signOut} data-testid="signout-btn-mobile"><LogOut size={18} /></button></div>
          <nav className="flex gap-1 overflow-x-auto"><NavItems me={me} /></nav>
        </header>
        <main className="md:ml-64 p-5 sm:p-10 max-w-[1400px]"><Outlet /><Footer /></main>
      </div>
    </MeContext.Provider>
  );
}
