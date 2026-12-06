import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { UserPlus, Trash2, Check } from "lucide-react";
import { useApi, useMe, errMsg } from "@/lib/api";
import { Card, ToggleRow, Badge, Empty } from "@/components/kit";

const LABELS = {
  upload: "Secret messages (/upload)", trivia: "Trivia", jeopardy: "Jeopardy", remind: "Reminders (/remind)", capsule: "Time capsules",
  duel: "Friend duels", time: "Local time (/time)", settime: "Set time zone", todo: "To-do list", palette: "Avatar palette",
  purge: "Purge", "8ball": "Magic 8-ball", coinflip: "Coin flip", roll: "Dice", wyr: "Would you rather",
};
const when = (ts) => new Date(ts * 1000).toLocaleString();

function InstallCard({ info }) {
  return (
    <Card title="Add Overseer to your account" subtitle="Use Overseer's personal commands in DMs, group chats and any server, even ones Overseer isn't in." testid="install-card">
      {info.install_url ? (
        <a data-testid="install-personal-btn" href={info.install_url} target="_blank" rel="noreferrer" className="taffy-btn btn-primary">
          <UserPlus size={16} /> Add to my apps
        </a>
      ) : <p className="text-sm text-[#8A87A1]">The bot is offline right now, so the add link isn't available.</p>}
      <p className="text-xs text-[#8A87A1] mt-3" data-testid="my-timezone">
        Your time zone: <b>{info.tz || "not set"}</b>{info.discord_linked ? " · it updates by itself when you open the dashboard, or use /settime" : " · connect Discord on My account to sync it"}
      </p>
    </Card>
  );
}

function CommandsCard({ info, onSave }) {
  return (
    <Card title="Personal commands" subtitle="Turn each command on or off for everyone using Overseer from their own account." testid="personal-cmds-card">
      {info.commands.map((c) => (
        <ToggleRow key={c.name} label={LABELS[c.name] || c.name} checked={c.on} testid={`personal-cmd-${c.name}`}
          onChange={(v) => onSave(info.commands.filter((x) => (x.name === c.name ? !v : !x.on)).map((x) => x.name))} />
      ))}
    </Card>
  );
}

function ReminderRow({ r, onCancel }) {
  const state = r.cancelled ? ["Stopped", "gray"] : r.failed ? [r.failed, "pink"] : r.sent ? ["Sent", "mint"] : r.repeat ? ["Repeating", "lav"] : ["Waiting", "sun"];
  return (
    <div data-testid={`reminder-${r.id}`} className="flex items-start gap-3 py-3 border-b-2 border-dashed border-[#F0EEF7] last:border-0">
      <span className="text-xl">{r.kind === "capsule" ? "💌" : "⏰"}</span>
      <div className="flex-1 min-w-0">
        <div className="font-semibold break-words">{r.text}</div>
        <div className="text-xs text-[#8A87A1]">{r.repeat && !r.sent ? `🔁 ${r.repeat === "daily" ? "Every day" : "Every week"} · next ` : ""}{when(r.due)}{r.kind === "capsule" && r.to_id !== r.user_id ? ` · to ${r.to_name}` : ""}</div>
      </div>
      <Badge tone={state[1]}>{state[0]}</Badge>
      {!r.sent && <button data-testid={`reminder-cancel-${r.id}`} onClick={() => onCancel(r.id)} className="text-[#8A87A1] hover:text-[#C2405E]" title="Cancel"><Trash2 size={16} /></button>}
    </div>
  );
}

function TodoRow({ t, onTick, onRemove }) {
  return (
    <div data-testid={`todo-${t.id}`} className="flex items-center gap-3 py-2.5 border-b-2 border-dashed border-[#F0EEF7] last:border-0">
      <button data-testid={`todo-tick-${t.id}`} onClick={() => onTick(t)}
        className={`h-6 w-6 rounded-lg border-2 grid place-items-center transition-colors duration-200 ${t.done ? "bg-[#B8E0D2] border-[#95D5B2]" : "border-[#DCD2F2] hover:bg-[#F4F1FC]"}`}>
        {t.done && <Check size={14} />}
      </button>
      <span className={`flex-1 ${t.done ? "line-through text-[#8A87A1]" : ""}`}>{t.text}</span>
      <button data-testid={`todo-remove-${t.id}`} onClick={() => onRemove(t.id)} className="text-[#8A87A1] hover:text-[#C2405E]"><Trash2 size={16} /></button>
    </div>
  );
}

function MineCard({ linked }) {
  const api = useApi();
  const [data, setData] = useState(null);
  const load = useCallback(() => api.get("/personal/mine").then((r) => setData(r.data)).catch(() => setData({ reminders: [], todos: [] })), [api]);
  useEffect(() => { if (linked) load(); }, [linked, load]);
  const act = (p) => p.then(load).catch((e) => toast.error(errMsg(e)));
  if (!linked) return <Card title="My reminders" testid="mine-card"><Empty>Connect Discord on <b>My account</b> to see your reminders, time capsules and to-dos.</Empty></Card>;
  if (!data) return null;
  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <Card title="My reminders & time capsules" subtitle="Made with /remind and /capsule" testid="mine-card">
        {data.reminders.length ? data.reminders.map((r) => <ReminderRow key={r.id} r={r} onCancel={(id) => act(api.delete(`/personal/reminders/${id}`))} />)
          : <Empty>Nothing yet — try <b>/remind in 2h stretch!</b></Empty>}
      </Card>
      <Card title="My to-do list" subtitle="Made with /todo" testid="todo-card">
        {data.todos.length ? data.todos.map((t) => <TodoRow key={t.id} t={t} onTick={(x) => act(api.patch(`/personal/todos/${x.id}`, { done: !x.done }))}
          onRemove={(id) => act(api.delete(`/personal/todos/${id}`))} />) : <Empty>Your list is empty — add with <b>/todo add</b>.</Empty>}
      </Card>
    </div>
  );
}

export default function MyOverseerPage() {
  const api = useApi();
  const me = useMe();
  const [info, setInfo] = useState(null);
  const load = useCallback(() => api.get("/personal/info").then((r) => setInfo(r.data)).catch((e) => toast.error(errMsg(e))), [api]);
  useEffect(() => { load(); }, [load]);
  const save = (off) => api.put("/personal/commands", { off }).then(() => { toast.success("Saved"); load(); }).catch((e) => toast.error(errMsg(e)));
  return (
    <div className="space-y-6" data-testid="my-overseer-page">
      <div className="fade-up">
        <h1 className="font-fredoka text-4xl sm:text-5xl font-semibold">My Overseer</h1>
        <p className="text-[#5D5A72] mt-2">Overseer on your own account — reminders, games, secret messages and more, anywhere on Discord.</p>
      </div>
      {info && <InstallCard info={info} />}
      <MineCard linked={!!info?.discord_linked} />
      {info && me.role === "owner" && <CommandsCard info={info} onSave={save} />}
    </div>
  );
}
