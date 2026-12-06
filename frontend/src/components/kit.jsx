import { Switch } from "@/components/ui/switch";
import { X, Plus } from "lucide-react";

export const Card = ({ title, subtitle, children, className = "", action, testid }) => (
  <section data-testid={testid} className={`taffy-card p-6 fade-up ${className}`}>
    {(title || action) && (
      <div className="flex items-start justify-between gap-4 mb-5">
        <div>
          {title && <h3 className="font-fredoka text-xl font-medium text-[#2D2A3E]">{title}</h3>}
          {subtitle && <p className="text-sm text-[#8A87A1] mt-1">{subtitle}</p>}
        </div>
        {action && <div className="shrink-0 whitespace-nowrap">{action}</div>}
      </div>
    )}
    {children}
  </section>
);

export const Field = ({ label, hint, children }) => (
  <label className="block space-y-1.5">
    <span className="label-tiny">{label}</span>
    {children}
    {hint && <span className="block text-xs text-[#8A87A1]">{hint}</span>}
  </label>
);

export const Select = ({ value, onChange, options, placeholder = "— none —", testid }) => (
  <select data-testid={testid} className="taffy-input" value={value || ""} onChange={(e) => onChange(e.target.value)}>
    <option value="">{placeholder}</option>
    {options.map((o) => (
      <option key={o.id} value={o.id}>{o.label || o.name}</option>
    ))}
  </select>
);

export const ToggleRow = ({ label, hint, checked, onChange, testid }) => (
  <div className="flex items-center justify-between gap-4 py-3 border-b-2 border-dashed border-[#F0EEF7] last:border-0">
    <div>
      <div className="font-semibold text-[#2D2A3E]">{label}</div>
      {hint && <div className="text-xs text-[#8A87A1]">{hint}</div>}
    </div>
    <Switch data-testid={testid} checked={!!checked} onCheckedChange={onChange} className="data-[state=checked]:bg-[#B19CD9]" />
  </div>
);

export const NumberField = ({ label, hint, value, onChange, testid, min = 0, max }) => (
  <Field label={label} hint={hint}>
    <input data-testid={testid} type="number" min={min} max={max} className="taffy-input" value={value ?? ""}
      onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />
  </Field>
);

export function ChipPicker({ options, value = [], onChange, testid, allLabel = "Add all" }) {
  const selected = options.filter((o) => value.includes(o.id));
  const rest = options.filter((o) => !value.includes(o.id));
  return (
    <div data-testid={testid} className="space-y-2">
      <div className="flex flex-wrap gap-2 min-h-[2rem]">
        {selected.length === 0 && <span className="text-xs text-[#8A87A1] py-1">Nothing selected</span>}
        {selected.map((o) => (
          <span key={o.id} className="inline-flex items-center gap-1 rounded-full bg-[#EFE9FB] border-2 border-[#DCD2F2] px-3 py-0.5 text-xs font-bold text-[#5D4A8A]">
            {o.label || o.name}
            <button data-testid={`${testid}-remove-${o.id}`} onClick={() => onChange(value.filter((v) => v !== o.id))}
              className="hover:text-[#C2405E]"><X size={12} /></button>
          </span>
        ))}
      </div>
      <div className="flex gap-2">
        <select data-testid={`${testid}-add`} className="taffy-input" value=""
          onChange={(e) => e.target.value && onChange([...value, e.target.value])}>
          <option value="">+ add…</option>
          {rest.map((o) => <option key={o.id} value={o.id}>{o.label || o.name}</option>)}
        </select>
        <button data-testid={`${testid}-all`} className="taffy-btn btn-ghost whitespace-nowrap text-xs"
          onClick={() => onChange(options.map((o) => o.id))}><Plus size={14} />{allLabel}</button>
        {value.length > 0 && (
          <button data-testid={`${testid}-clear`} className="taffy-btn btn-ghost text-xs" onClick={() => onChange([])}>Clear</button>
        )}
      </div>
    </div>
  );
}

export const Badge = ({ children, tone = "lav", testid }) => {
  const tones = {
    lav: "bg-[#EFE9FB] text-[#5D4A8A] border-[#DCD2F2]",
    pink: "bg-[#FFE4EA] text-[#C2405E] border-[#FF8FA3]",
    mint: "bg-[#E3F4EC] text-[#2F7A5C] border-[#95D5B2]",
    sun: "bg-[#FFF6DB] text-[#9A6B00] border-[#FFD166]",
    gray: "bg-[#F3F2F8] text-[#8A87A1] border-[#E8E6F2]",
  };
  return <span data-testid={testid} className={`inline-flex rounded-full border-2 px-2.5 py-0.5 text-[11px] font-bold ${tones[tone]}`}>{children}</span>;
};

export const Empty = ({ children }) => (
  <div className="text-center py-10 text-[#8A87A1] text-sm border-2 border-dashed border-[#E8E6F2] rounded-2xl">{children}</div>
);
