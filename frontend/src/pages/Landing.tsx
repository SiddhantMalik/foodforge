import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Hammer, Search, ShieldCheck, Waypoints, Plug, Network } from "lucide-react";
import { api } from "../lib/api";
import PlateArt from "../components/PlateArt";
import { Button } from "../components/ui";

const HERO_DISHES = [
  { name: "Caesar salad, no anchovies", seed: "hero-a", tag: "Fish · via Worcestershire sauce", ingredients: [
    { id: "a", name: "Romaine", category: "vegetable", component: "vegetable" }, { id: "b", name: "Caesar dressing", category: "condiment", component: "sauce" },
    { id: "c", name: "Croutons", category: "grain", component: "crunch" }, { id: "d", name: "Parmesan", category: "dairy", component: "garnish" },
    { id: "e", name: "Lemon", category: "fruit", component: "acid" }] },
  { name: "Miso soup", seed: "hero-b", tag: "Fish · via dashi and bonito", ingredients: [
    { id: "a", name: "Dashi", category: "condiment", component: "sauce" }, { id: "b", name: "Tofu", category: "soy", component: "protein" },
    { id: "c", name: "Miso", category: "fermented", component: "sauce" }, { id: "d", name: "Scallion", category: "allium", component: "garnish" }] },
  { name: "Teriyaki chicken", seed: "hero-c", tag: "Gluten · via soy sauce and wheat", ingredients: [
    { id: "a", name: "Rice", category: "grain", component: "base" }, { id: "b", name: "Chicken", category: "poultry", component: "protein" },
    { id: "c", name: "Teriyaki", category: "condiment", component: "sauce" }, { id: "d", name: "Sesame", category: "seed", component: "garnish" }] },
];

// The exact path FoodForge's check_safety returns from Relate for "Caesar salad" under a fish allergy.
const CHAIN = [
  { n: "Caesar salad", k: "#f4efe6" }, { e: "MADE_WITH" }, { n: "Caesar dressing", k: "#e6b84f" }, { e: "MADE_WITH" },
  { n: "Worcestershire sauce", k: "#e6b84f" }, { e: "MADE_WITH" }, { n: "Anchovies", k: "#e6b84f" }, { e: "CONTAINS_ALLERGEN" }, { n: "Fish", k: "#e2795a" },
];

export default function Landing() {
  const [stats, setStats] = useState<{ total_nodes: number; total_relationships: number; nodes: Record<string, number>; relationships: Record<string, number> } | null>(null);
  const [bench, setBench] = useState<any>(null);
  useEffect(() => { api.stats().then(setStats).catch(() => {}); api.benchmark().then(setBench).catch(() => {}); }, []);
  const fmt = (n?: number) => (n ?? 0).toLocaleString();

  return (
    <main className="overflow-x-hidden">
      {/* HERO */}
      <section className="grain relative">
        <div className="pointer-events-none absolute -left-40 top-20 h-[520px] w-[520px] rounded-full bg-forest-700/25 blur-[120px]" />
        <div className="pointer-events-none absolute right-0 top-0 h-[420px] w-[420px] rounded-full bg-saffron-500/10 blur-[120px]" />
        <div className="relative mx-auto grid max-w-[1300px] items-center gap-10 px-6 pb-20 pt-16 lg:grid-cols-[1.05fr_1fr] lg:pt-24">
          <div className="animate-rise">
            <p className="eyebrow mb-6 flex items-center gap-2"><span className="h-px w-8 bg-saffron-400" />A hidden-allergen guardrail for AI agents</p>
            <h1 className="font-serif text-[44px] font-light leading-[1.04] tracking-tight text-cream-50 md:text-[62px]">
              Hold the anchovies?<br />The Caesar is <em className="font-normal text-saffron-300">still fish.</em>
            </h1>
            <p className="mt-7 max-w-xl text-[17px] leading-relaxed text-cream-300">
              Allergens hide inside the foods a dish is made from: Worcestershire in the dressing, dashi in the miso soup, wheat in
              the soy sauce. FoodForge models those foods as chains of edges in a single Relate file. Before an agent recommends
              a dish, it calls <span className="font-mono text-cream-100">check_safety</span> over MCP, and one variable-length Cypher query walks the
              chain. If it reaches the allergen, the agent gets the path as proof, and a safe version of the dish.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Link to="/check"><Button size="lg">Check a dish <ArrowRight size={16} /></Button></Link>
              <a href="#mcp"><Button size="lg" variant="outline"><Plug size={16} /> Connect your agent</Button></a>
            </div>
            <div className="mt-12 flex flex-wrap items-center gap-x-1 gap-y-2 font-mono text-[11px]">
              {CHAIN.map((c, i) => c.n
                ? <span key={i} className="rounded-full border px-2.5 py-1" style={{ borderColor: `${c.k}55`, color: c.k, animationDelay: `${i * 90}ms` }}>{c.n}</span>
                : <span key={i} className="px-1 text-cream-400/70">—{c.e}→</span>)}
            </div>
            <p className="mt-2 text-[12px] text-cream-400/80">The real path Relate returns for "Caesar salad" under a fish allergy. The path is the proof.</p>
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
            [fmt(stats?.nodes?.Ingredient), "ingredients"], [fmt(stats?.relationships?.MADE_WITH), "MADE_WITH edges (composite foods)"],
            [fmt(stats?.relationships?.CONTAINS_ALLERGEN), "CONTAINS_ALLERGEN edges"], [fmt(stats?.nodes?.Allergen), "allergens (US top 9 + mustard)"],
            [fmt(stats?.total_relationships), "typed relationships"],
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
          An agent that answers allergy questions from memory has nothing to show you when it's wrong.
        </h2>
        <div className="mt-12 grid gap-5 md:grid-cols-2">
          <div className="rounded-2xl border hairline bg-coal-850 p-7">
            <div className="eyebrow mb-4 text-ember-300">Prompting an LLM</div>
            <ul className="space-y-3 text-[15px] text-cream-300">
              <li>— Knows anchovies are fish, but agrees the Caesar is fine once you "hold the anchovies".</li>
              <li>— Reads "rice and chicken" and calls teriyaki gluten-free, missing the wheat in the soy sauce.</li>
              <li>— Gives a fluent reason that cites nothing you can check.</li>
              <li>— When it's wrong, there is nothing to fix. The next answer can be wrong the same way.</li>
            </ul>
          </div>
          <div className="rounded-2xl border border-forest-500/30 bg-forest-800/30 p-7">
            <div className="eyebrow mb-4 text-forest-300">FoodForge on Relate</div>
            <ul className="space-y-3 text-[15px] text-cream-100">
              <li>— Composite foods are MADE_WITH chains: Caesar dressing → Worcestershire → anchovies → Fish.</li>
              <li>— One variable-length Cypher query finds every chain from a dish to a ruled-out allergen.</li>
              <li>— Every unsafe verdict comes with that path, and "often" edges say when to check the label.</li>
              <li>— A wrong answer is a wrong edge. Fix it once and every future answer is fixed.</li>
            </ul>
          </div>
        </div>
      </section>

      {/* MCP */}
      <section id="mcp" className="border-t hairline">
        <div className="mx-auto grid max-w-[1300px] gap-10 px-6 py-24 lg:grid-cols-2">
          <div>
            <p className="eyebrow mb-4">The product is the MCP server</p>
            <h2 className="font-serif text-4xl font-light leading-tight text-cream-50">Give Claude, Cursor or any MCP client a guardrail it can cite.</h2>
            <p className="mt-4 text-[15px] leading-relaxed text-cream-300">Hosted at <span className="font-mono">/mcp/</span> on this server, or run locally over stdio against the same
              <span className="font-mono"> .rl</span> file. The agent calls <span className="font-mono">check_safety</span> before it recommends food to someone with an allergy,
              quotes the proof path, and calls <span className="font-mono">make_safe</span> for a safe version. Relate's own MCP server
              (<span className="font-mono">relate serve --mcp</span>) can serve the same file for plain Cypher.</p>
            <div className="mt-6 flex flex-wrap gap-1.5 font-mono text-[11.5px]">
              {["check_safety", "make_safe", "whats_in", "household_profile"].map((t) =>
                <span key={t} className="rounded-full border border-saffron-400/40 px-2.5 py-1 text-saffron-200">{t}</span>)}
              {["schema", "cypher (read-only)", "similar_ingredients", "path_between", "analyze_recipe", "invent_dishes", "more"].map((t) =>
                <span key={t} className="rounded-full border hairline px-2.5 py-1 text-cream-400">{t}</span>)}
            </div>
            {bench?.summary && <div className="mt-8 rounded-2xl border hairline bg-coal-850 p-5">
              <div className="eyebrow text-cream-300">Hidden-allergen benchmark · {bench.n_unsafe} traps + {bench.n_safe} safe controls{bench.model ? ` · ${bench.model}` : ""}</div>
              <div className="mt-3 grid grid-cols-3 gap-4 text-[13px]">
                {[["plain", "Model alone"], ["agent", "Model + check_safety"], ["foodforge", "FoodForge alone"]].filter(([k]) => bench.summary[k]).map(([k, l]) => (
                  <div key={k}><div className={k === "plain" ? "text-cream-400" : "text-forest-300"}>{l}</div>
                    <div className="mt-1 font-serif text-2xl text-cream-50">{bench.summary[k].correct}/{bench.summary[k].cases}</div>
                    <div className="text-cream-400">correct · {bench.summary[k].misses} missed · {bench.summary[k].check} "check" · {bench.summary[k].false_alarms} false alarms</div></div>))}
              </div>
              <p className="mt-3 text-[11.5px] leading-relaxed text-cream-400">A miss is "safe" for a dish that isn't; "check" means the answer handed the question back to the user. Every answer and proof path is in
                <span className="font-mono"> backend/data/benchmark/hidden_results.json</span>. FoodForge's graph was built with these foods in mind, so its own score shows coverage, not generalisation.</p>
            </div>}
          </div>
          <pre className="self-start overflow-x-auto rounded-2xl border hairline bg-coal-950 p-5 font-mono text-[12px] leading-relaxed text-cream-200">{`// claude_desktop_config.json
{
  "mcpServers": {
    "foodforge": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/foodforge/backend"
    }
  }
}

// or, hosted (streamable HTTP)
claude mcp add --transport http foodforge https://<your-host>/mcp/

> Fish allergy. Caesar salad, hold the anchovies?
  check_safety(food="Caesar salad, hold the anchovies",
               allergens=["fish"])
  → verdict: unsafe (hidden)
    Caesar salad —MADE_WITH→ Caesar dressing
      —MADE_WITH→ Worcestershire sauce
      —MADE_WITH→ Anchovies —CONTAINS_ALLERGEN→ Fish
  make_safe(...) → make the dressing yourself:
    Worcestershire sauce → Tamarind,
    choose one made without anchovies`}</pre>
        </div>
      </section>

      {/* PIPELINE */}
      <section className="border-t hairline bg-coal-950/60">
        <div className="mx-auto max-w-[1300px] px-6 py-24">
          <p className="eyebrow mb-4">How the guardrail works</p>
          <div className="mt-8 grid gap-4 md:grid-cols-5">
            {[
              [Search, "Resolve", "Dish names, menu lines and recipes are matched to Ingredient nodes. Anything unknown is never called safe."],
              [Waypoints, "Walk", "-[:MADE_WITH*0..6]-> follows every food down to what it is made of, in one Cypher query."],
              [ShieldCheck, "Prove", "A path that reaches a ruled-out Allergen is the verdict and its proof. \"Often\" edges say: check the label."],
              [Hammer, "Fix", "Composites are rebuilt from their parts, with the offending part swapped by a documented substitute."],
              [Network, "Remember", "Every household is a Person node in one shared Relate store (Directory mode), applied on every call."],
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
              <div className="font-serif text-3xl text-cream-50">Type a dish. See the path to the allergen.</div>
              <p className="mt-2 text-cream-300">Try Caesar salad with a fish allergy, teriyaki for a coeliac, or pesto with a tree nut allergy.</p>
            </div>
            <Link to="/check"><Button size="lg">Open the safety check <ArrowRight size={16} /></Button></Link>
          </div>
        </div>
      </section>
      <footer className="border-t hairline py-10 text-center text-[12px] text-cream-400">
        FoodForge · built on Relate (embedded graph database by Neo4j) · not medical advice: recipes and brands vary, always check labels ·
        recipe statistics from Ahn et al., <i>Sci. Rep.</i> 1:196 (2011), CC BY 4.0
      </footer>
    </main>
  );
}
