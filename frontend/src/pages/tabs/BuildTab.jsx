import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Wand2, Plus } from "lucide-react";
import { Card, Field } from "@/components/kit";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { errMsg } from "@/lib/api";

function Presets({ api, gid }) {
  const [list, setList] = useState([]);
  const [pick, setPick] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/presets").then((r) => setList(r.data)).catch(() => {}); }, [api]);
  const go = async () => {
    if (busy) return;
    setBusy(true);
    try { const r = await api.post(`/guilds/${gid}/presets/${pick.key}`); toast.success(`Added ${r.data.channels.length} channels and ${r.data.roles.length} roles`); }
    catch (e) { toast.error(errMsg(e)); }
    setBusy(false);
  };
  return (
    <Card title="✨ Server presets" subtitle="One click adds a ready-made set of categories, channels and roles. Anything you already have is kept, and nothing is deleted." testid="presets-card">
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
        {list.map((p) => (
          <div key={p.key} data-testid={`preset-${p.key}`} className="rounded-2xl border-2 border-[#F0EEF7] p-4 flex flex-col gap-2 transition-transform hover:-translate-y-0.5">
            <div className="font-fredoka text-lg">{p.name}</div>
            <div className="text-xs text-[#8A87A1] flex-1">{p.layout.map(([c, ch]) => `${c}: ${ch.map((x) => x.replace("#", "🔊 ")).join(", ")}`).join(" · ")}</div>
            <div className="text-xs"><b>Roles:</b> {p.roles.join(", ")}</div>
            <button type="button" data-testid={`preset-apply-${p.key}`} disabled={busy} onClick={() => setPick(p)} className="taffy-btn btn-pink justify-center"><Wand2 size={14} /> {busy ? "Working…" : "Use this preset"}</button>
          </div>
        ))}
      </div>
      <AlertDialog open={!!pick} onOpenChange={(o) => !o && setPick(null)}>
        <AlertDialogContent data-testid="preset-confirm-dialog">
          <AlertDialogHeader><AlertDialogTitle>Add the {pick?.name} preset?</AlertDialogTitle>
            <AlertDialogDescription>Overseer creates the missing categories, channels and roles in your real server.</AlertDialogDescription></AlertDialogHeader>
          <AlertDialogFooter><AlertDialogCancel data-testid="preset-cancel">Cancel</AlertDialogCancel><AlertDialogAction data-testid="preset-confirm" onClick={go}>Add it</AlertDialogAction></AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Card>
  );
}

function Builder({ api, gid, meta }) {
  const [f, setF] = useState({ kind: "text", name: "", parent: "", color: "#FFD1DC" });
  const [busy, setBusy] = useState(false);
  const cats = meta.channels.filter((c) => c.type === "category");
  const make = async (e) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try { await api.post(`/guilds/${gid}/create`, f); toast.success(`${f.name} created — reload to see it in the pickers`); setF({ ...f, name: "" }); }
    catch (err) { toast.error(errMsg(err)); }
    setBusy(false);
  };
  return (
    <Card title="🧱 Create channels & roles" subtitle="Make something new in your server without opening Discord." testid="builder-card">
      <form onSubmit={make} className="grid sm:grid-cols-[150px_1fr_1fr_auto] gap-3 items-end">
        <Field label="Type"><select data-testid="builder-kind" className="taffy-input" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
          <option value="text">Text channel</option><option value="voice">Voice channel</option><option value="category">Category</option><option value="role">Role</option></select></Field>
        <Field label="Name"><input data-testid="builder-name" className="taffy-input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        {f.kind === "role" ? <Field label="Colour"><input data-testid="builder-color" type="color" className="taffy-input h-11 p-1" value={f.color} onChange={(e) => setF({ ...f, color: e.target.value })} /></Field>
          : <Field label="Category"><select data-testid="builder-parent" disabled={f.kind === "category"} className="taffy-input" value={f.parent} onChange={(e) => setF({ ...f, parent: e.target.value })}><option value="">— none —</option>{cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>}
        <button data-testid="builder-create-btn" disabled={busy} className="taffy-btn btn-primary"><Plus size={15} /> {busy ? "Creating…" : "Create"}</button>
      </form>
    </Card>
  );
}

export default function BuildTab(props) {
  return <div className="space-y-6"><Presets {...props} /><Builder {...props} /></div>;
}
