import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Save } from "lucide-react";
import { Card, ToggleRow, Field, NumberField } from "@/components/kit";
import { errMsg, useMe } from "@/lib/api";

const CMDS = ["8ball", "boop", "hug", "kiss", "pickup", "pat", "slap", "cuddle", "poke", "high5", "bite",
  "coinflip", "roll", "rps", "rpsls", "diceguess", "highcard", "luckyguess", "quickmath", "ship", "rate", "trivia", "wyr", "truth", "dare", "tictactoe", "slots", "scramble", "guessnumber", "higherlower"];

function GifEditor({ api }) {
  const [gifs, setGifs] = useState(null);
  useEffect(() => { api.get("/gifs").then((r) => setGifs(r.data)).catch((e) => toast.error(errMsg(e))); }, [api]);
  const save = async () => {
    try { const r = await api.put("/gifs", gifs); setGifs(r.data); toast.success("GIF lists saved"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  if (!gifs) return null;
  return (
    <Card title="GIF lists" subtitle="One GIF link per line (Tenor/Giphy direct .gif links work best). Shared by all servers. Empty = text only."
      testid="gif-editor-card" action={<button data-testid="save-gifs-btn" onClick={save} className="taffy-btn btn-primary"><Save size={15} /> Save GIFs</button>}>
      <div className="grid md:grid-cols-2 gap-4">
        {Object.keys(gifs).map((a) => (
          <Field key={a} label={`/${a} · ${gifs[a].length} gifs`}>
            <textarea data-testid={`gifs-${a}`} className="taffy-input min-h-[90px] text-xs" value={gifs[a].join("\n")}
              onChange={(e) => setGifs({ ...gifs, [a]: e.target.value.split("\n") })} />
          </Field>
        ))}
      </div>
    </Card>
  );
}

const LEVELS = [["easy", "🟢 Easy"], ["medium", "🟡 Medium"], ["hard", "🟠 Hard"], ["extreme", "🔴 Extreme"], ["impossible", "💀 Impossible"]];

function TriviaCard({ cfg, update }) {
  const tv = cfg.trivia;
  return (
    <Card title="🧠 Trivia rewards" subtitle="50 questions per difficulty; correct answers pay the configured amount." testid="trivia-card">
      <div className="grid grid-cols-2 gap-3">
        {LEVELS.map(([k, label]) => (
          <NumberField key={k} label={label} testid={`trivia-reward-${k}`} value={tv.rewards[k]} onChange={(v) => update((c) => { c.trivia.rewards[k] = v; })} />
        ))}
      </div>
      <p className="mt-3 text-xs text-[#8A87A1]" data-testid="game-reward-cooldown">All mini-game coin rewards share a 1-hour cooldown. Members can keep playing while it runs.</p>
    </Card>
  );
}

export default function FunTab({ api, cfg, update }) {
  const me = useMe();
  return (
    <div className="grid xl:grid-cols-[360px_1fr] gap-6 items-start">
      <Card title="Fun commands" subtitle="Turn single commands on or off." testid="fun-card">
        {CMDS.map((c) => (
          <ToggleRow key={c} label={`/${c}`} testid={`fun-${c}`} checked={cfg.fun[c]} onChange={(v) => update((x) => { x.fun[c] = v; })} />
        ))}
      </Card>
      <div className="space-y-6">
        <TriviaCard cfg={cfg} update={update} />
        {me?.role === "owner" && <GifEditor api={api} />}
      </div>
    </div>
  );
}
