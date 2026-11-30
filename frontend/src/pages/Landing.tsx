import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, FlaskConical, Scale, Sparkles, ShieldCheck, Waypoints, Plug, Network } from "lucide-react";
import { api } from "../lib/api";
import PlateArt from "../components/PlateArt";
import { Button } from "../components/ui";

const HERO_DISHES = [
  { name: "Mango–Miso Mushroom Tart", seed: "hero-a", tag: "Invented · every claim cited", ingredients: [
    { id: "a", name: "Puff pastry", category: "grain", component: "base" }, { id: "b", name: "Mushroom", category: "mushroom", component: "vegetable" },
    { id: "c", name: "Mango", category: "fruit", component: "sauce" }, { id: "d", name: "Miso", category: "fermented", component: "sauce" },
    { id: "e", name: "Curry leaf", category: "herb", component: "garnish" }, { id: "f", name: "Sesame", category: "seed", component: "crunch" }] },
  { name: "Charred Paneer, Tamarind & Pomegranate", seed: "hero-b", tag: "Nut-free · checked in the graph", ingredients: [
    { id: "a", name: "Basmati", category: "grain", component: "base" }, { id: "b", name: "Paneer", category: "dairy", component: "protein" },
    { id: "c", name: "Tamarind", category: "fruit", component: "acid" }, { id: "d", name: "Pomegranate", category: "fruit", component: "acid" },
    { id: "e", name: "Mint", category: "herb", component: "garnish" }] },
  { name: "Smoked Beetroot, Yuzu & Hazelnut", seed: "hero-c", tag: "Unusual pairing · shared compounds", ingredients: [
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
            <p className="eyebrow mb-6 flex items-center gap-2"><span className="h-px w-8 bg-saffron-400" />Grounded food reasoning for AI agents</p>
            <h1 className="font-serif text-[44px] font-light leading-[1.04] tracking-tight text-cream-50 md:text-[62px]">
              Relate gives your AI<br />a palate it <em className="font-normal text-saffron-300">can't hallucinate.</em>
            </h1>
            <p className="mt-7 max-w-xl text-[17px] leading-relaxed text-cream-300">
              FoodForge is a food knowledge graph in a single Relate file that agents query over MCP. It checks recipes against
              allergies and diets, finds substitutes that do the same job, and explains why ingredients work together, citing the
              graph path behind every answer. This web app shows what the agent sees.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Link to="/check"><Button size="lg">Make a recipe safe <ArrowRight size={16} /></Button></Link>
              <a href="#mcp"><Button size="lg" variant="outline"><Plug size={16} /> Connect your agent</Button></a>
              <Link to="/studio"><Button size="lg" variant="ghost"><Sparkles size={16} /> Invent a dish</Button></Link>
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
          A language model guesses at food facts. With allergies, a wrong guess is dangerous.
        </h2>
        <div className="mt-12 grid gap-5 md:grid-cols-2">
          <div className="rounded-2xl border hairline bg-coal-850 p-7">
            <div className="eyebrow mb-4 text-ember-300">Prompting an LLM</div>
            <ul className="space-y-3 text-[15px] text-cream-300">
              <li>— Suggests a substitute that sounds right but does a different job, or carries the same allergen.</li>
              <li>— Forgets that kimchi and fish sauce are not vegetarian, or that soy sauce has wheat.</li>
              <li>— Explanations sound plausible but cite nothing you can check.</li>
              <li>— Knows nothing about your household unless you repeat it every time.</li>
            </ul>
          </div>
          <div className="rounded-2xl border border-forest-500/30 bg-forest-800/30 p-7">
            <div className="eyebrow mb-4 text-forest-300">FoodForge on Relate</div>
            <ul className="space-y-3 text-[15px] text-cream-100">
              <li>— Swaps follow documented REPLACES edges or a shared culinary role, and must pass verified allergen data.</li>
              <li>— Diets and allergies are enforced in the graph before the model writes a word.</li>
              <li>— Every claim cites a path with its evidence tier: documented, recipe dataset, culinary, or yours.</li>
              <li>— Your household's allergies, likes and dislikes live as a Person node in the same local file.</li>
            </ul>
          </div>
        </div>
      </section>

      {/* MCP */}
      <section id="mcp" className="border-t hairline">
        <div className="mx-auto grid max-w-[1300px] gap-10 px-6 py-24 lg:grid-cols-2">
          <div>
            <p className="eyebrow mb-4">The product is the MCP server</p>
            <h2 className="font-serif text-4xl font-light leading-tight text-cream-50">Give Claude, Cursor or any MCP client the graph as tools.</h2>
            <p className="mt-4 text-[15px] leading-relaxed text-cream-300">Hosted at <span className="font-mono">/mcp/</span> on this server, or run locally over stdio against the same
              <span className="font-mono"> .rl</span> file. The agent calls <span className="font-mono">make_safe</span> before it suggests food to someone with an allergy,
              reads the <span className="font-mono">household_profile</span>, and cites the paths it gets back.</p>
            <div className="mt-6 flex flex-wrap gap-1.5 font-mono text-[11.5px]">
              {["make_safe", "analyze_recipe", "similar_ingredients", "path_between", "invent_dishes", "household_profile",
                "update_household_profile", "add_pairing", "rate_dish", "pairings", "explain_combination", "schema", "cypher (read-only)"].map((t) =>
                <span key={t} className="rounded-full border hairline px-2.5 py-1 text-cream-300">{t}</span>)}
            </div>
            {bench?.audited && <div className="mt-8 rounded-2xl border hairline bg-coal-850 p-5">
              <div className="eyebrow text-cream-300">Benchmark · {bench.n_prompts} allergy, diet and time prompts · {bench.model}</div>
              <div className="mt-3 grid grid-cols-2 gap-4 text-[13px]">
                <div><div className="text-cream-400">Plain model</div>
                  <div className="mt-1 text-cream-100">{bench.audited.plain.confirmed} confirmed violations, {bench.audited.plain.ambiguous} ambiguous</div>
                  <div className="text-cream-400">0 / {bench.n_prompts} answers cite evidence</div></div>
                <div><div className="text-forest-300">With FoodForge</div>
                  <div className="mt-1 text-cream-100">{bench.audited.foodforge.confirmed} confirmed violations, {bench.audited.foodforge.ambiguous} ambiguous</div>
                  <div className="text-cream-400">{bench.n_prompts - bench.summary.foodforge.no_dish} / {bench.n_prompts} answers cite graph paths</div></div>
              </div>
              <p className="mt-3 text-[11.5px] leading-relaxed text-cream-400">Every keyword flag was checked by hand. The first run caught a real gap in our own graph (kimchi offered for a shellfish allergy), which is now fixed. A modern model rarely breaks a stated constraint; the difference is that FoodForge's answers can be checked.</p>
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

> I'm allergic to peanuts. Make this satay safe.
  make_safe(recipe_text=..., allergens=["peanut"])
  → Peanut → Pumpkin seeds
    documented swap · same role (nut crunch)
    path: Peanut —CONTAINS_COMPOUND→ Alkylpyrazines
          ←CONTAINS_COMPOUND— Pumpkin seeds`}</pre>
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
              <div className="font-serif text-3xl text-cream-50">Paste a recipe. Get a safe version with the evidence.</div>
              <p className="mt-2 text-cream-300">Try chicken satay with a nut allergy, or make a curry vegan without losing its richness.</p>
            </div>
            <Link to="/check"><Button size="lg">Open recipe check <ArrowRight size={16} /></Button></Link>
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
