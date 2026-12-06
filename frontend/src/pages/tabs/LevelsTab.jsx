import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, Trophy } from "lucide-react";
import { Card, Field, Select, ToggleRow, NumberField, Empty, ChipPicker } from "@/components/kit";
import { errMsg } from "@/lib/api";

function Rewards({ meta, cfg, update, roleStatus, roleBusy, createRoles }) {
  const roles = meta.roles.filter((r) => r.assignable !== false).map((r) => ({ id: r.id, label: r.name }));
  const list = cfg.levels.rewards || [];
  return (
    <Card title="Level rewards" subtitle="Give a role automatically when someone reaches a level. Only roles below the bot's highest role are listed." testid="level-rewards-card"
      action={<button data-testid="add-reward-btn" className="taffy-btn btn-ghost" onClick={() => update((c) => { c.levels.rewards = [...(c.levels.rewards || []), { level: 5, role_id: "" }]; })}><Plus size={15} /> Add</button>}>
      <div className="mb-4 space-y-2">
        <p className="text-xs text-[#8A87A1]" data-testid="level-role-status">
          {roleStatus ? `Highest current member level: ${roleStatus.max_level}. ${roleStatus.mapped_through}/100 level rewards configured.` : "Checking level role setup…"}
        </p>
        <div className="flex flex-col items-start gap-2">
          <button type="button" data-testid="create-level-roles-first" className="taffy-btn btn-ghost"
            disabled={roleBusy || !roleStatus || roleStatus.mapped_through >= 50} onClick={() => createRoles()}>
            {roleBusy ? "Creating roles…" : roleStatus?.mapped_through >= 50 ? "Level 1–50 rewards configured" : "Set up Level 1–50 rewards"}
          </button>
          <button type="button" data-testid="create-level-roles-second" className="taffy-btn btn-ghost"
            disabled={roleBusy || !roleStatus || roleStatus.max_level < 50 || roleStatus.mapped_through < 50 || roleStatus.mapped_through >= 100}
            onClick={() => createRoles()}>
            {roleStatus?.mapped_through >= 100 ? "Level 51–100 rewards configured" : "Set up Level 51–100 rewards"}
          </button>
        </div>
      </div>
      {list.length === 0 && <Empty>No rewards yet.</Empty>}
      <div className="space-y-3">
        {list.map((r, idx) => (
          <div key={idx} className="grid grid-cols-[90px_1fr_auto] gap-3 items-end" data-testid={`reward-row-${idx}`}>
            <NumberField label="Level" min={1} testid={`reward-level-${idx}`} value={r.level} onChange={(v) => update((c) => { c.levels.rewards[idx].level = v; })} />
            <Field label="Role"><Select testid={`reward-role-${idx}`} value={r.role_id} options={roles} onChange={(v) => update((c) => { c.levels.rewards[idx].role_id = v; })} /></Field>
            <button data-testid={`reward-remove-${idx}`} className="taffy-btn btn-ghost mb-0.5" onClick={() => update((c) => { c.levels.rewards.splice(idx, 1); })}><Trash2 size={15} /></button>
          </div>
        ))}
      </div>
    </Card>
  );
}

function Advanced({ meta, cfg, update }) {
  const lv = cfg.levels;
  const roles = meta.roles.map((r) => ({ id: r.id, label: r.name }));
  const chans = meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));
  const mults = lv.multipliers || [];
  return (
    <Card title="Advanced XP" subtitle="Boost roles, quiet channels and how rewards work." testid="levels-advanced-card"
      action={<button data-testid="add-multiplier-btn" className="taffy-btn btn-ghost" onClick={() => update((c) => { c.levels.multipliers = [...(c.levels.multipliers || []), { role_id: "", multiplier: 2 }]; })}><Plus size={15} /> XP boost</button>}>
      {mults.map((m, idx) => (
        <div key={idx} className="grid grid-cols-[1fr_110px_auto] gap-3 items-end mb-3" data-testid={`multiplier-row-${idx}`}>
          <Field label="Role"><Select testid={`multiplier-role-${idx}`} value={m.role_id} options={roles} onChange={(v) => update((c) => { c.levels.multipliers[idx].role_id = v; })} /></Field>
          <Field label="× XP"><input data-testid={`multiplier-value-${idx}`} type="number" step="0.1" min="0" max="10" className="taffy-input" value={m.multiplier} onChange={(e) => update((c) => { c.levels.multipliers[idx].multiplier = e.target.value; })} /></Field>
          <button data-testid={`multiplier-remove-${idx}`} className="taffy-btn btn-ghost mb-0.5" onClick={() => update((c) => { c.levels.multipliers.splice(idx, 1); })}><Trash2 size={15} /></button>
        </div>
      ))}
      <div className="space-y-1.5 mt-2"><span className="label-tiny">No-XP channels</span>
        <ChipPicker testid="levels-no-xp" options={chans} value={lv.no_xp_channels || []} onChange={(v) => update((c) => { c.levels.no_xp_channels = v; })} />
      </div>
      <div className="mt-4 space-y-1">
        <ToggleRow label="Automatic level roles (Level 1 – Level 100)" hint="Members get a plain role for their current level and lose the old one. No colours, no pings." testid="levels-auto-roles" checked={lv.level_roles !== false} onChange={(v) => update((c) => { c.levels.level_roles = v; })} />
        <div className="grid sm:grid-cols-2 gap-3 my-3">
          <Field label="Only members with this role earn XP" hint="Everyone starts at Level 1. Pick your verified role so unverified members can't earn XP."><Select testid="levels-xp-role" value={lv.xp_role} placeholder="— everyone —" options={meta.roles.map((r) => ({ id: r.id, label: r.name }))} onChange={(v) => update((c) => { c.levels.xp_role = v; })} /></Field>
          <Field label="Role for the #1 yapper" hint="Goes to whoever has the most XP. Nobody gets pinged."><Select testid="levels-top-role" value={lv.top_role} options={meta.roles.map((r) => ({ id: r.id, label: r.name }))} onChange={(v) => update((c) => { c.levels.top_role = v; })} /></Field>
          <Field label="Live leaderboard channel" hint="Top 10 as an animated image that updates by itself."><Select testid="levels-board-channel" value={lv.leaderboard_channel} options={chans} onChange={(v) => update((c) => { c.levels.leaderboard_channel = v; })} /></Field>
        </div>
        <p className="text-xs text-[#8A87A1] mb-3">Everyone starts at Level 1. Reaching level 2 takes 3,000 XP, level 3 takes 3,100 more, level 4 takes 3,200 more, and so on.</p>
        <ToggleRow label="Keep all earned reward roles (off = only the highest one)" testid="levels-stack" checked={lv.stack_rewards !== false} onChange={(v) => update((c) => { c.levels.stack_rewards = v; })} />
        <ToggleRow label="Also DM members when they level up" testid="levels-dm" checked={!!lv.dm_levelup} onChange={(v) => update((c) => { c.levels.dm_levelup = v; })} />
      </div>
    </Card>
  );
}

function Board({ api, gid }) {
  const board = "xp";
  const [rows, setRows] = useState(null);
  useEffect(() => {
    let active = true;
    const load = () => api.get(`/guilds/${gid}/leaderboard`, { params: { board } })
      .then((r) => { if (active) setRows(r.data); })
      .catch((e) => { if (active) toast.error(errMsg(e)); });
    load();
    const timer = setInterval(load, 15000);
    return () => { active = false; clearInterval(timer); };
  }, [api, gid, board]);
  return (
    <Card title="Leaderboard" subtitle="Top 25 members." testid="leaderboard-card"
>
      {rows && rows.length === 0 && <Empty>Nobody yet — members earn XP by chatting (turn on Levels & XP in Features).</Empty>}
      <ol className="space-y-2">
        {(rows || []).map((r, n) => (
          <li key={r.user_id} data-testid={`board-row-${n}`} className="flex items-center gap-3 rounded-2xl border-2 border-[#F0EEF7] px-3 py-2">
            <span className={`w-7 text-center font-fredoka ${n < 3 ? "text-[#C2405E]" : "text-[#8A87A1]"}`}>{n < 3 ? <Trophy size={16} className="inline" /> : `#${n + 1}`}</span>
            {r.avatar ? <img src={r.avatar} alt="" className="h-8 w-8 rounded-full" /> : <div className="h-8 w-8 rounded-full bg-[#EFE9FB]" />}
            <span className="flex-1 font-semibold truncate">{r.name}</span>
            <span className="text-sm text-[#5D5A72]">Lvl {r.level} · {r.xp.toLocaleString()} XP</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export default function LevelsTab({ api, gid, meta, cfg, update, replace, dirty }) {
  const lv = cfg.levels;
  const [roleStatus, setRoleStatus] = useState(null);
  const [roleBusy, setRoleBusy] = useState(false);
  const set = (k, v) => update((c) => { c.levels[k] = v; });
  useEffect(() => {
    let active = true;
    const load = () => api.get(`/guilds/${gid}/levels/role-status`)
      .then((r) => { if (active) setRoleStatus(r.data); })
      .catch((e) => { if (active) toast.error(errMsg(e)); });
    load();
    const timer = setInterval(load, 15000);
    return () => { active = false; clearInterval(timer); };
  }, [api, gid]);
  const createRoles = async () => {
    if (dirty) {
      toast.error("Save your level settings before creating roles.");
      return;
    }
    setRoleBusy(true);
    try {
      const { data } = await api.post(`/guilds/${gid}/levels/roles`);
      setRoleStatus(data.status);
      replace(data.config);
      toast.success(data.created ? `Created ${data.created} level role(s)` : "Level roles are already set up");
    } catch (e) { toast.error(errMsg(e)); }
    setRoleBusy(false);
  };
  return (
    <div className="grid xl:grid-cols-2 gap-6 items-start">
      <div className="space-y-6">
        <Card title="Levels & XP" subtitle="Members earn random XP per message, once per cooldown." testid="levels-card">
          <ToggleRow label="Announce level-ups" testid="levels-announce" checked={lv.announce} onChange={(v) => set("announce", v)} />
          <div className="grid grid-cols-3 gap-3 mt-3">
            <NumberField label="Min XP" testid="levels-xp-min" value={lv.xp_min} onChange={(v) => set("xp_min", v)} />
            <NumberField label="Max XP" testid="levels-xp-max" value={lv.xp_max} onChange={(v) => set("xp_max", v)} />
            <NumberField label="Cooldown (s)" testid="levels-cooldown" value={lv.cooldown} onChange={(v) => set("cooldown", v)} />
          </div>
          <div className="mt-3"><Field label="Level-up message" hint="{member} = mention, {name} = name, {level} = new level">
            <input data-testid="levels-message" className="taffy-input" value={lv.message} onChange={(e) => set("message", e.target.value)} />
          </Field></div>
        </Card>
        <Rewards meta={meta} cfg={cfg} update={update} roleStatus={roleStatus} roleBusy={roleBusy} createRoles={createRoles} />
        <Advanced meta={meta} cfg={cfg} update={update} />
      </div>
      <Board api={api} gid={gid} />
    </div>
  );
}
