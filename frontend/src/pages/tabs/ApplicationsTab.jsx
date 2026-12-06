import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, Send, Check, X } from "lucide-react";
import { Card, Field, Select, ToggleRow, NumberField, Empty, Badge } from "@/components/kit";
import { errMsg } from "@/lib/api";
import InviteTracker from "@/components/InviteTracker";

const textChans = (meta) => meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));
const roleOpts = (meta) => meta.roles.filter((r) => r.assignable !== false).map((r) => ({ id: r.id, label: r.name }));
const newForm = () => ({ id: "", name: "Moderator", description: "Help keep the server safe", open: true, cooldown_days: 7, review_channel: "", accept_role: "", ping_role: "",
  questions: ["How old are you?", "Why do you want to be a moderator?", "How active are you each week?"] });

function FormCard({ f, i, meta, update, dirty }) {
  const set = (k, v) => update((c) => { c.applications.forms[i][k] = v; });
  const setQ = (qi, v) => update((c) => { c.applications.forms[i].questions[qi] = v; });
  return (
    <div data-testid={`app-form-${i}`} className="rounded-2xl border-2 border-[#F0EEF7] p-4 space-y-3">
      <div className="grid sm:grid-cols-[1fr_auto] gap-2 items-end">
        <Field label="Form name"><input data-testid={`app-form-name-${i}`} className="taffy-input" value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>
        <button data-testid={`app-form-remove-${i}`} className="taffy-btn btn-ghost mb-0.5" onClick={() => update((c) => { c.applications.forms.splice(i, 1); })}><Trash2 size={15} /></button>
      </div>
      <Field label="Short description"><input data-testid={`app-form-desc-${i}`} className="taffy-input" value={f.description || ""} onChange={(e) => set("description", e.target.value)} /></Field>
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Send applications to"><Select testid={`app-form-review-${i}`} value={f.review_channel} options={textChans(meta)} onChange={(v) => set("review_channel", v)} /></Field>
        <Field label="Role given when accepted"><Select testid={`app-form-role-${i}`} value={f.accept_role} options={roleOpts(meta)} onChange={(v) => set("accept_role", v)} /></Field>
        <Field label="Ping this role on new ones"><Select testid={`app-form-ping-${i}`} value={f.ping_role} options={meta.roles.map((r) => ({ id: r.id, label: r.name }))} onChange={(v) => set("ping_role", v)} /></Field>
        <NumberField label="Days before re-applying" testid={`app-form-cooldown-${i}`} value={f.cooldown_days} onChange={(v) => set("cooldown_days", v)} />
      </div>
      <div className="space-y-2">
        <span className="label-tiny">Questions (up to 5)</span>
        {f.questions.map((q, qi) => (
          <div key={qi} className="flex gap-2">
            <input data-testid={`app-form-q-${i}-${qi}`} className="taffy-input" value={q} onChange={(e) => setQ(qi, e.target.value)} />
            <button data-testid={`app-form-q-remove-${i}-${qi}`} className="taffy-btn btn-ghost" onClick={() => update((c) => { c.applications.forms[i].questions.splice(qi, 1); })}><X size={14} /></button>
          </div>
        ))}
        {f.questions.length < 5 && <button data-testid={`app-form-q-add-${i}`} className="taffy-btn btn-ghost text-xs" onClick={() => update((c) => { c.applications.forms[i].questions.push(""); })}><Plus size={14} /> Add question</button>}
      </div>
      <ToggleRow label="Open for applications" testid={`app-form-open-${i}`} checked={f.open !== false} onChange={(v) => set("open", v)} />
      {!f.id && dirty && <p className="text-xs text-[#9A6B00]">Save changes to make this form live.</p>}
    </div>
  );
}

function Forms({ api, gid, meta, cfg, update, replace, dirty }) {
  const ap = cfg.applications;
  const post = async () => {
    if (dirty) return toast.error("Save your changes first, then post the panel.");
    try { const r = await api.post(`/guilds/${gid}/applications-panel`); replace(r.data.config); toast.success(r.data.result); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="📝 Application forms" subtitle="Members use /apply or the Apply button. Staff accept or deny with buttons in Discord or right here." testid="app-forms-card"
      action={<button data-testid="app-form-add-btn" className="taffy-btn btn-primary" onClick={() => update((c) => { c.applications.forms = [...(c.applications.forms || []), newForm()]; })}><Plus size={15} /> New form</button>}>
      <ToggleRow label="Applications on" testid="apps-enabled" checked={ap.enabled} onChange={(v) => update((c) => { c.applications.enabled = v; })} />
      <div className="grid sm:grid-cols-[1fr_auto] gap-2 items-end my-4">
        <Field label="Apply button channel"><Select testid="apps-panel-channel" value={ap.panel_channel} options={textChans(meta)} onChange={(v) => update((c) => { c.applications.panel_channel = v; })} /></Field>
        <button data-testid="apps-post-panel-btn" className="taffy-btn btn-pink mb-0.5" onClick={post}><Send size={15} /> {ap.panel_message_id ? "Update panel" : "Post panel"}</button>
      </div>
      {(ap.forms || []).length === 0 && <Empty>No forms yet — press “New form” to make a Moderator application.</Empty>}
      <div className="space-y-4">{(ap.forms || []).map((f, i) => <FormCard key={i} f={f} i={i} meta={meta} update={update} dirty={dirty} />)}</div>
    </Card>
  );
}

function Submissions({ api, gid }) {
  const [list, setList] = useState(null);
  const [status, setStatus] = useState("pending");
  const [reasons, setReasons] = useState({});
  const load = useCallback(() => api.get(`/guilds/${gid}/applications`, { params: { status } }).then((r) => setList(r.data)).catch((e) => toast.error(errMsg(e))), [api, gid, status]);
  useEffect(() => { load(); }, [load]);
  const decide = async (id, decision) => {
    try { await api.post(`/guilds/${gid}/applications/${id}/decide`, { decision, reason: reasons[id] || "" }); toast.success(`Application ${decision}`); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const tone = { pending: "sun", accepted: "mint", denied: "pink" };
  return (
    <Card title="📬 Submitted applications" testid="app-submissions-card"
      action={<select data-testid="apps-status-filter" className="taffy-input" value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="pending">Waiting</option><option value="accepted">Accepted</option><option value="denied">Denied</option><option value="">All</option></select>}>
      {list && list.length === 0 && <Empty>Nothing here yet.</Empty>}
      <div className="space-y-3">
        {(list || []).map((a) => (
          <div key={a.id} data-testid={`app-${a.id}`} className="rounded-2xl border-2 border-[#F0EEF7] p-4 space-y-2">
            <div className="flex items-center gap-3">
              {a.avatar && <img src={a.avatar} alt="" className="h-9 w-9 rounded-full" />}
              <div className="flex-1 min-w-0"><div className="font-semibold truncate">{a.user_name}</div><div className="text-xs text-[#8A87A1]">{a.form_name} · {new Date(a.at).toLocaleString()}</div></div>
              <Badge tone={tone[a.status]} testid={`app-status-${a.id}`}>{a.status}</Badge>
            </div>
            {a.answers.map((qa, qi) => (<div key={qi}><div className="label-tiny">{qa.q}</div><p className="text-sm whitespace-pre-wrap">{qa.a || "—"}</p></div>))}
            {a.status === "pending" ? (
              <div className="flex flex-wrap gap-2 pt-1">
                <input data-testid={`app-reason-${a.id}`} className="taffy-input flex-1 min-w-[180px]" placeholder="Note to them (optional)" value={reasons[a.id] || ""} onChange={(e) => setReasons({ ...reasons, [a.id]: e.target.value })} />
                <button data-testid={`app-accept-${a.id}`} className="taffy-btn btn-primary" onClick={() => decide(a.id, "accepted")}><Check size={15} /> Accept</button>
                <button data-testid={`app-deny-${a.id}`} className="taffy-btn btn-ghost" onClick={() => decide(a.id, "denied")}><X size={15} /> Deny</button>
              </div>
            ) : <p className="text-xs text-[#8A87A1]">By {a.reviewer || "staff"}{a.reason ? ` — ${a.reason}` : ""}</p>}
          </div>
        ))}
      </div>
    </Card>
  );
}

function Verification({ api, gid, meta, cfg, update, replace, dirty }) {
  const vc = cfg.verification;
  const set = (k, v) => update((c) => { c.verification[k] = v; });
  const cats = meta.channels.filter((c) => c.type === "category").map((c) => ({ id: c.id, label: c.name }));
  const post = async () => {
    if (dirty) return toast.error("Save your changes first, then post the panel.");
    try { const r = await api.post(`/guilds/${gid}/verification-panel`); replace(r.data.config); toast.success(r.data.result); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="🪪 Member verification" subtitle="New members press Verify and get a private ticket with your questions, a Copy button, and Accept / Deny buttons for staff. Use {member} to mention them." testid="verify-card">
      <ToggleRow label="Verification on" testid="verify-enabled" checked={vc.enabled} onChange={(v) => set("enabled", v)} />
      <div className="grid sm:grid-cols-2 gap-3 mt-3">
        <Field label="Verify button channel"><Select testid="verify-panel-channel" value={vc.panel_channel} options={textChans(meta)} onChange={(v) => set("panel_channel", v)} /></Field>
        <Field label="Create tickets in"><Select testid="verify-category" value={vc.category} options={cats} onChange={(v) => set("category", v)} /></Field>
        <Field label="Remove this role when accepted"><Select testid="verify-remove-role" value={vc.remove_role} options={roleOpts(meta)} onChange={(v) => set("remove_role", v)} /></Field>
        <Field label="Give this role when accepted"><Select testid="verify-add-role" value={vc.add_role} options={roleOpts(meta)} onChange={(v) => set("add_role", v)} /></Field>
      </div>
      <div className="space-y-3 mt-3">
        <Field label="Panel text"><textarea data-testid="verify-panel-text" rows={2} className="taffy-input" value={vc.panel_text} onChange={(e) => set("panel_text", e.target.value)} /></Field>
        <Field label="Questions (shown in every ticket)"><textarea data-testid="verify-questions" rows={8} className="taffy-input font-mono text-xs" value={vc.questions} onChange={(e) => set("questions", e.target.value)} /></Field>
        <Field label="Accepted message"><textarea data-testid="verify-accept-msg" rows={2} className="taffy-input" value={vc.accept_message} onChange={(e) => set("accept_message", e.target.value)} /></Field>
        <Field label="Denied message"><textarea data-testid="verify-deny-msg" rows={2} className="taffy-input" value={vc.deny_message} onChange={(e) => set("deny_message", e.target.value)} /></Field>
      </div>
      <button data-testid="verify-post-panel-btn" className="taffy-btn btn-pink mt-4" onClick={post}><Send size={15} /> {vc.panel_message_id ? "Update panel" : "Post panel"}</button>
    </Card>
  );
}

function Adult({ api, gid, meta, cfg, update, replace, dirty }) {
  const ac = cfg.adult || {};
  const set = (k, v) => update((c) => { c.adult = { ...(c.adult || {}), [k]: v }; });
  const cats = meta.channels.filter((c) => c.type === "category").map((c) => ({ id: c.id, label: c.name }));
  const roles = meta.roles.map((r) => ({ id: r.id, label: r.name }));
  const owner = meta.access === "owner";
  const post = async () => {
    if (dirty) return toast.error("Save your changes first, then post the panel.");
    try { const r = await api.post(`/guilds/${gid}/adult-panel`); replace(r.data.config); toast.success(r.data.result); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="🔞 18+ verification" testid="adult-card"
      subtitle="Private ID tickets. Uploads are hidden instantly, encrypted, and only one admin can unlock each image once, for a few minutes. IDs never appear in transcripts. Only the server owner can change this.">
      <fieldset disabled={!owner} className="min-w-0">
        <ToggleRow label="18+ verification on" testid="adult-enabled" checked={!!ac.enabled} onChange={(v) => set("enabled", v)} />
        <div className="grid sm:grid-cols-2 gap-3 mt-3">
          <Field label="Panel channel"><Select testid="adult-panel-channel" value={ac.panel_channel} options={textChans(meta)} onChange={(v) => set("panel_channel", v)} /></Field>
          <Field label="Create tickets in"><Select testid="adult-category" value={ac.category} options={cats} onChange={(v) => set("category", v)} /></Field>
          <Field label="Give this role when ID verified"><Select testid="adult-grant-role" value={ac.grant_role} options={roleOpts(meta)} onChange={(v) => set("grant_role", v)} /></Field>
          <NumberField label="Private view lasts (seconds)" testid="adult-view-seconds" value={ac.view_seconds ?? 120} min={30} max={300} onChange={(v) => set("view_seconds", v)} />
          <Field label="Admins (can unlock IDs)"><Select testid="adult-admin-role" value={ac.admin_role} options={roles} onChange={(v) => set("admin_role", v)} /></Field>
          <Field label="Mods (listed only)"><Select testid="adult-mod-role" value={ac.mod_role} options={roles} onChange={(v) => set("mod_role", v)} /></Field>
          <Field label="Trial mods (listed only)"><Select testid="adult-trial-role" value={ac.trial_role} options={roles} onChange={(v) => set("trial_role", v)} /></Field>
          <Field label="GIF link (optional — blank uses Overseer's animated banner)"><input data-testid="adult-gif-url" className="taffy-input" value={ac.gif_url || ""} onChange={(e) => set("gif_url", e.target.value)} placeholder="https://…gif" /></Field>
        </div>
        <Field label="Panel text (blank = Overseer's privacy-first default)"><textarea data-testid="adult-panel-text" rows={5} className="taffy-input mt-1" value={ac.panel_text || ""} onChange={(e) => set("panel_text", e.target.value)} /></Field>
        <p className="text-xs text-[#8A87A1] mt-2">The staff list on the panel updates by itself whenever someone gains or loses these roles.</p>
        <button data-testid="adult-post-panel-btn" type="button" className="taffy-btn btn-pink mt-4" onClick={post}><Send size={15} /> {ac.panel_message_id ? "Update panel" : "Post panel"}</button>
      </fieldset>
    </Card>
  );
}

export default function ApplicationsTab(props) {
  return (
    <div className="space-y-6">
      <div className="grid xl:grid-cols-[3fr_2fr] gap-6 items-start"><Verification {...props} /><InviteTracker api={props.api} gid={props.gid} /></div>
      <Adult {...props} />
      <div className="grid xl:grid-cols-2 gap-6 items-start"><Forms {...props} /><Submissions {...props} /></div>
    </div>
  );
}
