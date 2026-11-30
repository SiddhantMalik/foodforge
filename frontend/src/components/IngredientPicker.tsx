import { useEffect, useMemo, useRef, useState } from "react";
import { Plus, Search, Star, X, Sparkles } from "lucide-react";
import clsx from "clsx";
import { api, IngredientLite } from "../lib/api";

export interface PickerState { have: string[]; want: string[]; avoid: string[] }

export default function IngredientPicker({ all, value, onChange, diets }: {
  all: IngredientLite[]; value: PickerState; onChange: (v: PickerState) => void; diets: string[];
}) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"have" | "avoid">("have");
  const [sugg, setSugg] = useState<{ id: string; name: string; reason: string }[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const byId = useMemo(() => Object.fromEntries(all.map((i) => [i.id, i])), [all]);
  const selected = new Set([...value.have, ...value.want, ...value.avoid]);
  const results = useMemo(() => {
    const s = q.trim().toLowerCase();
    return all.filter((i) => !selected.has(i.id) && (!s || i.name.toLowerCase().includes(s) || (i.category || "").includes(s))).slice(0, 9);
  }, [q, all, value]);

  const current = [...value.want, ...value.have];
  useEffect(() => {
    const t = setTimeout(() => api.suggest(current, diets).then((r) => setSugg(r.suggestions)).catch(() => setSugg([])), 250);
    return () => clearTimeout(t);
  }, [current.join(","), diets.join(",")]);

  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  const add = (id: string, where: "have" | "avoid" = mode) => {
    const next = { have: value.have.filter((x) => x !== id), want: value.want.filter((x) => x !== id), avoid: value.avoid.filter((x) => x !== id) };
    next[where] = [...next[where], id];
    onChange(next);
    setQ("");
  };
  const remove = (id: string) => onChange({ have: value.have.filter((x) => x !== id), want: value.want.filter((x) => x !== id), avoid: value.avoid.filter((x) => x !== id) });
  const toggleWant = (id: string) => {
    if (value.want.includes(id)) onChange({ ...value, want: value.want.filter((x) => x !== id), have: [...value.have, id] });
    else onChange({ ...value, have: value.have.filter((x) => x !== id), want: [...value.want, id] });
  };

  return (
    <div ref={box} className="space-y-3">
      <div className="flex gap-1 rounded-full bg-coal-800 p-1 text-[11px]">
        {(["have", "avoid"] as const).map((m) => (
          <button key={m} type="button" onClick={() => setMode(m)}
            className={clsx("flex-1 rounded-full py-1 transition-colors", mode === m ? "bg-coal-600 text-cream-50" : "text-cream-400")}>
            {m === "have" ? "Add ingredients" : "Avoid ingredients"}
          </button>
        ))}
      </div>
      <div className="relative">
        <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-cream-400" />
        <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
          onKeyDown={(e) => { if (e.key === "Enter" && results[0]) { add(results[0].id); e.preventDefault(); } }}
          placeholder={mode === "have" ? "Search ingredients (cheddar, miso, mango…)" : "Ingredient to avoid…"}
          className="h-10 w-full rounded-xl border hairline bg-coal-800 pl-9 pr-3 text-sm text-cream-50 placeholder:text-cream-400/60 focus:border-saffron-400/60 focus:outline-none" />
        {open && results.length > 0 && (
          <div className="absolute z-30 mt-1 max-h-72 w-full overflow-auto rounded-xl border hairline bg-coal-800 p-1 shadow-2xl scroll-thin">
            {results.map((r) => (
              <button key={r.id} type="button" onClick={() => add(r.id)}
                className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-coal-700">
                <span>{r.name}</span><span className="text-[11px] text-cream-400">{r.category}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {(value.want.length + value.have.length) > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {[...value.want, ...value.have].map((id) => {
            const want = value.want.includes(id);
            return (
              <span key={id} className={clsx("group inline-flex items-center gap-1 rounded-full border py-1 pl-2 pr-1.5 text-xs",
                want ? "border-saffron-400/60 bg-saffron-400/10 text-saffron-300" : "border-forest-500/50 bg-forest-800/40 text-forest-300")}>
                <button type="button" title={want ? "Must use (click to make optional)" : "Optional (click to require)"} onClick={() => toggleWant(id)}>
                  <Star size={11} fill={want ? "currentColor" : "none"} />
                </button>
                {byId[id]?.name ?? id.replace("ing:", "")}
                <button type="button" onClick={() => remove(id)} className="opacity-60 hover:opacity-100"><X size={12} /></button>
              </span>
            );
          })}
        </div>
      )}
      {value.avoid.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.avoid.map((id) => (
            <span key={id} className="inline-flex items-center gap-1 rounded-full border border-ember-500/50 bg-ember-500/10 py-1 pl-2.5 pr-1.5 text-xs text-ember-300 line-through decoration-ember-400/60">
              {byId[id]?.name ?? id}
              <button type="button" onClick={() => remove(id)}><X size={12} /></button>
            </span>
          ))}
        </div>
      )}
      {sugg.length > 0 && (
        <div>
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] text-cream-400"><Sparkles size={11} className="text-saffron-400" />
            {current.length ? "Graph suggests (multi-hop)" : "Popular starting points"}</div>
          <div className="flex flex-wrap gap-1.5">
            {sugg.filter((s) => !selected.has(s.id)).slice(0, 6).map((s) => (
              <button key={s.id} type="button" title={s.reason} onClick={() => add(s.id, "have")}
                className="inline-flex items-center gap-1 rounded-full border border-dashed border-cream-100/20 px-2.5 py-1 text-xs text-cream-300 hover:border-saffron-400/60 hover:text-cream-50">
                <Plus size={11} />{s.name}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
