import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Eye } from "lucide-react";
import { Card, Badge } from "@/components/kit";
import { useApi, errMsg } from "@/lib/api";

const Row = ({ k, v }) => (
  <div className="flex justify-between gap-4 py-2 border-b-2 border-dashed border-[#F0EEF7] last:border-0 text-sm">
    <span className="text-[#5D5A72]">{k.replace(/_/g, " ")}</span><span className="font-bold text-right">{v}</span>
  </div>
);
const fmt = (v) => (v === true ? "on" : v === false ? "off" : v === null || v === "" ? "—" : Array.isArray(v) ? (v.length ? v.join(", ") : "—") : String(v));

export default function ViewServerPage() {
  const { gid } = useParams();
  const api = useApi();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get(`/view/guilds/${gid}`).then((r) => setD(r.data)).catch((e) => setErr(errMsg(e))); }, [api, gid]);
  if (err) return <div className="taffy-card p-8 text-[#C2405E]" data-testid="view-error">{err}</div>;
  if (!d) return <div className="font-fredoka text-[#8A87A1]">Loading…</div>;
  return (
    <div className="space-y-6">
      <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-[#8A87A1]"><ArrowLeft size={15} /> All servers</Link>
      <div className="flex items-center gap-4 fade-up">
        {d.icon ? <img src={d.icon} alt="" className="h-16 w-16 rounded-2xl" /> : <div className="h-16 w-16 rounded-2xl bg-[#FFD1DC]" />}
        <div><p className="label-tiny flex items-center gap-1"><Eye size={12} /> View only</p><h1 className="font-fredoka text-3xl sm:text-4xl font-semibold" data-testid="view-server-name">{d.name}</h1></div>
      </div>
      <div className="grid lg:grid-cols-2 xl:grid-cols-3 gap-6">
        <Card title="Features" testid="view-features">{Object.entries(d.features).map(([k, v]) => <Row key={k} k={k} v={fmt(v)} />)}<Row k="server locked" v={fmt(d.locked)} /></Card>
        <Card title="Channels" testid="view-channels">{Object.entries(d.channels).map(([k, v]) => <Row key={k} k={k} v={v ? `#${v}` : "—"} />)}</Card>
        <Card title="Roles" testid="view-roles">{Object.entries(d.roles).map(([k, v]) => <Row key={k} k={k} v={fmt(v)} />)}</Card>
        <Card title="AutoMod" testid="view-automod">{Object.entries(d.automod).map(([k, v]) => <Row key={k} k={k} v={fmt(v)} />)}<Row k="blocked words" v={`${d.blocked_word_count} words`} /></Card>
        <Card title="Ignored channels & 18+" testid="view-ignored">{Object.entries(d.ignored).map(([k, v]) => <Row key={k} k={k} v={fmt(v)} />)}<Row k="18+ channels" v={fmt(d.adult_channels)} /></Card>
        <Card title="Fun & welcome" testid="view-fun">{Object.entries(d.fun).map(([k, v]) => <Row key={k} k={`/${k}`} v={fmt(v)} />)}<Row k="welcome message" v={d.welcome.message} /></Card>
      </div>
      <Card title="Reaction role cards" testid="view-panels">
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {d.reaction_panels.map((p) => (
            <div key={p.title} className="rounded-2xl border-2 border-[#E8E6F2] p-4">
              <div className="font-fredoka text-lg flex items-center gap-2">{p.title} {!p.enabled && <Badge tone="gray">off</Badge>}{p.exclusive && <Badge>pick one</Badge>}</div>
              <div className="mt-2 flex flex-wrap gap-1.5">{p.roles.map((r) => <span key={r.name} className="rounded-full border-2 border-[#E8E6F2] px-2.5 py-0.5 text-xs font-bold">{r.emoji.startsWith("<") ? "🙂" : r.emoji} {r.name}</span>)}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
