import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api, getHousehold, setHousehold, Meta, Profile as P, UserEdge, IngredientLite } from "../lib/api";
import { Card, Chip, Label } from "../components/ui";
import IngredientSearch from "../components/IngredientSearch";

function Items({ items, onRemove }: { items: { id: string; name: string; source?: string }[]; onRemove: (id: string) => void }) {
  if (!items.length) return <p className="mt-2 text-[12.5px] text-cream-500">None yet.</p>;
  return <div className="mt-2 flex flex-wrap gap-1.5">{items.map((i) => (
    <span key={i.id} className="flex items-center gap-1 rounded-full bg-coal-700 px-2.5 py-0.5 text-[12px] text-cream-200">
      {i.name}{i.source === "ratings" && <span className="text-[11px] text-cream-500">from ratings</span>}
      <button type="button" aria-label={`Remove ${i.name}`} onClick={() => onRemove(i.id)} className="text-cream-400 hover:text-ember-300"><X size={12} /></button>
    </span>))}</div>;
}

export default function Profile() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [p, setP] = useState<P | null>(null);
  const [edges, setEdges] = useState<UserEdge[]>([]);
  const [a, setA] = useState<IngredientLite | null>(null);
  const [b, setB] = useState<IngredientLite | null>(null);
  const [rel, setRel] = useState("pairs");
  const [hh, setHh] = useState(getHousehold());
  const [all, setAll] = useState<{ household: string; allergens: string[] }[]>([]);
  const [persistent, setPersistent] = useState(true);
  const load = () => { api.profile().then(setP).catch(() => {}); api.households().then((r) => setAll(r.households)).catch(() => {}); };
  const switchTo = (h: string) => { setHousehold(h); setHh(getHousehold()); load(); };
  useEffect(() => {
    api.meta().then(setMeta).catch(() => {});
    api.health().then((h) => setPersistent(h.persistent !== false)).catch(() => {});
    load();
    api.userPairings().then((r) => setEdges(r.edges)).catch(() => {});
  }, []);
  const upd = (body: any) => api.updateProfile(body).then(setP);
  const toggle = (xs: string[], x: string) => (xs.includes(x) ? xs.filter((y) => y !== x) : [...xs, x]);
  const remove = (id: string) => upd({ remove: [id] });

  return (
    <main className="mx-auto max-w-[1100px] px-5 pb-24 pt-10">
      <p className="eyebrow">Household</p>
      <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Households in the shared store</h1>
      <p className="mt-2 max-w-2xl text-[14px] text-cream-400">Every household is a <span className="font-mono text-cream-300">Person</span> node with
        <span className="font-mono text-cream-300"> LIKES</span>, <span className="font-mono text-cream-300">DISLIKES</span> and
        <span className="font-mono text-cream-300"> HAS_IN_PANTRY</span> edges, in the same Relate store (Directory mode) as the food graph. Agents pick one with
        the <span className="font-mono text-cream-300">household</span> argument. Allergies and diets become hard constraints on every safety check.</p>
      {!persistent && <p className="mt-3 max-w-2xl rounded-md border border-saffron-400/30 px-3 py-2 text-[12.5px] text-saffron-300">This is the hosted demo: households, pairings and ratings are kept while the server instance is warm and reset after it restarts. Run it locally or in Docker for a store that persists.</p>}
      <div data-tour="households" className="mt-6 flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[12px] text-cream-400">Active household:</span>
        {all.map((h) => <Chip key={h.household} active={h.household === hh} onClick={() => switchTo(h.household)}>{h.household}{h.allergens.length ? ` · ${h.allergens.join(", ").replace(/_/g, " ")}` : ""}</Chip>)}
        <input aria-label="New household id" placeholder="new household id" onKeyDown={(e) => { if (e.key === "Enter") { const v = (e.target as HTMLInputElement).value; if (v) { switchTo(v); api.updateProfile({}).then(load); } } }}
          className="ml-2 w-44 rounded-full border hairline bg-white px-3 py-1 text-[12px] text-cream-100 outline-none" />
      </div>
      {p && <div className="mt-8 grid gap-5 md:grid-cols-2">
        <Card className="p-5"><Label>Allergies</Label>
          <div className="mt-2 flex flex-wrap gap-1.5">{meta?.allergens.map((x) => <Chip key={x} active={p.allergens.includes(x)} onClick={() => upd({ allergens: toggle(p.allergens, x) })}>{x.replace("_", " ")}</Chip>)}</div>
          <div className="mt-5"><Label>Diets</Label></div>
          <div className="mt-2 flex flex-wrap gap-1.5">{meta?.diets.map((d) => <Chip key={d.id} active={p.diets.includes(d.id)} onClick={() => upd({ diets: toggle(p.diets, d.id) })}>{d.name}</Chip>)}</div>
        </Card>
        <Card className="p-5"><Label>Dislikes (never used)</Label>
          <div className="mt-2"><IngredientSearch placeholder="Add a dislike, e.g. cilantro" onPick={(i) => upd({ add_dislikes: [i.id] })} /></div>
          <Items items={p.dislikes} onRemove={remove} />
          <div className="mt-5"><Label>Likes (preferred)</Label></div>
          <div className="mt-2"><IngredientSearch placeholder="Add a like" onPick={(i) => upd({ add_likes: [i.id] })} /></div>
          <Items items={p.likes} onRemove={remove} />
        </Card>
        <Card className="p-5"><Label>Pantry</Label>
          <div className="mt-2"><IngredientSearch placeholder="What do you keep at home?" onPick={(i) => upd({ add_pantry: [i.id] })} /></div>
          <Items items={p.pantry} onRemove={remove} />
        </Card>
        <Card className="p-5"><Label hint="change the graph, change the answer">Teach the graph a pairing</Label>
          <p className="mt-1 text-[12.5px] text-cream-400">Adds a <span className="font-mono">PAIRS_WITH</span> or <span className="font-mono">CONFLICTS_WITH</span> edge (evidence: you). The next invention uses it.</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <div>{a ? <Chip active onClick={() => setA(null)}>{a.name} ×</Chip> : <IngredientSearch placeholder="First ingredient" onPick={setA} />}</div>
            <div>{b ? <Chip active onClick={() => setB(null)}>{b.name} ×</Chip> : <IngredientSearch placeholder="Second ingredient" onPick={setB} />}</div>
          </div>
          <div className="mt-3 flex items-center gap-2">
            <Chip active={rel === "pairs"} onClick={() => setRel("pairs")}>go together</Chip>
            <Chip active={rel === "clashes"} onClick={() => setRel("clashes")}>clash</Chip>
            <button type="button" disabled={!a || !b} onClick={() => a && b && api.addPairing(a.id, b.id, rel).then((r) => { setEdges(r.edges); setA(null); setB(null); })}
              className="ml-auto rounded-md bg-cream-50 px-4 py-1.5 text-[13px] font-medium text-white hover:bg-cream-200 disabled:opacity-40">Add edge</button>
          </div>
          <div className="mt-3 space-y-1">{edges.map((e) => (
            <div key={e.a + e.b} className="flex items-center justify-between rounded-lg bg-coal-900/60 px-3 py-1.5 font-mono text-[11.5px] text-cream-300">
              <span>{e.a_name} —{e.relation}→ {e.b_name}</span>
              <button type="button" aria-label={`Remove ${e.a_name} and ${e.b_name} edge`} onClick={() => api.removePairing(e.a, e.b).then((r) => setEdges(r.edges))} className="text-cream-400 hover:text-ember-300"><X size={12} /></button>
            </div>))}</div>
        </Card>
      </div>}
    </main>
  );
}
