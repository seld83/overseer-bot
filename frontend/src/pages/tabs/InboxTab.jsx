import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Paperclip, Send, MessageCircle, Plus, FileText, Trash2 } from "lucide-react";
import { Card, Empty } from "@/components/kit";
import { errMsg } from "@/lib/api";

function Attachment({ api, base, mid, idx, f }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let u = "";
    api.get(`${base}/${mid}/${idx}`, { responseType: "blob" }).then((r) => { u = URL.createObjectURL(r.data); setUrl(u); }).catch(() => {});
    return () => u && URL.revokeObjectURL(u);
  }, [api, base, mid, idx]);
  if (f.type?.startsWith("image/") && url) return <a href={url} target="_blank" rel="noreferrer"><img src={url} alt={f.name} className="mt-2 max-h-56 rounded-xl border-2 border-white" /></a>;
  return <a href={url || undefined} download={f.name} className="mt-2 inline-flex items-center gap-1.5 text-xs underline"><FileText size={13} />{f.name}</a>;
}

function Thread({ api, base, fileBase, uid, onSent }) {
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState("");
  const end = useRef(null);
  const fileRef = useRef(null);
  const load = useCallback(() => api.get(`${base}/${uid}`).then((r) => setMsgs(r.data)).catch(() => {}), [api, base, uid]);
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t); }, [load]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [msgs.length]);
  const send = async (e) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("text", text);
    files.forEach((f) => fd.append("files", f));
    setBusy(true);
    try { await api.post(`${base}/${uid}`, fd); setText(""); setFiles([]); if (fileRef.current) fileRef.current.value = ""; load(); onSent(); }
    catch (err) { toast.error(errMsg(err)); }
    setBusy(false);
  };
  const remove = async (message) => {
    const target = message.can_delete_discord ? "the message from the recipient's DMs and this inbox" : "this message from the inbox";
    if (!window.confirm(`Delete ${target}?`)) return;
    setDeleting(message.id);
    try {
      await api.delete(`${base}/${uid}/${message.id}`);
      await load();
      onSent();
      toast.success("Message deleted");
    } catch (err) { toast.error(errMsg(err)); }
    setDeleting("");
  };
  return (
    <div className="flex flex-col h-[560px]" data-testid="inbox-thread">
      <div className="flex-1 overflow-y-auto space-y-3 pr-1">
        {msgs.length === 0 && <Empty>No messages yet — say hi!</Empty>}
        {msgs.map((m) => (
          <div key={m.id} data-testid={`inbox-msg-${m.id}`} className={`max-w-[78%] rounded-2xl px-4 py-2.5 text-sm ${m.dir === "out" ? "ml-auto bg-[#FFD1DC]" : "bg-[#F4F1FC]"}`}>
            {m.text && <div className="whitespace-pre-wrap break-words">{m.text}</div>}
            {(m.files || []).map((f, i) => <Attachment key={i} api={api} base={fileBase} mid={m.id} idx={i} f={f} />)}
            <div className="mt-1 flex items-center justify-between gap-2">
              <div className="text-[10px] text-[#8A87A1]">{m.dir === "out" ? `sent by ${m.by}` : "received"} · {new Date(m.at).toLocaleString()}</div>
              {m.can_delete && <button type="button" data-testid={`inbox-delete-${m.id}`} title="Delete your message" aria-label="Delete your message"
                disabled={deleting === m.id} onClick={() => remove(m)} className="p-1 text-[#8A87A1] hover:text-[#C2405E] disabled:opacity-50">
                <Trash2 size={13} />
              </button>}
            </div>
          </div>
        ))}
        <div ref={end} />
      </div>
      <form onSubmit={send} className="mt-3 flex items-end gap-2">
        <textarea data-testid="inbox-compose" rows={2} className="taffy-input flex-1" placeholder="Write a reply…" value={text} onChange={(e) => setText(e.target.value)} />
        <label className="taffy-btn btn-ghost cursor-pointer" title="Attach files">
          <Paperclip size={15} />{files.length > 0 && files.length}
          <input ref={fileRef} data-testid="inbox-file-input" type="file" multiple className="hidden" onChange={(e) => setFiles([...e.target.files].slice(0, 5))} />
        </label>
        <button data-testid="inbox-send-btn" disabled={busy} className="taffy-btn btn-primary"><Send size={15} /> Send</button>
      </form>
    </div>
  );
}

function MemberSearch({ members, q, setQ, onPick }) {
  const term = q.trim().toLowerCase();
  const hits = term ? members.filter((m) => m.id.includes(term) || m.name.toLowerCase().includes(term)).slice(0, 8) : [];
  return (
    <div className="mb-4 relative">
      <input data-testid="inbox-member-search" className="taffy-input" placeholder="Search a member by name or ID to message…" value={q} onChange={(e) => setQ(e.target.value)} />
      {term && (
        <div className="absolute z-20 mt-1 w-full rounded-2xl border-2 border-[#F0EEF7] bg-white shadow-lg overflow-hidden" data-testid="inbox-member-results">
          {hits.length === 0 && <div className="px-3 py-2 text-sm text-[#8A87A1]">No member matches.</div>}
          {hits.map((m) => (
            <button key={m.id} data-testid={`inbox-member-${m.id}`} onClick={() => onPick(m.id)} className="w-full text-left px-3 py-2 hover:bg-[#FFF5F8] flex items-center gap-2 text-sm">
              <Plus size={13} className="text-[#C2405E]" /><span className="font-semibold truncate">{m.name}</span><span className="ml-auto text-xs text-[#8A87A1]">{m.id}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function Inbox({ api, base, fileBase, members, onRead }) {
  const [threads, setThreads] = useState([]);
  const [sel, setSel] = useState("");
  const [pick, setPick] = useState("");
  const load = useCallback(() => api.get(base).then((r) => setThreads(r.data)).catch((e) => toast.error(errMsg(e))), [api, base]);
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t); }, [load]);
  const open = (uid) => { setSel(uid); setTimeout(() => { load(); onRead?.(); }, 600); };
  return (
    <div className="grid lg:grid-cols-[320px_1fr] gap-6 items-start">
      <Card title="Conversations" subtitle="DMs people sent to the bot for you, and your replies." testid="inbox-list-card">
        {members && <MemberSearch members={members} q={pick} setQ={setPick} onPick={(id) => { open(id); setPick(""); }} />}
        {threads.length === 0 && <Empty>No messages yet.</Empty>}
        <div className="space-y-1.5 max-h-[480px] overflow-y-auto">
          {threads.map((t) => (
            <button key={t.user_id} data-testid={`inbox-thread-${t.user_id}`} onClick={() => open(t.user_id)}
              className={`w-full flex items-center gap-3 rounded-2xl px-3 py-2 text-left border-2 transition-colors ${sel === t.user_id ? "border-[#FFB5CC] bg-[#FFF5F8]" : "border-transparent hover:bg-[#F9F8FF]"}`}>
              {t.avatar ? <img src={t.avatar} alt="" className="h-9 w-9 rounded-full" /> : <div className="h-9 w-9 rounded-full bg-[#EFE9FB]" />}
              <div className="flex-1 min-w-0"><div className="font-semibold text-sm truncate">{t.user_name}</div><div className="text-xs text-[#8A87A1] truncate">{t.last_dir === "out" ? "You: " : ""}{t.last_text}</div></div>
              {t.unread > 0 && <span data-testid={`inbox-unread-${t.user_id}`} className="min-w-5 h-5 px-1.5 rounded-full bg-[#C2405E] text-white text-[11px] grid place-items-center">{t.unread}</span>}
            </button>
          ))}
        </div>
      </Card>
      <Card title={sel ? (threads.find((t) => t.user_id === sel)?.user_name || members?.find((m) => m.id === sel)?.name || "Conversation") : "Pick a conversation"} testid="inbox-thread-card">
        {sel ? <Thread api={api} base={base} fileBase={fileBase} uid={sel} onSent={load} /> : <div className="py-16 grid place-items-center text-[#8A87A1]"><MessageCircle size={36} /><p className="mt-2 text-sm">Choose someone on the left.</p></div>}
      </Card>
    </div>
  );
}

export default function InboxTab({ api, gid, meta }) {
  return <Inbox api={api} base={`/guilds/${gid}/inbox`} fileBase={`/guilds/${gid}/inbox-file`} members={meta.members} />;
}
