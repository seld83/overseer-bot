import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Search, Trash2, FileText } from "lucide-react";
import { Card, Badge, Empty } from "@/components/kit";
import { errMsg } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const tone = { counted: "pink", formal: "sun", expired: "gray", removed: "gray" };
const fmt = (s) => (s ? new Date(s).toLocaleString() : "—");

export default function WarningsTab({ api, gid, meta }) {
  const [q, setQ] = useState("");
  const [warnings, setWarnings] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [open, setOpen] = useState(null);

  const load = (query = q) => {
    api.get(`/guilds/${gid}/warnings`, { params: { q: query } }).then((r) => setWarnings(r.data)).catch((e) => toast.error(errMsg(e)));
    if (meta?.access === "owner") api.get(`/guilds/${gid}/tickets`, { params: { q: query } }).then((r) => setTickets(r.data)).catch(() => {});
  };
  useEffect(() => { load(""); }, [api, gid]); // eslint-disable-line react-hooks/exhaustive-deps

  const remove = async (w) => {
    try { await api.delete(`/guilds/${gid}/warnings/${w.id}`); toast.success("Warning removed"); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={(e) => { e.preventDefault(); load(); }} className="flex gap-3 max-w-xl">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-3 text-[#8A87A1]" />
          <input data-testid="warnings-search" className="taffy-input !pl-9 bg-white" placeholder="Search by member name or user ID" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <button data-testid="warnings-search-btn" className="taffy-btn btn-primary">Search</button>
      </form>
      <Card title={`Warnings (${warnings.length})`} subtitle="Warnings expire from the ladder after 6 months but stay here forever." testid="warnings-card">
        {warnings.length === 0 ? <Empty>No warnings found.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left label-tiny">
                <th className="py-2 pr-3">Date</th><th className="pr-3">Member</th><th className="pr-3">Reason</th><th className="pr-3">Offense</th><th className="pr-3">Status</th><th className="pr-3">By</th><th />
              </tr></thead>
              <tbody>
                {warnings.map((w) => (
                  <tr key={w.id} data-testid={`warning-row-${w.id}`} className="border-t-2 border-[#F0EEF7]">
                    <td className="py-3 pr-3 whitespace-nowrap text-[#5D5A72]">{fmt(w.created_at)}</td>
                    <td className="pr-3 font-bold">{w.user_name}<div className="text-[11px] text-[#8A87A1] font-normal">{w.user_id}</div></td>
                    <td className="pr-3">{w.reason}</td>
                    <td className="pr-3">{w.offense_word ? <span className="spoiler font-bold">{w.offense_word}</span> : "—"}</td>
                    <td className="pr-3"><Badge tone={tone[w.status]}>{w.status}{w.counted && w.number ? ` ${w.number}/5` : ""}</Badge>
                      {w.appeal_status && <span className="ml-1"><Badge tone="mint" testid={`warning-appeal-${w.id}`}>appeal {w.appeal_status}</Badge></span>}</td>
                    <td className="pr-3 text-[#5D5A72]">{w.moderator_name}</td>
                    <td>{!w.removed && <button data-testid={`warning-remove-${w.id}`} onClick={() => remove(w)} className="text-[#8A87A1] hover:text-[#C2405E]"><Trash2 size={15} /></button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {meta?.access === "owner" && <Card title={`Tickets & investigations (${tickets.length})`} subtitle="Transcripts are saved when a ticket closes." testid="tickets-card">
        {tickets.length === 0 ? <Empty>No tickets yet.</Empty> : (
          <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
            {tickets.map((t) => (
              <button key={t.id} data-testid={`ticket-${t.id}`} onClick={() => setOpen(t)} className="text-left rounded-2xl border-2 border-[#E8E6F2] p-4 hover:border-[#B19CD9] transition-colors duration-200">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-fredoka truncate">#{t.channel_name}</span>
                  <Badge tone={t.status === "open" ? "mint" : "gray"}>{t.status}</Badge>
                </div>
                <div className="text-xs text-[#8A87A1] mt-1">{t.kind === "investigation" ? `Investigation · ${t.subject_name}` : t.kind === "appeal" ? `Appeal by ${t.opener_name}` : `Opened by ${t.opener_name}`}</div>
                <div className="text-xs text-[#8A87A1]">{fmt(t.created_at)}</div>
              </button>
            ))}
          </div>
        )}
      </Card>}
      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="bg-white max-w-3xl rounded-2xl" data-testid="transcript-dialog">
          <DialogHeader><DialogTitle className="font-fredoka flex items-center gap-2"><FileText size={18} /> #{open?.channel_name}</DialogTitle></DialogHeader>
          <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap text-xs bg-[#F9F8FF] rounded-xl p-4 border-2 border-[#E8E6F2]">{open?.transcript || "Transcript is saved when the ticket closes."}</pre>
        </DialogContent>
      </Dialog>
    </div>
  );
}
