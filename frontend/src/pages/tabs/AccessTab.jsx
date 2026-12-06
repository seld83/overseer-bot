import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Search } from "lucide-react";
import { Card, Badge, Empty } from "@/components/kit";
import { errMsg } from "@/lib/api";

const tone = { admin: "pink", mod: "lav", viewer: "gray" };

export default function AccessTab({ api, gid }) {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const load = (query = q) => api.get(`/guilds/${gid}/member-perms`, { params: { q: query } }).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e)));
  useEffect(() => { load(""); }, [api, gid]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = async (m, perm) => {
    try { await api.put(`/guilds/${gid}/member-perms/${m.id}`, { perm }); setRows((rs) => rs.map((x) => (x.id === m.id ? { ...x, override: perm } : x))); toast.success(`${m.name}: ${perm}`); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Dashboard access" subtitle="You decide who helps run this server on the dashboard. Admin: all settings and member chat. Mod: warnings, blocked words and purges. Viewer (default): only their own info. Backups, transcripts, this page and the activity log stay owner-only." testid="access-card">
      <form onSubmit={(e) => { e.preventDefault(); load(); }} className="flex gap-3 mb-5 max-w-lg">
        <div className="relative flex-1"><Search size={16} className="absolute left-3 top-3 text-[#8A87A1]" />
          <input data-testid="access-search" className="taffy-input !pl-9" placeholder="Search members" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <button data-testid="access-search-btn" className="taffy-btn btn-primary">Search</button>
      </form>
      {!rows ? null : rows.length === 0 ? <Empty>No members found.</Empty> : (
        <div className="space-y-2">
          {rows.map((m) => (
            <div key={m.id} data-testid={`access-row-${m.id}`} className="flex flex-wrap items-center gap-3 rounded-xl border-2 border-[#F0EEF7] px-4 py-2.5">
              <img src={m.avatar} alt="" className="h-9 w-9 rounded-full" />
              <div className="flex-1 min-w-[160px]">
                <div className="font-bold">{m.name} <span className="text-xs text-[#8A87A1] font-normal">@{m.username}</span></div>
                <div className="text-xs text-[#8A87A1]">{m.dashboard_account ? `Dashboard: ${m.dashboard_account}` : "No dashboard account yet"}</div>
              </div>
              {m.is_owner ? <Badge tone="mint">Owner</Badge> : (
                <select data-testid={`access-select-${m.id}`} className="taffy-input !w-36" value={m.override} onChange={(e) => set(m, e.target.value)}>
                  <option value="auto">Viewer</option><option value="admin">Admin</option><option value="mod">Mod</option>
                </select>
              )}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
