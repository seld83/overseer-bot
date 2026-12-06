import { Card, Field, ToggleRow } from "@/components/kit";

export default function CustomizeTab({ cfg, update }) {
  const cu = cfg.custom;
  const set = (k, v) => update((c) => { c.custom[k] = v; });
  return (
    <div className="grid xl:grid-cols-2 gap-6 items-start">
      <Card title="Member messages" subtitle="{name} = their name, {member} = mention, {server} = server name." testid="custom-messages-card">
        <ToggleRow label="DM new members a welcome message" testid="custom-join-dm" checked={cu.join_dm} onChange={(v) => set("join_dm", v)} />
        <textarea data-testid="custom-join-dm-text" rows={3} className="taffy-input mt-2" value={cu.join_dm_text} onChange={(e) => set("join_dm_text", e.target.value)} />
        <div className="mt-5"><ToggleRow label="Post a goodbye message when someone leaves (welcome channel)" testid="custom-goodbye" checked={cu.goodbye} onChange={(v) => set("goodbye", v)} /></div>
        <input data-testid="custom-goodbye-text" className="taffy-input mt-2" value={cu.goodbye_text} onChange={(e) => set("goodbye_text", e.target.value)} />
      </Card>
      <div className="space-y-6">
        <Card title="Bot look & suggestions" testid="custom-bot-card">
          <Field label="Bot nickname in this server" hint="Leave empty to use 'Overseer'.">
            <input data-testid="custom-bot-nick" maxLength={32} className="taffy-input" value={cu.bot_nick} onChange={(e) => set("bot_nick", e.target.value)} />
          </Field>
          <div className="mt-4"><ToggleRow label="Post /suggest ideas anonymously" testid="custom-suggest-anon" checked={cu.suggest_anonymous} onChange={(v) => set("suggest_anonymous", v)} /></div>
          <div className="grid grid-cols-2 gap-3 mt-3">
            <Field label="Upvote emoji"><input data-testid="custom-suggest-up" className="taffy-input" style={{ fontSize: "1.25rem" }} value={cu.suggest_up} onChange={(e) => set("suggest_up", e.target.value)} /></Field>
            <Field label="Downvote emoji"><input data-testid="custom-suggest-down" className="taffy-input" style={{ fontSize: "1.25rem" }} value={cu.suggest_down} onChange={(e) => set("suggest_down", e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Backups" testid="custom-backups-card">
          <ToggleRow label="Save a backup automatically every week" testid="custom-backups-auto" checked={cfg.backups_auto !== false} onChange={(v) => update((c) => { c.backups_auto = v; })} />
        </Card>
      </div>
    </div>
  );
}
