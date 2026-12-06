import { Plus, Trash2 } from "lucide-react";
import { Card, Field, Select, ToggleRow, NumberField, Empty } from "@/components/kit";

function AntiRaid({ meta, cfg, update }) {
  const ar = cfg.antiraid;
  const set = (k, v) => update((c) => { c.antiraid[k] = v; });
  return (
    <Card title="🛡️ Anti-raid shield" subtitle="Owner only. Watches for floods of new joins and brand-new accounts." testid="antiraid-card">
      <ToggleRow label="Shield on" testid="antiraid-enabled" checked={ar.enabled} onChange={(v) => set("enabled", v)} />
      <div className="grid grid-cols-2 gap-3 mt-3">
        <NumberField label="Joins…" min={2} testid="antiraid-joins" value={ar.joins} onChange={(v) => set("joins", v)} />
        <NumberField label="…within seconds" min={2} testid="antiraid-seconds" value={ar.seconds} onChange={(v) => set("seconds", v)} />
        <Field label="Then">
          <select data-testid="antiraid-action" className="taffy-input" value={ar.action} onChange={(e) => set("action", e.target.value)}>
            <option value="lock">Lock the server + alert</option><option value="alert">Only alert staff</option>
          </select>
        </Field>
        <Field label="Alert role"><Select testid="antiraid-alert-role" value={ar.alert_role} options={meta.roles.map((r) => ({ id: r.id, label: r.name }))} onChange={(v) => set("alert_role", v)} /></Field>
      </div>
      <div className="mt-3"><NumberField label="Kick accounts younger than (days, 0 = off)" testid="antiraid-min-days" value={ar.min_account_days} onChange={(v) => set("min_account_days", v)} /></div>
    </Card>
  );
}

function Schedules({ meta, cfg, update }) {
  const list = cfg.schedules || [];
  const chans = meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));
  const set = (i, k, v) => update((c) => { c.schedules[i][k] = v; });
  return (
    <Card title="⏰ Scheduled announcements" subtitle="Owner only. The bot posts these on repeat — reminders, rules, events." testid="schedules-card"
      action={<button data-testid="add-schedule-btn" className="taffy-btn btn-primary" onClick={() => update((c) => { c.schedules = [...(c.schedules || []), { channel: "", message: "", every_hours: 24, enabled: true }]; })}><Plus size={15} /> Add</button>}>
      {list.length === 0 && <Empty>No scheduled posts yet.</Empty>}
      <div className="space-y-3">
        {list.map((s, i) => (
          <div key={s.id || i} data-testid={`schedule-${i}`} className="rounded-2xl border-2 border-[#F0EEF7] p-3 space-y-2">
            <div className="grid grid-cols-[1fr_130px_auto] gap-2 items-end">
              <Field label="Channel"><Select testid={`schedule-channel-${i}`} value={s.channel} options={chans} onChange={(v) => set(i, "channel", v)} /></Field>
              <NumberField label="Every (hours)" min={1} testid={`schedule-hours-${i}`} value={s.every_hours} onChange={(v) => set(i, "every_hours", v)} />
              <button data-testid={`schedule-remove-${i}`} className="taffy-btn btn-ghost mb-0.5" onClick={() => update((c) => { c.schedules.splice(i, 1); })}><Trash2 size={15} /></button>
            </div>
            <textarea data-testid={`schedule-message-${i}`} rows={2} className="taffy-input" value={s.message} onChange={(e) => set(i, "message", e.target.value)} />
            <div className="flex items-center justify-between text-xs text-[#8A87A1]">
              <ToggleRow label="On" testid={`schedule-enabled-${i}`} checked={s.enabled !== false} onChange={(v) => set(i, "enabled", v)} />
              <span>{s.last_sent ? `last posted ${new Date(s.last_sent).toLocaleString()}` : "not posted yet"}</span>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function OwnerSystemsTab(props) {
  return <div className="grid xl:grid-cols-2 gap-6 items-start"><AntiRaid {...props} /><Schedules {...props} /></div>;
}
