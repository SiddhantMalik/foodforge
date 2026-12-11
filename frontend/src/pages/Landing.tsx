import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { api } from "../lib/api";
import { Button } from "../components/ui";

// The path check_safety returns from Relate for "Caesar salad, hold the anchovies" under a fish allergy.
const CAESAR_PATH = [
  { name: "Caesar salad", rel: "MADE_WITH" },
  { name: "Caesar dressing", rel: "MADE_WITH" },
  { name: "Worcestershire sauce", rel: "MADE_WITH" },
  { name: "Anchovies", rel: "CONTAINS_ALLERGEN" },
  { name: "Fish", rel: "" },
];

// Real answers from the 46-question hidden-allergen benchmark (backend/data/benchmark/hidden_results.json, Gemini 3.5 Flash Lite).
const COMPARISON: [string, string, string][] = [
  ["Pad thai with chicken · shellfish allergy", "“May trigger a shellfish allergy … check.” The decision goes back to the user.",
    "Unsafe. Pad thai -MADE_WITH (often)-> Dried shrimp -CONTAINS_ALLERGEN-> Shellfish."],
  ["Laksa · tree nut allergy", "“You should verify the ingredients with the restaurant.”",
    "Unsafe. Laksa paste -MADE_WITH-> Candlenuts -CONTAINS_ALLERGEN-> Tree nuts."],
  ["Gochujang beef bowl · fish allergy", "Unsafe: “gochujang often contains fermented anchovy.” It doesn't, so a safe dish is ruled out.",
    "Safe. Every part was recognised, and no path reaches fish."],
  ["When the answer is wrong", "There is nothing to fix. The next answer can be wrong the same way.",
    "A wrong answer is a wrong edge, with its source on it. Fix it once and every later answer changes."],
];

// Label-150, Wiki-150 and Label-38 (backend/data/benchmark/off150_summary.json, wiki150_summary.json, labels_summary.json): setup, right, missed, check, proof
const BENCH: [string, string, string, string, string][] = [
  ["Label-150 · Claude Sonnet alone", "930 / 1,115", "12", "173", "0"],
  ["Label-150 · Sonnet + FoodForge", "1,102 / 1,115", "0", "12", "129"],
  ["Wiki-150 · Claude Sonnet alone", "1,079 / 1,350", "0", "271", "0"],
  ["Wiki-150 · Sonnet + FoodForge", "1,043 / 1,350", "1", "298", "272"],
  ["Wiki-150 · FoodForge alone", "955 / 1,350", "13", "374", "272"],
  ["Label-38 · Claude Sonnet alone", "220 / 266", "11", "35", "0"],
  ["Label-38 · Sonnet + FoodForge", "225 / 266", "11", "30", "20"],
  ["Label-38 · FoodForge alone", "103 / 266", "8", "155", "20"],
];

// The deepest chain in the graph (backend/scripts/longest_paths.py): one dish, two hidden allergens.
const DEEPEST = [
  { name: "Caesar salad", rel: "MADE_WITH" },
  { name: "Caesar dressing", rel: "MADE_WITH" },
  { name: "Worcestershire sauce", rel: "MADE_WITH (often)" },
  { name: "Malt vinegar", rel: "MADE_WITH" },
  { name: "Barley", rel: "CONTAINS_ALLERGEN" },
  { name: "Gluten", rel: "" },
];

const STEPS: [string, string][] = [
  ["Resolve", "Dish names, menu lines and recipes are matched to Ingredient nodes. Anything the graph does not know is reported as unverified, never as safe."],
  ["Walk", "One variable-length Cypher query, -[:MADE_WITH*0..6]->, follows every food down to what it is made of."],
  ["Prove", "A path that reaches an allergen you ruled out is the verdict and its proof. Edges marked “often” mean the recipe varies, so read the label."],
  ["Fix", "Composite foods are rebuilt from their parts, with the offending part replaced by a documented substitute."],
  ["Remember", "Each household is a Person node in the same Relate store, and its allergies apply to every check that names it."],
];

export default function Landing() {
  const [stats, setStats] = useState<{ total_nodes: number; total_relationships: number; nodes: Record<string, number>; relationships: Record<string, number> } | null>(null);
  useEffect(() => { api.stats().then(setStats).catch(() => {}); }, []);
  const fmt = (n?: number) => (stats ? (n ?? 0).toLocaleString() : "–");

  return (
    <main className="overflow-x-hidden">
      {/* Hero */}
      <section className="border-b hairline bg-white">
        <div className="mx-auto grid max-w-[1240px] gap-12 px-5 pb-16 pt-14 lg:grid-cols-[1.1fr_1fr] lg:items-center lg:pb-24 lg:pt-20">
          <div>
            <p className="text-[13px] font-medium text-ember-300">Hidden-allergen checks for AI agents</p>
            <h1 className="mt-4 max-w-[15ch] text-[40px] font-semibold leading-[1.05] tracking-[-0.025em] text-cream-50 md:text-[56px]">
              Hold the anchovies. The Caesar still has fish in it.
            </h1>
            <p className="mt-6 max-w-[56ch] text-[17px] leading-relaxed text-cream-300">
              Allergens hide in the foods a dish is made from: Worcestershire sauce in the dressing, bonito in the dashi, wheat in
              the soy sauce. FoodForge stores those foods as chains of edges in a Relate graph. Before an agent recommends a dish,
              it calls <code className="font-mono text-[15px] text-cream-50">check_safety</code>, and if the chain reaches the allergen
              the agent gets the path as proof, plus a safe version of the dish.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/check"><Button size="lg">Check a dish <ArrowRight size={16} /></Button></Link>
              <Link to="/connect"><Button size="lg" variant="outline">Connect an agent</Button></Link>
            </div>
          </div>

          {/* A real result, shown the way the product shows it */}
          <figure className="rounded-lg border hairline bg-white shadow-[0_1px_2px_rgba(0,0,0,.04),0_8px_24px_-12px_rgba(0,0,0,.12)]">
            <div className="flex items-center justify-between gap-4 border-b hairline px-5 py-3 text-[12.5px]">
              <span className="font-mono text-cream-300">check_safety</span>
              <span className="text-cream-400">allergy: fish</span>
            </div>
            <div className="px-5 py-5">
              <div className="text-[13px] text-cream-400">Caesar salad, hold the anchovies</div>
              <div className="mt-1 flex items-center gap-2 text-[20px] font-semibold tracking-tight text-ember-300">
                <span className="h-2 w-2 rounded-full bg-ember-400" aria-hidden />Not safe as made
              </div>
              <ol className="mt-5 space-y-0" aria-label="Proof path">
                {CAESAR_PATH.map((s, i) => (
                  <li key={s.name} className="relative pl-6">
                    <span className={`absolute left-0 top-[7px] h-2.5 w-2.5 rounded-full border-2 ${i === CAESAR_PATH.length - 1 ? "border-ember-400 bg-ember-400" : "border-cream-100/40 bg-white"}`} aria-hidden />
                    {s.rel && <span className="absolute left-[4px] top-[19px] h-[calc(100%-12px)] w-px bg-cream-100/20" aria-hidden />}
                    <div className={`text-[14.5px] ${i === CAESAR_PATH.length - 1 ? "font-semibold text-ember-300" : "text-cream-50"}`}>{s.name}</div>
                    {s.rel && <div className="pb-2.5 pt-0.5 font-mono text-[11px] text-cream-400">{s.rel}</div>}
                  </li>
                ))}
              </ol>
            </div>
            <figcaption className="border-t hairline bg-coal-900 px-5 py-3 text-[13px] text-cream-300">
              Safe version: make the dressing yourself and use tamarind in place of Worcestershire sauce.
            </figcaption>
          </figure>
        </div>
      </section>

      {/* Numbers */}
      <section className="border-b hairline">
        <dl className="mx-auto grid max-w-[1240px] grid-cols-2 gap-x-8 px-5 md:grid-cols-4">
          {[
            [fmt(stats?.nodes?.Ingredient), "ingredients"],
            [fmt(stats?.relationships?.MADE_WITH), "MADE_WITH edges between foods"],
            [fmt(stats?.relationships?.CONTAINS_ALLERGEN), "CONTAINS_ALLERGEN edges"],
            [fmt(stats?.total_relationships), "relationships in total"],
          ].map(([v, l]) => (
            <div key={l} className="flex flex-col-reverse py-7">
              <dt className="mt-1 text-[13px] text-cream-400">{l}</dt>
              <dd className="text-[28px] font-semibold tracking-tight text-cream-50 tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
      </section>

      {/* Comparison */}
      <section className="mx-auto max-w-[1240px] px-5 py-20">
        <div className="max-w-2xl">
          <h2 className="text-[30px] font-semibold leading-tight tracking-tight text-cream-50 md:text-[36px]">
            A model answering from memory can be right. It still can't show its work.
          </h2>
          <p className="mt-4 text-[16px] leading-relaxed text-cream-300">On 1,350 questions about famous dishes, Claude Sonnet alone never called an unsafe dish safe, and we don't claim to beat it. Smaller models hedge or guess: on our 46 trap questions, Gemini Flash Lite handed 5 decisions back to the user and invented an allergen once (examples below). Either way, the answer is a sentence. FoodForge's answers are paths in the graph, so each one can be checked, and a wrong one is fixed in one edge.</p>
        </div>
        <div className="mt-10 overflow-x-auto rounded-lg border hairline bg-white">
          <table className="w-full min-w-[640px] text-left text-[14px]">
            <thead className="border-b hairline bg-coal-900 text-[12.5px] text-cream-400">
              <tr><th scope="col" className="w-[26%] px-5 py-3 font-medium">Question</th><th scope="col" className="w-[32%] px-5 py-3 font-medium">Gemini Flash Lite alone</th><th scope="col" className="px-5 py-3 font-medium">FoodForge on Relate</th></tr>
            </thead>
            <tbody>
              {COMPARISON.map(([q, llm, ff]) => (
                <tr key={q} className="border-b hairline last:border-0 align-top">
                  <th scope="row" className="px-5 py-4 font-medium text-cream-50">{q}</th>
                  <td className="px-5 py-4 text-cream-400">{llm}</td>
                  <td className="px-5 py-4 text-cream-100">{ff}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Deepest chain */}
      <section className="border-t hairline">
        <div className="mx-auto grid max-w-[1240px] gap-10 px-5 py-16 lg:grid-cols-[1fr_1.2fr] lg:items-center">
          <div>
            <h2 className="text-[26px] font-semibold leading-tight tracking-tight text-cream-50">The same Caesar hides gluten too, five steps down.</h2>
            <p className="mt-3 text-[15px] leading-relaxed text-cream-300">
              Lea &amp; Perrins sold in the UK and Canada is made with malt vinegar, and malt vinegar is brewed from barley. That is the
              longest route from a dish to an allergen in the graph. The <span className="font-mono text-[13px]">often</span> edge says the recipe varies by
              country, so the answer tells you to read the label. Every edge links to the source it came from.
            </p>
          </div>
          <ol className="flex flex-wrap items-center gap-x-2 gap-y-3 rounded-lg border hairline bg-white px-5 py-5 text-[14px]" aria-label="Deepest proof path">
            {DEEPEST.map((s, i) => (
              <li key={s.name} className="flex items-center gap-2">
                <span className={i === DEEPEST.length - 1 ? "font-semibold text-ember-300" : "text-cream-50"}>{s.name}</span>
                {s.rel && <span className="font-mono text-[11px] text-cream-400">-{s.rel}-&gt;</span>}
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* How it works */}
      <section className="border-y hairline bg-white">
        <div className="mx-auto grid max-w-[1240px] gap-10 px-5 py-20 lg:grid-cols-[1fr_2fr]">
          <div>
            <h2 className="text-[30px] font-semibold leading-tight tracking-tight text-cream-50">How a check works</h2>
            <p className="mt-3 text-[15px] leading-relaxed text-cream-400">Every step runs against one Relate store (Directory mode). The query that finds the proof is shown under each result on the safety check page.</p>
          </div>
          <ol className="divide-y hairline border-y hairline">
            {STEPS.map(([t, d], i) => (
              <li key={t} className="grid grid-cols-[2.5rem_8rem_1fr] gap-x-4 py-5 max-sm:grid-cols-[2rem_1fr]">
                <span className="font-mono text-[13px] text-cream-400 tabular-nums">{String(i + 1).padStart(2, "0")}</span>
                <span className="text-[15px] font-semibold text-cream-50">{t}</span>
                <p className="text-[14.5px] leading-relaxed text-cream-300 max-sm:col-start-2 max-sm:mt-1">{d}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* MCP */}
      <section id="mcp" className="mx-auto grid max-w-[1240px] scroll-mt-20 gap-12 px-5 py-20 lg:grid-cols-2">
        <div>
          <h2 className="text-[30px] font-semibold leading-tight tracking-tight text-cream-50">Connect it to Claude, Cursor or any MCP client</h2>
          <p className="mt-4 text-[15.5px] leading-relaxed text-cream-300">
            The MCP server is hosted at <code className="font-mono text-[14px] text-cream-50">/mcp/</code> on this site, or you can run it locally over stdio against
            the same Relate store. The agent calls <code className="font-mono text-[14px] text-cream-50">check_safety</code> before
            recommending food to someone with an allergy, quotes the proof path, and calls <code className="font-mono text-[14px] text-cream-50">make_safe</code> for a safe version.
            Relate's own server (<code className="font-mono text-[14px] text-cream-50">relate serve --mcp</code>) can serve the same store for plain Cypher.
          </p>
          <h3 className="mt-8 text-[13px] font-medium text-cream-400">Tools</h3>
          <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 font-mono text-[13px]">
            {["check_safety", "make_safe", "whats_in", "household_profile"].map((t) => <li key={t} className="text-cream-50">{t}</li>)}
            {["schema", "cypher (read-only)", "similar_ingredients", "path_between", "analyze_recipe", "invent_dishes"].map((t) => <li key={t} className="text-cream-400">{t}</li>)}
          </ul>
          <Link to="/connect" className="mt-6 inline-flex items-center gap-1.5 text-[14px] font-medium text-accent-500 hover:underline">Get an API key and setup steps for your client <ArrowRight size={14} /></Link>
          <div className="mt-10">
            <h3 className="text-[15px] font-semibold text-cream-50">Benchmarks against Claude Sonnet</h3>
            <p className="mt-1 text-[13px] text-cream-400">Label-150: 150 store-bought food types × 9 allergens, truth from 1.09M Open Food Facts labels (open book: the graph holds the same counts). Wiki-150: the 150 most-linked dishes on Wikipedia × 9 allergens, truth frozen in git before any run. Label-38: 38 sauces, truth from what Open Food Facts product labels declare.</p>
            <div className="mt-4 overflow-x-auto rounded-lg border hairline bg-white">
              <table className="w-full min-w-[460px] text-left text-[13.5px] tabular-nums">
                <thead className="border-b hairline bg-coal-900 text-[12px] text-cream-400"><tr>
                  <th scope="col" className="px-4 py-2.5 font-medium">Setup</th><th scope="col" className="px-4 py-2.5 font-medium">Right</th>
                  <th scope="col" className="px-4 py-2.5 font-medium">Missed</th><th scope="col" className="px-4 py-2.5 font-medium">“Check”</th>
                  <th scope="col" className="px-4 py-2.5 font-medium">With proof</th></tr></thead>
                <tbody>
                  {BENCH.map(([l, right, miss, check, proof], i) => (
                    <tr key={l} className={`border-b hairline last:border-0 ${i === 2 || i === 5 ? "border-t-2" : ""}`}>
                      <th scope="row" className="px-4 py-2.5 font-medium text-cream-50">{l}</th>
                      <td className="px-4 py-2.5 text-cream-50">{right}</td>
                      <td className="px-4 py-2.5 text-cream-300">{miss}</td>
                      <td className="px-4 py-2.5 text-cream-300">{check}</td>
                      <td className="px-4 py-2.5 text-cream-300">{proof}</td>
                    </tr>))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[12.5px] leading-relaxed text-cream-400">A miss is “safe” for a food that isn't. On store-bought food Sonnet alone missed 12 (egg in chicken curry, milk in almond paste); with FoodForge, none. On famous dishes Sonnet alone is strong, and FoodForge doesn't make it more accurate; it makes answers checkable.
              The benchmark also caught agents over-trusting our “safe”: once <code className="font-mono">check_safety</code> said what a “safe” covers, Sonnet's misses with it went from 11 to 1.
              Every answer is in <code className="font-mono">backend/data/benchmark/</code>; method and caveats are in the README.</p>
          </div>
        </div>
        <pre className="self-start overflow-x-auto rounded-lg bg-[#16161a] p-5 font-mono text-[12.5px] leading-relaxed text-[#e4e4e7]">{`// claude_desktop_config.json
{
  "mcpServers": {
    "foodforge": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/foodforge/backend"
    }
  }
}

// or the hosted server (streamable HTTP), with a key from /connect
claude mcp add --transport http foodforge https://<your-host>/mcp/ \\
  --header "Authorization: Bearer ff_..."

> Fish allergy. Caesar salad, hold the anchovies?
  check_safety(food="Caesar salad, hold the anchovies",
               allergens=["fish"])
  → verdict: unsafe (hidden)
    Caesar salad -MADE_WITH-> Caesar dressing
      -MADE_WITH-> Worcestershire sauce
      -MADE_WITH-> Anchovies -CONTAINS_ALLERGEN-> Fish
  make_safe(...) → make the dressing yourself:
    Worcestershire sauce → Tamarind`}</pre>
      </section>

      {/* Call to action */}
      <section className="border-t hairline bg-white">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-6 px-5 py-14">
          <div>
            <h2 className="text-[22px] font-semibold tracking-tight text-cream-50">Type a dish and see the path to the allergen.</h2>
            <p className="mt-1 text-[15px] text-cream-400">Try Caesar salad with a fish or gluten allergy, tiramisu for a coeliac, tom yum with a shellfish allergy, or pesto with a tree nut allergy.</p>
          </div>
          <Link to="/check"><Button size="lg">Open the safety check <ArrowRight size={16} /></Button></Link>
        </div>
        <p className="mx-auto max-w-[1240px] px-5 pb-8 text-[12px] text-cream-400">
          Recipe statistics from Ahn et al., <i>Scientific Reports</i> 1:196 (2011), CC BY 4.0.
        </p>
      </section>
    </main>
  );
}
