import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Cake, Trash2, Wand2 } from "lucide-react";
import { Card, Field, Select, NumberField, Empty, Badge } from "@/components/kit";
import { errMsg } from "@/lib/api";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const hourLabel = (h) => `${((h + 11) % 12) + 1}:00 ${h < 12 ? "AM" : "PM"}`;

function Settings({ api, gid, meta, cfg, update, replace }) {
  const bd = cfg.birthdays;
  const set = (k, v) => update((c) => { c.birthdays[k] = v; });
  const roles = meta.roles.map((r) => ({ id: r.id, label: r.name }));
  const chans = meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));
  const setup = async () => {
    try { const r = await api.post(`/guilds/${gid}/birthdays/setup`); replace(r.data); toast.success("#birthdays, Birthday and Birthday Ping are ready"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Birthday settings" subtitle="Members save their date with /birthday set. The card posts at the chosen hour, Eastern Time (EST/EDT)."
      testid="birthday-settings-card"
      action={<button data-testid="birthday-setup-btn" className="taffy-btn btn-ghost" onClick={setup}><Wand2 size={15} /> Create channel & roles</button>}>
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label="Announce at (Eastern Time)">
          <select data-testid="birthday-hour" className="taffy-input" value={bd.hour} onChange={(e) => set("hour", Number(e.target.value))}>
            {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{hourLabel(h)}</option>)}
          </select>
        </Field>
        <NumberField label="Birthday coin gift" testid="birthday-gift" value={bd.gift} onChange={(v) => set("gift", v)} />
        <Field label="Announcement channel"><Select testid="birthday-channel" value={cfg.channels.birthdays} options={chans} onChange={(v) => update((c) => { c.channels.birthdays = v; })} /></Field>
        <Field label="Birthday role (for the day)"><Select testid="birthday-role" value={bd.role_id} options={roles} onChange={(v) => set("role_id", v)} /></Field>
        <Field label="Birthday Ping role" hint="Members opt in with /birthday pings"><Select testid="birthday-ping-role" value={bd.ping_role_id} options={roles} onChange={(v) => set("ping_role_id", v)} /></Field>
      </div>
      <div className="mt-4"><Field label="Message" hint="{member} = mention, {name} = name">
        <input data-testid="birthday-message" className="taffy-input" value={bd.message} onChange={(e) => set("message", e.target.value)} />
      </Field></div>
    </Card>
  );
}

function List({ api, gid }) {
  const [rows, setRows] = useState(null);
  const load = useCallback(() => api.get(`/guilds/${gid}/birthdays`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [api, gid]);
  useEffect(() => { load(); }, [load]);
  const del = async (b) => {
    if (!window.confirm(`Remove ${b.name}'s birthday?`)) return;
    try { await api.delete(`/guilds/${gid}/birthdays/${b.user_id}`); toast.success("Birthday removed"); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Saved birthdays" subtitle="Everyone who used /birthday set." testid="birthday-list-card">
      {rows && rows.length === 0 && <Empty>No birthdays saved yet.</Empty>}
      <div className="space-y-2 max-h-[560px] overflow-y-auto">
        {(rows || []).map((b, n) => (
          <div key={b.user_id} data-testid={`birthday-row-${n}`} className="flex items-center gap-3 rounded-2xl border-2 border-[#F0EEF7] px-3 py-2">
            <Cake size={16} className="text-[#C2405E]" />
            {b.avatar ? <img src={b.avatar} alt="" className="h-8 w-8 rounded-full" /> : <div className="h-8 w-8 rounded-full bg-[#EFE9FB]" />}
            <span className="flex-1 font-semibold truncate">{b.name}</span>
            {!b.in_server && <Badge tone="gray">left server</Badge>}
            <span className="text-sm text-[#5D5A72]">{MONTHS[b.month - 1]} {b.day}</span>
            <span className="text-xs text-[#8A87A1] hidden sm:inline">{b.tz}</span>
            <button data-testid={`birthday-delete-${n}`} className="taffy-btn btn-ghost" onClick={() => del(b)}><Trash2 size={14} /></button>
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function BirthdaysTab(props) {
  return (
    <div className="grid xl:grid-cols-2 gap-6 items-start">
      <Settings {...props} />
      <List api={props.api} gid={props.gid} />
    </div>
  );
}
