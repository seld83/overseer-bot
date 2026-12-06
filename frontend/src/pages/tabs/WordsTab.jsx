import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, Search } from "lucide-react";
import { Card, Field, Empty } from "@/components/kit";
import { errMsg } from "@/lib/api";

const CATS = ["slur", "nsfw", "profanity", "custom"];
const catTone = { slur: "pink", nsfw: "sun", profanity: "lav", custom: "mint" };

export default function WordsTab({ api, gid }) {
  const [words, setWords] = useState([]);
  const [form, setForm] = useState({ words: "", category: "custom", severity: "mild" });
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");

  useEffect(() => { api.get(`/guilds/${gid}/words`).then((r) => setWords(r.data)).catch((e) => toast.error(errMsg(e))); }, [api, gid]);

  const add = async () => {
    if (!form.words.trim()) return;
    try {
      const r = await api.post(`/guilds/${gid}/words`, form);
      setWords((w) => [...w, ...r.data].sort((a, b) => a.word.localeCompare(b.word)));
      setForm((f) => ({ ...f, words: "" }));
      toast.success(`Added ${r.data.length} word(s)`);
    } catch (e) { toast.error(errMsg(e)); }
  };
  const patch = async (w, change) => {
    setWords((ws) => ws.map((x) => (x.id === w.id ? { ...x, ...change } : x)));
    await api.patch(`/guilds/${gid}/words/${w.id}`, change).catch((e) => toast.error(errMsg(e)));
  };
  const del = async (w) => {
    setWords((ws) => ws.filter((x) => x.id !== w.id));
    await api.delete(`/guilds/${gid}/words/${w.id}`).catch((e) => toast.error(errMsg(e)));
  };
  const shown = useMemo(() => words.filter((w) => (!q || w.word.includes(q.toLowerCase())) && (!cat || w.category === cat)), [words, q, cat]);

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
      <Card className="min-w-0" title="Add words" subtitle="Comma or line separated. Works in any language (Thai, Japanese, Spanish…). Matching ignores case, accents, l33t-speak and spacing tricks; symbols-only entries are ignored." testid="add-words-card">
        <div className="space-y-4">
          <Field label="Words">
            <textarea data-testid="new-words-input" className="taffy-input min-h-[110px]" value={form.words} placeholder="word1, word2"
              onChange={(e) => setForm({ ...form, words: e.target.value })} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Category">
              <select data-testid="new-words-category" className="taffy-input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATS.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Severity" hint="Severe stays blocked in 18+ channels">
              <select data-testid="new-words-severity" className="taffy-input" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
                <option>mild</option><option>severe</option>
              </select>
            </Field>
          </div>
          <button data-testid="add-words-btn" onClick={add} className="taffy-btn btn-primary"><Plus size={16} /> Add words</button>
        </div>
      </Card>
      <Card className="min-w-0" title={`Blocked words (${words.length})`} subtitle="Category 'slur' uses the longer slur timeouts." testid="words-list-card">
        <div className="mb-5 flex min-w-0 flex-wrap gap-3">
          <div className="relative min-w-0 flex-1 basis-[200px]">
            <Search size={16} className="absolute left-3 top-3 text-[#8A87A1]" />
            <input data-testid="words-search" className="taffy-input !pl-9" placeholder="Search words" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <select data-testid="words-filter-category" className="taffy-input w-auto max-w-full" value={cat} onChange={(e) => setCat(e.target.value)}>
            <option value="">All categories</option>{CATS.map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        {shown.length === 0 ? <Empty>No words match.</Empty> : (
          <div className="grid min-w-0 grid-cols-1 gap-2.5 xl:grid-cols-2">
            {shown.map((w) => (
              <div key={w.id} data-testid={`word-row-${w.id}`} className="flex min-w-0 items-center gap-2 rounded-xl border-2 border-[#E8E6F2] px-2 py-2 sm:px-3">
                <span className="spoiler min-w-0 flex-1 truncate font-bold" title="hover to reveal">{w.word}</span>
                <select data-testid={`word-category-${w.id}`} className="w-[6.5rem] shrink-0 rounded-lg border-2 border-[#E8E6F2] bg-white px-1 py-0.5 text-xs" value={w.category} onChange={(e) => patch(w, { category: e.target.value })}>
                  {CATS.map((c) => <option key={c}>{c}</option>)}
                </select>
                <select data-testid={`word-severity-${w.id}`} className="w-[5rem] shrink-0 rounded-lg border-2 border-[#E8E6F2] bg-white px-1 py-0.5 text-xs" value={w.severity} onChange={(e) => patch(w, { severity: e.target.value })}>
                  <option>mild</option><option>severe</option>
                </select>
                <button data-testid={`word-delete-${w.id}`} onClick={() => del(w)} className="text-[#8A87A1] hover:text-[#C2405E]"><Trash2 size={15} /></button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
