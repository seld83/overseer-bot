import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { MessageSquare, Heart, Trophy, Coins, Eye } from "lucide-react";
import { Card, Empty, ToggleRow, Field } from "@/components/kit";
import { errMsg } from "@/lib/api";

const FIELDS = [["level", "Level"], ["messages", "Messages sent"], ["reactions", "Reactions sent"], ["coins", "Coins"], ["roles", "Roles"], ["past_roles", "Past roles"], ["joined", "Join date"], ["birthday", "Birthday"]];
export const CARD_BGS = ["pastel", "sunset", "ocean", "mint", "night", "candy", "lemon", "lavender"];
export const CARD_FONTS = ["Fredoka", "Nunito", "Pacifico", "Baloo2", "Lobster", "BebasNeue", "PressStart2P", "DancingScript", "Bangers"];

const Stat = ({ icon: Icon, label, value, testid, note }) => (
  <div className="min-w-0 rounded-2xl border-2 border-[#F0EEF7] p-4" data-testid={testid}>
    <div className="label-tiny flex items-center gap-1.5"><Icon size={13} />{label}</div>
    <div className={`font-fredoka font-semibold mt-1 leading-tight ${label === "Coins" ? "text-xl sm:text-2xl break-all" : "text-3xl"}`} title={String(value)}>{value}</div>
    {note && <div className="text-[11px] text-[#8A87A1] mt-1">{note}</div>}
  </div>
);

function CardPrefs({ api, gid, me, reload }) {
  const [hidden, setHidden] = useState(me.card.hidden);
  const [style, setStyle] = useState(me.card.style || {});
  const [img, setImg] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const changed = JSON.stringify([hidden, style]) !== JSON.stringify([me.card.hidden, me.card.style || {}]);
  const save = async () => {
    try { await api.put(`/guilds/${gid}/me/card`, { hidden, style }); toast.success("Saved! /viewcard shows this now."); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  const preview = useCallback(async () => {
    setBusy(true);
    try {
      const r = await api.post(`/guilds/${gid}/me/card/preview`, { hidden, style }, { responseType: "blob" });
      setImg((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(r.data); }); setErr("");
    } catch (e) {
      const d = e?.response?.data;
      setErr(d instanceof Blob ? JSON.parse(await d.text()).detail || "Preview failed" : errMsg(e));
    }
    setBusy(false);
  }, [api, gid, hidden, style]);
  useEffect(() => { const t = setTimeout(preview, 500); return () => clearTimeout(t); }, [preview]);
  return (
    <Card title="Your /viewcard" subtitle="Choose what people see when they use /viewcard on you." testid="me-card-prefs">
      <div className="grid sm:grid-cols-2 gap-x-6">
        {FIELDS.map(([k, label]) => (
          <ToggleRow key={k} label={label} testid={`card-show-${k}`} checked={!hidden.includes(k)} onChange={(v) => setHidden(v ? hidden.filter((h) => h !== k) : [...hidden, k])} />
        ))}
      </div>
      {me.allow_custom_card ? (
        <div className="grid sm:grid-cols-3 gap-3 mt-4" data-testid="card-style-editor">
          <Field label="Background"><select data-testid="card-style-bg" className="taffy-input" value={style.bg || ""} onChange={(e) => setStyle({ ...style, bg: e.target.value })}><option value="">Server default</option>{CARD_BGS.map((b) => <option key={b}>{b}</option>)}</select></Field>
          <Field label="Name font"><select data-testid="card-style-font" className="taffy-input" value={style.name_font || ""} onChange={(e) => setStyle({ ...style, name_font: e.target.value })}><option value="">Server default</option>{CARD_FONTS.map((f) => <option key={f}>{f}</option>)}</select></Field>
          <Field label="Name colour"><input data-testid="card-style-color" type="color" className="taffy-input h-11 p-1" value={style.name_color || "#D65C96"} onChange={(e) => setStyle({ ...style, name_color: e.target.value })} /></Field>
        </div>
      ) : <p className="text-xs text-[#8A87A1] mt-3">This server uses the owner's card design.</p>}
      <div className="flex gap-2 mt-4">
        <button data-testid="card-prefs-save" onClick={save} disabled={!changed} className="taffy-btn btn-primary">{changed ? "Save" : "Saved"}</button>
        <button data-testid="card-prefs-preview" onClick={preview} className="taffy-btn btn-ghost"><Eye size={15} /> {busy ? "Updating…" : "Refresh preview"}</button>
      </div>
      {err && <p data-testid="card-prefs-error" className="text-sm text-[#C2405E] mt-3">{err}</p>}
      {img && <img src={img} alt="card preview" data-testid="card-prefs-preview-img" className={`mt-4 w-full rounded-2xl transition-opacity ${busy ? "opacity-60" : ""}`} />}
      <p className="text-xs text-[#8A87A1] mt-2">This preview uses your real stats and updates by itself.{changed ? " Press Save so /viewcard shows it." : ""}</p>
    </Card>
  );
}

export function MeSection({ api, gid }) {
  const [me, setMe] = useState(null);
  const load = useCallback(() => api.get(`/guilds/${gid}/me`).then((r) => setMe(r.data)).catch(() => {}), [api, gid]);
  useEffect(() => { load(); }, [load]);
  if (!me) return null;
  const bf = me.backfill;
  const note = bf.status === "done" ? "includes messages from before Overseer" : bf.total ? `counting old messages… ${bf.done}/${bf.total} channels` : "old messages are being counted";
  return (
    <div className="space-y-6" data-testid="me-section">
      <Card title="You in this server" subtitle="Only you can see this." testid="community-me">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Stat icon={MessageSquare} label="Messages sent" value={me.messages.toLocaleString()} testid="me-messages" note={note} />
          <Stat icon={Heart} label="Reactions sent" value={me.reactions.toLocaleString()} testid="me-reactions" note="counted since this update" />
          <Stat icon={Trophy} label="Level" value={me.level} testid="me-level" />
          <Stat icon={Coins} label="Coins" value={me.coins.toLocaleString()} testid="me-coins" />
        </div>
      </Card>
      <div className="grid xl:grid-cols-2 gap-6 items-start">
        <CardPrefs api={api} gid={gid} me={me} reload={load} />
        <div className="space-y-6">
          <Card title="Your messages with staff" subtitle="Your DMs with this server's staff through Overseer." testid="me-dms">
            {me.dms.length === 0 ? <Empty>No messages yet. DM Overseer to reach the staff.</Empty> : (
              <div className="space-y-2 max-h-80 overflow-y-auto">
                {me.dms.map((m, i) => (
                  <div key={i} className={`rounded-2xl px-4 py-2 text-sm max-w-[85%] ${m.dir === "in" ? "bg-[#F4F1FC]" : "bg-[#FFE4EC] ml-auto"}`}>
                    <div className="text-[11px] text-[#8A87A1]">{m.dir === "in" ? "You" : m.by || "Staff"} · {new Date(m.at).toLocaleString()}</div>
                    {m.text || (m.files?.length ? `📎 ${m.files.map((f) => f.name).join(", ")}` : "")}
                  </div>
                ))}
              </div>
            )}
          </Card>
          <Card title="Your activity" subtitle="Things you did on the dashboard for this server." testid="me-logs">
            {me.logs.length === 0 ? <Empty>Nothing yet.</Empty> : <div className="max-h-80 overflow-y-auto pr-1">{me.logs.map((l, i) => (
              <div key={i} className="flex justify-between gap-3 py-2 border-b-2 border-dashed border-[#F0EEF7] last:border-0 text-sm"><span>{l.action}{l.target ? ` · ${l.target}` : ""}</span><span className="text-[#8A87A1] whitespace-nowrap">{new Date(l.at).toLocaleDateString()}</span></div>
            ))}</div>}
          </Card>
        </div>
      </div>
    </div>
  );
}
