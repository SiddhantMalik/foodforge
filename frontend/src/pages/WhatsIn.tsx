import { useState } from "react";
import { Search } from "lucide-react";
import { api, MadeOf } from "../lib/api";
import { Button, Card, Chip, Label, Spinner } from "../components/ui";

const EXAMPLES = ["Caesar salad", "ponzu", "kimchi", "pad thai", "hummus", "laksa paste", "teriyaki sauce", "mole poblano"];

/** What a food is made of, all the way down the MADE_WITH chains, and every allergen they reach. */
export default function WhatsIn() {
  const [q, setQ] = useState("Caesar salad");
  const [res, setRes] = useState<MadeOf | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (food = q) => { setBusy(true); try { setRes(await api.madeOf(food)); } finally { setBusy(false); } };
  return (
    <main className="mx-auto max-w-[1100px] px-5 pb-24 pt-10">
      <p className="eyebrow">What's in it</p>
      <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Everything a food is made of</h1>
      <p className="mt-2 max-w-2xl text-[14px] text-cream-400">Composite foods are chains of MADE_WITH edges in the graph. Follow them down and you find
        the allergens a label on the dish would hide.</p>
      <div data-tour="whats-in-search" className="mt-6 flex max-w-lg gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && run()}
          aria-label="Food to look inside" className="min-w-0 flex-1 rounded-md border hairline bg-white px-3 py-2 text-[14px] text-cream-100 outline-none sm:max-w-80" />
        <Button className="shrink-0" onClick={() => run()} disabled={busy}>{busy ? <Spinner className="h-4 w-4" /> : <Search size={16} />}Look inside</Button>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">{EXAMPLES.map((e) => <Chip key={e} onClick={() => { setQ(e); run(e); }}>{e}</Chip>)}</div>
      {res && !res.found && <p className="mt-6 text-saffron-300">"{q}" isn't in the graph. Treat it as unverified.</p>}
      {res?.found && <div className="mt-8 grid gap-6 md:grid-cols-2">
        <Card className="p-5">
          <Label hint={res.composite ? `${res.made_with.length} chains` : "a base food"}>{res.food} is made with</Label>
          <ul className="mt-3 space-y-1.5 font-mono text-[12px]">
            {res.made_with.map((m) => (
              <li key={m.chain.join(">")} style={{ paddingLeft: `${(m.chain.length - 2) * 18}px` }} title={m.note}
                className={m.certainty === "often" ? "text-saffron-300" : "text-cream-200"}>
                └ {m.chain[m.chain.length - 1]}{m.certainty === "often" && <span className="text-[11px]"> (often)</span>}
              </li>))}
            {!res.made_with.length && <li className="text-cream-400">Nothing: it's a base food.</li>}
          </ul>
          {res.source_url && <p className="mt-4 text-[12px] text-cream-400">Recipe source: <a href={res.source_url} target="_blank" rel="noreferrer" className="underline hover:text-cream-200">{decodeURIComponent(res.source_url.replace("https://en.wikipedia.org/wiki/", "Wikipedia: ").replace(/_/g, " "))}</a></p>}
        </Card>
        <Card className="p-5">
          <Label>Allergens it reaches</Label>
          {Object.keys(res.allergens).length === 0 && <p className="mt-3 text-[13px] text-forest-300">None of the US top 9 or mustard.</p>}
          <div className="mt-3 space-y-3">{Object.entries(res.allergens).map(([a, paths]) => (
            <div key={a}><div className="text-[13px] text-ember-200">{a.replace("_", " ")}</div>
              {paths.map((p) => <div key={p} className="mt-1 rounded-lg bg-coal-900/70 px-2.5 py-1.5 font-mono text-[11px] text-cream-300">{p}</div>)}</div>))}
          </div>
          <div className="mt-4 text-[12px] text-cream-400">Diets: {res.diets.join(", ") || "none"}</div>
        </Card>
      </div>}
    </main>
  );
}
