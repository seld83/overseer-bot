import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Search } from "lucide-react";
import { Card, Empty } from "@/components/kit";
import { errMsg } from "@/lib/api";

export default function InviteTracker({ api, gid }) {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  useEffect(() => { api.get(`/guilds/${gid}/invites`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))); }, [api, gid]);
  const term = q.trim().toLowerCase();
  const shown = (rows || []).filter((r) => !term || r.inviter_name.toLowerCase().includes(term) || r.inviter_id.includes(term) || r.members.some((m) => m.name.toLowerCase().includes(term) || m.id.includes(term)));
  return (
    <Card title="📨 Invite tracker" subtitle="Who invited who — great for checking “a friend invited me” answers. Also /checkinvite and /checkinvites in Discord." testid="invite-tracker-card">
      <div className="relative mb-3">
        <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#8A87A1]" />
        <input data-testid="invite-search" className="taffy-input" style={{ paddingLeft: "2.4rem" }} placeholder="Search a name or ID" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {rows && shown.length === 0 && <Empty>No tracked joins yet. New joins are tracked from now on.</Empty>}
      <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
        {shown.map((r) => (
          <details key={r.inviter_id || r.inviter_name} data-testid={`invite-row-${r.inviter_id || "unknown"}`} className="rounded-2xl border-2 border-[#F0EEF7] px-4 py-2.5">
            <summary className="cursor-pointer flex items-center justify-between gap-3"><span className="font-bold">{r.inviter_name}</span><span className="text-sm text-[#8A87A1]">{r.count} invited</span></summary>
            <div className="mt-2 space-y-1">
              {r.members.map((m) => <div key={m.id + m.at} className="text-sm flex justify-between gap-3"><span>{m.name}</span><span className="text-[#8A87A1]">{new Date(m.at).toLocaleDateString()} · {m.code}</span></div>)}
            </div>
          </details>
        ))}
      </div>
    </Card>
  );
}
