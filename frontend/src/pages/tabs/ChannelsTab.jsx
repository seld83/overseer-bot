import { toast } from "sonner";
import { Card, Field, Select, ChipPicker } from "@/components/kit";
import { errMsg } from "@/lib/api";

const CHANNELS = [
  ["welcome", "Welcome channel", "text"], ["modlog", "Mod-log channel", "text"],
  ["warnlog", "Public warnings channel", "text", "Where warning pings go (falls back to the channel where it happened)"],
  ["roles_channel", "Reaction roles channel", "text", "Usually #get-ur-roles"],
  ["ticket_category", "Ticket category", "category"],
  ["birthdays", "Birthday channel", "text", "Where birthday cards are posted"],
  ["shop_log", "Shop log channel", "text", "Staff get pinged here for custom shop rewards (falls back to mod-log)"],
  ["levelup", "Level-up channel", "text", "Where level-up messages go (empty = the channel they chatted in)"],
];
const ROLES = [
  ["admin_role", "Admin role", "Pinged + can see tickets (e.g. purrh~)"], ["mod_role", "Moderator role", "Pinged + can see tickets (e.g. hhnyaa)"],
  ["guard_role", "Investigation role", "Only role that sees muzzle investigations (Grand Corner Guard)"],
  ["muzzle_role", "Muzzle role"], ["muted_role", "Muted role"], ["lock_role", "Server Locked role"],
  ["autorole", "Auto-role on join"],
];

export default function ChannelsTab({ api, gid, meta, cfg, update }) {
  const syncMod = async () => {
    try { const r = await api.post(`/guilds/${gid}/sync-mod-role`); toast.success(`${r.data.role} now has moderator permissions`); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const chans = (type) => meta.channels.filter((c) => c.type === type).map((c) => ({ id: c.id, label: (type === "category" ? "📁 " : "# ") + c.name }));
  const roles = meta.roles.map((r) => ({ id: r.id, label: r.name }));
  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <Card title="Channels" subtitle="Where the bot posts things." testid="channels-card">
        <div className="space-y-4">
          {CHANNELS.map(([k, label, type, hint]) => (
            <Field key={k} label={label} hint={hint}>
              <Select testid={`channel-${k}`} value={cfg.channels[k]} options={chans(type)} onChange={(v) => update((c) => { c.channels[k] = v; })} />
            </Field>
          ))}
        </div>
      </Card>
      <Card title="Roles" subtitle="Leave empty and the bot finds or creates them by name." testid="roles-card">
        <div className="space-y-4">
          {ROLES.map(([k, label, hint]) => (
            <Field key={k} label={label} hint={hint}>
              <Select testid={`role-${k}`} value={cfg.roles[k]} options={roles} onChange={(v) => update((c) => { c.roles[k] = v; })} />
            </Field>
          ))}
          <button data-testid="sync-mod-role-btn" onClick={syncMod} className="taffy-btn btn-mint">Give the Moderator role its mod permissions in Discord</button>
          <Field label="Roles kept when muzzled" hint="These roles are not stripped by /muzzle">
            <ChipPicker testid="muzzle-keep" options={roles} value={cfg.roles.muzzle_keep} onChange={(v) => update((c) => { c.roles.muzzle_keep = v; })} />
          </Field>
          <Field label="Extra ticket viewers" hint="These people are added to and pinged in every ticket and appeal (not investigations)">
            <ChipPicker testid="ticket-users" options={meta.members || []} value={cfg.ticket_users || []} allLabel="Add all"
              onChange={(v) => update((c) => { c.ticket_users = v; })} />
          </Field>
        </div>
      </Card>
    </div>
  );
}
