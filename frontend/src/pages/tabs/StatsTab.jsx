import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "@/components/kit";
import { errMsg } from "@/lib/api";
import { MeSection } from "@/components/MeSection";

const SERIES = [
  ["warnings", "Warnings", "#FF8FA3"],
  ["joins", "Joins", "#95D5B2"],
  ["automod", "AutoMod hits", "#B19CD9"],
];

const Stat = ({ label, value, color, testid }) => (
  <div data-testid={testid} className="taffy-card p-5 fade-up">
    <div className="flex items-center gap-2 label-tiny"><span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />{label}</div>
    <div className="font-fredoka text-4xl font-semibold mt-2">{value}</div>
  </div>
);

export default function StatsTab({ api, gid }) {
  const [weeks, setWeeks] = useState(8);
  const [data, setData] = useState(null);
  useEffect(() => {
    api.get(`/guilds/${gid}/stats`, { params: { weeks } }).then((r) => setData(r.data)).catch((e) => toast.error(errMsg(e)));
  }, [api, gid, weeks]);
  if (!data) return <div className="font-fredoka text-[#8A87A1]">Loading stats…</div>;
  const rules = Object.entries(data.automod_by_rule).sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {SERIES.map(([k, label, color]) => <Stat key={k} testid={`stat-total-${k}`} label={`${label} · ${weeks}w`} value={data.totals[k]} color={color} />)}
        <Stat testid="stat-total-leaves" label={`Leaves · ${weeks}w`} value={data.totals.leaves} color="#F4A261" />
      </div>
      <Card title="Weekly activity" subtitle="Joins and AutoMod hits are counted from when this feature was turned on."
        testid="stats-chart-card"
        action={
          <select data-testid="stats-weeks" className="taffy-input w-auto" value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}>
            {[4, 8, 12, 26].map((w) => <option key={w} value={w}>Last {w} weeks</option>)}
          </select>
        }>
        <div className="h-[320px]" data-testid="stats-chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.weeks} barGap={4}>
              <CartesianGrid strokeDasharray="4 4" stroke="#F0EEF7" vertical={false} />
              <XAxis dataKey="week" tick={{ fill: "#8A87A1", fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fill: "#8A87A1", fontSize: 12 }} axisLine={false} tickLine={false} width={32} />
              <Tooltip cursor={{ fill: "#F9F8FF" }} contentStyle={{ borderRadius: 14, border: "2px solid #E8E6F2", fontFamily: "Nunito" }} />
              <Legend wrapperStyle={{ fontFamily: "Nunito", fontSize: 13 }} />
              {SERIES.map(([k, label, color]) => <Bar key={k} dataKey={k} name={label} fill={color} radius={[8, 8, 0, 0]} />)}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card title="AutoMod hits by rule" testid="stats-rules-card">
        {rules.length === 0 ? <p className="text-sm text-[#8A87A1]">No AutoMod hits in this period.</p> : (
          <div className="flex flex-wrap gap-2">
            {rules.map(([r, n]) => (
              <span key={r} data-testid={`stats-rule-${r}`} className="rounded-full border-2 border-[#DCD2F2] bg-[#EFE9FB] px-3 py-1 text-sm font-bold text-[#5D4A8A]">{r}: {n}</span>
            ))}
          </div>
        )}
      </Card>
      <MeSection api={api} gid={gid} />
    </div>
  );
}
