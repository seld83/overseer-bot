import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Search } from "lucide-react";
import { Card, Field, Empty } from "@/components/kit";
import { errMsg } from "@/lib/api";

export default function PurgeTab({ api, gid }) {
  const [f, setF] = useState({ user: "", channel: "", date: "" });
  const [rows, setRows] = useState([]);
  const load = (params = f) => api.get(`/guilds/${gid}/purges`, { params }).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e)));
  useEffect(() => { load({}); }, [api, gid]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <Card title="Purge backups" subtitle="Messages removed with /purge are kept here for 4 weeks, then deleted automatically." testid="purge-card">
      <form onSubmit={(e) => { e.preventDefault(); load(); }} className="grid sm:grid-cols-4 gap-3 items-end mb-6">
        <Field label="User"><input data-testid="purge-filter-user" className="taffy-input" value={f.user} placeholder="name or ID" onChange={(e) => setF({ ...f, user: e.target.value })} /></Field>
        <Field label="Channel"><input data-testid="purge-filter-channel" className="taffy-input" value={f.channel} placeholder="general" onChange={(e) => setF({ ...f, channel: e.target.value })} /></Field>
        <Field label="Sent on"><input data-testid="purge-filter-date" type="date" className="taffy-input" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
        <button data-testid="purge-search-btn" className="taffy-btn btn-primary justify-center"><Search size={15} /> Search</button>
      </form>
      {rows.length === 0 ? <Empty>No purged messages found.</Empty> : (
        <div className="space-y-2">
          {rows.map((m) => (
            <div key={m.id} data-testid={`purge-row-${m.id}`} className="rounded-xl border-2 border-[#F0EEF7] px-4 py-3">
              <div className="flex flex-wrap gap-x-3 text-xs text-[#8A87A1]">
                <b className="text-[#2D2A3E]">{m.author_name}</b><span>#{m.channel_name}</span><span>{new Date(m.created_at).toLocaleString()}</span><span>purged by {m.purged_by}</span>
              </div>
              <div className="text-sm mt-1 whitespace-pre-wrap break-words">{m.content || <i className="text-[#8A87A1]">(no text)</i>}</div>
              {m.attachments?.map((a) => <a key={a} href={a} target="_blank" rel="noreferrer" className="text-xs text-[#8B6FC6] underline block">{a}</a>)}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
