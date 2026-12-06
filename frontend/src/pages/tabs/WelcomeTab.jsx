import { useEffect, useState } from "react";
import { toast } from "sonner";
import Cropper from "react-easy-crop";
import { Eye, Upload, Trash2 } from "lucide-react";
import { Card, Field, ToggleRow } from "@/components/kit";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { errMsg } from "@/lib/api";
import { CARD_BGS, CARD_FONTS } from "@/components/MeSection";

const DEF = { bg: "pastel", sparkles: true, title_font: "Pacifico", name_font: "Fredoka", sub_font: "Fredoka", title_size: 78, name_size: 58, sub_size: 36,
  layout: "side", position: "middle", title_color: "#4A3A6E", name_color: "#D65C96", sub_color: "#7864A0" };
const SWATCH = { pastel: "#FFD6E6,#D6E2FF", sunset: "#FFC4A0,#FF96BE", ocean: "#A0D7FF,#8296EB", mint: "#C3F5DE,#FFF0C8", night: "#2A244A,#604096", candy: "#FFCCF0,#C6FFF8", lemon: "#FFF6B8,#FFCCD6", lavender: "#E8DCFF,#C4B2F5" };

async function cropToBlob(src, area, w, h) {
  const img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = src; });
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  c.getContext("2d").drawImage(img, area.x, area.y, area.width, area.height, 0, 0, w, h);
  return new Promise((ok) => c.toBlob(ok, "image/jpeg", 0.9));
}

function CropDialog({ src, aspect, onClose, onDone }) {
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [area, setArea] = useState(null);
  return (
    <Dialog open={!!src} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-white rounded-2xl border-2 max-w-3xl" data-testid="crop-dialog">
        <DialogHeader><DialogTitle className="font-fredoka">Crop & resize your background</DialogTitle></DialogHeader>
        <div className="relative h-[360px] rounded-2xl overflow-hidden bg-[#2D2A3E]">
          {src && <Cropper image={src} crop={crop} zoom={zoom} aspect={aspect} onCropChange={setCrop} onZoomChange={setZoom} onCropComplete={(_, px) => setArea(px)} />}
        </div>
        <Field label="Zoom"><input data-testid="crop-zoom" type="range" min="1" max="4" step="0.05" value={zoom} onChange={(e) => setZoom(Number(e.target.value))} className="w-full accent-[#C8A2C8]" /></Field>
        <button data-testid="crop-save-btn" disabled={!area} onClick={() => onDone(area)} className="taffy-btn btn-primary justify-center"><Upload size={15} /> Use this background</button>
      </DialogContent>
    </Dialog>
  );
}

function Designer({ api, gid, meta, cfg, update, replace, dirty }) {
  const w = cfg.welcome;
  const st = { ...DEF, ...(w.card_style || {}) };
  const owner = meta.access === "owner";
  const [src, setSrc] = useState("");
  const set = (k, v) => update((c) => { c.welcome.card_style = { ...st, [k]: v }; });
  const pick = (e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) setSrc(URL.createObjectURL(f)); };
  const upload = async (area) => {
    if (dirty) return toast.error("Save your changes first, then add a background.");
    const big = st.layout === "center";
    const blob = await cropToBlob(src, area, 1100, big ? 600 : 400);
    const fd = new FormData();
    fd.append("file", blob, "background.jpg");
    try { const r = await api.post(`/guilds/${gid}/welcome-bg`, fd); r.data.welcome.card_style = { ...st, bg: "custom" }; replace(r.data); update(() => {}); setSrc(""); toast.success("Background added — press Save to use it"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const sel = (k, opts, testid) => <select data-testid={testid} disabled={!owner} className="taffy-input" value={st[k]} onChange={(e) => set(k, e.target.value)}>{opts.map((o) => <option key={o} value={o}>{o}</option>)}</select>;
  return (
    <Card title="🎨 Card designer" subtitle={owner ? "Design the welcome card. It's also the default look for /viewcard." : "Only the server owner can change the card design."} testid="card-designer">
      <span className="label-tiny">Background</span>
      <div className="flex flex-wrap gap-2 mt-2 mb-4">
        {CARD_BGS.map((b) => (
          <button key={b} type="button" data-testid={`card-bg-${b}`} disabled={!owner} onClick={() => set("bg", b)} title={b}
            className={`h-11 w-16 rounded-xl border-2 transition-transform hover:-translate-y-0.5 ${st.bg === b ? "border-[#2D2A3E]" : "border-white"}`} style={{ background: `linear-gradient(135deg, ${SWATCH[b]})` }} />
        ))}
        {w.bg_path && <button type="button" data-testid="card-bg-custom" disabled={!owner} onClick={() => set("bg", "custom")} className={`h-11 px-3 rounded-xl border-2 text-xs font-bold ${st.bg === "custom" ? "border-[#2D2A3E]" : "border-[#E8E6F2]"}`}>My image</button>}
        {owner && <label data-testid="card-bg-upload" className="h-11 px-3 rounded-xl border-2 border-dashed border-[#C8A2C8] text-xs font-bold grid place-items-center cursor-pointer hover:bg-[#F7F5FF]"><span className="flex items-center gap-1"><Upload size={13} /> Add your own</span><input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={pick} /></label>}
        {owner && w.bg_path && <button type="button" data-testid="card-bg-remove" onClick={() => update((c) => { c.welcome.bg_path = ""; c.welcome.card_style = { ...st, bg: "pastel" }; })} className="h-11 px-3 rounded-xl text-xs text-[#C2405E]"><Trash2 size={13} /></button>}
      </div>
      <ToggleRow label="Hearts & sparkles" testid="card-sparkles" checked={st.sparkles} onChange={(v) => owner && set("sparkles", v)} />
      <div className="grid sm:grid-cols-2 gap-3 mt-3">
        <Field label="Layout">{sel("layout", ["side", "center"], "card-layout")}</Field>
        <Field label="Text placement">{sel("position", ["top", "middle", "bottom"], "card-position")}</Field>
        {[["title", "Title"], ["name", "Name"], ["sub", "Subtitle"]].map(([k, label]) => (
          <div key={k} className="sm:col-span-2 grid grid-cols-[1fr_90px_70px] gap-2 items-end">
            <Field label={`${label} font`}>{sel(`${k}_font`, CARD_FONTS, `card-${k}-font`)}</Field>
            <Field label="Size"><input data-testid={`card-${k}-size`} type="number" min="12" max="140" disabled={!owner} className="taffy-input" value={st[`${k}_size`]} onChange={(e) => set(`${k}_size`, Number(e.target.value))} /></Field>
            <Field label="Colour"><input data-testid={`card-${k}-color`} type="color" disabled={!owner} className="taffy-input h-11 p-1" value={st[`${k}_color`]} onChange={(e) => set(`${k}_color`, e.target.value)} /></Field>
          </div>
        ))}
      </div>
      <div className="mt-4"><ToggleRow label="Allow Custom Card" hint="Members can pick their own /viewcard background, font and colour from the presets. Off = everyone uses your design." testid="card-allow-custom" checked={!!w.allow_custom_card} onChange={(v) => owner && update((c) => { c.welcome.allow_custom_card = v; })} /></div>
      <CropDialog src={src} aspect={st.layout === "center" ? 1100 / 600 : 1100 / 400} onClose={() => setSrc("")} onDone={upload} />
    </Card>
  );
}

export default function WelcomeTab(props) {
  const { api, gid, cfg, update } = props;
  const w = cfg.welcome;
  const [img, setImg] = useState("");
  const set = (k, v) => update((c) => { c.welcome[k] = v; });
  const sv = (t) => (t || "").replaceAll("{server}", props.meta.name).replaceAll("{name}", "itsokbae");
  const [busy, setBusy] = useState(false);
  const preview = async (quiet = false) => {
    setBusy(true);
    try {
      const r = await api.post("/preview/welcome", { title: sv(w.card_title), subtitle: sv(w.card_subtitle), name: "itsokbae", style: { ...DEF, ...(w.card_style || {}) }, guild_id: gid }, { responseType: "blob" });
      setImg((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(r.data); });
    } catch (e) { if (!quiet) toast.error(errMsg(e)); }
    setBusy(false);
  };
  const sig = JSON.stringify([w.card_title, w.card_subtitle, w.card_style, w.bg_path]);
  useEffect(() => {
    const t = setTimeout(() => preview(true), 600);
    return () => clearTimeout(t);
  }, [sig]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="grid xl:grid-cols-2 gap-6 items-start">
      <div className="space-y-6">
        <Card title="Welcome message" subtitle="{member} pings the new member, {name} is their name, {server} is the server name." testid="welcome-card">
          <div className="space-y-4">
            <Field label="Message"><textarea data-testid="welcome-message" className="taffy-input min-h-[90px]" value={w.message} onChange={(e) => set("message", e.target.value)} /></Field>
            <ToggleRow label="Send welcome card image" testid="welcome-card-enabled" checked={w.card_enabled} onChange={(v) => set("card_enabled", v)} />
            <Field label="Card title"><input data-testid="welcome-card-title" className="taffy-input" value={w.card_title} onChange={(e) => set("card_title", e.target.value)} /></Field>
            <Field label="Card subtitle"><input data-testid="welcome-card-subtitle" className="taffy-input" value={w.card_subtitle} onChange={(e) => set("card_subtitle", e.target.value)} /></Field>
          </div>
        </Card>
        <Designer {...props} />
      </div>
      <div className="xl:sticky xl:top-6"><Card title="Live preview" subtitle="Updates by itself as you design. The real card uses the new member's avatar." testid="welcome-preview-card">
        <button type="button" data-testid="welcome-preview-btn" onClick={() => preview()} className="taffy-btn btn-mint mb-4"><Eye size={15} /> {busy ? "Updating…" : "Refresh preview"}</button>
        <div className="rounded-2xl border-2 border-dashed border-[#E8E6F2] min-h-[200px] grid place-items-center overflow-hidden bg-[#F9F8FF]">
          {img ? <img src={img} alt="welcome preview" data-testid="welcome-preview-img" className="w-full" /> : <span className="text-sm text-[#8A87A1]">Drawing your card…</span>}
        </div>
        <p className="text-sm text-[#5D5A72] mt-4">Message preview: <b>{w.message.replace("{member}", "@newfriend").replace("{name}", "newfriend").replace("{server}", props.meta.name)}</b></p>
      </Card></div>
    </div>
  );
}
