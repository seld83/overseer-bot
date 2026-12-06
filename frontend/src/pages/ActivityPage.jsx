import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { ScrollText, Search, RefreshCw } from "lucide-react";
import { Card, Empty, Badge } from "@/components/kit";
import { Navigate } from "react-router-dom";
import { errMsg, useApi, useMe } from "@/lib/api";

const TONE = { account: "lav", team: "pink", dashboard: "mint", server: "sun", command: "gray" };

function Filters({ facets, f, setF, reload }) {
  const sel = (key, opts, label) => (
    <select data-testid={`audit-filter-${key}`} className="taffy-input" value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}>
      <option value="">{label}</option>
      {opts.map((o) => <option key={o.id ?? o} value={o.id ?? o}>{o.name ?? o}</option>)}
    </select>
  );
  return (
    <div className="grid md:grid-cols-[1.4fr_1fr_1.4fr_auto] gap-3 items-center">
      <div className="relative">
        <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#8A87A1]" />
        <input data-testid="audit-search" className="taffy-input" style={{ paddingLeft: "2.25rem" }} placeholder="Person, Discord ID or target…" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
      </div>
      {sel("category", facets.categories, "All types")}
      {sel("action", facets.actions, "All actions")}
      {facets.guilds.length > 0 && sel("guild", facets.guilds, "All servers")}
      <button data-testid="audit-refresh-btn" className="taffy-btn btn-ghost" onClick={reload}><RefreshCw size={15} /></button>
    </div>
  );
}

function Row({ e, n }) {
  return (
    <div data-testid={`audit-row-${n}`} className="grid md:grid-cols-[150px_110px_1fr] gap-x-4 gap-y-1 rounded-2xl border-2 border-[#F0EEF7] px-4 py-3 text-sm">
      <span className="text-xs text-[#8A87A1]">{new Date(e.at).toLocaleString()}</span>
      <span><Badge tone={TONE[e.category] || "gray"}>{e.category}</Badge></span>
      <div className="min-w-0">
        <b>{e.actor_name}</b> <span className="text-[#5D5A72]">{e.action}</span>
        {e.target && <> · <span className="font-semibold">{e.target}</span></>}
        {e.guild_name && <span className="text-[#8A87A1]"> in {e.guild_name}</span>}
        {e.detail && <div className="text-xs text-[#8A87A1] truncate">{e.detail}</div>}
        {e.ip && <div className="text-xs text-[#8A87A1]" data-testid={`audit-ip-${n}`}>from {e.location || "unknown location"} · IP {e.ip}</div>}
      </div>
    </div>
  );
}

export default function ActivityPage() {
  const me = useMe();
  return me?.role === "owner" ? <Activity /> : <Navigate to="/" replace />;
}

export function ActivityLog({ api, base, showGuild = false }) {
  const [facets, setFacets] = useState({ categories: [], actions: [], guilds: [] });
  const [f, setF] = useState({ q: "", category: "", action: "", guild: "" });
  const [rows, setRows] = useState(null);
  const [more, setMore] = useState(false);
  const load = useCallback((before = "") => {
    api.get(base, { params: { ...f, before, limit: 100 } })
      .then((r) => { setRows((old) => (before ? [...(old || []), ...r.data] : r.data)); setMore(r.data.length === 100); })
      .catch((e) => toast.error(errMsg(e)));
  }, [api, f, base]);
  useEffect(() => { api.get(`${base}/facets`).then((r) => setFacets(r.data)).catch(() => {}); }, [api, base]);
  useEffect(() => { const t = setTimeout(() => load(), 250); return () => clearTimeout(t); }, [load]);
  return (
    <Card testid="audit-card">
      <Filters facets={{ ...facets, guilds: showGuild ? facets.guilds : [] }} f={f} setF={setF} reload={() => load()} />
      <div className="mt-5 space-y-2">
        {rows && rows.length === 0 && <Empty>Nothing matches these filters.</Empty>}
        {(rows || []).map((e, n) => <Row key={e.id} e={e} n={n} />)}
      </div>
      {more && <button data-testid="audit-load-more" className="taffy-btn btn-ghost mt-4" onClick={() => load(rows[rows.length - 1].at)}>Load older</button>}
    </Card>
  );
}

function Activity() {
  const api = useApi();
  return (
    <div className="space-y-6" data-testid="activity-page">
      <div className="fade-up">
        <p className="label-tiny">Overseer only</p>
        <h1 className="font-fredoka text-4xl font-semibold tracking-tight inline-flex items-center gap-3"><ScrollText /> Login activity</h1>
        <p className="text-[#8A87A1] mt-1">Who logged in, when and from where, failed logins, new accounts, password changes and servers adding or removing the bot. Each server's own activity is only visible to its owner.</p>
      </div>
      <ActivityLog api={api} base="/audit" />
    </div>
  );
}
