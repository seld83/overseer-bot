import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, UserPlus, UserMinus, Users, Sparkles } from "lucide-react";
import { Card, Empty } from "@/components/kit";
import { useApi, errMsg } from "@/lib/api";
import { MeSection } from "@/components/MeSection";

const Stat = ({ icon: Icon, label, value, testid }) => (
  <div className="taffy-card p-5 fade-up" data-testid={testid}>
    <div className="label-tiny flex items-center gap-1.5"><Icon size={13} />{label}</div>
    <div className="font-fredoka text-4xl font-semibold mt-1">{value}</div>
  </div>
);

export default function CommunityPage() {
  const { gid } = useParams();
  const api = useApi();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get(`/community/guilds/${gid}`).then((r) => setD(r.data)).catch((e) => setErr(errMsg(e))); }, [api, gid]);
  if (err) return <div className="taffy-card p-8 text-[#C2405E]" data-testid="community-error">{err}</div>;
  if (!d) return <div className="font-fredoka text-[#8A87A1]">Loading…</div>;
  return (
    <div className="space-y-6">
      <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-[#8A87A1]"><ArrowLeft size={15} /> All servers</Link>
      <div className="flex items-center gap-4 fade-up">
        {d.icon ? <img src={d.icon} alt="" className="h-16 w-16 rounded-2xl" /> : <div className="h-16 w-16 rounded-2xl bg-[#FFD1DC]" />}
        <div><p className="label-tiny">Community</p><h1 className="font-fredoka text-3xl sm:text-4xl font-semibold" data-testid="community-server-name">{d.name}</h1></div>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat icon={Users} label="Members" value={d.member_count} testid="community-members" />
        <Stat icon={UserPlus} label="Joined this week" value={d.week.joins} testid="community-week-joins" />
        <Stat icon={UserMinus} label="Left this week" value={d.week.leaves} testid="community-week-leaves" />
        <Stat icon={Sparkles} label="Boosts" value={d.boosts} testid="community-boosts" />
      </div>
      <MeSection api={api} gid={gid} />
      <Card title="Recent arrivals & goodbyes" testid="community-recent">
        {d.recent.length === 0 ? <Empty>No activity recorded yet.</Empty> : (
          <div className="space-y-2">
            {d.recent.map((e, i) => (
              <div key={i} className="flex items-center gap-3 rounded-xl border-2 border-[#F0EEF7] px-4 py-2.5 text-sm">
                {e.type === "join" ? <UserPlus size={16} className="text-[#2F7A5C]" /> : <UserMinus size={16} className="text-[#C2405E]" />}
                <span className="font-bold flex-1">{e.name}</span>
                <span className="text-[#8A87A1]">{e.type === "join" ? "joined" : "left"} · {new Date(e.at).toLocaleDateString()}</span>
              </div>
            ))}
          </div>
        )}
      </Card>
      {d.access && <Link to={`/view/${gid}`} data-testid="community-view-setup" className="taffy-btn btn-pink">View the bot setup</Link>}
    </div>
  );
}
