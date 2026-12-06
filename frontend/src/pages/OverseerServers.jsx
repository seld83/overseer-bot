import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Crown, Trash2, Send, Users, Power, PowerOff } from "lucide-react";
import { useApi, errMsg } from "@/lib/api";
import { Badge, Card, Empty } from "@/components/kit";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";

function ActionDialog({ open, onClose, title, desc, cta, danger, onSubmit, testid }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => { setBusy(true); try { await onSubmit(text); setText(""); onClose(); } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-white rounded-2xl border-2" data-testid={`${testid}-dialog`}>
        <DialogHeader><DialogTitle className="font-fredoka">{title}</DialogTitle><DialogDescription>{desc}</DialogDescription></DialogHeader>
        <textarea data-testid={`${testid}-text`} rows={5} className="taffy-input" value={text} onChange={(e) => setText(e.target.value)} placeholder={danger ? "Reason (sent to the server owner)" : "Your message to the server owner"} />
        <button data-testid={`${testid}-submit`} disabled={busy || !text.trim()} onClick={go} className={`taffy-btn ${danger ? "btn-danger" : "btn-primary"} justify-center`}>{cta}</button>
      </DialogContent>
    </Dialog>
  );
}

function Row({ g, onDm, onRemove, picked, onPick, onToggle }) {
  const days = g.pending_since ? Math.max(0, 7 - Math.floor((Date.now() - new Date(g.pending_since)) / 86400000)) : null;
  return (
    <div data-testid={`ov-server-${g.id}`} className={`flex flex-wrap items-center gap-3 rounded-2xl border-2 px-4 py-3 transition-colors ${picked ? "border-[#C8A2C8] bg-[#FBF8FF]" : "border-[#F0EEF7]"}`}>
      <input type="checkbox" data-testid={`ov-pick-${g.id}`} checked={picked} onChange={() => onPick(g.id)} className="h-4 w-4 accent-[#C8A2C8]" />
      {g.icon ? <img src={g.icon} alt="" className="h-10 w-10 rounded-xl" /> : <div className="h-10 w-10 rounded-xl bg-[#FFD1DC] grid place-items-center font-fredoka">{g.name[0]}</div>}
      <div className="flex-1 min-w-[200px]">
        <div className="font-bold">{g.name} <span className="text-xs text-[#8A87A1] font-normal">{g.id}</span></div>
        <div className="text-xs text-[#8A87A1] flex flex-wrap gap-x-3"><span className="inline-flex items-center gap-1"><Crown size={12} />{g.owner_name}</span><span className="inline-flex items-center gap-1"><Users size={12} />{g.member_count}</span>
          <span>{g.backups} backups · {g.transcripts} transcripts (contents private)</span></div>
      </div>
      {g.approved ? <Badge tone="mint">active</Badge> : <Badge tone="sun">{days === null ? "inactive" : `inactive · leaves in ${days}d`}</Badge>}
      <button data-testid={`ov-toggle-${g.id}`} onClick={() => onToggle([g.id], !g.approved)} className={`taffy-btn ${g.approved ? "btn-ghost" : "btn-mint"}`}>
        {g.approved ? <><PowerOff size={14} /> Deactivate</> : <><Power size={14} /> Activate</>}</button>
      <button data-testid={`ov-dm-${g.id}`} onClick={() => onDm(g)} className="taffy-btn btn-ghost"><Send size={14} /> Message owner</button>
      <button data-testid={`ov-remove-${g.id}`} onClick={() => onRemove(g)} className="taffy-btn btn-danger"><Trash2 size={14} /> Remove</button>
    </div>
  );
}

export default function OverseerServers() {
  const api = useApi();
  const [rows, setRows] = useState(null);
  const [dm, setDm] = useState(null);
  const [rm, setRm] = useState(null);
  const [picked, setPicked] = useState([]);
  const [bulkRm, setBulkRm] = useState(false);
  const load = () => api.get("/overseer/guilds").then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e)));
  useEffect(() => { load(); const f = () => load(); window.addEventListener("overseer-servers-changed", f); return () => window.removeEventListener("overseer-servers-changed", f); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const pick = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const all = rows && rows.length > 0 && picked.length === rows.length;
  const toggle = async (ids, active) => {
    try { await api.post("/allowlist/bulk", { action: active ? "activate" : "deactivate", ids }); toast.success(`${ids.length} server(s) ${active ? "activated" : "deactivated"}`); setPicked([]); load(); window.dispatchEvent(new Event("allowlist-changed")); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Every server with Overseer" subtitle="Tick servers to activate, deactivate or remove them one by one or all at once. You can also message their owner. Their settings, members and logs stay private to each server owner." testid="overseer-servers-card">
      {rows && rows.length === 0 && <Empty>The bot isn't in any servers yet.</Empty>}
      {rows && rows.length > 0 && (
        <div data-testid="ov-bulk-bar" className="flex flex-wrap items-center gap-2 mb-3 rounded-2xl bg-[#F7F5FF] px-4 py-2.5">
          <label className="inline-flex items-center gap-2 text-sm font-semibold mr-auto cursor-pointer">
            <input type="checkbox" data-testid="ov-pick-all" checked={all} onChange={() => setPicked(all ? [] : rows.map((g) => g.id))} className="h-4 w-4 accent-[#C8A2C8]" />
            {picked.length ? `${picked.length} selected` : "Select all"}
          </label>
          <button data-testid="ov-bulk-activate" disabled={!picked.length} onClick={() => toggle(picked, true)} className="taffy-btn btn-mint text-xs"><Power size={13} /> Activate</button>
          <button data-testid="ov-bulk-deactivate" disabled={!picked.length} onClick={() => toggle(picked, false)} className="taffy-btn btn-ghost text-xs"><PowerOff size={13} /> Deactivate</button>
          <button data-testid="ov-bulk-remove" disabled={!picked.length} onClick={() => setBulkRm(true)} className="taffy-btn btn-danger text-xs"><Trash2 size={13} /> Remove</button>
        </div>
      )}
      <div className="space-y-2">{(rows || []).map((g) => <Row key={g.id} g={g} onDm={setDm} onRemove={setRm} picked={picked.includes(g.id)} onPick={pick} onToggle={toggle} />)}</div>
      <ActionDialog open={bulkRm} onClose={() => setBulkRm(false)} testid="ov-bulk-remove" danger title={`Remove Overseer from ${picked.length} server(s)?`} desc="The bot DMs each server owner your reason, then leaves." cta="Remove bot"
        onSubmit={async (t) => { for (const id of picked) { await api.post(`/overseer/guilds/${id}/remove`, { reason: t }); } toast.success(`Left ${picked.length} server(s)`); setPicked([]); load(); }} />
      <ActionDialog open={!!dm} onClose={() => setDm(null)} testid="ov-dm" title={`Message the owner of ${dm?.name}`} desc="The bot DMs them. Their reply shows up in your Inbox." cta="Send DM"
        onSubmit={async (t) => { await api.post(`/overseer/guilds/${dm.id}/dm-owner`, { message: t }); toast.success("DM sent"); }} />
      <ActionDialog open={!!rm} onClose={() => setRm(null)} testid="ov-remove" danger title={`Remove Overseer from ${rm?.name}?`} desc="The bot DMs the server owner your reason, then leaves." cta="Remove bot"
        onSubmit={async (t) => { await api.post(`/overseer/guilds/${rm.id}/remove`, { reason: t }); toast.success(`Left ${rm.name}`); load(); }} />
    </Card>
  );
}
