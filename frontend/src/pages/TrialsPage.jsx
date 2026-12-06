import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Ban, Clock, Plus, Minus, Square, Search, Gift } from "lucide-react";
import { Navigate } from "react-router-dom";
import { useApi, useMe, errMsg } from "@/lib/api";
import { Card, ToggleRow, Badge, Empty } from "@/components/kit";

const UNITS = [["seconds", 1], ["minutes", 60], ["hours", 3600], ["days", 86400], ["weeks", 604800], ["months", 2592000], ["years", 31536000]];
const secs = (n, u) => Math.round(Number(n || 0) * (UNITS.find((x) => x[0] === u)?.[1] || 1));

export function fmtLeft(s) {
  if (s == null) return "—";
  if (s <= 0) return "ended";
  const parts = [[31536000, "y"], [86400, "d"], [3600, "h"], [60, "m"], [1, "s"]];
  const out = [];
  for (const [n, l] of parts) if (s >= n && out.length < 3) { out.push(`${Math.floor(s / n)}${l}`); s %= n; }
  return out.join(" ");
}

function Length({ n, u, setN, setU, testid }) {
  return (
    <div className="flex gap-2">
      <input data-testid={`${testid}-number`} type="number" min="0" className="taffy-input w-28" value={n} onChange={(e) => setN(e.target.value)} />
      <select data-testid={`${testid}-unit`} className="taffy-input w-32" value={u} onChange={(e) => setU(e.target.value)}>
        {UNITS.map(([k]) => <option key={k} value={k}>{k}</option>)}
      </select>
    </div>
  );
}

function SettingsCard({ data, onSaved }) {
  const api = useApi();
  const [on, setOn] = useState(data.enabled);
  const best = [...UNITS].reverse().find(([, k]) => data.length_seconds && data.length_seconds % k === 0) || ["days", 86400];
  const [n, setN] = useState(data.length_seconds ? data.length_seconds / best[1] : "");
  const [u, setU] = useState(best[0]);
  const save = () => api.put("/overseer/trials/settings", { enabled: on, length_seconds: secs(n, u) })
    .then(() => { toast.success("Trial settings saved"); onSaved(); }).catch((e) => toast.error(errMsg(e)));
  return (
    <Card title="Trial settings" subtitle="When on, every NEW server and every NEW personal user gets a free trial. Servers Overseer is already in, and their members, are never timed." testid="trial-settings">
      <ToggleRow label="Trials" hint="Off by default" checked={on} onChange={setOn} testid="trials-enabled" />
      <div className="flex flex-wrap items-end gap-3 mt-4">
        <div><div className="label-tiny mb-1.5">Trial length</div><Length n={n} u={u} setN={setN} setU={setU} testid="trial-length" /></div>
        <button data-testid="trial-settings-save" className="taffy-btn btn-primary" onClick={save}>Save</button>
      </div>
    </Card>
  );
}

function RecordRow({ r, onDone }) {
  const api = useApi();
  const [n, setN] = useState(1);
  const [u, setU] = useState("days");
  const base = `/overseer/trials/${r.kind}/${r.id}`;
  const run = (p, msg) => p.then((res) => { toast.success(msg + (res.data?.left_servers?.length ? ` · left ${res.data.left_servers.join(", ")}` : "")); onDone(); })
    .catch((e) => toast.error(errMsg(e)));
  const status = r.banned ? ["Banned", "pink"] : r.status === "trial" ? (r.locked ? ["Locked", "gray"] : ["On trial", "sun"]) : ["Free", "mint"];
  return (
    <div data-testid={`trial-row-${r.kind}-${r.id}`} className="py-4 border-b-2 border-dashed border-[#F0EEF7] last:border-0 space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-lg">{r.kind === "guild" ? "🏠" : "👤"}</span>
        <div className="min-w-0 flex-1">
          <div className="font-semibold truncate">{r.name}</div>
          <div className="text-xs text-[#8A87A1]">{r.kind === "guild" ? "Server" : "Personal user"} · {r.id}</div>
        </div>
        <Badge tone={status[1]} testid={`trial-status-${r.id}`}>{status[0]}</Badge>
        {r.requested && <Badge tone="lav" testid={`trial-ext-${r.id}`}>⏳ Asked for more time</Badge>}
        <span className="font-fredoka text-lg w-24 text-right" data-testid={`trial-left-${r.id}`}>{fmtLeft(r.left)}</span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Length n={n} u={u} setN={setN} setU={setU} testid={`trial-adjust-${r.id}`} />
        <button data-testid={`trial-add-${r.id}`} className="taffy-btn btn-mint text-sm" onClick={() => run(api.post(`${base}/time`, { seconds: secs(n, u) }), "Time added")}><Plus size={14} />Add</button>
        <button data-testid={`trial-remove-${r.id}`} className="taffy-btn btn-ghost text-sm" onClick={() => run(api.post(`${base}/time`, { seconds: -secs(n, u) }), "Time removed")}><Minus size={14} />Remove</button>
        <button data-testid={`trial-end-${r.id}`} className="taffy-btn btn-ghost text-sm" onClick={() => run(api.post(`${base}/end`), "Trial ended")}><Square size={14} />End now</button>
        <button data-testid={`trial-free-${r.id}`} className="taffy-btn btn-ghost text-sm" onClick={() => run(api.post(`${base}/free`), "No longer timed")}><Gift size={14} />Make free</button>
        <button data-testid={`trial-ban-${r.id}`} className="taffy-btn btn-danger text-sm"
          onClick={() => (r.banned || window.confirm(`Ban ${r.name} from Overseer?${r.kind === "user" ? " Overseer also leaves every server they own." : " Overseer leaves this server."}`))
            && run(api.post(`${base}/ban`, { banned: !r.banned }), r.banned ? "Unbanned" : "Banned")}><Ban size={14} />{r.banned ? "Unban" : "Ban"}</button>
      </div>
    </div>
  );
}

const QUICK = [["+1 day", 86400], ["+1 week", 604800], ["+1 month", 2592000]];

function RequestsCard({ rows, onDone }) {
  const api = useApi();
  const asks = rows.filter((r) => r.requested).sort((a, b) => (a.ext_requested_at || 0) - (b.ext_requested_at || 0));
  const run = (p, msg) => p.then(() => { toast.success(msg); onDone(); }).catch((e) => toast.error(errMsg(e)));
  return (
    <Card title={`More-time requests (${asks.length})`} subtitle="People who pressed “Ask for more time” in their trial warning. Adding time DMs them the good news." testid="trial-requests">
      {asks.length ? asks.map((r) => (
        <div key={`${r.kind}-${r.id}`} data-testid={`trial-request-${r.id}`} className="flex flex-wrap items-center gap-3 py-3 border-b-2 border-dashed border-[#F0EEF7] last:border-0">
          <span className="text-lg">{r.kind === "guild" ? "🏠" : "👤"}</span>
          <div className="min-w-0 flex-1">
            <div className="font-semibold truncate">{r.name}</div>
            <div className="text-xs text-[#8A87A1]">Asked {r.ext_requested_at ? new Date(r.ext_requested_at * 1000).toLocaleString() : ""} · {r.locked ? "trial ended" : `${fmtLeft(r.left)} left`}</div>
          </div>
          {QUICK.map(([label, s]) => (
            <button key={label} data-testid={`trial-request-add-${s}-${r.id}`} className="taffy-btn btn-mint text-sm"
              onClick={() => run(api.post(`/overseer/trials/${r.kind}/${r.id}/time`, { seconds: s }), `Added ${label.slice(1)}`)}>{label}</button>
          ))}
          <button data-testid={`trial-request-dismiss-${r.id}`} className="taffy-btn btn-ghost text-sm"
            onClick={() => run(api.post(`/overseer/trials/${r.kind}/${r.id}/dismiss`), "Request dismissed")}>Dismiss</button>
        </div>
      )) : <Empty>No open requests.</Empty>}
    </Card>
  );
}

function AddCard({ onDone }) {
  const api = useApi();
  const [kind, setKind] = useState("user");
  const [id, setId] = useState("");
  const [n, setN] = useState(7);
  const [u, setU] = useState("days");
  const go = (path, body, msg) => api.post(`/overseer/trials/${kind}/${id.trim()}/${path}`, body).then(() => { toast.success(msg); setId(""); onDone(); })
    .catch((e) => toast.error(errMsg(e)));
  return (
    <Card title="Give a trial or ban by ID" subtitle="Paste a Discord user ID or server ID." testid="trial-add-card">
      <div className="flex flex-wrap items-end gap-3">
        <select data-testid="trial-new-kind" className="taffy-input w-40" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="user">Personal user</option><option value="guild">Server</option>
        </select>
        <input data-testid="trial-new-id" className="taffy-input w-56" placeholder="Discord ID" value={id} onChange={(e) => setId(e.target.value)} />
        <Length n={n} u={u} setN={setN} setU={setU} testid="trial-new-length" />
        <button data-testid="trial-new-give" className="taffy-btn btn-primary" onClick={() => go("time", { seconds: secs(n, u) }, "Trial given")}><Clock size={16} />Give trial</button>
        <button data-testid="trial-new-ban" className="taffy-btn btn-danger" onClick={() => window.confirm("Ban this ID from Overseer?") && go("ban", { banned: true }, "Banned")}><Ban size={16} />Ban</button>
      </div>
    </Card>
  );
}

export default function TrialsPage() {
  const me = useMe();
  return me.role === "owner" ? <Trials /> : <Navigate to="/" replace />;
}

function Trials() {
  const api = useApi();
  const [data, setData] = useState(null);
  const [q, setQ] = useState("");
  const load = useCallback(() => api.get("/overseer/trials").then((r) => setData(r.data)).catch((e) => toast.error(errMsg(e))), [api]);
  useEffect(() => { load(); const t = setInterval(load, 15000); return () => clearInterval(t); }, [load]);
  useEffect(() => {
    const t = setInterval(() => setData((d) => d && { ...d, records: d.records.map((r) => (r.left > 0 ? { ...r, left: r.left - 1, locked: r.left - 1 <= 0 } : r)) }), 1000);
    return () => clearInterval(t);
  }, []);
  if (!data) return null;
  const rows = data.records.filter((r) => !q || `${r.name} ${r.id}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-6" data-testid="trials-page">
      <div className="fade-up">
        <h1 className="font-fredoka text-4xl sm:text-5xl font-semibold">Trials</h1>
        <p className="text-[#5D5A72] mt-2">Timed access for new servers and personal users, plus bans. Bans always work, even with Trials off.</p>
      </div>
      <RequestsCard rows={data.records} onDone={load} />
      <SettingsCard data={data} onSaved={load} />
      <AddCard onDone={load} />
      <Card title={`Trials & bans (${data.records.length})`} testid="trial-list"
        action={<label className="flex items-center gap-2 taffy-input py-1.5"><Search size={14} /><input data-testid="trial-search" className="outline-none bg-transparent w-40" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} /></label>}>
        {rows.length ? rows.map((r) => <RecordRow key={`${r.kind}-${r.id}`} r={r} onDone={load} />) : <Empty>No trials or bans right now. Records that are free and not banned are hidden.</Empty>}
      </Card>
    </div>
  );
}
