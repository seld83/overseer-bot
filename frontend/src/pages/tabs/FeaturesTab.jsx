import { Card, ToggleRow } from "@/components/kit";

const FEATURES = [
  ["automod", "AutoMod", "Blocked words, spam, caps, mentions, invites and links"],
  ["warnings", "Public warnings", "Post warning pings in the warnings channel"],
  ["welcome", "Welcome cards", "Greet new members with a pastel card"],
  ["reaction_roles", "Reaction roles", "Give roles when members react on role cards"],
  ["tickets", "Tickets", "Let members use /openticket"],
  ["modlog", "Mod-log", "Log deletes, edits, joins, leaves, roles and mod actions"],
  ["fun", "Fun commands", "/hug, /boop, /8ball and friends"],
  ["giveaways", "Giveaways", "Allow /giveaway"],
  ["polls", "Polls", "Allow /poll"],
  ["purge_backup", "Purge backups", "Keep purged messages for 4 weeks"],
  ["levels", "Levels & XP", "Off by default. Members earn XP for chatting, /rank cards and level-up rewards"],
  ["economy", "Coins", "/collect, /balance, /give, /slots and coin bets"],
  ["shop", "Coin shop", "/shop and /buy roles or custom rewards"],
  ["birthdays", "Birthdays", "/birthday set, pastel birthday cards, birthday role and coin gift"],
  ["gifs", "Allow GIFs", "Lets verified members post GIFs (gives them Embed Links) and lets Tenor/Giphy links past the AutoMod link filter"],
];

export default function FeaturesTab({ cfg, update }) {
  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <Card title="Features" subtitle="Turn whole features on or off for this server." testid="features-card">
        {FEATURES.map(([k, label, hint]) => (
          <ToggleRow key={k} label={label} hint={hint} testid={`feature-${k}`} checked={cfg.features[k]}
            onChange={(v) => update((c) => { c.features[k] = v; })} />
        ))}
      </Card>
      <Card title="Server lock" subtitle="Use /lockserver and /unlockserver in Discord." testid="lock-card">
        <div className="rounded-2xl bg-[#F9F8FF] border-2 border-[#E8E6F2] p-5">
          <div className="label-tiny">Current state</div>
          <div className="font-fredoka text-2xl mt-1" data-testid="lock-state">{cfg.locked ? "🔒 Locked" : "🔓 Open"}</div>
          <p className="text-sm text-[#8A87A1] mt-2">While locked, everyone except admins/mods gets the "Server Locked" role. Staff who lose their perms are locked automatically and released when their perms come back.</p>
        </div>
      </Card>
    </div>
  );
}
