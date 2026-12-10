import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { api, IngredientLite } from "../lib/api";

/** Small search box that resolves a name to a graph ingredient. */
export default function IngredientSearch({ onPick, placeholder = "Search ingredients…" }: { onPick: (i: IngredientLite) => void; placeholder?: string }) {
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState<IngredientLite[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) { setOpts([]); return; }
    const t = setTimeout(() => api.search(q).then((r) => setOpts(r.results.slice(0, 7))).catch(() => setOpts([])), 150);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div className="relative">
      <div className="flex items-center gap-2 rounded-md border hairline bg-coal-900/60 px-3 py-2">
        <Search size={14} className="text-cream-400" />
        <input aria-label={placeholder || "Search ingredients"} value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder}
          className="w-full bg-transparent text-[13.5px] text-cream-100 outline-none placeholder:text-cream-500" />
      </div>
      {opts.length > 0 && (
        <div className="absolute z-20 mt-1 w-full overflow-hidden rounded-md border hairline bg-coal-850 shadow-xl">
          {opts.map((o) => (
            <button key={o.id} type="button" onClick={() => { onPick(o); setQ(""); setOpts([]); }}
              className="flex w-full items-center justify-between px-3 py-2 text-left text-[13px] text-cream-200 hover:bg-coal-700">
              <span>{o.name}</span><span className="text-[11px] text-cream-500">{o.category}</span>
            </button>))}
        </div>)}
    </div>
  );
}
