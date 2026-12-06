import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Save, Send } from "lucide-react";
import { Card, Field } from "@/components/kit";
import { useApi, useMe, errMsg } from "@/lib/api";
import { BotStatusCard } from "@/pages/ServersPage";

export default function SettingsPage() {
  const api = useApi();
  const me = useMe();
  const [status, setStatus] = useState(null);
  const [settings, setSettings] = useState({ owner_discord_ids: [], detected_owner_ids: [], max_upload_mb: 5 });
  const [dm, setDm] = useState({ user_id: "", message: "Hi! You've been picked as the official test subject for Taffy's Corner bot. Thanks for helping test ♡" });

  useEffect(() => {
    api.get("/bot/status").then((r) => setStatus(r.data)).catch(() => {});
    api.get("/settings").then((r) => setSettings(r.data)).catch((e) => toast.error(errMsg(e)));
  }, [api]);

  const save = async () => {
    try { const r = await api.put("/settings", { owner_discord_ids: settings.owner_discord_ids, max_upload_mb: Number(settings.max_upload_mb) || 5 }); setSettings(r.data); toast.success("Saved"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const sendDm = async (e) => {
    e.preventDefault();
    try { await api.post("/dm", dm); toast.success("DM sent"); } catch (err) { toast.error(errMsg(err)); }
  };
  const admin = me.role === "owner";

  return (
    <div className="space-y-8">
      <div className="fade-up">
        <p className="label-tiny">Bot</p>
        <h1 className="font-fredoka text-4xl sm:text-5xl font-semibold tracking-tight mt-1">Bot settings</h1>
      </div>
      <BotStatusCard status={status} />
      <div className="grid xl:grid-cols-2 gap-6 items-start">
        <Card title="Bot owners" subtitle="The Overseer's Discord account(s). The Overseer gets join alerts and can use /coinsadmin in any server — nothing else. The Discord app owner is detected automatically." testid="owners-card"
          action={admin && <button data-testid="save-owners-btn" onClick={save} className="taffy-btn btn-primary"><Save size={15} /> Save</button>}>
          <Field label="Extra owner Discord user IDs" hint="Comma separated">
            <input data-testid="owner-ids-input" disabled={!admin} className="taffy-input" value={settings.owner_discord_ids.join(", ")}
              onChange={(e) => setSettings({ ...settings, owner_discord_ids: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
          </Field>
          <Field label="Max card image size (MB)" hint="How big an image server owners can upload for welcome cards (0.5–25 MB).">
            <input data-testid="max-upload-mb-input" type="number" min="0.5" max="25" step="0.5" disabled={!admin} className="taffy-input w-32" value={settings.max_upload_mb}
              onChange={(e) => setSettings({ ...settings, max_upload_mb: e.target.value })} />
          </Field>
          <p className="text-xs text-[#8A87A1] mt-3" data-testid="detected-owners">Active owner IDs: {settings.detected_owner_ids.join(", ") || "— (bot offline)"}</p>
        </Card>
        {false && (
          <Card title="Send a DM from the bot" subtitle="For example, tell your test subject they're testing the bot." testid="dm-card">
            <form onSubmit={sendDm} className="space-y-4">
              <Field label="Discord user ID"><input data-testid="dm-user-id" required className="taffy-input" value={dm.user_id} onChange={(e) => setDm({ ...dm, user_id: e.target.value })} /></Field>
              <Field label="Message"><textarea data-testid="dm-message" required className="taffy-input min-h-[90px]" value={dm.message} onChange={(e) => setDm({ ...dm, message: e.target.value })} /></Field>
              <button data-testid="dm-send-btn" disabled={!status?.online} className="taffy-btn btn-primary"><Send size={15} /> Send DM</button>
            </form>
          </Card>
        )}
      </div>
    </div>
  );
}
