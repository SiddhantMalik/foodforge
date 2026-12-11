import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck, ShieldQuestion, Search } from "lucide-react";
import { api, AdaptResult, Meta } from "../lib/api";
import { Button, Card, Chip, Label, Spinner } from "../components/ui";
import SafeSwaps from "../components/SafeSwaps";
import ProofChain from "../components/ProofChain";

const EXAMPLES: { text: string; allergens: string[]; diets: string[]; label: string }[] = [
  { label: "Caesar salad, hold the anchovies · fish allergy", text: "Caesar salad, hold the anchovies", allergens: ["fish"], diets: [] },
  { label: "Miso soup · fish allergy", text: "miso soup", allergens: ["fish"], diets: [] },
  { label: "Teriyaki chicken · coeliac", text: "teriyaki sauce, chicken, rice", allergens: ["gluten"], diets: [] },
  { label: "Pesto pasta · tree nut allergy", text: "pesto, spaghetti", allergens: ["tree_nut"], diets: [] },
  { label: "Thai red curry · shellfish allergy", text: "Thai red curry paste, chicken, coconut milk", allergens: ["shellfish"], diets: [] },
  { label: "Vegetable pad thai · vegetarian", text: "pad thai, tofu", allergens: [], diets: ["vegetarian"] },
];

export default function Guardrail() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [text, setText] = useState(EXAMPLES[0].text);
  const [allergens, setAllergens] = useState<string[]>(EXAMPLES[0].allergens);
  const [diets, setDiets] = useState<string[]>([]);
  const [useProfile, setUseProfile] = useState(false);
  const [res, setRes] = useState<AdaptResult | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);
  const toggle = (xs: string[], x: string) => (xs.includes(x) ? xs.filter((y) => y !== x) : [...xs, x]);
  const run = async (t = text, a = allergens, d = diets) => {
    setBusy(true); setErr("");
    try { setRes(await api.adapt({ text: t, allergens: a, diets: d, use_profile: useProfile })); }
    catch (e: any) { setErr(e.message); setRes(null); } finally { setBusy(false); }
  };
  const pick = (e: typeof EXAMPLES[number]) => { setText(e.text); setAllergens(e.allergens); setDiets(e.diets); run(e.text, e.allergens, e.diets); };
  // A path from label counts ("on 30 of 190 labels") is "may contain" unless at least half the labels declare it,
  // the same rule as check_safety. A recipe chain, or a label majority, makes it unsafe.
  const labelShare = (p: AdaptResult["proof"][number]) => {
    const r = p.rels.find((x) => x.certainty === "labels"); const m = r?.note?.match(/on (\d+) of (\d+) labels/);
    return r ? (m ? Number(m[1]) / Number(m[2]) : 0) : null;
  };
  const labelOnly = !!res && res.proof.length > 0 && res.proof.every((p) => { const s = labelShare(p); return s !== null && s < 0.5; });
  const unsafe = res && res.proof.length > 0 && !labelOnly;
  const hidden = res?.hidden_allergens ?? [];

  return (
    <main className="mx-auto max-w-[1240px] px-5 pb-24 pt-10">
      <p className="eyebrow">Safety check</p>
      <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Is it safe? Show me the path.</h1>
      <p className="mt-2 max-w-2xl text-[14px] text-cream-400">Type a dish, a menu line or a recipe. FoodForge walks the graph from each food through
        everything it is made of (one variable-length Cypher query in Relate) and stops at any allergen you rule out. The path it finds is the proof.</p>
      <div data-tour="check-examples" className="mt-5 flex flex-wrap gap-1.5">{EXAMPLES.map((e) => <Chip key={e.label} onClick={() => pick(e)}>{e.label}</Chip>)}</div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Card className="self-start p-5">
          <Label>Dish, menu line or recipe</Label>
          <textarea aria-label="Dish, menu line or recipe" value={text} onChange={(e) => setText(e.target.value)} rows={4}
            className="mt-2 w-full rounded-md border hairline bg-white p-3 font-mono text-[12.5px] text-cream-100 outline-none" />
          <div className="mt-4"><Label>Allergies</Label>
            <div className="mt-2 flex flex-wrap gap-1.5">{meta?.allergens.map((a) => <Chip key={a} active={allergens.includes(a)} onClick={() => setAllergens(toggle(allergens, a))}>{a.replace("_", " ")}</Chip>)}</div></div>
          <div className="mt-4"><Label>Diet</Label>
            <div className="mt-2 flex flex-wrap gap-1.5">{meta?.diets.map((d) => <Chip key={d.id} active={diets.includes(d.id)} onClick={() => setDiets(toggle(diets, d.id))}>{d.name}</Chip>)}</div></div>
          <label className="mt-4 flex items-center gap-2 text-[13px] text-cream-300">
            <input type="checkbox" checked={useProfile} onChange={(e) => setUseProfile(e.target.checked)} /> Also apply my household's allergies
          </label>
          <Button className="mt-5" onClick={() => run()} disabled={busy}>{busy ? <Spinner className="h-4 w-4" /> : <Search size={16} />}Check it</Button>
          {err && <p className="mt-3 text-[13px] text-ember-300">{err}</p>}
        </Card>
        <div className="space-y-6">
          {!res && !busy && <div className="rounded-lg border border-dashed border-cream-100/15 p-10 text-center text-cream-400">Pick an example or type a dish.</div>}
          {res && <>
            <Card className={unsafe ? "border-ember-500/40 p-5" : "p-5"}>
              {labelOnly ? <div className="flex items-center gap-2 font-semibold tracking-tight text-[20px] text-saffron-300"><ShieldQuestion size={22} />May contain it: read the label</div>
                : unsafe ? <div className="flex items-center gap-2 font-semibold tracking-tight text-[20px] text-ember-200"><ShieldAlert size={22} />Not safe as made</div>
                : !res.constraints.allergens.length && !res.constraints.diets.length ? <div className="flex items-center gap-2 font-semibold tracking-tight text-[20px] text-saffron-300"><ShieldQuestion size={22} />Nothing to check against: pick an allergy or a diet</div>
                : res.status === "safe" ? <div className="flex items-center gap-2 font-semibold tracking-tight text-[20px] text-forest-300"><ShieldCheck size={22} />Safe: every ingredient was checked</div>
                : <div className="flex items-center gap-2 font-semibold tracking-tight text-[20px] text-saffron-300"><ShieldQuestion size={22} />Not verified</div>}
              {labelOnly && <p className="mt-1 text-[13px] text-cream-300">Some store-bought versions declare it on the label. The path says how many, from Open Food Facts.</p>}
              {!labelOnly && hidden.length > 0 && <p className="mt-1 text-[13px] text-cream-300">{hidden.length === 1 ? "The allergen is" : "Allergens are"} hidden inside something the dish is made from. A tag on the dish would not show you why; the path does.</p>}
              <div className="mt-4 space-y-3">
                {res.proof.map((p) => <div key={p.text}><ProofChain p={p} />
                  {p.rels.filter((r) => r.type === "MADE_WITH" && r.note).slice(-1).map((r) => <div key={r.note!} className="mt-1 text-[11.5px] text-cream-400">{r.certainty === "labels" ? "Open Food Facts: " : ""}{r.note}{r.source && <> · <a href={r.source} target="_blank" rel="noreferrer" className="underline hover:text-cream-200">source</a></>}</div>)}
                </div>)}
              </div>
              {res.unknown.length > 0 && <p className="mt-3 text-[12.5px] text-saffron-300">Not in the graph, so not checked: {res.unknown.join(", ")}</p>}
            </Card>
            {unsafe && <Card className="p-5"><Label>Safe version</Label><div className="mt-3"><SafeSwaps res={res} /></div></Card>}
            <details className="rounded-lg border hairline bg-coal-900/50 p-4 text-[12px] text-cream-400">
              <summary className="cursor-pointer">The Cypher query behind the proof</summary>
              <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-cream-300">{`UNWIND $ids AS iid
MATCH p = (food:Ingredient {id: iid})-[:MADE_WITH*0..6]->(src:Ingredient)
          -[:CONTAINS_ALLERGEN]->(a:Allergen)
WHERE a.key IN $allergens
RETURN iid, a.key AS allergen, length(p) AS hops, nodes(p), relationships(p)`}</pre>
            </details>
          </>}
        </div>
      </div>
    </main>
  );
}
