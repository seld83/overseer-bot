import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Server, Users, Terminal, Activity, Github } from "lucide-react";
import { http } from "@/lib/api";
import { Footer } from "@/pages/TosPage";

const REPO = "https://github.com/seld83/overseer-bot";
const num = (n) => (n == null ? "—" : Number(n).toLocaleString());

export function fmtUptime(s) {
  if (s == null) return "—";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
}

function Stat({ icon: Icon, label, value, tone, testid, delay }) {
  return (
    <div data-testid={testid} className="taffy-card p-6 fade-up" style={{ animationDelay: `${delay}ms` }}>
      <div className="h-11 w-11 rounded-2xl grid place-items-center mb-4" style={{ background: tone }}><Icon size={20} className="text-[#2D2A3E]" /></div>
      <div className="font-fredoka text-4xl font-semibold" data-testid={`${testid}-value`}>{value}</div>
      <div className="label-tiny mt-1">{label}</div>
    </div>
  );
}

export default function StatsPage() {
  const [s, setS] = useState(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    const load = () => http.get("/public/stats").then((r) => { setS(r.data); setErr(false); }).catch(() => setErr(true));
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="min-h-screen bg-[#F9F8FF] p-6 sm:p-12">
      <div className="max-w-4xl mx-auto space-y-8" data-testid="stats-page">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-[#8A87A1]"><ArrowLeft size={15} /> Back</Link>
        <div className="fade-up">
          <div className="inline-flex items-center gap-2 rounded-full bg-white border-2 border-[#E8E6F2] px-4 py-1.5 text-sm font-bold" data-testid="stats-status">
            <span className={`h-2.5 w-2.5 rounded-full ${s?.online ? "bg-[#52B788] animate-pulse" : "bg-[#C2405E]"}`} />
            {err ? "Can't reach Overseer right now" : s ? (s.online ? "Overseer is online" : "Overseer is offline") : "Checking…"}
          </div>
          <h1 className="font-fredoka text-4xl sm:text-5xl lg:text-6xl font-semibold mt-4">Overseer, live</h1>
          <p className="text-[#5D5A72] mt-2 max-w-xl">Real numbers from the running bot, updated every 30 seconds. No login needed.</p>
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Stat icon={Server} label="Servers" value={num(s?.servers)} tone="#FFD1DC" testid="stat-servers" delay={0} />
          <Stat icon={Users} label="Members reached" value={num(s?.members)} tone="#E2D9F3" testid="stat-members" delay={80} />
          <Stat icon={Terminal} label="Commands run" value={num(s?.commands_run)} tone="#B8E0D2" testid="stat-commands" delay={160} />
          <Stat icon={Activity} label="Up for" value={fmtUptime(s?.uptime_seconds)} tone="#FFF1C1" testid="stat-uptime" delay={240} />
        </div>
        {s?.online_since && <p className="text-xs text-[#8A87A1]" data-testid="stats-since">Online without a restart since {new Date(s.online_since * 1000).toLocaleString()}.</p>}
        <a href={REPO} target="_blank" rel="noreferrer" data-testid="stats-source-link" className="taffy-card p-6 flex items-center gap-4 hover:-translate-y-0.5 transition-transform duration-200">
          <Github size={28} />
          <div><div className="font-fredoka text-lg">Read the source</div><div className="text-sm text-[#5D5A72]">See exactly what Overseer does and what it stores.</div></div>
        </a>
        <Footer centered />
      </div>
    </div>
  );
}
