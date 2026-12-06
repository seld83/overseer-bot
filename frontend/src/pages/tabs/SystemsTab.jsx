import { Plus, Trash2 } from "lucide-react";
import { Card, Field, Select, ToggleRow, NumberField, Empty, ChipPicker } from "@/components/kit";

const textChans = (meta) => meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));

function Starboard({ meta, cfg, update }) {
  const sb = cfg.starboard;
  const set = (k, v) => update((c) => { c.starboard[k] = v; });
  return (
    <Card title="⭐ Starboard" subtitle="When a message gets enough star reactions, the bot reposts it to your starboard channel so the best moments are saved." testid="starboard-card">
      <ToggleRow label="Starboard on" testid="starboard-enabled" checked={sb.enabled} onChange={(v) => set("enabled", v)} />
      <div className="grid sm:grid-cols-3 gap-3 mt-3">
        <Field label="Channel"><Select testid="starboard-channel" value={sb.channel} options={textChans(meta)} onChange={(v) => set("channel", v)} /></Field>
        <Field label="Emoji"><input data-testid="starboard-emoji" className="taffy-input" style={{ fontSize: "1.25rem" }} value={sb.emoji} onChange={(e) => set("emoji", e.target.value)} /></Field>
        <NumberField label="Stars needed" min={1} testid="starboard-threshold" value={sb.threshold} onChange={(v) => set("threshold", v)} />
      </div>
      <div className="mt-3"><ToggleRow label="Count the author's own star" testid="starboard-self" checked={sb.self_star} onChange={(v) => set("self_star", v)} /></div>
    </Card>
  );
}

function ArtShowcase({ meta, cfg, update }) {
  const art = cfg.art;
  const set = (k, v) => update((c) => { c.art[k] = v; });
  return (
    <Card title="🎨 Art & music showcase" subtitle="When someone posts a file (pictures, videos, audio, music) in an art channel, the bot adds a star. If you pick a showcase channel, it also reposts it there with an @mention and their message." testid="art-card">
      <ToggleRow label="Showcase on" testid="art-enabled" checked={art.enabled} onChange={(v) => set("enabled", v)} />
      <div className="space-y-3 mt-3">
        <Field label="Art channels (watched)"><ChipPicker testid="art-channels" options={textChans(meta)} value={art.channels || []} onChange={(v) => set("channels", v)} /></Field>
        <div className="grid sm:grid-cols-[1fr_120px] gap-3">
          <Field label="Showcase channel (optional)" hint="Leave empty to only add the star."><Select testid="art-forward-channel" value={art.forward_channel} options={textChans(meta)} onChange={(v) => set("forward_channel", v)} /></Field>
          <Field label="Reaction"><input data-testid="art-emoji" className="taffy-input" style={{ fontSize: "1.25rem" }} value={art.emoji} onChange={(e) => set("emoji", e.target.value)} /></Field>
        </div>
      </div>
    </Card>
  );
}

function Responders({ cfg, update }) {
  const list = cfg.autoresponders || [];
  const set = (i, k, v) => update((c) => { c.autoresponders[i][k] = v; });
  return (
    <Card title="💬 Auto-responders" subtitle="The bot replies automatically when a message matches a trigger. {user} = mention, {name} = name, {server} = server." testid="responders-card"
      action={<button data-testid="add-responder-btn" className="taffy-btn btn-primary" onClick={() => update((c) => { c.autoresponders = [...(c.autoresponders || []), { trigger: "", response: "", match: "contains" }]; })}><Plus size={15} /> Add</button>}>
      {list.length === 0 && <Empty>{"No auto-responders yet — try trigger \"good morning\" → \"Good morning {user}! ☀️\"."}</Empty>}
      <div className="space-y-3">
        {list.map((a, i) => (
          <div key={i} data-testid={`responder-${i}`} className="rounded-2xl border-2 border-[#F0EEF7] p-3 space-y-2">
            <div className="grid grid-cols-[1fr_140px_auto] gap-2 items-end">
              <Field label="Trigger"><input data-testid={`responder-trigger-${i}`} className="taffy-input" value={a.trigger} onChange={(e) => set(i, "trigger", e.target.value)} /></Field>
              <Field label="Match">
                <select data-testid={`responder-match-${i}`} className="taffy-input" value={a.match} onChange={(e) => set(i, "match", e.target.value)}>
                  <option value="contains">Contains</option><option value="exact">Exact</option><option value="starts">Starts with</option>
                </select>
              </Field>
              <button data-testid={`responder-remove-${i}`} className="taffy-btn btn-ghost mb-0.5" onClick={() => update((c) => { c.autoresponders.splice(i, 1); })}><Trash2 size={15} /></button>
            </div>
            <textarea data-testid={`responder-response-${i}`} rows={2} className="taffy-input" placeholder="Reply" value={a.response} onChange={(e) => set(i, "response", e.target.value)} />
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function SystemsTab(props) {
  return <div className="grid xl:grid-cols-2 gap-6 items-start"><Starboard {...props} /><Responders {...props} /><ArtShowcase {...props} /></div>;
}
