import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, Check, Undo2, Minus, Coins } from "lucide-react";
import { Card, Field, Select, ToggleRow, NumberField, Empty, Badge, ChipPicker } from "@/components/kit";
import { errMsg } from "@/lib/api";

const blank = () => ({ name: "", emoji: "🎁", description: "", kind: "role", role_id: "", price: 500, stock: -1, enabled: true });

function CurrencyCard({ meta, cfg, update }) {
  const chans = meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));
  const ec = cfg.economy;
  const set = (k, v) => update((c) => { c.economy[k] = v; });
  return (
    <Card title="Coins" subtitle="Members get coins with /collect once every 24 hours (streaks add a bonus) and a few coins for chatting." testid="currency-card">
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Coin name"><input data-testid="economy-currency" className="taffy-input" value={ec.currency} onChange={(e) => set("currency", e.target.value)} /></Field>
        <Field label="Coin emoji"><input data-testid="economy-emoji" className="taffy-input" style={{ fontSize: "1.25rem" }} value={ec.emoji} onChange={(e) => set("emoji", e.target.value)} /></Field>
        <NumberField label="/collect amount" testid="economy-daily" value={ec.daily} onChange={(v) => set("daily", v)} />
        <NumberField label="Streak bonus per day" testid="economy-streak-bonus" value={ec.streak_bonus} onChange={(v) => set("streak_bonus", v)} />
        <NumberField label="Max streak days counted" testid="economy-streak-max" value={ec.streak_max} onChange={(v) => set("streak_max", v)} />
        <NumberField label="Coins per chat message" hint="Only after they send a message" testid="economy-chat-coins" value={ec.chat_coins} onChange={(v) => set("chat_coins", v)} />
        <NumberField label="Chat coin cooldown (seconds)" hint="600 = 10 minutes" testid="economy-chat-cooldown" value={ec.chat_cooldown} onChange={(v) => set("chat_cooldown", v)} />
      </div>
      <div className="mt-4 space-y-1.5"><span className="label-tiny">/coinboard channels</span>
        <ChipPicker testid="economy-board-channels" options={chans} value={ec.board_channels || []} onChange={(v) => set("board_channels", v)} />
        <span className="block text-xs text-[#8A87A1]">Where members can use /coinboard. Empty = anywhere.</span>
      </div>
    </Card>
  );
}

function ItemRow({ it, idx, roles, update }) {
  const set = (k, v) => update((c) => { c.shop.items[idx][k] = v; });
  return (
    <div data-testid={`shop-item-${idx}`} className="rounded-2xl border-2 border-[#F0EEF7] p-4 space-y-3">
      <div className="grid grid-cols-[70px_1fr_120px] gap-3">
        <Field label="Emoji"><input data-testid={`shop-item-emoji-${idx}`} className="taffy-input" style={{ fontSize: "1.25rem" }} value={it.emoji} onChange={(e) => set("emoji", e.target.value)} /></Field>
        <Field label="Name"><input data-testid={`shop-item-name-${idx}`} className="taffy-input" value={it.name} onChange={(e) => set("name", e.target.value)} /></Field>
        <NumberField label="Price" testid={`shop-item-price-${idx}`} value={it.price} onChange={(v) => set("price", v)} />
      </div>
      <Field label="Description"><input data-testid={`shop-item-desc-${idx}`} className="taffy-input" value={it.description} onChange={(e) => set("description", e.target.value)} /></Field>
      <div className="grid sm:grid-cols-[150px_1fr_120px] gap-3 items-end">
        <Field label="Type">
          <select data-testid={`shop-item-kind-${idx}`} className="taffy-input" value={it.kind} onChange={(e) => set("kind", e.target.value)}>
            <option value="role">Gives a role</option><option value="custom">Custom reward</option>
          </select>
        </Field>
        {it.kind === "role"
          ? <Field label="Role"><Select testid={`shop-item-role-${idx}`} value={it.role_id} options={roles} onChange={(v) => set("role_id", v)} /></Field>
          : <p className="text-xs text-[#8A87A1] pb-2">Staff get pinged in the shop log channel to hand it out.</p>}
        <NumberField label="Stock (-1 = ∞)" min={-1} testid={`shop-item-stock-${idx}`} value={it.stock} onChange={(v) => set("stock", v)} />
      </div>
      <div className="flex items-center justify-between">
        <ToggleRow label="For sale" testid={`shop-item-enabled-${idx}`} checked={it.enabled} onChange={(v) => set("enabled", v)} />
        <button data-testid={`shop-item-remove-${idx}`} className="taffy-btn btn-ghost" onClick={() => update((c) => { c.shop.items.splice(idx, 1); })}><Trash2 size={15} /> Remove</button>
      </div>
    </div>
  );
}

function ItemsCard({ api, gid, meta, cfg, update, replace }) {
  const starter = async () => {
    try { const r = await api.post(`/guilds/${gid}/shop/starter`); replace(r.data); toast.success("Starter colours and VIP added"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const roles = meta.roles.filter((r) => r.assignable !== false).map((r) => ({ id: r.id, label: r.name }));
  const items = cfg.shop.items || [];
  return (
    <Card title="Shop items" subtitle="What members can buy with /buy. Role items are given instantly; only roles the bot can assign are listed." testid="shop-items-card"
      action={<div className="flex gap-2"><button data-testid="shop-starter-btn" className="taffy-btn btn-ghost" onClick={starter}>Starter items</button><button data-testid="add-shop-item-btn" className="taffy-btn btn-primary" onClick={() => update((c) => { c.shop.items = [...(c.shop.items || []), blank()]; })}><Plus size={15} /> Add item</button></div>}>
      {items.length === 0 && <Empty>No items yet — add a colour role, a VIP role or a custom reward.</Empty>}
      <div className="space-y-4">{items.map((it, idx) => <ItemRow key={it.id || idx} it={it} idx={idx} roles={roles} update={update} />)}</div>
    </Card>
  );
}

function BoardCard({ api, gid, meta, cfg, update, replace }) {
  const chans = meta.channels.filter((c) => c.type === "text").map((c) => ({ id: c.id, label: `# ${c.name}` }));
  const post = async () => {
    try { const r = await api.post(`/guilds/${gid}/shop/board`); replace(r.data); toast.success("Shop board posted in Discord"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="#coin-shop board" subtitle="A message listing every item with an Open shop button. It updates by itself whenever you save shop changes or stock runs down."
      testid="shop-board-card" action={<button data-testid="shop-board-btn" className="taffy-btn btn-primary" onClick={post}>Post / refresh</button>}>
      <Field label="Board channel" hint="Leave empty and the bot creates #coin-shop">
        <Select testid="shop-board-channel" value={cfg.channels.coin_shop} options={chans} onChange={(v) => update((c) => { c.channels.coin_shop = v; c.shop.board_message_id = ""; })} />
      </Field>
      {cfg.shop.board_message_id && cfg.channels.coin_shop && <p className="text-xs text-[#2F7A5C] mt-3" data-testid="shop-board-status">Board is live — it will auto-update.</p>}
    </Card>
  );
}

function Purchases({ api, gid }) {
  const [rows, setRows] = useState([]);
  const load = useCallback(() => api.get(`/guilds/${gid}/purchases`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [api, gid]);
  useEffect(() => { load(); }, [load]);
  const mark = async (p, status) => {
    try { await api.patch(`/guilds/${gid}/purchases/${p.id}`, { status }); toast.success(status === "refunded" ? "Refunded" : "Updated"); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const tone = { pending: "sun", done: "mint", refunded: "gray" };
  return (
    <Card title="Purchases" subtitle="Custom rewards wait here until you mark them done." testid="purchases-card">
      {rows.length === 0 && <Empty>No purchases yet.</Empty>}
      <div className="space-y-2 max-h-[420px] overflow-y-auto">
        {rows.map((p, n) => (
          <div key={p.id} data-testid={`purchase-row-${n}`} className="flex items-center gap-3 rounded-2xl border-2 border-[#F0EEF7] px-3 py-2 text-sm">
            <div className="flex-1 min-w-0"><b>{p.name}</b> bought <b>{p.item}</b> · {p.price.toLocaleString()}<div className="text-xs text-[#8A87A1]">{new Date(p.at).toLocaleString()}</div></div>
            <Badge tone={tone[p.status]}>{p.status}</Badge>
            {p.status === "pending" && <button data-testid={`purchase-done-${n}`} className="taffy-btn btn-ghost" title="Mark done" onClick={() => mark(p, "done")}><Check size={14} /></button>}
            {p.status !== "refunded" && <button data-testid={`purchase-refund-${n}`} className="taffy-btn btn-ghost" title="Refund" onClick={() => mark(p, "refunded")}><Undo2 size={14} /></button>}
          </div>
        ))}
      </div>
    </Card>
  );
}

function Wallets({ api, gid, meta, cfg }) {
  const [rows, setRows] = useState([]);
  const [who, setWho] = useState("");
  const [amt, setAmt] = useState(100);
  const load = useCallback(() => api.get(`/guilds/${gid}/leaderboard`, { params: { board: "coins" } }).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [api, gid]);
  useEffect(() => { load(); }, [load]);
  const adjust = async (user_id, amount) => {
    try { const r = await api.post(`/guilds/${gid}/coins`, { user_id, amount }); toast.success(`New balance: ${r.data.coins.toLocaleString()}`); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Wallets" subtitle="Same as /coinsadmin add and /coinsadmin remove. Balances never go below 0." testid="wallets-card">
      <div className="grid grid-cols-[1fr_110px_auto_auto] gap-2 items-end mb-4">
        <Field label="Member"><Select testid="wallet-member" value={who} options={meta.members.map((m) => ({ id: m.id, label: m.name }))} onChange={setWho} placeholder="— pick a member —" /></Field>
        <NumberField label="Amount" min={1} testid="wallet-amount" value={amt} onChange={setAmt} />
        <button data-testid="wallet-add-btn" disabled={!who || !amt} className="taffy-btn btn-primary" onClick={() => adjust(who, Number(amt))}><Plus size={15} /> Add</button>
        <button data-testid="wallet-remove-btn" disabled={!who || !amt} className="taffy-btn btn-ghost" onClick={() => adjust(who, -Number(amt))}><Minus size={15} /> Remove</button>
      </div>
      {rows.length === 0 && <Empty>Nobody has coins yet — members can /collect daily.</Empty>}
      <ol className="space-y-2">
        {rows.map((r, n) => (
          <li key={r.user_id} data-testid={`wallet-row-${n}`} className="flex items-center gap-3 rounded-2xl border-2 border-[#F0EEF7] px-3 py-2">
            <span className="w-7 text-center font-fredoka text-[#8A87A1]">#{n + 1}</span>
            {r.avatar ? <img src={r.avatar} alt="" className="h-8 w-8 rounded-full" /> : <div className="h-8 w-8 rounded-full bg-[#EFE9FB]" />}
            <span className="flex-1 font-semibold truncate">{r.name}</span>
            <span className="text-sm text-[#5D5A72] inline-flex items-center gap-1"><Coins size={14} />{r.coins.toLocaleString()} {cfg.economy.emoji}</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export default function ShopTab({ api, gid, meta, cfg, update, replace }) {
  return (
    <div className="grid xl:grid-cols-2 gap-6 items-start">
      <div className="space-y-6"><CurrencyCard meta={meta} cfg={cfg} update={update} /><ItemsCard api={api} gid={gid} meta={meta} cfg={cfg} update={update} replace={replace} /></div>
      <div className="space-y-6"><BoardCard api={api} gid={gid} meta={meta} cfg={cfg} update={update} replace={replace} /><Wallets api={api} gid={gid} meta={meta} cfg={cfg} /><Purchases api={api} gid={gid} /></div>
    </div>
  );
}
