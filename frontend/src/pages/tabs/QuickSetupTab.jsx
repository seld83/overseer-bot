import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, X, Search, ShieldCheck, Sparkles, Users } from "lucide-react";
import { Card, Badge } from "@/components/kit";
import AutoSetupDialog, { PERM_TEXT } from "@/pages/tabs/AutoSetupDialog";
import { errMsg } from "@/lib/api";

const LABELS = {
  "roles.admin_role": "Admin role", "roles.mod_role": "Moderator role", "adult.trial_role": "Trial Mod role", "adult.grant_role": "ID-verified role",
  "verification.add_role": "Verified role", "birthdays.role_id": "Birthday role", "roles.muted_role": "Muted role",
  "channels.ticket_category": "Support tickets category", "adult.category": "ID check tickets category", "verification.panel_channel": "Verify channel",
  "adult.panel_channel": "ID verification channel", "applications.panel_channel": "Staff applications channel", "channels.roles_channel": "Reaction roles channel",
  "channels.welcome": "Welcome channel", "starboard.channel": "Starboard channel", "channels.levelup": "Level-up channel",
  "levels.leaderboard_channel": "Leaderboard channel", "channels.birthdays": "Birthdays channel", "channels.suggest": "Suggestions channel",
  "channels.modlog": "Mod log channel", "channels.warnlog": "Warn log channel", "channels.transcripts": "Ticket transcripts channel",
};
const tid = (k) => k.replace(/\./g, "-");

function MemberPicker({ api, gid, item, onDone }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  const [picked, setPicked] = useState([]);
  const [current, setCurrent] = useState([]);
  const base = `/guilds/${gid}/quicksetup/${item.key}/members`;
  const loadCurrent = useCallback(() => api.get(base).then((r) => setCurrent(r.data)).catch(() => {}), [api, base]);
  useEffect(() => { loadCurrent(); }, [loadCurrent]);
  useEffect(() => {
    if (!q.trim()) { setHits([]); return undefined; }
    const t = setTimeout(() => api.get(`/guilds/${gid}/member-search`, { params: { q } }).then((r) => setHits(r.data)).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q, api, gid]);
  const send = (ids, remove) => api.post(base, { user_ids: ids, remove })
    .then((r) => { toast.success(`${remove ? "Removed" : "Done"}: ${r.data.done.join(", ") || "nobody"}`); setPicked([]); loadCurrent(); onDone(); })
    .catch((e) => toast.error(errMsg(e)));
  const role = item.kind === "role";
  return (
    <div className="mt-3 rounded-2xl bg-[#F9F8FF] p-3 space-y-2" data-testid={`members-${tid(item.key)}`}>
      <div className="label-tiny flex items-center gap-1"><Users size={12} /> {role ? "Give this role to" : "Who else can see this channel"}</div>
      <label className="taffy-input flex items-center gap-2 py-2"><Search size={14} />
        <input data-testid={`member-search-${tid(item.key)}`} className="bg-transparent outline-none flex-1" placeholder="Search by name, username or user ID" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {hits.length > 0 && (
        <div className="max-h-44 overflow-auto rounded-xl bg-white border-2 border-[#F0EEF7]">
          {hits.map((m) => (
            <button key={m.id} type="button" data-testid={`member-hit-${m.id}`} onClick={() => { setPicked((p) => (p.some((x) => x.id === m.id) ? p : [...p, m])); setQ(""); }}
              className="w-full flex items-center gap-2 px-3 py-2 text-left hover:bg-[#F4F1FC] transition-colors duration-150">
              <img src={m.avatar} alt="" className="h-6 w-6 rounded-full" /><b className="text-sm">{m.name}</b><span className="text-xs text-[#8A87A1]">@{m.username} · {m.id}</span>
            </button>
          ))}
        </div>
      )}
      {picked.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {picked.map((m) => (
            <span key={m.id} className="inline-flex items-center gap-1 rounded-full bg-[#E2D9F3] px-2.5 py-1 text-xs font-bold">{m.name}
              <button type="button" onClick={() => setPicked((p) => p.filter((x) => x.id !== m.id))}><X size={12} /></button></span>
          ))}
          <button type="button" data-testid={`member-apply-${tid(item.key)}`} className="taffy-btn btn-primary text-xs py-1.5" onClick={() => send(picked.map((m) => m.id), false)}>
            {role ? "Give role" : "Let them see it"}
          </button>
        </div>
      )}
      {current.length > 0 && (
        <div className="flex flex-wrap gap-1.5 text-xs">
          {current.slice(0, 40).map((m) => (
            <span key={m.id} className="inline-flex items-center gap-1 rounded-full bg-white border-2 border-[#F0EEF7] px-2 py-0.5">{m.name}
              <button type="button" title="Remove" data-testid={`member-remove-${tid(item.key)}-${m.id}`} onClick={() => send([m.id], true)}><X size={11} /></button></span>
          ))}
        </div>
      )}
    </div>
  );
}

function ItemRow({ api, gid, item, options, presets, onDone }) {
  const [open, setOpen] = useState(false);
  const base = `/guilds/${gid}/quicksetup/${item.key}`;
  const act = (p, msg) => p.then(() => { toast.success(msg); onDone(); }).catch((e) => toast.error(errMsg(e)));
  return (
    <div className="py-4 border-b-2 border-dashed border-[#F0EEF7] last:border-0" data-testid={`qs-item-${tid(item.key)}`}>
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-semibold flex items-center gap-2">{LABELS[item.key] || item.key}
            {item.id ? <Badge tone="mint">Set</Badge> : item.missing_saved ? <Badge tone="pink">Deleted in Discord</Badge> : <Badge tone="sun">Not set</Badge>}</div>
          <div className="text-xs text-[#8A87A1]">{item.why}</div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 mt-2">
        <select data-testid={`qs-select-${tid(item.key)}`} className="taffy-input flex-1 min-w-[200px]" value={item.id}
          onChange={(e) => act(api.post(`${base}/set`, { id: e.target.value }), e.target.value ? "Saved" : "Removed")}>
          <option value="">— none —</option>
          {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        {!item.id && <button type="button" data-testid={`qs-create-${tid(item.key)}`} className="taffy-btn btn-mint text-sm" onClick={() => act(api.post(`${base}/create`, {}), `Created ${item.default_name}`)}><Plus size={14} />Create “{item.default_name}”</button>}
        {item.id && <button type="button" data-testid={`qs-clear-${tid(item.key)}`} className="taffy-btn btn-ghost text-sm" onClick={() => act(api.post(`${base}/set`, { id: "" }), "Removed from Overseer (nothing deleted in Discord)")}><X size={14} />Remove</button>}
        {item.id && <button type="button" data-testid={`qs-people-${tid(item.key)}`} className="taffy-btn btn-ghost text-sm" onClick={() => setOpen((o) => !o)}><Users size={14} />{item.kind === "role" ? "Members" : "Viewers"}</button>}
      </div>
      {item.kind !== "role" && item.id && (
        <div className="flex flex-wrap gap-1.5 mt-2" data-testid={`qs-perms-${tid(item.key)}`}>
          <span className="text-xs text-[#8A87A1] self-center"><ShieldCheck size={12} className="inline" /> Set permissions:</span>
          {Object.entries(presets).map(([k, label]) => (
            <button key={k} type="button" data-testid={`qs-perm-${tid(item.key)}-${k}`} title={PERM_TEXT[k]}
              className={`rounded-full px-3 py-1 text-xs font-bold border-2 transition-colors duration-150 ${k === item.preset ? "border-[#B19CD9] bg-[#F4F1FC]" : "border-[#F0EEF7] hover:bg-[#F9F8FF]"}`}
              onClick={() => act(api.post(`${base}/perms`, { preset: k }), `Permissions set: ${label}`)}>{label}{k === item.preset ? " (recommended)" : ""}</button>
          ))}
        </div>
      )}
      {open && item.id && <MemberPicker api={api} gid={gid} item={item} onDone={onDone} />}
    </div>
  );
}

export default function QuickSetupTab({ api, gid }) {
  const [data, setData] = useState(null);
  const [meta, setMeta] = useState(null);
  const [auto, setAuto] = useState(false);
  const load = useCallback(() => {
    api.get(`/guilds/${gid}/quicksetup`).then((r) => setData(r.data)).catch((e) => toast.error(errMsg(e)));
    api.get(`/guilds/${gid}/meta`).then((r) => setMeta(r.data)).catch(() => {});
  }, [api, gid]);
  useEffect(() => { load(); }, [load]);
  if (!data || !meta) return null;
  const opts = (kind) => (kind === "role" ? meta.roles.map((r) => ({ id: r.id, label: r.name }))
    : meta.channels.filter((c) => c.type === kind).map((c) => ({ id: c.id, label: (kind === "category" ? "📁 " : "# ") + c.name })));
  const missing = data.items.filter((i) => !i.id).length;
  const list = (kinds) => data.items.filter((i) => kinds.includes(i.kind)).map((i) => (
    <ItemRow key={i.key} api={api} gid={gid} item={i} options={opts(i.kind)} presets={data.presets} onDone={load} />));
  return (
    <div className="space-y-6" data-testid="quick-setup-tab">
      <Card title="Quick Bot Set Up" subtitle="Every role and channel Overseer needs, in one place. Pick existing ones, create them one by one, or let Automatic Setup do it all." testid="qs-header"
        action={<button type="button" data-testid="auto-setup-btn" className="taffy-btn btn-primary" onClick={() => setAuto(true)}><Sparkles size={16} />Automatic Setup</button>}>
        <div className="flex flex-wrap gap-2 text-sm">
          <Badge tone={missing ? "sun" : "mint"} testid="qs-missing">{missing ? `${missing} not set yet` : "All set"}</Badge>
          {!(data.bot.manage_roles && data.bot.manage_channels) && <Badge tone="pink" testid="qs-bot-perms">Overseer needs Manage Roles and Manage Channels</Badge>}
          <span className="text-[#8A87A1]">Overseer's role: <b>{data.bot.top_role}</b> — it can only manage roles below it.</span>
        </div>
      </Card>
      <div className="grid xl:grid-cols-2 gap-6 items-start">
        <Card title="Roles" testid="qs-roles">{list(["role"])}</Card>
        <Card title="Channels & categories" testid="qs-channels">{list(["category", "text"])}</Card>
      </div>
      <AutoSetupDialog api={api} gid={gid} items={data.items} labels={LABELS} presets={data.presets} guildRoles={opts("role").filter((r) => r.label !== "@everyone")}
        open={auto} onClose={() => setAuto(false)} onDone={load} />
    </div>
  );
}
