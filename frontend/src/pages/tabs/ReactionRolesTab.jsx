import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, Eye, Send, Wand2 } from "lucide-react";
import { Card, Field, Select } from "@/components/kit";
import { Switch } from "@/components/ui/switch";
import { errMsg } from "@/lib/api";

function Panel({ idx, panel, ctx }) {
  const { api, gid, meta, update, save, dirty, replace } = ctx;
  const [img, setImg] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (fn) => update((c) => fn(c.reaction_panels[idx]));
  const roles = meta.roles.map((r) => ({ id: r.id, label: r.name }));

  const preview = async () => {
    try {
      const r = await api.post("/preview/panel", { title: panel.title, roles: panel.roles, seed: idx, exclusive: !!panel.exclusive }, { responseType: "blob" });
      setImg(URL.createObjectURL(r.data));
    } catch (e) { toast.error(errMsg(e)); }
  };
  useEffect(() => {
    const t = setTimeout(preview, 600);
    return () => clearTimeout(t);
  }, [panel.title, panel.exclusive, JSON.stringify(panel.roles)]); // eslint-disable-line react-hooks/exhaustive-deps

  const publish = async () => {
    setBusy(true);
    try {
      if (dirty && !(await save())) { setBusy(false); return; }
      const r = await api.post(`/guilds/${gid}/panels/${idx}/publish`);
      replace(r.data.config);
      toast.success(r.data.result === "posted" ? `${panel.title} card posted & reactions added` : `${panel.title} is turned off, so its old post was taken down`);
      preview();
    } catch (e) { toast.error(errMsg(e)); }
    setBusy(false);
  };

  return (
    <Card testid={`panel-${panel.key}`} title={`${idx + 1}. ${panel.title}`} subtitle={panel.message_id ? "Posted — saving name/color changes updates the Discord image automatically" : "Not posted yet"}
      action={<Switch data-testid={`panel-enabled-${panel.key}`} checked={panel.enabled} onCheckedChange={(v) => set((p) => { p.enabled = v; })} className="data-[state=checked]:bg-[#B19CD9]" />}>
      <div className="grid 2xl:grid-cols-[1fr_420px] gap-6">
        <div className="space-y-3">
          <Field label="Card title">
            <input data-testid={`panel-title-${panel.key}`} className="taffy-input" value={panel.title} onChange={(e) => set((p) => { p.title = e.target.value; })} />
          </Field>
          <label className="flex items-center gap-3 text-sm font-semibold">
            <Switch data-testid={`panel-exclusive-${panel.key}`} checked={!!panel.exclusive} onCheckedChange={(v) => set((p) => { p.exclusive = v; })} className="data-[state=checked]:bg-[#B19CD9]" />
            Pick one only (choosing a role removes the others on this card)
          </label>
          <div className="label-tiny pt-2">Roles</div>
          {panel.roles.map((r, ri) => (
            <div key={ri} data-testid={`panel-${panel.key}-role-${ri}`} className="grid grid-cols-[56px_1fr_44px_1fr_32px] gap-2 items-center">
              <input className="taffy-input text-center px-1" value={r.emoji} placeholder="😀" data-testid={`panel-${panel.key}-emoji-${ri}`}
                onChange={(e) => set((p) => { p.roles[ri].emoji = e.target.value; })} />
              <input className="taffy-input" value={r.name} placeholder="Role name" data-testid={`panel-${panel.key}-name-${ri}`}
                onChange={(e) => set((p) => { p.roles[ri].name = e.target.value; })} />
              <input type="color" className="h-10 w-11 rounded-xl border-2 border-[#E8E6F2] bg-white p-1 cursor-pointer" value={r.color || "#c8bee6"}
                data-testid={`panel-${panel.key}-color-${ri}`} onChange={(e) => set((p) => { p.roles[ri].color = e.target.value; })} />
              <Select testid={`panel-${panel.key}-link-${ri}`} value={r.role_id} options={roles} placeholder="create / match by name"
                onChange={(v) => set((p) => { p.roles[ri].role_id = v; })} />
              <button data-testid={`panel-${panel.key}-remove-${ri}`} onClick={() => set((p) => { p.roles.splice(ri, 1); })} className="text-[#8A87A1] hover:text-[#C2405E]"><Trash2 size={16} /></button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2 pt-2">
            <button data-testid={`panel-add-role-${panel.key}`} disabled={panel.roles.length >= 20} onClick={() => set((p) => { p.roles.push({ role_id: "", name: "", emoji: "", color: "" }); })} className="taffy-btn btn-ghost"><Plus size={15} /> Add role</button>
            <button data-testid={`panel-preview-${panel.key}`} onClick={preview} className="taffy-btn btn-mint"><Eye size={15} /> Preview card</button>
            <button data-testid={`panel-publish-${panel.key}`} onClick={publish} disabled={busy} className="taffy-btn btn-primary"><Send size={15} />{busy ? "Posting…" : "Save & post to Discord"}</button>
          </div>
        </div>
        <div className="rounded-2xl border-2 border-dashed border-[#E8E6F2] min-h-[200px] grid place-items-center overflow-hidden bg-[#F9F8FF]">
          {img ? <img src={img} alt="preview" data-testid={`panel-preview-img-${panel.key}`} className="w-full" /> : <span className="text-sm text-[#8A87A1]">Click "Preview card"</span>}
        </div>
      </div>
    </Card>
  );
}

export default function ReactionRolesTab(ctx) {
  const { api, gid, cfg, meta, replace } = ctx;
  const channel = meta.channels.find((c) => c.id === cfg.channels.roles_channel);
  const importRoles = async () => {
    try { const r = await api.post(`/guilds/${gid}/import-roles`); replace(r.data.config); toast.success(`Matched ${r.data.matched} existing roles`); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6">
      <div className="taffy-card p-5 flex flex-wrap items-center gap-4 justify-between">
        <div className="text-sm text-[#5D5A72]">Cards post to <b data-testid="roles-channel-name">{channel ? `#${channel.name}` : "no channel set (Channels & Roles tab)"}</b>. Each card is a fresh pastel image, regenerated every time you post.</div>
        <button data-testid="import-roles-btn" onClick={importRoles} className="taffy-btn btn-pink"><Wand2 size={15} /> Match existing server roles</button>
      </div>
      {cfg.reaction_panels.map((p, i) => <Panel key={p.key} idx={i} panel={p} ctx={ctx} />)}
    </div>
  );
}
