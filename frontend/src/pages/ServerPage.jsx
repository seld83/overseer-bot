import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft, Save, Lock } from "lucide-react";
import { useApi, errMsg } from "@/lib/api";
import FeaturesTab from "@/pages/tabs/FeaturesTab";
import ChannelsTab from "@/pages/tabs/ChannelsTab";
import AutomodTab from "@/pages/tabs/AutomodTab";
import WordsTab from "@/pages/tabs/WordsTab";
import WarningsTab from "@/pages/tabs/WarningsTab";
import ReactionRolesTab from "@/pages/tabs/ReactionRolesTab";
import WelcomeTab from "@/pages/tabs/WelcomeTab";
import FunTab from "@/pages/tabs/FunTab";
import LevelsTab from "@/pages/tabs/LevelsTab";
import ShopTab from "@/pages/tabs/ShopTab";
import BirthdaysTab from "@/pages/tabs/BirthdaysTab";
import PurgeTab from "@/pages/tabs/PurgeTab";
import StatsTab from "@/pages/tabs/StatsTab";
import AccessTab from "@/pages/tabs/AccessTab";
import InboxTab from "@/pages/tabs/InboxTab";
import BackupsTab from "@/pages/tabs/BackupsTab";
import CustomizeTab from "@/pages/tabs/CustomizeTab";
import CommandsTab from "@/pages/tabs/CommandsTab";
import SystemsTab from "@/pages/tabs/SystemsTab";
import ApplicationsTab from "@/pages/tabs/ApplicationsTab";
import OwnerSystemsTab from "@/pages/tabs/OwnerSystemsTab";
import ServerActivityTab from "@/pages/tabs/ServerActivityTab";
import BuildTab from "@/pages/tabs/BuildTab";
import QuickSetupTab from "@/pages/tabs/QuickSetupTab";

const SECTIONS = [
  ["Overview", [["stats", "Stats", StatsTab, false, "view"], ["inbox", "Inbox", InboxTab, false, "manage"], ["activity", "Activity log", ServerActivityTab, false, "owner"]]],
  ["Setup", [["quicksetup", "Quick Bot Set Up", QuickSetupTab, false, "manage"], ["features", "Features", FeaturesTab, true, "manage"], ["channels", "Channels & Roles", ChannelsTab, true, "channels"], ["customize", "Customize", CustomizeTab, true, "manage"],
    ["build", "Presets & builder", BuildTab, false, "owner"], ["commands", "Commands", CommandsTab, true, "owner"], ["access", "Dashboard access", AccessTab, false, "owner"]]],
  ["Moderation", [["automod", "AutoMod", AutomodTab, true, "messages"], ["words", "Blocked words", WordsTab, false, "moderate"], ["warnings", "Warnings & Tickets", WarningsTab, false, "moderate"],
    ["purge", "Purge backups", PurgeTab, false, "messages"], ["owner-systems", "Anti-raid & schedules", OwnerSystemsTab, true, "owner"]]],
  ["Community", [["welcome", "Welcome & cards", WelcomeTab, true, "channels"], ["roles", "Reaction roles", ReactionRolesTab, true, "manage"], ["applications", "Verify & apply", ApplicationsTab, true, "manage"],
    ["systems", "Starboard & replies", SystemsTab, true, "messages"], ["birthdays", "Birthdays", BirthdaysTab, true, "manage"]]],
  ["Economy & fun", [["shop", "Coin shop", ShopTab, true, "manage"], ["levels", "Levels (XP)", LevelsTab, true, "manage"], ["fun", "Fun & GIFs", FunTab, true, "manage"]]],
  ["Safety", [["backups", "Backups", BackupsTab, false, "owner"]]],
];

const canSee = (need, access) => need !== "owner" || access === "owner";
const canEdit = (need, meta) => need === "view" || ["owner", "edit"].includes(meta.access) || (meta.caps || []).includes(need);

const BOT_FIELD = /(message_id|_msg_id|^rev$)$/;
const userView = (c) => JSON.stringify(c, (k, v) => (BOT_FIELD.test(k) ? undefined : v));
function syncBotFields(target, src) {
  if (!target || !src || typeof target !== "object" || typeof src !== "object") return target;
  for (const k of Object.keys(src)) {
    if (BOT_FIELD.test(k)) target[k] = src[k];
    else if (typeof src[k] === "object" && src[k] !== null) syncBotFields(target[k], src[k]);
  }
  return target;
}

const isObj = (v) => v && typeof v === "object" && !Array.isArray(v);
// Applies only the leaf fields I changed (mine vs base) on top of the latest saved config.
function applyMine(latest, mine, base) {
  if (!isObj(mine) || !isObj(base) || !isObj(latest)) return structuredClone(mine);
  const out = { ...latest };
  for (const k of Object.keys(mine)) {
    if (BOT_FIELD.test(k)) continue;
    if (userView(mine[k]) === userView(base[k])) continue;
    out[k] = isObj(mine[k]) && isObj(base[k]) && isObj(latest[k]) ? applyMine(latest[k], mine[k], base[k]) : structuredClone(mine[k]);
  }
  return out;
}

export default function ServerPage() {
  const { gid } = useParams();
  const api = useApi();
  const [meta, setMeta] = useState(null);
  const [cfg, setCfg] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState("stats");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.get(`/guilds/${gid}/meta`), api.get(`/guilds/${gid}/config`)])
      .then(([m, c]) => { setMeta(m.data); base.current = c.data; setCfg(c.data); })
      .catch((e) => setError(errMsg(e)));
    const t = setInterval(() => api.get(`/guilds/${gid}/meta`).then((m) => setMeta(m.data)).catch((e) => setError(errMsg(e))), 15000);
    return () => clearInterval(t);
  }, [api, gid]);

  const base = useRef(null);
  const live = useRef({ dirty: false, rev: null, asked: null });
  live.current.dirty = dirty;
  live.current.rev = cfg?.rev;
  useEffect(() => {
    const t = setInterval(async () => {
      try {
        const { data } = await api.get(`/guilds/${gid}/config`);
        const L = live.current;
        if (L.rev == null || data.rev === L.rev) return;
        if (userView(data) === userView(base.current)) {
          base.current = data;
          setCfg((c) => syncBotFields(structuredClone(c), data));
          return;
        }
        if (L.asked === data.rev) return;
        L.asked = data.rev;
        const pos = window.innerWidth < 1024 ? "top-center" : "top-right";
        if (!L.dirty) { base.current = data; setCfg(data); toast("Someone else just saved changes — you're seeing them now.", { position: pos, duration: 4000 }); return; }
        toast("Someone else just saved changes to this server.", {
          position: pos, duration: 10000, description: "Use theirs, or keep editing — your save only changes the parts you edited.",
          action: { label: "Use theirs", onClick: () => { base.current = data; setCfg(data); setDirty(false); } },
          cancel: { label: "Keep mine", onClick: () => {} },
        });
      } catch { /* offline */ }
    }, 5000);
    return () => clearInterval(t);
  }, [api, gid]);

  const update = (fn) => { setCfg((c) => { const n = structuredClone(c); fn(n); return n; }); setDirty(true); };
  const replace = (c) => { base.current = c; setCfg(c); setDirty(false); };

  const [unread, setUnread] = useState(0);
  useEffect(() => {
    const poll = () => api.get("/inbox/unread").then((r) => setUnread(r.data[gid] || 0)).catch(() => {});
    poll(); const t = setInterval(poll, 15000); return () => clearInterval(t);
  }, [api, gid]);

  const save = async () => {
    setSaving(true);
    const put = (body) => api.put(`/guilds/${gid}/config`, body);
    try {
      const mine = Object.keys(cfg).filter((k) => k !== "rev" && userView(cfg[k]) !== userView(base.current?.[k]));
      const merged = async () => {
        const { data: latest } = await api.get(`/guilds/${gid}/config`);
        const out = { ...applyMine(latest, Object.fromEntries(mine.map((k) => [k, cfg[k]])), base.current || {}), rev: latest.rev };
        return syncBotFields(out, latest);
      };
      let r;
      try { r = await put(await merged()); } catch (e) {
        if (e.response?.status !== 409) throw e;
        r = await put(await merged());
      }
      replace(r.data); toast.success("Saved! The bot picked up your changes.");
      setSaving(false);
      return true;
    } catch (e) { toast.error(errMsg(e)); }
    setSaving(false);
    return false;
  };

  if (error && /View-only|No access/.test(error)) return <Navigate to={`/community/${gid}`} replace />;
  if (error) return <div className="taffy-card p-8 text-[#C2405E]" data-testid="server-error">{error}</div>;
  if (!meta || !cfg) return <div className="font-fredoka text-[#8A87A1]">Loading server…</div>;
  if (!["owner", "edit", "mod"].includes(meta.access)) return <Navigate to={`/community/${gid}`} replace />;
  const ctx = { api, gid, meta, cfg, update, replace, save, dirty };
  const sections = SECTIONS.map(([name, items]) => [name, items.filter(([k, , , , need]) => canSee(need, meta.access) && !(k === "inbox" && meta.access === "mod"))]).filter(([, items]) => items.length);
  const tabs = sections.flatMap(([, items]) => items);
  const cur = tabs.find((t) => t[0] === tab) || tabs[0];
  const [, curLabel, Comp, saveable, need] = cur;
  const editable = canEdit(need, meta);

  return (
    <div className="space-y-6 pb-24">
      <Link to="/" data-testid="back-to-servers" className="inline-flex items-center gap-1.5 text-sm text-[#8A87A1] hover:text-[#2D2A3E]"><ArrowLeft size={15} /> All servers</Link>
      <div className="flex items-center gap-4 fade-up">
        {meta.icon ? <img src={meta.icon} alt="" className="h-16 w-16 rounded-2xl" /> : <div className="h-16 w-16 rounded-2xl bg-[#FFD1DC] grid place-items-center font-fredoka text-2xl">{meta.name[0]}</div>}
        <div>
          <p className="label-tiny" data-testid="server-access-label">{{ owner: "Owner", edit: "Admin", mod: "Moderator" }[meta.access]}</p>
          <h1 className="font-fredoka text-3xl sm:text-4xl font-semibold tracking-tight" data-testid="server-name">{meta.name}</h1>
        </div>
      </div>
      <div className="grid lg:grid-cols-[230px_1fr] gap-6 items-start">
        <nav data-testid="server-side-menu" className="lg:sticky lg:top-6 bg-white border-2 border-[#E8E6F2] rounded-3xl p-3 flex lg:flex-col gap-4 overflow-x-auto">
          {sections.map(([name, items]) => (
            <div key={name} className="min-w-max lg:min-w-0">
              <div className="label-tiny px-3 pb-1.5">{name}</div>
              <div className="flex lg:flex-col gap-1">
                {items.map(([k, label, , , n]) => (
                  <button key={k} data-testid={`tab-${k}`} onClick={() => setTab(k)}
                    className={`text-left rounded-full px-4 py-2 font-fredoka text-[14px] whitespace-nowrap transition-colors duration-200 flex items-center justify-between gap-2 ${cur[0] === k ? "bg-[#FFD1DC] text-[#2D2A3E]" : "text-[#5D5A72] hover:bg-[#F4F1FC]"}`}>
                    <span>{k === "inbox" && unread ? `${label} (${unread})` : label}</span>
                    {!canEdit(n, meta) && <Lock size={12} className="text-[#B9B5CC]" />}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <section className="min-w-0 fade-up" key={cur[0]} data-testid={`panel-${cur[0]}`}>
          <h2 className="font-fredoka text-2xl font-semibold mb-4">{curLabel}</h2>
          {!editable && <div data-testid="view-only-banner" className="mb-4 rounded-2xl bg-[#F7F5FF] border-2 border-[#E8E6F2] px-4 py-3 text-sm text-[#5D5A72] flex items-center gap-2"><Lock size={14} /> View only — your Discord permissions don't allow changes here.</div>}
          <fieldset disabled={!editable} className="min-w-0"><Comp {...ctx} /></fieldset>
        </section>
      </div>
      {dirty && saveable && editable && (
        <div className="fixed bottom-6 inset-x-0 md:left-64 z-40 flex justify-center px-3 pointer-events-none"><div className="fade-up pointer-events-auto">
          <div className="flex items-center gap-4 bg-[#2D2A3E] text-white rounded-full pl-6 pr-2 py-2 shadow-xl">
            <span className="text-sm whitespace-nowrap">Unsaved changes</span>
            <button data-testid="save-config-btn" onClick={save} disabled={saving} className="taffy-btn btn-pink"><Save size={16} />{saving ? "Saving…" : "Save changes"}</button>
          </div>
        </div></div>
      )}
    </div>
  );
}
