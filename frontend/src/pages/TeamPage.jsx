import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy, Link2, Trash2, Search, ShieldCheck } from "lucide-react";
import { Card, Field, Badge, Empty } from "@/components/kit";
import { Avatar } from "@/components/Layout";
import { useApi, useMe, errMsg, displayName } from "@/lib/api";

const ROLES = ["viewer", "owner"];
const LABEL = { owner: "Overseer", viewer: "Member account" };
const TYPES = { server_owner: "Server member" };
const TYPE_HINT = { server_owner: "Once they connect Discord, they manage the servers they own, admin or moderate — exactly as far as their Discord permissions allow." };

export default function TeamPage() {
  const api = useApi();
  const me = useMe();
  const [users, setUsers] = useState([]);
  const [invites, setInvites] = useState([]);
  const [q, setQ] = useState("");
  const [form, setForm] = useState({ username: "", account_type: "server_owner" });
  const [link, setLink] = useState("");
  const [reset, setReset] = useState(null);

  const load = (query = q) => {
    api.get("/users", { params: { q: query } }).then((r) => setUsers(r.data.users)).catch((e) => toast.error(errMsg(e)));
    api.get("/invites").then((r) => setInvites(r.data)).catch(() => {});
  };
  useEffect(() => { load(""); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const create = async (e) => {
    e.preventDefault();
    try { const r = await api.post("/invites", form); setLink(r.data.url); toast.success("Secure link created — it expires in 5 minutes"); setForm({ ...form, username: "" }); load(); }
    catch (err) { toast.error(errMsg(err)); }
  };
  const copy = async (u) => {
    try { await navigator.clipboard.writeText(u); }
    catch { const t = document.createElement("textarea"); t.value = u; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); }
    toast.success("Link copied to clipboard");
  };
  const act = async (u, kind) => {
    const name = u.username || u.email;
    try {
      if (kind === "delete") { if (!window.confirm(`Delete ${name}'s account for good?`)) return; await api.delete(`/users/${u.user_id}`); toast.success("Account deleted"); }
      if (kind === "reset") { const r = await api.post(`/users/${u.user_id}/reset-link`); setReset({ url: r.data.url, name }); toast.success("Reset link made — it works for 30 minutes"); }
      if (kind === "signout") { await api.post(`/users/${u.user_id}/signout`); toast.success(`${name} was signed out everywhere`); }
      if (kind === "disable") { await api.post(`/users/${u.user_id}/disable`, { disabled: !u.disabled }); toast.success(u.disabled ? "Account re-enabled" : "Account disabled"); }
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const setRole = async (u, role) => {
    try { await api.patch(`/users/${u.user_id}/role`, { role }); toast.success("Role updated"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  if (me.role !== "owner") return <Empty>Only the Overseer can create logins.</Empty>;

  return (
    <div className="space-y-8">
      <div className="fade-up">
        <p className="label-tiny">Access</p>
        <h1 className="font-fredoka text-4xl sm:text-5xl font-semibold tracking-tight mt-1">Team & logins</h1>
      </div>
      <div className="grid xl:grid-cols-[420px_1fr] gap-6 items-start">
        <Card title="Create a login" subtitle="You pick a display name and type — no email needed. They open a private one-time link (expires in 5 minutes or once used), set a password and can add an email if they want." testid="invite-card">
          <form onSubmit={create} className="space-y-4">
            <Field label="Display name (their login name)" hint="3-32 letters, numbers, _ or .">
              <input data-testid="invite-identifier" required className="taffy-input" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
            </Field>
            <p className="text-xs text-[#8A87A1]" data-testid="invite-type-hint">{TYPE_HINT.server_owner}</p>
            <button data-testid="invite-submit" className="taffy-btn btn-primary"><Link2 size={15} /> Generate secure link</button>
            {link && (
              <div data-testid="invite-link-box" className="rounded-xl bg-[#F9F8FF] border-2 border-[#E8E6F2] p-3 text-xs break-all">
                {link}
                <button type="button" data-testid="invite-link-copy" onClick={() => copy(link)} className="taffy-btn btn-mint text-xs mt-2 flex"><Copy size={13} /> Copy</button>
              </div>
            )}
          </form>
        </Card>
        <div className="space-y-6">
          <Card title="Why you can't see their password" testid="password-proof-card">
            <div className="flex gap-3 text-sm text-[#5D5A72]">
              <ShieldCheck className="text-[#2F7A5C] shrink-0" />
              <ul className="list-disc pl-4 space-y-1">
                <li>The link only holds a random one-time token — no password exists until they create one.</li>
                <li>Their password is typed on their own device and scrambled with bcrypt before it's saved. Only the scrambled hash is stored; it can't be turned back into the password.</li>
                <li>No page or API in this dashboard returns passwords — not even to admins. Show them the green note on their setup page.</li>
              </ul>
            </div>
          </Card>
          <Card title="Pending links" testid="invites-list-card">
            {invites.length === 0 ? <Empty>No pending links.</Empty> : invites.map((inv) => (
              <div key={inv.user_id} data-testid={`invite-row-${inv.user_id}`} className="flex flex-wrap items-center gap-3 rounded-xl border-2 border-[#F0EEF7] px-4 py-3 mb-2">
                <div className="flex-1 font-bold">{inv.username || inv.email}<div className="text-xs text-[#8A87A1] font-normal">{inv.email}</div></div>
                <Badge tone={inv.expired ? "gray" : "sun"}>{inv.expired ? "expired" : "waiting"}</Badge><Badge>{TYPES[inv.role] || inv.role}</Badge>
                <button data-testid={`invite-revoke-${inv.user_id}`} onClick={async () => { await api.delete(`/invites/${inv.user_id}`); load(); }} className="text-[#8A87A1] hover:text-[#C2405E]"><Trash2 size={15} /></button>
              </div>
            ))}
          </Card>
        </div>
      </div>
      <BroadcastCard api={api} />
      <Card title="Find an account" subtitle="Search by the User ID they copy from their account page, or by name/email. Server access always comes from Discord — server owners decide who helps manage their server." testid="users-card">
        <form onSubmit={(e) => { e.preventDefault(); load(); }} className="flex gap-3 mb-5 max-w-lg">
          <div className="relative flex-1"><Search size={16} className="absolute left-3 top-3 text-[#8A87A1]" />
            <input data-testid="user-search" className="taffy-input !pl-9" placeholder="User ID, username or email" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <button data-testid="user-search-btn" className="taffy-btn btn-primary">Search</button>
        </form>
        {reset && (
          <div data-testid="reset-link-box" className="mb-4 rounded-2xl border-2 border-[#FFB5CC] bg-[#FFF5F8] p-4">
            <div className="text-sm font-semibold">Password reset link for {reset.name} <span className="text-xs font-normal text-[#8A87A1]">(works once, for 30 minutes)</span></div>
            <div className="mt-2 flex gap-2">
              <input data-testid="reset-link-input" readOnly className="taffy-input font-mono text-xs" value={reset.url} onFocus={(e) => e.target.select()} />
              <button data-testid="reset-link-copy" onClick={() => copy(reset.url)} className="taffy-btn btn-primary">Copy</button>
              <button data-testid="reset-link-close" onClick={() => setReset(null)} className="taffy-btn btn-ghost">Close</button>
            </div>
          </div>
        )}
        {users.length === 0 ? <Empty>No accounts found.</Empty> : users.map((u) => (
          <div key={u.user_id} data-testid={`user-row-${u.user_id}`} className="flex flex-wrap items-center gap-3 rounded-xl border-2 border-[#F0EEF7] px-4 py-3 mb-2">
            <Avatar user={u} />
            <div className="flex-1 min-w-[180px]">
              <div className="font-bold">{displayName(u)}</div>
              <div className="text-xs text-[#8A87A1]">ID {u.user_id}{u.email ? ` · ${u.email}${u.email_verified ? " ✓" : " (unverified)"}` : ""}{u.discord_name ? ` · Discord: ${u.discord_name}` : ""}</div>
            </div>
            <select data-testid={`user-role-${u.user_id}`} className="taffy-input !w-40" value={u.role} onChange={(e) => setRole(u, e.target.value)}>
              {ROLES.map((r) => <option key={r} value={r}>{LABEL[r]}</option>)}
            </select>
            {u.role !== "owner" && (
              <div className="flex flex-wrap gap-1.5 w-full sm:w-auto">
                {u.disabled && <Badge tone="pink">disabled</Badge>}
                <button data-testid={`user-reset-${u.user_id}`} onClick={() => act(u, "reset")} className="taffy-btn btn-ghost !py-1.5 text-xs">Reset link</button>
                <button data-testid={`user-signout-${u.user_id}`} onClick={() => act(u, "signout")} className="taffy-btn btn-ghost !py-1.5 text-xs">Sign out</button>
                <button data-testid={`user-disable-${u.user_id}`} onClick={() => act(u, "disable")} className="taffy-btn btn-ghost !py-1.5 text-xs">{u.disabled ? "Enable" : "Disable"}</button>
                <button data-testid={`user-delete-${u.user_id}`} onClick={() => act(u, "delete")} className="taffy-btn btn-danger !py-1.5 text-xs">Delete</button>
              </div>
            )}
          </div>
        ))}
      </Card>
    </div>
  );
}

function BroadcastCard({ api }) {
  const [text, setText] = useState("");
  const send = async () => {
    if (!window.confirm("DM this to the owner of every approved server?")) return;
    try { const r = await api.post("/overseer/broadcast", { message: text }); toast.success(`Sent to ${r.data.sent} owner(s)`); setText(""); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Announce to all server owners" subtitle="The bot DMs your message to the owner of every approved server. Replies land in your Inbox." testid="broadcast-card">
      <textarea data-testid="broadcast-text" rows={3} className="taffy-input" value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. New features are live! Check the dashboard 💖" />
      <button data-testid="broadcast-send-btn" disabled={!text.trim()} onClick={send} className="taffy-btn btn-primary mt-3">Send announcement</button>
    </Card>
  );
}
