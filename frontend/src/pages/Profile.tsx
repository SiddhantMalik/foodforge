import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api, Meta, Profile as P, UserEdge, IngredientLite } from "../lib/api";
import { Card, Chip, Label } from "../components/ui";
import IngredientSearch from "../components/IngredientSearch";

function Items({ items, onRemove }: { items: { id: string; name: string; source?: string }[]; onRemove: (id: string) => void }) {
  if (!items.length) return <p className="mt-2 text-[12.5px] text-cream-500">None yet.</p>;
  return <div className="mt-2 flex flex-wrap gap-1.5">{items.map((i) => (
    <span key={i.id} className="flex items-center gap-1 rounded-full bg-coal-700 px-2.5 py-0.5 text-[12px] text-cream-200">
      {i.name}{i.source === "ratings" && <span className="text-[10px] text-cream-500">from ratings</span>}
      <button type="button" onClick={() => onRemove(i.id)} className="text-cream-400 hover:text-ember-300"><X size={12} /></button>
    </span>))}</div>;
}

export default function Profile() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [p, setP] = useState<P | null>(null);
  const [edges, setEdges] = useState<UserEdge[]>([]);
  const [a, setA] = useState<IngredientLite | null>(null);
  const [b, setB] = useState<IngredientLite | null>(null);
  const [rel, setRel] = useState("pairs");
  useEffect(() => {
    api.meta().then(setMeta).catch(() => {});
    api.profile().then(setP).catch(() => {});
    api.userPairings().then((r) => setEdges(r.edges)).catch(() => {});
  }, []);
  const upd = (body: any) => api.updateProfile(body).then(setP);
  const toggle = (xs: string[], x: string) => (xs.includes(x) ? xs.filter((y) => y !== x) : [...xs, x]);
  const remove = (id: string) => upd({ remove: [id] });

  return (
    <main className="mx-auto max-w-[1100px] px-5 pb-24 pt-10">
      <p className="eyebrow">Taste profile</p>
      <h1 className="font-serif text-5xl font-light text-cream-50">Your household's taste graph</h1>
      <p className="mt-2 max-w-2xl text-[14px] text-cream-400">Stored as a <span className="font-mono text-cream-300">Person</span> node with
        <span className="font-mono text-cream-300"> LIKES</span>, <span className="font-mono text-cream-300">DISLIKES</span> and
        <span className="font-mono text-cream-300"> HAS_IN_PANTRY</span> edges in the same local Relate file as the food graph. Nothing leaves your machine.
        Allergies and diets become hard constraints, dislikes are never used, and likes are preferred. Thumbs up or down on dishes add likes and dislikes over time.</p>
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
              className="ml-auto rounded-full bg-saffron-400 px-4 py-1.5 text-[13px] text-coal-900 disabled:opacity-40">Add edge</button>
          </div>
          <div className="mt-3 space-y-1">{edges.map((e) => (
            <div key={e.a + e.b} className="flex items-center justify-between rounded-lg bg-coal-900/60 px-3 py-1.5 font-mono text-[11.5px] text-cream-300">
              <span>{e.a_name} —{e.relation}→ {e.b_name}</span>
              <button type="button" onClick={() => api.removePairing(e.a, e.b).then((r) => setEdges(r.edges))} className="text-cream-400 hover:text-ember-300"><X size={12} /></button>
            </div>))}</div>
        </Card>
      </div>}
    </main>
  );
}
