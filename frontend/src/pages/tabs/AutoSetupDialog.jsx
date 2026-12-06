import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Wand2, Sparkles, Plus, Trash2, ChevronDown, Search, X } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { errMsg } from "@/lib/api";

export const PERM_TEXT = {
  role: "Created with exactly the permissions it needs and sorted under Overseer's role.",
  staff: "Hidden from everyone except Admins, Moderators and Trial Mods.", admin: "Hidden from everyone except Admins.",
  read_only: "Everyone can read, only staff can post.", public: "Everyone can read and post.",
};
const tid = (k) => k.replace(/[^a-z0-9]+/gi, "-");
const blank = () => ({ names: {}, channels: {}, extras: [] });

function Section({ title, count, open, onToggle, testid, children }) {
  return (
    <div className="rounded-2xl border-2 border-[#F0EEF7]">
      <button type="button" data-testid={testid} onClick={onToggle} className="w-full flex items-center justify-between px-4 py-3 font-fredoka text-lg hover:bg-[#F9F8FF] rounded-2xl transition-colors duration-150">
        <span>{title} <span className="text-sm text-[#8A87A1]">({count})</span></span>
        <ChevronDown size={18} className={`transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
      </button>
      {open && <div className="px-4 pb-4 space-y-2">{children}</div>}
    </div>
  );
}

function People({ api, gid, value, onChange, testid }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  useEffect(() => {
    if (!q.trim()) { setHits([]); return undefined; }
    const t = setTimeout(() => api.get(`/guilds/${gid}/member-search`, { params: { q } }).then((r) => setHits(r.data)).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q, api, gid]);
  return (
    <div className="space-y-1.5">
      <label className="taffy-input flex items-center gap-2 py-1.5"><Search size={13} />
        <input data-testid={testid} className="bg-transparent outline-none flex-1 text-sm" placeholder="Give it to… (name, username or ID)" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {hits.length > 0 && (
        <div className="max-h-36 overflow-auto rounded-xl bg-white border-2 border-[#F0EEF7]">
          {hits.map((m) => (
            <button key={m.id} type="button" data-testid={`${testid}-hit-${m.id}`} onClick={() => { if (!value.some((x) => x.id === m.id)) onChange([...value, m]); setQ(""); }}
              className="w-full text-left px-3 py-1.5 text-sm hover:bg-[#F4F1FC]"><b>{m.name}</b> <span className="text-xs text-[#8A87A1]">@{m.username} · {m.id}</span></button>
          ))}
        </div>
      )}
      <div className="flex flex-wrap gap-1">
        {value.map((m) => <span key={m.id} className="inline-flex items-center gap-1 rounded-full bg-[#E2D9F3] px-2 py-0.5 text-xs font-bold">{m.name}
          <button type="button" onClick={() => onChange(value.filter((x) => x.id !== m.id))}><X size={11} /></button></span>)}
      </div>
    </div>
  );
}

function ChannelRow({ item, label, d, set, roleOpts, presets }) {
  const [open, setOpen] = useState(false);
  const c = d.channels[item.key] || {};
  const upd = (patch) => set((x) => ({ ...x, channels: { ...x.channels, [item.key]: { ...c, ...patch } } }));
  const roles = c.roles || [];
  const [rq, setRq] = useState("");
  const shown = roleOpts.filter((r) => roles.includes(r.id) || !rq || r.label.toLowerCase().includes(rq.toLowerCase())).slice(0, rq ? 60 : 12);
  return (
    <div className="rounded-xl bg-[#F9F8FF] p-3" data-testid={`auto-ch-${tid(item.key)}`}>
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex-1 min-w-[160px] text-sm font-semibold">{label}</div>
        <input data-testid={`auto-name-${tid(item.key)}`} className="taffy-input w-48" value={d.names[item.key] ?? item.default_name}
          onChange={(e) => set((x) => ({ ...x, names: { ...x.names, [item.key]: e.target.value } }))} />
        {item.kind === "text" && <button type="button" data-testid={`auto-ch-edit-${tid(item.key)}`} className="taffy-btn btn-ghost text-xs py-1.5" onClick={() => setOpen((o) => !o)}>{open ? "Done" : "Description & access"}</button>}
      </div>
      {open && (
        <div className="mt-3 space-y-2">
          <textarea data-testid={`auto-topic-${tid(item.key)}`} className="taffy-input w-full min-h-[64px] text-sm" maxLength={1024} placeholder="Channel description"
            value={c.topic ?? item.topic} onChange={(e) => upd({ topic: e.target.value })} />
          <select data-testid={`auto-preset-${tid(item.key)}`} className="taffy-input w-full text-sm" value={c.preset || item.preset} onChange={(e) => upd({ preset: e.target.value })}>
            {Object.entries(presets).map(([k, l]) => <option key={k} value={k}>{l}{k === item.preset ? " (recommended)" : ""}</option>)}
          </select>
          <div className="text-xs text-[#8A87A1]">{PERM_TEXT[c.preset || item.preset]} Also let these roles see it:</div>
          <input data-testid={`auto-ch-role-search-${tid(item.key)}`} className="taffy-input w-full text-sm py-1.5" placeholder={`Search ${roleOpts.length} roles`} value={rq} onChange={(e) => setRq(e.target.value)} />
          <div className="flex flex-wrap gap-1.5">
            {shown.map((r) => {
              const on = roles.includes(r.id);
              return <button key={r.id} type="button" data-testid={`auto-ch-role-${tid(item.key)}-${tid(r.id)}`} onClick={() => upd({ roles: on ? roles.filter((x) => x !== r.id) : [...roles, r.id] })}
                className={`rounded-full px-2.5 py-1 text-xs font-bold border-2 transition-colors duration-150 ${on ? "bg-[#B8E0D2] border-[#95D5B2]" : "border-[#E8E6F2] bg-white"}`}>{r.label}</button>;
            })}
          </div>
        </div>
      )}
    </div>
  );
}

function ExtraRow({ api, gid, x, n, set }) {
  const upd = (patch) => set((d) => ({ ...d, extras: d.extras.map((e, i) => (i === n ? { ...e, ...patch } : e)) }));
  return (
    <div className="rounded-xl bg-[#F9F8FF] p-3 space-y-2" data-testid={`auto-extra-${n}`}>
      <div className="flex flex-wrap items-center gap-2">
        <input data-testid={`auto-extra-name-${n}`} className="taffy-input flex-1 min-w-[160px]" placeholder="Role name" maxLength={90} value={x.name} onChange={(e) => upd({ name: e.target.value })} />
        <input data-testid={`auto-extra-color-${n}`} type="color" className="h-10 w-12 rounded-xl border-2 border-[#E8E6F2]" value={x.color || "#B19CD9"} onChange={(e) => upd({ color: e.target.value })} />
        <label className="flex items-center gap-1.5 text-xs font-bold"><input data-testid={`auto-extra-hoist-${n}`} type="checkbox" checked={!!x.hoist} onChange={(e) => upd({ hoist: e.target.checked })} />Show separately</label>
        <button type="button" data-testid={`auto-extra-remove-${n}`} className="text-[#8A87A1] hover:text-[#C2405E]" onClick={() => set((d) => ({ ...d, extras: d.extras.filter((_, i) => i !== n) }))}><Trash2 size={16} /></button>
      </div>
      <People api={api} gid={gid} value={x.members || []} onChange={(v) => upd({ members: v })} testid={`auto-extra-people-${n}`} />
    </div>
  );
}

export default function AutoSetupDialog({ api, gid, items, labels, presets, guildRoles, open, onClose, onDone }) {
  const key = `overseer_qs_draft_${gid}`;
  const [d, setD] = useState(() => { try { return { ...blank(), ...JSON.parse(localStorage.getItem(key) || "{}") }; } catch { return blank(); } });
  const [openSec, setOpenSec] = useState({});
  const [busy, setBusy] = useState(false);
  useEffect(() => { localStorage.setItem(key, JSON.stringify(d)); }, [key, d]);
  const defaults = useMemo(() => ({ ...Object.fromEntries(items.map((i) => [i.key, i.default_name])), _staff_category: "Staff", _public_category: "Overseer" }), [items]);
  const todo = items.filter((i) => !i.id);
  const byKey = Object.fromEntries(items.map((i) => [i.key, i]));
  const edited = d.extras.length > 0 || Object.entries(d.names).some(([k, v]) => (v || "").trim() !== defaults[k])
    || Object.entries(d.channels).some(([k, c]) => (c.topic !== undefined && c.topic !== byKey[k]?.topic) || (c.preset && c.preset !== byKey[k]?.preset) || (c.roles || []).length);
  const roleOpts = [...guildRoles, ...d.extras.filter((x) => x.name.trim()).map((x) => ({ id: `new:${x.name.trim()}`, label: `${x.name.trim()} (new)` }))];
  const toggle = (s) => setOpenSec((o) => ({ ...o, [s]: !o[s] }));
  const start = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const body = edited ? { names: { ...defaults, ...d.names }, channels: d.channels, extra_roles: d.extras.filter((x) => x.name.trim()).map((x) => ({ ...x, members: (x.members || []).map((m) => m.id) })) } : {};
      const r = await api.post(`/guilds/${gid}/quicksetup/run`, body);
      toast.success(`Created ${r.data.created.length} things${r.data.kept.length ? `, kept ${r.data.kept.length} you already had` : ""}`);
      localStorage.removeItem(key);
      setD(blank());
      onDone(); onClose();
    } catch (e) { toast.error(errMsg(e)); }
    setBusy(false);
  };
  const roles = todo.filter((i) => i.kind === "role");
  const chans = todo.filter((i) => i.kind !== "role");
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-2xl max-h-[88vh] overflow-y-auto" data-testid="auto-setup-dialog">
        <DialogHeader>
          {!edited && (todo.length > 0) && (
            <button type="button" data-testid="auto-create-now" disabled={busy} onClick={start} className="taffy-btn btn-primary w-[calc(100%-2.5rem)] justify-center mb-3">
              <Sparkles size={16} /> {busy ? "Setting up…" : "Create Now"}</button>
          )}
          <DialogTitle className="font-fredoka text-2xl">Automatic Setup</DialogTitle>
          <DialogDescription>Here's everything Overseer will do. Open a section to rename things, edit channel descriptions, choose who can see each channel, or add your own roles. Your edits are saved even if you close this.</DialogDescription>
        </DialogHeader>
        <ul className="text-sm text-[#5D5A72] space-y-1.5 list-disc pl-5" data-testid="auto-setup-summary">
          <li>Create <b>{roles.length + d.extras.filter((x) => x.name.trim()).length}</b> roles with exactly the permissions they need, sorted under Overseer's role (Admin highest, Muted lowest).</li>
          <li>Create <b>{chans.length}</b> channels and categories with descriptions; staff ones go in a private <b>{d.names._staff_category || "Staff"}</b> category, public ones in <b>{d.names._public_category || "Overseer"}</b>.</li>
          <li>Set every permission automatically. Anything you already set is kept, and nothing is deleted.</li>
        </ul>
        {todo.length === 0 && d.extras.length === 0 && <p className="text-sm font-bold" data-testid="auto-nothing">Everything Overseer needs is already set up. 🎉 You can still add your own roles below.</p>}
        <div className="space-y-3 mt-2">
          {roles.length > 0 && <Section title="Roles Overseer needs" count={roles.length} open={openSec.roles} onToggle={() => toggle("roles")} testid="auto-sec-roles">
            {roles.map((i) => <ChannelRow key={i.key} item={i} label={labels[i.key]} d={d} set={setD} roleOpts={[]} presets={presets} />)}
            <p className="text-xs text-[#8A87A1]">{PERM_TEXT.role}</p>
          </Section>}
          <Section title="Your own roles" count={d.extras.length} open={openSec.extras} onToggle={() => toggle("extras")} testid="auto-sec-extras">
            {d.extras.map((x, n) => <ExtraRow key={n} api={api} gid={gid} x={x} n={n} set={setD} />)}
            <button type="button" data-testid="auto-extra-add" className="taffy-btn btn-mint text-sm" onClick={() => { setD((x) => ({ ...x, extras: [...x.extras, { name: "", color: "#B19CD9", hoist: false, members: [] }] })); setOpenSec((o) => ({ ...o, extras: true })); }}>
              <Plus size={14} />Add a role</button>
          </Section>
          {chans.length > 0 && <Section title="Channels & categories" count={chans.length} open={openSec.chans} onToggle={() => toggle("chans")} testid="auto-sec-channels">
            {[["_staff_category", "Staff category"], ["_public_category", "Public category"]].map(([k, l]) => (
              <ChannelRow key={k} item={{ key: k, kind: "category", default_name: defaults[k] }} label={l} d={d} set={setD} roleOpts={[]} presets={presets} />))}
            {chans.map((i) => <ChannelRow key={i.key} item={i} label={labels[i.key]} d={d} set={setD} roleOpts={roleOpts} presets={presets} />)}
          </Section>}
        </div>
        {edited && (
          <div className="flex flex-wrap gap-2 mt-4">
            <button type="button" data-testid="auto-save-start" disabled={busy} onClick={start} className="taffy-btn btn-primary flex-1 justify-center">
              <Wand2 size={16} /> {busy ? "Setting up…" : "Save Changes and Start"}</button>
            <button type="button" data-testid="auto-reset" className="taffy-btn btn-ghost" onClick={() => setD(blank())}>Undo my edits</button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
