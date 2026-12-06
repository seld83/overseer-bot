import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Archive, RotateCcw, Trash2, Undo2, Download, RefreshCcw } from "lucide-react";
import { Card, Empty, Badge, ToggleRow } from "@/components/kit";
import { errMsg } from "@/lib/api";

export default function BackupsTab({ api, gid }) {
  const [rows, setRows] = useState([]);
  const [opts, setOpts] = useState({ structure: true, settings: true });
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.get(`/guilds/${gid}/backups`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [api, gid]);
  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t); }, [load]);
  const create = async () => { setBusy(true); try { await api.post(`/guilds/${gid}/backups`); toast.success("Backup saved"); load(); } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  const restore = async (b) => {
    if (!window.confirm("Restore this backup? Missing roles and channels are recreated and permissions are put back. Nothing is deleted.")) return;
    try { await api.post(`/guilds/${gid}/backups/${b.id}/restore`, opts); toast.success("Restore started — this can take a minute"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const undo = async (b) => {
    if (!window.confirm("Undo the last restore? Roles and channels it created are deleted and everything goes back to how it was right before.")) return;
    try { await api.post(`/guilds/${gid}/backups/${b.id}/undo`); toast.success("Undoing the restore…"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const exportData = async () => {
    const r = await api.get(`/guilds/${gid}/export`);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(r.data, null, 2)], { type: "application/json" }));
    a.download = `overseer-${gid}-export.json`; a.click();
  };
  const resetAll = async () => {
    if (!window.confirm("Reset ALL bot settings for this server to defaults? A backup is saved first, so you can restore it.")) return;
    try { await api.post(`/guilds/${gid}/reset-settings`); toast.success("Settings reset — reload to see them"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (b) => { if (!window.confirm("Delete this backup?")) return; await api.delete(`/guilds/${gid}/backups/${b.id}`); load(); };
  return (
    <div className="grid xl:grid-cols-[380px_1fr] gap-6 items-start">
      <Card title="Server backups" subtitle="Saves your roles, channels, categories, permissions and all bot settings. Messages are never saved. Only you (the server owner) can see or restore these. The last 10 are kept." testid="backups-card">
        <button data-testid="backup-create-btn" disabled={busy} onClick={create} className="taffy-btn btn-primary"><Archive size={15} /> {busy ? "Saving…" : "Back up now"}</button>
        <div className="mt-5 space-y-1">
          <p className="label-tiny">When restoring</p>
          <ToggleRow label="Roles, channels & permissions" testid="restore-structure" checked={opts.structure} onChange={(v) => setOpts({ ...opts, structure: v })} />
          <ToggleRow label="Bot settings" testid="restore-settings" checked={opts.settings} onChange={(v) => setOpts({ ...opts, settings: v })} />
        </div>
        <div className="mt-6 pt-5 border-t-2 border-dashed border-[#F0EEF7] space-y-2">
          <p className="label-tiny">Owner tools</p>
          <button data-testid="export-data-btn" onClick={exportData} className="taffy-btn btn-ghost w-full justify-center"><Download size={15} /> Download all server data</button>
          <button data-testid="reset-settings-btn" onClick={resetAll} className="taffy-btn btn-danger w-full justify-center"><RefreshCcw size={15} /> Reset bot settings to defaults</button>
        </div>
      </Card>
      <Card title="Saved backups" testid="backups-list-card">
        {rows.length === 0 && <Empty>No backups yet.</Empty>}
        <div className="space-y-2">
          {rows.map((b, n) => (
            <div key={b.id} data-testid={`backup-row-${n}`} className="flex flex-wrap items-center gap-3 rounded-2xl border-2 border-[#F0EEF7] px-4 py-3">
              <div className="flex-1 min-w-[200px]">
                <div className="font-semibold">{new Date(b.created_at).toLocaleString()}</div>
                <div className="text-xs text-[#8A87A1]">{b.roles} roles · {b.channels} channels · by {b.by}</div>
                {b.restore_status && <div className="mt-1"><Badge tone={b.restore_status.startsWith("failed") ? "pink" : b.restore_status === "running" ? "sun" : "mint"}>{b.restore_status}</Badge></div>}
              </div>
              <button data-testid={`backup-restore-${n}`} onClick={() => restore(b)} disabled={b.restore_status === "running"} className="taffy-btn btn-ghost"><RotateCcw size={14} /> Restore</button>
              {b.can_undo && <button data-testid={`backup-undo-${n}`} onClick={() => undo(b)} className="taffy-btn btn-ghost"><Undo2 size={14} /> Undo restore</button>}
              <button data-testid={`backup-delete-${n}`} onClick={() => del(b)} className="taffy-btn btn-ghost"><Trash2 size={14} /></button>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
