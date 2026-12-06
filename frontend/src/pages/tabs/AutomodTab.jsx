import { Card, Field, ToggleRow, NumberField, ChipPicker } from "@/components/kit";

const RULES = [
  ["block_words", "words", "Blocked words", "Deletes + warns. Slurs get longer timeouts."],
  ["mass_ping", "mass_ping", "Mass pings", "Only the owner and admins can ping @everyone/@here or protected roles"],
  ["spam", "spam", "Spam", "Letter/word repeats, emote walls and keysmash"],
  ["caps", "caps", "Excessive caps", "Deletes very shouty messages"],
  ["mentions", "mentions", "Mass mentions", "Deletes + warns"],
  ["invites", "invites", "Invite links", "Blocks discord.gg invites"],
  ["links", "links", "Other links", "Blocks links not on the allowlist"],
  ["block_stickers", "stickers", "Block stickers", "Deletes any message with a sticker"],
  ["block_emojis", "emojis", "Block emotes", "Deletes messages with emojis or custom server emotes"],
];
const NUMS = [
  ["letter_repeat", "Letter repeat limit", "Same letter this many times = delete"],
  ["word_repeat", "Word repeat limit", "Same word back-to-back = 'no spamming.'"],
  ["spam_char_limit", "Emote/keysmash char limit", "Pure emote walls this long = delete"],
  ["spam_delete_after", "Delete after N spam notices", "Within 1 hour"],
  ["spam_warn_after", "Warn after N spam notices", "Within 1 hour"],
  ["caps_percent", "Caps %", "Uppercase share that triggers"],
  ["caps_min_length", "Caps min letters", "Ignore short messages"],
  ["mention_limit", "Mention limit", "Mentions in one message"],
  ["notice_delete_seconds", "Notice auto-delete (s)", "How long 'no spamming' stays"],
];

export default function AutomodTab({ meta, cfg, update }) {
  const am = cfg.automod;
  const channels = meta.channels.filter((c) => c.type !== "category").map((c) => ({ id: c.id, label: (c.type === "voice" ? "🔊 " : "# ") + c.name }));
  const roles = meta.roles.map((r) => ({ id: r.id, label: r.name }));
  return (
    <div className="grid xl:grid-cols-2 gap-6">
      <Card title="Rules" subtitle="Applies to everyone, including you (except timeouts/bans on the owner)." testid="automod-rules-card">
        {RULES.map(([k, , label, hint]) => (
          <ToggleRow key={k} label={label} hint={hint} testid={`automod-${k}`} checked={am[k]} onChange={(v) => update((c) => { c.automod[k] = v; })} />
        ))}
      </Card>
      <Card title="Thresholds" testid="automod-thresholds-card">
        <div className="grid sm:grid-cols-2 gap-4">
          {NUMS.map(([k, label, hint]) => (
            <NumberField key={k} label={label} hint={hint} testid={`threshold-${k}`} value={am[k]} onChange={(v) => update((c) => { c.automod[k] = v; })} />
          ))}
        </div>
        <div className="mt-5 space-y-4">
          <Field label="Link allowlist" hint="Comma separated domains">
            <textarea data-testid="link-allowlist" className="taffy-input min-h-[70px]" value={am.link_allowlist.join(", ")}
              onChange={(e) => update((c) => { c.automod.link_allowlist = e.target.value.split(",").map((s) => s.trim()).filter(Boolean); })} />
          </Field>
          <Field label="Mass-mention allowlist" hint="Members with these roles can mention many people">
            <ChipPicker testid="mention-allowlist" options={roles} value={cfg.roles.mention_allowlist} onChange={(v) => update((c) => { c.roles.mention_allowlist = v; })} />
          </Field>
          <Field label="Protected ping roles" hint="Only the owner and admins can ping these roles (plus @everyone/@here)">
            <ChipPicker testid="ping-protected" options={roles} value={cfg.roles.ping_protected || []} onChange={(v) => update((c) => { c.roles.ping_protected = v; })} />
          </Field>
        </div>
      </Card>
      <Card title="18+ channels" subtitle="Same as /set18 — only the most severe words stay blocked here." testid="adult-channels-card">
        <ChipPicker testid="adult-channels" options={channels} value={cfg.adult_channels} allLabel="All channels"
          onChange={(v) => update((c) => { c.adult_channels = v; })} />
      </Card>
      <Card title="Ignored channels per rule" subtitle="Same as /ignorechannel — text and voice channels." testid="ignored-card">
        <div className="space-y-5">
          {RULES.map(([, rule, label]) => (
            <Field key={rule} label={label}>
              <ChipPicker testid={`ignored-${rule}`} options={channels} value={cfg.ignored[rule] || []} allLabel="All channels"
                onChange={(v) => update((c) => { c.ignored[rule] = v; })} />
            </Field>
          ))}
        </div>
      </Card>
    </div>
  );
}
