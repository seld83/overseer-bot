import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, ShieldCheck, Wand2 } from "lucide-react";
import { Card, Badge, ToggleRow } from "@/components/kit";
import { useApi, useAuth, errMsg } from "@/lib/api";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";

export default function AllowlistCard() {
  const api = useApi();
  const { refresh } = useAuth();
  const [d, setD] = useState(null);
  const [row, setRow] = useState({ id: "", note: "" });
  const [confirm, setConfirm] = useState(false);
  const applyAll = async () => {
    try { const r = await api.post("/allowlist/bulk", { action: "apply_all" }); setD(r.data); toast.success(d.enabled ? "Every server now needs your approval" : "Overseer is active in every server"); window.dispatchEvent(new Event("overseer-servers-changed")); }
    catch (e) { toast.error(errMsg(e)); }
  };
  useEffect(() => {
    const load = () => api.get("/allowlist").then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e)));
    load(); window.addEventListener("allowlist-changed", load);
    return () => window.removeEventListener("allowlist-changed", load);
  }, [api]);
  const save = async (next) => {
    try { const r = await api.put("/allowlist", { enabled: next.enabled, servers: next.servers }); setD(r.data); toast.success("Authorized servers saved"); refresh(); window.dispatchEvent(new Event("overseer-servers-changed")); }
    catch (e) { toast.error(errMsg(e)); }
  };
  if (!d) return null;
  const add = (e) => {
    e.preventDefault();
    if (!/^\d{15,22}$/.test(row.id.trim())) return toast.error("Paste a valid server ID (numbers only)");
    save({ ...d, servers: [...d.servers.filter((s) => s.id !== row.id.trim()), { id: row.id.trim(), note: row.note }] });
    setRow({ id: "", note: "" });
  };
  const unauth = d.joined.filter((g) => !g.authorized);
  return (
    <Card title="Authorized servers" subtitle="Overseer only works in servers on this list." testid="allowlist-card">
      <ToggleRow label="Servers need my permission" testid="allowlist-enabled" checked={d.enabled} onChange={(v) => save({ ...d, enabled: v })}
        hint={d.enabled ? "On: new servers stay inactive until you add their ID. The owner gets a DM telling them to ask you, and the bot leaves after 7 days." : "Off: anyone can add Overseer and it works straight away. Servers that already have it keep their current status."} />
      <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-[#F7F5FF] px-4 py-3 my-3">
        <p className="text-sm text-[#5D5A72] flex-1 min-w-[220px]">{d.enabled ? "Turned this on? Servers that already have the bot stay active unless you apply it to all of them." : "Turned this off? Servers waiting for approval stay inactive unless you apply it to all of them."}</p>
        <button data-testid="allowlist-apply-all-btn" onClick={() => setConfirm(true)} className="taffy-btn btn-ghost"><Wand2 size={15} /> Apply to all servers</button>
      </div>
      <AlertDialog open={confirm} onOpenChange={setConfirm}>
        <AlertDialogContent data-testid="allowlist-apply-all-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>Apply to every server?</AlertDialogTitle>
            <AlertDialogDescription>{d.enabled ? "Every server except the ones you own becomes inactive until you approve it again." : "Overseer becomes active in every server it's in right now."}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="allowlist-apply-all-cancel">Cancel</AlertDialogCancel>
            <AlertDialogAction data-testid="allowlist-apply-all-confirm" onClick={applyAll}>Apply to all</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <form onSubmit={add} className="grid sm:grid-cols-[1fr_1fr_auto] gap-3 my-4">
        <input data-testid="allowlist-id-input" className="taffy-input" placeholder="Server ID" value={row.id} onChange={(e) => setRow({ ...row, id: e.target.value })} />
        <input data-testid="allowlist-note-input" className="taffy-input" placeholder="Note (optional)" value={row.note} onChange={(e) => setRow({ ...row, note: e.target.value })} />
        <button data-testid="allowlist-add-btn" className="taffy-btn btn-primary justify-center"><Plus size={15} /> Add</button>
      </form>
      <div className="space-y-2">
        {d.servers.map((s) => (
          <div key={s.id} data-testid={`allowlist-row-${s.id}`} className="flex items-center gap-3 rounded-xl border-2 border-[#F0EEF7] px-4 py-2.5">
            <ShieldCheck size={16} className="text-[#2F7A5C]" />
            <span className="font-mono text-sm flex-1">{s.id}</span><span className="text-sm text-[#5D5A72]">{s.note}</span>
            <button data-testid={`allowlist-remove-${s.id}`} onClick={() => save({ ...d, servers: d.servers.filter((x) => x.id !== s.id) })} className="text-[#8A87A1] hover:text-[#C2405E]"><Trash2 size={15} /></button>
          </div>
        ))}
      </div>
      {unauth.length > 0 && (
        <div className="mt-4 space-y-2">
          <div className="label-tiny">Joined but not authorized</div>
          {unauth.map((g) => (
            <div key={g.id} className="flex items-center gap-3 text-sm">
              <Badge tone="sun">inactive</Badge><span className="flex-1">{g.name} <span className="font-mono text-xs text-[#8A87A1]">{g.id}</span></span>
              <button data-testid={`allowlist-approve-${g.id}`} onClick={() => save({ ...d, servers: [...d.servers, { id: g.id, note: g.name }] })} className="taffy-btn btn-mint text-xs">Authorize</button>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
