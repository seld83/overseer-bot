import { useRef, useState } from "react";
import { toast } from "sonner";
import { Copy, Upload, Save, KeyRound } from "lucide-react";
import { Card, Field, Badge, ToggleRow } from "@/components/kit";
import { Avatar } from "@/components/Layout";
import { startDiscordConnect } from "@/components/Gates";
import { useApi, useAuth, errMsg } from "@/lib/api";
import { THEMES, applyTheme } from "@/lib/theme";

export default function AccountPage() {
  const api = useApi();
  const { user, setUser, refresh, signOut } = useAuth();
  const [del, setDel] = useState({ open: false, password: "", confirm: "" });
  const disconnect = async () => {
    if (!window.confirm("Disconnect Discord from this account? You'll lose access to your servers here until you connect again.")) return;
    try { await api.delete("/discord"); setUser({ ...user, discord_id: null, discord_name: null, discord_avatar: null }); toast.success("Discord disconnected"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const deleteMe = async (e) => {
    e.preventDefault();
    try { await api.post("/auth/me/delete", { password: del.password, confirm: del.confirm }); toast.success("Your account was deleted"); signOut(); }
    catch (er) { toast.error(errMsg(er)); }
  };
  const [p, setP] = useState({ username: user.username || "", email: user.email || "" });
  const [pw, setPw] = useState({ current: "", new: "", confirm: "" });
  const file = useRef(null);
  const [theme, setTheme] = useState(localStorage.getItem("overseer_theme") || "taffy");

  const saveProfile = async () => {
    try { const r = await api.patch("/auth/profile", p); setUser(r.data); toast.success(r.data.email && !r.data.email_verified ? "Saved — check your email for a code" : "Saved"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const savePw = async (e) => {
    e.preventDefault();
    try { await api.post("/auth/password", pw); setPw({ current: "", new: "", confirm: "" }); toast.success("Password changed"); }
    catch (er) { toast.error(errMsg(er)); }
  };
  const upload = async (ev) => {
    const f = ev.target.files?.[0];
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try { await api.post("/auth/avatar", fd); await refresh(); setUser((u) => ({ ...u, has_avatar: true, avatar_v: Date.now() })); toast.success("Picture updated"); }
    catch (e) { toast.error(errMsg(e)); }
  };

  return (
    <div className="space-y-8">
      <div className="fade-up"><p className="label-tiny">Account</p><h1 className="font-fredoka text-4xl sm:text-5xl font-semibold tracking-tight mt-1">My account</h1></div>
      <div className="grid xl:grid-cols-2 gap-6 items-start">
        <Card title="Profile" testid="profile-card">
          <div className="flex items-center gap-4 mb-6">
            <Avatar user={user} size={72} />
            <div>
              <input ref={file} type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={upload} data-testid="avatar-file-input" />
              <button data-testid="avatar-upload-btn" onClick={() => file.current.click()} className="taffy-btn btn-ghost"><Upload size={15} /> Change picture</button>
            </div>
          </div>
          <div className="rounded-xl bg-[#F9F8FF] border-2 border-[#E8E6F2] p-3 mb-5 flex items-center justify-between gap-3">
            <div><div className="label-tiny">Your user ID</div><div className="font-bold font-mono" data-testid="my-user-id">{user.user_id}</div></div>
            <button data-testid="copy-user-id" onClick={() => { navigator.clipboard.writeText(user.user_id); toast.success("Copied — send it to the owner"); }} className="taffy-btn btn-mint text-xs"><Copy size={13} /> Copy</button>
          </div>
          <div className="space-y-4">
            <Field label="Username"><input data-testid="profile-username" className="taffy-input" value={p.username} onChange={(e) => setP({ ...p, username: e.target.value })} /></Field>
            <Field label="Email" hint={user.email ? (user.email_verified ? "Verified ✓" : "Not verified yet") : "Optional for viewers"}>
              <input data-testid="profile-email" type="email" className="taffy-input" value={p.email} onChange={(e) => setP({ ...p, email: e.target.value })} />
            </Field>
            <button data-testid="profile-save" onClick={saveProfile} className="taffy-btn btn-primary"><Save size={15} /> Save profile</button>
          </div>
        </Card>
        <div className="space-y-6">
          <Card title="Change password" testid="password-card">
            <form onSubmit={savePw} className="space-y-4">
              <Field label="Current password"><input data-testid="pw-current" type="password" required className="taffy-input" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></Field>
              <Field label="New password"><input data-testid="pw-new" type="password" required className="taffy-input" value={pw.new} onChange={(e) => setPw({ ...pw, new: e.target.value })} /></Field>
              <Field label="New password again"><input data-testid="pw-confirm" type="password" required className="taffy-input" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} /></Field>
              <button data-testid="pw-save" className="taffy-btn btn-primary"><KeyRound size={15} /> Change password</button>
            </form>
          </Card>
          <Card title="Colour theme" subtitle="Changes the dashboard colours on this device. Pictures keep their real colours." testid="theme-card">
            <div className="flex flex-wrap gap-2">
              {THEMES.map(([k, label, pal]) => (
                <button key={k} type="button" data-testid={`theme-${k}`} onClick={() => { applyTheme(k); setTheme(k); }}
                  className={`flex items-center gap-2 rounded-full border-2 px-3 py-1.5 text-sm font-bold transition-transform hover:-translate-y-0.5 ${theme === k ? "border-[#2D2A3E]" : "border-[#E8E6F2]"}`}>
                  <span className="h-4 w-4 rounded-full" style={{ background: `linear-gradient(135deg, ${pal.pink}, ${pal.accent})` }} />{label}
                </button>
              ))}
            </div>
          </Card>
          {user.role === "owner" && (
            <Card title="Overseer menu" testid="overseer-menu-card">
              <ToggleRow label="Show the Logins page" testid="show-logins-toggle" checked={!!user.show_logins_pref}
                hint={user.approval_required ? "It always shows while servers need your permission. This keeps it visible when you turn that off." : "Hidden while servers don't need your permission. Turn this on to bring it back."}
                onChange={async (v) => { try { const r = await api.put("/auth/me/prefs", { show_logins: v }); setUser({ ...user, ...r.data }); } catch (e) { toast.error(errMsg(e)); } }} />
            </Card>
          )}
          <Card title="Discord" testid="discord-card">
            {user.discord_id ? (
              <div className="flex items-center gap-3">
                {user.discord_avatar && <img src={user.discord_avatar} alt="" className="h-10 w-10 rounded-full" />}
                <div className="flex-1"><div className="font-bold" data-testid="discord-name">{user.discord_name}</div><Badge tone="mint">connected</Badge></div>
                <button data-testid="discord-reconnect" onClick={startDiscordConnect} className="taffy-btn btn-ghost text-xs">Reconnect</button>
                <button data-testid="discord-disconnect" onClick={disconnect} className="taffy-btn btn-danger text-xs">Disconnect</button>
              </div>
            ) : <button data-testid="discord-connect" onClick={startDiscordConnect} className="taffy-btn text-white" style={{ background: "#5865F2" }}>Connect Discord</button>}
          </Card>
          {user.role !== "owner" && (
            <Card title="Delete account" subtitle="Removes your Overseer login for good. Your Discord account and servers aren't touched." testid="delete-account-card">
              {!del.open ? <button data-testid="delete-account-open" onClick={() => setDel({ ...del, open: true })} className="taffy-btn btn-danger">Delete my account</button> : (
                <form onSubmit={deleteMe} className="space-y-3">
                  {user.has_password
                    ? <Field label="Your password"><input data-testid="delete-account-password" type="password" required className="taffy-input" value={del.password} onChange={(e) => setDel({ ...del, password: e.target.value })} /></Field>
                    : <Field label="Type DELETE to confirm"><input data-testid="delete-account-confirm" required className="taffy-input" value={del.confirm} onChange={(e) => setDel({ ...del, confirm: e.target.value })} /></Field>}
                  <div className="flex gap-2">
                    <button data-testid="delete-account-submit" className="taffy-btn btn-danger">Delete forever</button>
                    <button type="button" data-testid="delete-account-cancel" onClick={() => setDel({ open: false, password: "", confirm: "" })} className="taffy-btn btn-ghost">Cancel</button>
                  </div>
                </form>
              )}
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
