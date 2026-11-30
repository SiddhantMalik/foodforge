import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Network, FlaskConical, Scale, Sparkles, ShieldCheck, Waypoints } from "lucide-react";
import { api } from "../lib/api";
import PlateArt from "../components/PlateArt";
import { Button } from "../components/ui";

const HERO_DISHES = [
  { name: "Mango–Miso Mushroom Tart", seed: "hero-a", tag: "Experimental", ingredients: [
    { id: "a", name: "Puff pastry", category: "grain", component: "base" }, { id: "b", name: "Mushroom", category: "mushroom", component: "vegetable" },
    { id: "c", name: "Mango", category: "fruit", component: "sauce" }, { id: "d", name: "Miso", category: "fermented", component: "sauce" },
    { id: "e", name: "Curry leaf", category: "herb", component: "garnish" }, { id: "f", name: "Sesame", category: "seed", component: "crunch" }] },
  { name: "Charred Paneer, Tamarind & Pomegranate", seed: "hero-b", tag: "Unexpected", ingredients: [
    { id: "a", name: "Basmati", category: "grain", component: "base" }, { id: "b", name: "Paneer", category: "dairy", component: "protein" },
    { id: "c", name: "Tamarind", category: "fruit", component: "acid" }, { id: "d", name: "Pomegranate", category: "fruit", component: "acid" },
    { id: "e", name: "Mint", category: "herb", component: "garnish" }] },
  { name: "Smoked Beetroot, Yuzu & Hazelnut", seed: "hero-c", tag: "Avant-garde", ingredients: [
    { id: "a", name: "Beetroot", category: "vegetable", component: "vegetable" }, { id: "b", name: "Yogurt", category: "dairy", component: "sauce" },
    { id: "c", name: "Yuzu", category: "fruit", component: "acid" }, { id: "d", name: "Hazelnut", category: "nut", component: "crunch" },
    { id: "e", name: "Dill", category: "herb", component: "garnish" }] },
];

// The exact multi-hop chain FoodForge retrieves from Relate for mango + mushroom + miso.
const CHAIN = [
  { n: "Mango", k: "#8fbf9f" }, { e: "HAS_FLAVOR" }, { n: "Sour", k: "#e6b84f" }, { e: "BALANCES" }, { n: "Umami", k: "#e6b84f" },
  { e: "HAS_FLAVOR ←" }, { n: "Mushroom", k: "#8fbf9f" }, { e: "CONTAINS" }, { n: "Glutamate", k: "#7cc9c2" }, { e: "← CONTAINS" }, { n: "Miso", k: "#8fbf9f" },
];

export default function Landing() {
  const [stats, setStats] = useState<{ total_nodes: number; total_relationships: number; nodes: Record<string, number> } | null>(null);
  useEffect(() => { api.stats().then(setStats).catch(() => {}); }, []);
  const fmt = (n?: number) => (n ?? 0).toLocaleString();

  return (
    <main className="overflow-x-hidden">
      {/* HERO */}
      <section className="grain relative">
        <div className="pointer-events-none absolute -left-40 top-20 h-[520px] w-[520px] rounded-full bg-forest-700/25 blur-[120px]" />
        <div className="pointer-events-none absolute right-0 top-0 h-[420px] w-[420px] rounded-full bg-saffron-500/10 blur-[120px]" />
        <div className="relative mx-auto grid max-w-[1300px] items-center gap-10 px-6 pb-20 pt-16 lg:grid-cols-[1.05fr_1fr] lg:pt-24">
          <div className="animate-rise">
            <p className="eyebrow mb-6 flex items-center gap-2"><span className="h-px w-8 bg-saffron-400" />Where ingredients become inventions</p>
            <h1 className="font-serif text-[46px] font-light leading-[1.02] tracking-tight text-cream-50 md:text-[68px]">
              Your ingredients.<br />Our knowledge graph.<br /><em className="font-normal text-saffron-300">Infinite possibilities.</em>
            </h1>
            <p className="mt-7 max-w-xl text-[17px] leading-relaxed text-cream-300">
              FoodForge discovers the hidden relationships between ingredients, flavors, textures, and techniques to invent
              dishes that shouldn't exist — but work.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Link to="/studio"><Button size="lg">Start inventing <ArrowRight size={16} /></Button></Link>
              <Link to="/explore"><Button size="lg" variant="outline"><Network size={16} /> Explore the food graph</Button></Link>
            </div>
            <div className="mt-12 flex flex-wrap items-center gap-x-1 gap-y-2 font-mono text-[11px]">
              {CHAIN.map((c, i) => c.n
                ? <span key={i} className="rounded-full border px-2.5 py-1" style={{ borderColor: `${c.k}55`, color: c.k, animationDelay: `${i * 90}ms` }}>{c.n}</span>
                : <span key={i} className="px-1 text-cream-400/70">—{c.e}→</span>)}
            </div>
            <p className="mt-2 text-[12px] text-cream-400/80">A real path retrieved from Relate, and the reason mango, miso and mushroom can share a plate.</p>
          </div>

          <div className="relative h-[600px] animate-rise [animation-delay:150ms]">
            {HERO_DISHES.map((d, i) => (
              <figure key={d.seed} className="absolute transition-transform duration-700 hover:-translate-y-2"
                style={{ left: ["0%", "52%", "26%"][i], top: ["0%", "4%", "57%"][i], zIndex: 3 - i }}>
                <PlateArt seed={d.seed} ingredients={d.ingredients} size={[260, 240, 210][i]} />
                <figcaption className="mt-1 ml-6">
                  <span className="eyebrow text-[9.5px] text-saffron-300">{d.tag}</span>
                  <div className="font-serif text-[17px] text-cream-100">{d.name}</div>
                </figcaption>
              </figure>
            ))}
          </div>
        </div>
      </section>

      {/* STATS */}
      <section className="border-y hairline bg-coal-950">
        <div className="mx-auto grid max-w-[1300px] grid-cols-2 gap-px px-6 md:grid-cols-5">
          {[
            [fmt(stats?.nodes?.Ingredient), "ingredients"], [fmt((stats?.nodes?.Compound ?? 0) + (stats?.nodes?.Molecule ?? 0)), "flavor compounds & molecules"],
            [fmt(stats?.total_relationships), "typed relationships"], ["57,691", "recipes analysed (Ahn et al.)"],
            [fmt(stats?.nodes?.Technique), "techniques"],
          ].map(([v, l]) => (
            <div key={l} className="py-8">
              <div className="font-serif text-4xl text-cream-50">{stats ? v : "—"}</div>
              <div className="mt-1 text-[12px] text-cream-400">{l}</div>
            </div>
          ))}
        </div>
      </section>

      {/* WHY GRAPH */}
      <section className="mx-auto max-w-[1300px] px-6 py-24">
        <p className="eyebrow mb-4">Why a graph, not just a prompt</p>
        <h2 className="max-w-3xl font-serif text-4xl font-light leading-tight text-cream-50 md:text-5xl">
          An LLM alone can be creative or it can be reliable. The graph lets FoodForge be both.
        </h2>
        <div className="mt-12 grid gap-5 md:grid-cols-2">
          <div className="rounded-2xl border hairline bg-coal-850 p-7">
            <div className="eyebrow mb-4 text-ember-300">Prompting an LLM</div>
            <ul className="space-y-3 text-[15px] text-cream-300">
              <li>— Recombines familiar recipes it has seen most often.</li>
              <li>— "Creative" means random. No way to tell bold from broken.</li>
              <li>— Explanations sound plausible but cite nothing.</li>
              <li>— Can't prove it respected your allergies or equipment.</li>
            </ul>
          </div>
          <div className="rounded-2xl border border-forest-500/30 bg-forest-800/30 p-7">
            <div className="eyebrow mb-4 text-forest-300">FoodForge on Relate</div>
            <ul className="space-y-3 text-[15px] text-cream-100">
              <li>— Finds partners through multi-hop paths: flavor balance, shared compounds, umami synergy, texture contrast.</li>
              <li>— Novelty is measured: pair rarity across 57,691 recipes, path length, distance from classic dishes.</li>
              <li>— Every "why it works" claim cites a concrete path, with evidence tier and provenance.</li>
              <li>— Constraints are enforced in the graph before the LLM writes a word.</li>
            </ul>
          </div>
        </div>
      </section>

      {/* PIPELINE */}
      <section className="border-t hairline bg-coal-950/60">
        <div className="mx-auto max-w-[1300px] px-6 py-24">
          <p className="eyebrow mb-4">How the engine thinks</p>
          <div className="mt-8 grid gap-4 md:grid-cols-5">
            {[
              [Waypoints, "Retrieve", "12 Cypher path patterns explore the neighborhoods of your ingredients in Relate."],
              [FlaskConical, "Discover", "Indirect partners via flavor balance, documented compounds and dataset co-occurrence."],
              [Scale, "Score", "Six weighted heuristic sub-scores, plus a separate novelty engine."],
              [ShieldCheck, "Reject", "Diet, allergen, conflict and plausibility gates, with reasons you can read."],
              [Sparkles, "Write & explain", "The LLM writes only from graph context and must cite path IDs."],
            ].map(([Icon, t, d]: any, i) => (
              <div key={t} className="relative rounded-2xl border hairline bg-coal-850 p-6">
                <span className="font-mono text-[11px] text-cream-400">0{i + 1}</span>
                <Icon className="mt-3 text-saffron-400" size={22} />
                <div className="mt-4 font-serif text-xl text-cream-50">{t}</div>
                <p className="mt-2 text-[13.5px] leading-relaxed text-cream-400">{d}</p>
              </div>
            ))}
          </div>
          <div className="mt-14 flex flex-wrap items-center justify-between gap-6 rounded-3xl border border-saffron-500/25 bg-gradient-to-r from-saffron-500/10 to-transparent p-8">
            <div>
              <div className="font-serif text-3xl text-cream-50">Bring four ingredients. Leave with an invention.</div>
              <p className="mt-2 text-cream-300">Try “mango, mushrooms, paneer and rice. Something unusual, vegetarian, Indian-inspired.”</p>
            </div>
            <Link to="/studio"><Button size="lg">Open the studio <ArrowRight size={16} /></Button></Link>
          </div>
        </div>
      </section>
      <footer className="border-t hairline py-10 text-center text-[12px] text-cream-400">
        FoodForge · built on Relate (embedded graph database by Neo4j) · scores are FoodForge heuristics, not validated science ·
        recipe statistics from Ahn et al., <i>Sci. Rep.</i> 1:196 (2011), CC BY 4.0
      </footer>
    </main>
  );
}
