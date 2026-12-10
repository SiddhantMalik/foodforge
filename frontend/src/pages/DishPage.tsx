import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Bookmark, Check, ThumbsDown, ThumbsUp, ChefHat, Clock, Copy, Flame, GitBranch, Minus, Network, Plus, Printer, ShoppingBasket, Shuffle, Zap } from "lucide-react";
import { api, Dish, GEdge, GNode, Meta, RemixResponse } from "../lib/api";
import PlateArt from "../components/PlateArt";
import DishGraph from "../components/DishGraph";
import { edgeKey } from "../components/GraphCanvas";
import { NOVELTY_TONE } from "../components/DishCard";
import { Badge, Button, Card, ScoreBar, ScoreRing, Spinner } from "../components/ui";
import { SUBSCORE_LABEL } from "../lib/theme";

const COMPONENT_LABEL: Record<string, string> = {
  base: "Base", protein: "Protein", vegetable: "Vegetable", sauce: "Sauce", fat: "Fat", acid: "Acid", aromatic: "Aromatics",
  crunch: "Crunch", garnish: "Garnish", dessert: "Dessert",
};
const REMIX_GROUPS: [string, string[]][] = [
  ["Direction", ["more_experimental", "more_traditional"]],
  ["Tradition", ["more_indian", "more_japanese", "more_mexican", "more_mediterranean"]],
  ["Flavor & texture", ["more_spicy", "more_acidic", "more_crunchy", "more_creamy"]],
  ["Practical", ["vegan", "higher_protein", "fewer_ingredients", "faster"]],
];

export default function DishPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const [dish, setDish] = useState<Dish | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [activePath, setActivePath] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [remix, setRemix] = useState<RemixResponse | null>(null);
  const [saved, setSaved] = useState(false);
  const [servings, setServings] = useState(2);
  const [copied, setCopied] = useState<string | null>(null);
  const factor = servings / 2;
  const copy = (label: string, text: string) => {
    navigator.clipboard?.writeText(text).then(() => { setCopied(label); setTimeout(() => setCopied(null), 1500); }).catch(() => {});
  };
  const graphRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setDish(null); setRemix(null); setSaved(false); setActivePath(null);
    api.dish(id!).then(setDish).catch((e) => setErr(e.message));
    api.creations().then((r) => setSaved(r.creations.some((c) => c.id === id))).catch(() => {});
  }, [id]);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);

  const doRemix = async (modifier: string, cuisine?: string) => {
    if (!dish) return;
    setBusy(modifier); setErr(null);
    try {
      const r = await api.remix(dish.id, modifier, cuisine);
      setRemix(r);
      setTimeout(() => document.getElementById("remix")?.scrollIntoView({ behavior: "smooth" }), 50);
    } catch (e: any) { setErr(e.message); } finally { setBusy(null); }
  };
  const save = async () => { if (dish) { await api.save(dish.id); setSaved(true); } };
  const [rated, setRated] = useState<{ rating: number; pairs_updated: number } | null>(null);
  const rate = async (r: 1 | -1) => { if (dish) setRated(await api.rate(dish.id, r)); };
  const showPath = (pid: string) => { setActivePath(pid); graphRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }); };

  // merged graph for remix diff: union of original + remixed, with edge tones
  const diffGraph = useMemo(() => {
    if (!remix || !dish) return null;
    const tone: Record<string, "added" | "removed"> = {};
    remix.diff.edges_added.forEach((e) => (tone[edgeKey(e)] = "added"));
    remix.diff.edges_removed.forEach((e) => (tone[edgeKey(e)] = "removed"));
    const nodes = new Map<string, GNode>();
    [...dish.graph.nodes.filter((n) => n.kind !== "Component" && n.kind !== "Creation"),
     ...remix.dish.graph.nodes.filter((n) => n.kind !== "Component" && n.kind !== "Creation")].forEach((n) => nodes.set(n.id, n));
    const center: GNode = { id: "creation:remix", name: remix.dish.name, kind: "Creation" };
    const pathEdges: GEdge[] = [...dish.paths, ...remix.dish.paths].flatMap((p) => p.edges);
    const ingIds = new Set(remix.dish.ingredients.map((i) => i.id));
    const links: GEdge[] = [...nodes.values()].filter((n) => n.kind === "Ingredient" && n.component).map((n) => ({
      source: "creation:remix", target: n.id, type: ingIds.has(n.id) ? "USES" : "DROPPED", evidence: "generated",
    }));
    links.forEach((e) => { if (e.type === "DROPPED") tone[edgeKey(e)] = "removed"; else if (!dish.ingredients.some((i) => i.id === e.target)) tone[edgeKey(e)] = "added"; });
    return { graph: { nodes: [center, ...nodes.values()], edges: [...pathEdges, ...links], dish_node: "creation:remix" }, tone,
      paths: remix.dish.paths };
  }, [remix, dish]);

  if (err && !dish) return <div className="mx-auto max-w-3xl p-10 text-center text-cream-300">{err}<div className="mt-4"><Link to="/studio" className="text-saffron-300">Back to studio</Link></div></div>;
  if (!dish) return <div className="flex h-[70vh] items-center justify-center"><Spinner className="h-8 w-8 text-saffron-400" /></div>;

  const grouped = Object.entries(dish.ingredients.reduce<Record<string, typeof dish.ingredients>>((m, i) => ((m[i.component] ||= []).push(i), m), {}));
  const flavors = Object.entries(dish.compatibility.flavor_vector).slice(0, 9);
  const maxF = Math.max(...flavors.map(([, v]) => v), 0.01);

  return (
    <main className="mx-auto max-w-[1400px] px-5 pb-24">
      <button type="button" onClick={() => nav(-1)} className="mt-6 flex items-center gap-1.5 text-[13px] text-cream-400 hover:text-cream-100"><ArrowLeft size={14} />Back</button>

      {/* HERO */}
      <section className="mt-4 grid items-center gap-10 lg:grid-cols-[440px_1fr]">
        <div className="flex justify-center"><PlateArt seed={dish.id} ingredients={dish.ingredients} size={420} /></div>
        <div className="animate-rise">
          <div className="flex flex-wrap gap-2">
            <Badge tone={NOVELTY_TONE[dish.novelty.label]}>{dish.novelty.label}</Badge>
            <Badge>{dish.cuisine_inspiration || dish.cuisine_names.join(" · ")}</Badge>
            <Badge>Creativity · {dish.creativity_name}</Badge>
            {dish.remix && <Badge tone="saffron"><GitBranch size={11} />Remix: {dish.remix.label}</Badge>}
          </div>
          <h1 className="mt-4 text-[34px] font-semibold leading-[1.1] tracking-tight text-cream-50 md:text-[44px]">{dish.name}</h1>
          <p className="mt-4 max-w-2xl text-[16px] leading-relaxed text-cream-300">{dish.description}</p>
          <div className="mt-5 flex gap-5 text-[13px] text-cream-300">
            <span className="flex items-center gap-1.5"><Clock size={14} />{dish.minutes} min</span>
            <span className="flex items-center gap-1.5"><ChefHat size={14} />{dish.difficulty}</span>
            <span className="flex items-center gap-1.5"><Network size={14} />{dish.paths.length} graph paths</span>
          </div>
          <div className="mt-7 flex gap-6">
            <ScoreRing value={dish.scores.novelty} label="Novelty" color="#cf4a2c" size={74} />
            <ScoreRing value={dish.scores.flavor_coherence} label="Flavor coherence" color="#c98a1a" size={74} />
            <ScoreRing value={dish.scores.graph_support} label="Graph support" color="#2e8a5a" size={74} />
            <ScoreRing value={dish.scores.compatibility} label="Compatibility" color="#111110" size={74} />
          </div>
          <div className="mt-8 flex flex-wrap gap-2">
            <Button onClick={() => doRemix("more_experimental")} disabled={!!busy}>{busy === "more_experimental" ? <Spinner /> : <Zap size={14} />}Increase novelty</Button>
            <Button variant="outline" onClick={() => doRemix("simpler")} disabled={!!busy}>{busy === "simpler" ? <Spinner /> : <Minus size={14} />}Make it simpler</Button>
            <select disabled={!!busy} value="" onChange={(e) => e.target.value && doRemix("change_cuisine", e.target.value)}
              className="h-10 rounded-full border border-cream-100/15 bg-coal-850 px-4 text-sm text-cream-100">
              <option value="">{busy === "change_cuisine" ? "Re-traversing…" : "Change cuisine…"}</option>
              {meta?.cuisines.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <div className="flex items-center gap-1 rounded-full border hairline p-1" title="Your rating is written into the graph and shapes future inventions">
              <button type="button" aria-label="I like this" onClick={() => rate(1)}
                className={`grid h-8 w-8 place-items-center rounded-full ${rated?.rating === 1 ? "bg-forest-400/30 text-forest-300" : "text-cream-300 hover:bg-coal-700"}`}><ThumbsUp size={14} /></button>
              <button type="button" aria-label="Not for me" onClick={() => rate(-1)}
                className={`grid h-8 w-8 place-items-center rounded-full ${rated?.rating === -1 ? "bg-ember-400/30 text-ember-300" : "text-cream-300 hover:bg-coal-700"}`}><ThumbsDown size={14} /></button>
            </div>
            {rated && <span className="text-[11.5px] text-cream-400">Remembered: {rated.pairs_updated} ingredient pairs updated in the graph</span>}
            <Button variant={saved ? "secondary" : "outline"} onClick={save}>{saved ? <Check size={14} /> : <Bookmark size={14} />}{saved ? "Saved to graph" : "Save dish"}</Button>
            <Button variant="ghost" onClick={() => graphRef.current?.scrollIntoView({ behavior: "smooth" })}><Network size={14} />Explore its graph</Button>
          </div>
        </div>
      </section>

      {err && <div className="mt-6 rounded-md border border-ember-500/40 bg-ember-500/10 p-3 text-sm text-ember-300">{err}</div>}

      {/* NOVELTY */}
      <Card className="mt-10 grid gap-6 p-6 md:grid-cols-[1fr_340px]">
        <div>
          <div className="eyebrow mb-2">Why it's {dish.novelty.label.toLowerCase()}</div>
          <p className="font-semibold tracking-tight text-[21px] leading-snug text-cream-100">{dish.novelty.explanation}</p>
          <p className="mt-3 text-[11.5px] text-cream-400">{dish.novelty.caveat}</p>
        </div>
        <div className="space-y-2.5">
          {Object.entries(dish.novelty.signals).map(([k, v]) => <ScoreBar key={k} label={k.replace(/_/g, " ")} value={v} color="#cf4a2c" />)}
        </div>
      </Card>

      {/* RECIPE + ANALYSIS */}
      <section className="mt-8 grid gap-6 lg:grid-cols-[1.25fr_1fr]">
        <div className="print-area rounded-lg border hairline bg-white p-6 md:p-10">
          <h1 className="print-only mb-4 font-semibold tracking-tight text-[28px] text-cream-50">{dish.name}</h1>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-[12.5px] font-medium text-cream-400">Recipe · {dish.generator}</div>
            <div className="no-print flex items-center gap-2">
              <button type="button" onClick={() => copy("recipe", recipeText(dish, servings))} title="Copy recipe as text"
                className="flex items-center gap-1 rounded-full border border-cream-100/15 px-2.5 py-1 text-[11.5px] text-cream-200 hover:bg-coal-800">
                {copied === "recipe" ? <Check size={12} /> : <Copy size={12} />}Copy</button>
              <button type="button" onClick={() => window.print()} title="Print or save as PDF"
                className="flex items-center gap-1 rounded-full border border-cream-100/15 px-2.5 py-1 text-[11.5px] text-cream-200 hover:bg-coal-800">
                <Printer size={12} />Print</button>
            </div>
          </div>
          <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
            <h2 className="font-semibold tracking-tight text-[24px] text-cream-50">Ingredients</h2>
            <div className="flex items-center gap-2 text-[13px] text-cream-200">
              <span>Serves</span>
              <button type="button" aria-label="Fewer servings" onClick={() => setServings(Math.max(1, servings - 1))}
                className="no-print grid h-7 w-7 place-items-center rounded-full border border-cream-100/15 hover:bg-coal-800"><Minus size={13} /></button>
              <span className="w-5 text-center font-mono text-[15px] text-cream-50">{servings}</span>
              <button type="button" aria-label="More servings" onClick={() => setServings(Math.min(12, servings + 1))}
                className="no-print grid h-7 w-7 place-items-center rounded-full border border-cream-100/15 hover:bg-coal-800"><Plus size={13} /></button>
            </div>
          </div>
          <div className="mt-5 grid gap-x-8 gap-y-5 sm:grid-cols-2">
            {grouped.map(([comp, items]) => (
              <div key={comp}>
                <div className="mb-1.5 text-[12px] font-semibold text-forest-300">{COMPONENT_LABEL[comp] || comp}</div>
                {items.map((i) => (
                  <div key={i.id} className="flex items-baseline justify-between gap-3 border-b border-cream-100/10 py-1.5 text-[14px]">
                    <span className="text-cream-50">{i.name}{i.anchor && <span className="ml-1.5 text-[11px] text-saffron-600">★</span>}
                      <span className="block text-[11.5px] text-cream-400">{i.technique_name}{i.prep ? ` · ${i.prep}` : ""}</span></span>
                    <span className="shrink-0 font-mono text-[12px] text-cream-300">{scaleQty(i.quantity, factor)}</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
          {dish.pantry && dish.pantry.length > 0 && <p className="mt-3 text-[12px] text-cream-400">Pantry: {dish.pantry.map((p: any) => `${p.name} (${p.quantity})`).join(", ")}</p>}
          {dish.shopping_list && (
            <div className="mt-6 rounded-lg border border-cream-100/10 bg-coal-900 p-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-[12px] font-semibold text-forest-300"><ShoppingBasket size={13} />Shopping list</div>
                {dish.shopping_list.length > 0 && (
                  <button type="button" onClick={() => copy("list", shoppingText(dish, factor))}
                    className="no-print flex items-center gap-1 text-[11.5px] text-cream-300 hover:text-cream-50">
                    {copied === "list" ? <Check size={12} /> : <Copy size={12} />}Copy list</button>)}
              </div>
              {dish.shopping_list.length === 0
                ? <p className="mt-2 text-[13.5px] text-cream-200">Nothing to buy: this uses only what you have{dish.staples?.length ? ` plus staples (${dish.staples.map(short).join(", ")})` : ""}.</p>
                : <ul className="mt-2 space-y-1 text-[13.5px] text-cream-100">
                    {dish.shopping_list.map((x) => {
                      const ing = dish.ingredients.find((i) => i.id === x.id);
                      const sub = dish.substitutions.find((s) => s.for_id === x.id);
                      return <li key={x.id} className="flex justify-between gap-3"><span>{short(x.name)}
                        {x.swap_from_your_kitchen
                          ? <span className="text-[11.5px] text-forest-300"> · or use your {short(x.swap_from_your_kitchen.name).toLowerCase()} ({Math.round(x.swap_from_your_kitchen.similarity * 100)}% similar{x.swap_from_your_kitchen.shared_traits.length ? `: ${x.swap_from_your_kitchen.shared_traits.slice(0, 2).join(", ").toLowerCase()}` : ""})</span>
                          : sub && <span className="text-[11.5px] text-cream-400"> · or use {short(sub.use)}</span>}</span>
                        <span className="font-mono text-[12px] text-cream-400">{ing ? scaleQty(ing.quantity, factor) : ""}</span></li>;
                    })}
                    {!!dish.staples?.length && <li className="pt-1 text-[11.5px] text-cream-400">Assumed in your kitchen: {dish.staples.map(short).join(", ")}</li>}
                  </ul>}
            </div>)}
          <h2 className="mt-10 font-semibold tracking-tight text-[24px] text-cream-50">Method</h2>
          <ol className="mt-4 space-y-4">
            {dish.instructions.map((s, i) => (
              <li key={i} className="grid grid-cols-[32px_1fr] gap-3 text-[15px] leading-relaxed text-cream-100">
                <span className="font-semibold tracking-tight text-[20px] leading-none text-saffron-600">{i + 1}</span><span>{s}</span>
              </li>
            ))}
          </ol>
          <h2 className="mt-10 font-semibold tracking-tight text-[24px] text-cream-50">Plating</h2>
          <p className="mt-3 text-[15px] italic leading-relaxed text-cream-200">{dish.plating}</p>
        </div>

        <div className="space-y-6">
          <Card className="p-6">
            <div className="eyebrow mb-1">Why it works</div>
            <p className="mb-4 text-[11.5px] text-cream-400">Every claim cites graph paths retrieved from Relate. Click one to trace it.</p>
            <div className="space-y-3">
              {dish.why_it_works.map((w, i) => (
                <div key={i} className="text-[14px] leading-relaxed text-cream-200">
                  {w.text}{" "}
                  {w.path_ids.map((p) => (
                    <button key={p} type="button" onClick={() => showPath(p)}
                      className="ml-0.5 rounded bg-saffron-400/15 px-1.5 py-0.5 font-mono text-[11px] text-saffron-300 hover:bg-saffron-400/30">{p}</button>
                  ))}
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-6">
            <div className="mb-4 flex items-baseline justify-between"><div className="eyebrow">Compatibility breakdown</div>
              <span className="text-[11px] text-cream-400">FoodForge heuristic</span></div>
            <div className="space-y-3">
              {Object.entries(dish.compatibility.subscores).map(([k, v]) => (
                <ScoreBar key={k} label={`${SUBSCORE_LABEL[k] ?? k} · w ${Math.round((dish.compatibility.weights[k] ?? 0) * 100)}%`} value={v} color="#2e8a5a" />
              ))}
            </div>
          </Card>

          <Card className="p-6">
            <div className="eyebrow mb-3">Flavor profile</div>
            <div className="space-y-1.5">
              {flavors.map(([k, v]) => (
                <div key={k} className="grid grid-cols-[86px_1fr] items-center gap-2 text-[12px]">
                  <span className="text-cream-300">{k.replace("_", " ")}</span>
                  <div className="h-2 rounded-full bg-coal-700"><div className="h-full rounded-full bg-saffron-400/80" style={{ width: `${(v / maxF) * 100}%` }} /></div>
                </div>
              ))}
            </div>
            {dish.compatibility.flavor_rules_hit.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-1.5">
                {dish.compatibility.flavor_rules_hit.slice(0, 5).map((r, i) => (
                  <span key={i} className="rounded-full border hairline px-2 py-0.5 text-[11px] text-cream-300">{r.a} <span className="text-saffron-300">{r.type.toLowerCase()}</span> {r.b}</span>
                ))}
              </div>
            )}
            <div className="eyebrow mb-2 mt-6">Texture profile</div>
            <div className="flex flex-wrap gap-1.5">{dish.compatibility.textures.map((t) => <span key={t} className="rounded-full bg-coal-700 px-2 py-0.5 text-[11px] text-cream-200">{t}</span>)}</div>
            {dish.compatibility.texture_contrasts.length > 0 && <p className="mt-2 text-[12px] text-cream-400">Contrasts: {dish.compatibility.texture_contrasts.map((c) => c.join(" × ")).join(" · ")}</p>}
          </Card>

          <Card className="p-6">
            <div className="eyebrow mb-3">Dietary & allergens</div>
            <div className="flex flex-wrap gap-1.5">{dish.dietary.suitable_for.map((d) => <Badge key={d} tone="green">{d.replace("_", "-")}</Badge>)}</div>
            <p className="mt-3 text-[13px] text-cream-300">Contains: {dish.dietary.allergens.length ? dish.dietary.allergens.join(", ").replace(/_/g, " ") : "none of the tracked allergens"}</p>
            {dish.substitutions.length > 0 && (<>
              <div className="eyebrow mb-2 mt-6">Substitutions (graph REPLACES edges)</div>
              <div className="space-y-1.5">{dish.substitutions.slice(0, 6).map((s, i) => (
                <div key={i} className="text-[13px] text-cream-300"><span className="text-cream-100">{s.use}</span> for {s.for}
                  {s.diet !== "-" && <span className="ml-1 text-[11px] text-forest-300">({s.diet.replace("_", "-")})</span>}
                  <span className="block text-[11.5px] text-cream-400">{s.notes}</span></div>))}</div>
            </>)}
          </Card>
        </div>
      </section>

      {/* GRAPH */}
      <section ref={graphRef} className="mt-14 scroll-mt-20">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="eyebrow">The reasoning behind the dish</p>
            <h2 className="text-[28px] font-semibold tracking-tight text-cream-50 md:text-[32px]">Its graph</h2>
          </div>
          <p className="max-w-md text-[12.5px] text-cream-400">A focused subgraph: only the relationships that justified this invention. Nodes marked “yours” came from your request.</p>
        </div>
        <DishGraph graph={dish.graph} paths={dish.paths} activePath={activePath} onActivePath={setActivePath} />
      </section>

      {/* REMIX */}
      <section className="mt-14">
        <p className="eyebrow">Remix</p>
        <h2 className="text-[28px] font-semibold tracking-tight text-cream-50 md:text-[32px]">Push it somewhere new</h2>
        <p className="mt-2 max-w-2xl text-[13.5px] text-cream-400">Remixing re-runs graph traversal with modified constraints. It doesn't rewrite text: diets swap through REPLACES edges, "more acidic" retrieves sour ingredients connected to the dish, cuisine shifts re-weight USED_IN_CUISINE.</p>
        <div className="mt-6 grid gap-4 md:grid-cols-4">
          {REMIX_GROUPS.map(([g, mods]) => (
            <div key={g}>
              <div className="mb-2 text-[11px] text-cream-400">{g}</div>
              <div className="flex flex-wrap gap-1.5">
                {mods.map((m) => (
                  <Button key={m} size="sm" variant="outline" disabled={!!busy} onClick={() => doRemix(m)}>
                    {busy === m ? <Spinner /> : m.includes("spicy") ? <Flame size={12} /> : <Shuffle size={12} />}{meta?.remixes[m] ?? m}
                  </Button>
                ))}
              </div>
            </div>
          ))}
        </div>

        {remix && diffGraph && (
          <div id="remix" className="mt-10 scroll-mt-20 space-y-5">
            <Card className="flex flex-wrap items-center justify-between gap-6 p-6">
              <div className="flex items-center gap-6">
                <PlateArt seed={remix.dish.id} ingredients={remix.dish.ingredients} size={120} />
                <div>
                  <Badge tone="saffron">{remix.dish.remix?.label}</Badge>
                  <div className="mt-2 font-semibold tracking-tight text-[24px] text-cream-50">{remix.dish.name}</div>
                  <div className="mt-2 flex flex-wrap gap-1.5 text-[12px]">
                    {remix.diff.ingredients_added.map((x) => <span key={x} className="rounded-full bg-forest-700/60 px-2 py-0.5 text-forest-300">+ {x}</span>)}
                    {remix.diff.ingredients_removed.map((x) => <span key={x} className="rounded-full bg-ember-500/15 px-2 py-0.5 text-ember-300 line-through">{x}</span>)}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-6">
                <div className="space-y-1 font-mono text-[12px]">
                  {Object.entries(remix.diff.score_delta).map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-6"><span className="text-cream-400">{k.replace("_", " ")}</span>
                      <span className={v >= 0 ? "text-forest-300" : "text-ember-300"}>{v >= 0 ? "+" : ""}{Math.round(v * 100)}</span></div>
                  ))}
                </div>
                <Link to={`/dish/${remix.dish.id}`}><Button>Open remix</Button></Link>
              </div>
            </Card>
            <div className="flex items-center gap-5 text-[12px] text-cream-400">
              <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 bg-forest-300" />{remix.diff.edges_added.length} new relationships</span>
              <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 border-t-2 border-dashed border-ember-400" />{remix.diff.edges_removed.length} dropped</span>
              <span>{remix.diff.edges_kept.length} kept</span>
            </div>
            <DishGraph graph={diffGraph.graph} paths={diffGraph.paths} activePath={null} onActivePath={() => {}} edgeTone={diffGraph.tone} height={560} />
          </div>
        )}
      </section>
    </main>
  );
}


const short = (name: string) => name.replace(/\s*\(.*?\)/g, "").split(" / ")[0];

/** Scale the numbers in a quantity like "160 g", "1–2 tbsp" or "2 cloves / 1 small" for a new serving count. */
export function scaleQty(q: string, factor: number): string {
  if (!q || factor === 1) return q;
  let hit = false;
  const out = q.replace(/\d+(?:\.\d+)?/g, (m) => {
    hit = true;
    const v = parseFloat(m) * factor;
    return v >= 10 ? String(Math.round(v)) : String(Math.round(v * 4) / 4).replace(/\.25$/, "¼").replace(/\.5$/, "½").replace(/\.75$/, "¾").replace(/^0(?=[¼½¾])/, "");
  });
  return hit ? out : `${q} ×${factor % 1 ? factor.toFixed(1) : factor}`;
}

function shoppingText(dish: Dish, factor: number): string {
  return (dish.shopping_list || []).map((x) => {
    const ing = dish.ingredients.find((i) => i.id === x.id);
    return `- ${short(x.name)}${ing ? ` (${scaleQty(ing.quantity, factor)})` : ""}`;
  }).join("\n");
}

function recipeText(dish: Dish, servings: number): string {
  const f = servings / 2;
  return [
    dish.name, dish.description, `Serves ${servings} · about ${dish.minutes} min · ${dish.difficulty}`, "",
    "INGREDIENTS", ...dish.ingredients.map((i) => `- ${scaleQty(i.quantity, f)} ${short(i.name)}`), "",
    "METHOD", ...dish.instructions.map((s, i) => `${i + 1}. ${s.replace(/\*\*/g, "")}`), "",
    "PLATING", dish.plating, "",
    "WHY IT WORKS", ...dish.why_it_works.map((w) => `- ${w.text} [${w.path_ids.join(", ")}]`), "",
    `Invented by FoodForge from a Relate food graph · ${window.location.href}`,
  ].join("\n");
}
