import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import PlateArt from "../components/PlateArt";
import { Button, Spinner } from "../components/ui";

type Creation = Awaited<ReturnType<typeof api.creations>>["creations"][number];

export default function Saved() {
  const [items, setItems] = useState<Creation[] | null>(null);
  const load = () => api.creations().then((r) => setItems(r.creations)).catch(() => setItems([]));
  useEffect(() => { load(); }, []);
  const remove = async (id: string) => {
    if (!confirm("Remove this creation from the graph?")) return;
    await api.deleteCreation(id); load();
  };

  return (
    <main className="mx-auto max-w-[1240px] px-5 pb-24 pt-10">
      <p className="eyebrow">Saved creations</p>
      <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Your inventions</h1>
      <p className="mt-2 max-w-xl text-[14px] text-cream-400">Saved dishes are written back into Relate as <span className="font-mono text-cream-300">Creation</span> nodes linked to their ingredients (USED_IN_DISH) and to the dish they were remixed from, so they persist across restarts.</p>
      {!items ? <div className="mt-16 flex justify-center"><Spinner className="h-7 w-7 text-saffron-400" /></div> : items.length === 0 ? (
        <div className="mt-16 rounded-lg border border-dashed border-cream-100/15 p-12 text-center">
          <p className="font-semibold tracking-tight text-[20px] text-cream-200">Nothing saved yet.</p>
          <Link to="/studio"><Button className="mt-5">Invent something</Button></Link>
        </div>
      ) : (
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((c) => (
            <article key={c.id} className="flex flex-col rounded-lg border hairline bg-coal-850 p-5">
              <div className="flex justify-center"><PlateArt seed={c.id} ingredients={c.plate} size={170} /></div>
              <h3 className="mt-3 font-semibold tracking-tight text-[20px] leading-tight text-cream-50">{c.name}</h3>
              <div className="mt-1 text-[12px] text-cream-400">{c.cuisine} · saved {new Date(c.saved_at * 1000).toLocaleDateString()}</div>
              <div className="mt-3 flex flex-wrap gap-1.5">{c.ingredients.map((n) => <span key={n} className="rounded-full bg-coal-700 px-2 py-0.5 text-[11px] text-cream-300">{n}</span>)}</div>
              <div className="mt-3 font-mono text-[11px] text-cream-400">novelty {Math.round(c.novelty * 100)} · compatibility {Math.round(c.compatibility * 100)}</div>
              <div className="mt-auto flex items-center justify-between pt-5">
                <button type="button" onClick={() => remove(c.id)} className="flex items-center gap-1 text-[12px] text-cream-400 hover:text-ember-300"><Trash2 size={13} />Remove</button>
                <Link to={`/dish/${c.id}`} className="flex items-center gap-1 text-[13px] text-saffron-300 hover:text-saffron-200">Open <ArrowUpRight size={14} /></Link>
              </div>
            </article>
          ))}
        </div>
      )}
    </main>
  );
}
