import { useEffect, useState } from "react";
import { Card } from "@/components/kit";

const OPTS = [["default", "Default"], ["everyone", "Everyone (bot check only)"], ["mod", "Mods +"], ["admin", "Admins +"], ["owner", "Owner only"], ["off", "Turned off"]];

export default function CommandsTab({ api, gid, cfg, update }) {
  const [cmds, setCmds] = useState([]);
  const [q, setQ] = useState("");
  useEffect(() => { api.get(`/guilds/${gid}/commands`).then((r) => setCmds(r.data)).catch(() => {}); }, [api, gid]);
  const perms = cfg.command_perms || {};
  const shown = cmds.filter((c) => c.name.includes(q.trim().toLowerCase()));
  return (
    <Card title="Who can use each command" subtitle="Default keeps the command's built-in rule (staff commands stay staff-only). You can make any command owner-only, admin-only, mods-only, or turn it off." testid="commands-card">
      <input data-testid="commands-search" className="taffy-input mb-4" placeholder="Search commands…" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="grid md:grid-cols-2 gap-2">
        {shown.map((c) => (
          <div key={c.name} data-testid={`command-row-${c.name}`} className="flex items-center gap-3 rounded-2xl border-2 border-[#F0EEF7] px-3 py-2">
            <div className="flex-1 min-w-0"><div className="font-semibold text-sm">/{c.name}</div><div className="text-xs text-[#8A87A1] truncate">{c.description}</div></div>
            <select data-testid={`command-perm-${c.name}`} className="taffy-input !w-36" value={perms[c.name] || "default"}
              onChange={(e) => update((x) => { x.command_perms = { ...(x.command_perms || {}), [c.name]: e.target.value }; })}>
              {OPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
        ))}
      </div>
    </Card>
  );
}
