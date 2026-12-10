import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { api, Meta, RecipeAnalysis } from "../lib/api";
import { Button, Card, Chip, Label, Spinner } from "../components/ui";
import SafeSwaps, { PathLine } from "../components/SafeSwaps";

const EXAMPLE = `Chicken satay
500g chicken thighs, 3 tbsp peanut butter, 200ml coconut milk, 1 lime,
2 tbsp soy sauce, 2 cloves garlic, thumb of ginger, 1 tbsp brown sugar`;

export default function RecipeCheck() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [text, setText] = useState(EXAMPLE);
  const [allergens, setAllergens] = useState<string[]>(["peanut", "tree_nut"]);
  const [diets, setDiets] = useState<string[]>([]);
  const [useProfile, setUseProfile] = useState(true);
  const [res, setRes] = useState<RecipeAnalysis | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);
  const toggle = (xs: string[], x: string) => (xs.includes(x) ? xs.filter((y) => y !== x) : [...xs, x]);
  const run = async () => {
    setBusy(true); setErr("");
    try { setRes(await api.analyzeRecipe({ text, allergens, diets, use_profile: useProfile })); }
    catch (e: any) { setErr(e.message); setRes(null); } finally { setBusy(false); }
  };

  return (
    <main className="mx-auto max-w-[1240px] px-5 pb-24 pt-10">
      <p className="eyebrow">Recipe check</p>
      <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Make a recipe safe, and see why it works</h1>
      <p className="mt-2 max-w-2xl text-[14px] text-cream-400">Paste any recipe. FoodForge maps it onto the graph, swaps what breaks your allergies or diet for
        ingredients that do the same job (a documented substitution or a shared culinary role, with verified allergen data), and cites the graph path behind every claim.</p>
      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Card className="p-5">
          <Label>Recipe</Label>
          <textarea aria-label="Recipe" value={text} onChange={(e) => setText(e.target.value)} rows={9}
            className="mt-2 w-full rounded-md border hairline bg-white p-3 font-mono text-[12.5px] text-cream-100 outline-none" />
          <div className="mt-4"><Label>Allergies</Label>
            <div className="mt-2 flex flex-wrap gap-1.5">{meta?.allergens.map((a) => <Chip key={a} active={allergens.includes(a)} onClick={() => setAllergens(toggle(allergens, a))}>{a.replace("_", " ")}</Chip>)}</div></div>
          <div className="mt-4"><Label>Diet</Label>
            <div className="mt-2 flex flex-wrap gap-1.5">{meta?.diets.map((d) => <Chip key={d.id} active={diets.includes(d.id)} onClick={() => setDiets(toggle(diets, d.id))}>{d.name}</Chip>)}</div></div>
          <label className="mt-4 flex items-center gap-2 text-[13px] text-cream-300">
            <input type="checkbox" checked={useProfile} onChange={(e) => setUseProfile(e.target.checked)} /> Also apply my household taste profile
          </label>
          <Button className="mt-5" onClick={run} disabled={busy}>{busy ? <Spinner className="h-4 w-4" /> : <Search size={16} />}Check recipe</Button>
          {err && <p className="mt-3 text-[13px] text-ember-300">{err}</p>}
        </Card>
        <div className="space-y-6">
          {!res && !busy && <div className="rounded-lg border border-dashed border-cream-100/15 p-10 text-center text-cream-400">Results appear here.</div>}
          {res && <>
            <Card className="p-5">
              <Label hint={`compatibility ${Math.round(res.compatibility.compatibility * 100)} · ${res.novelty.label}`}>Recognised</Label>
              <div className="mt-2 flex flex-wrap gap-1.5">{res.ingredients.map((i) => <span key={i.id} className="rounded-full bg-coal-700 px-2.5 py-0.5 text-[12px] text-cream-200">{i.name}</span>)}</div>
              {res.unrecognised.length > 0 && <p className="mt-2 text-[12px] text-cream-500">Not in the graph: {res.unrecognised.map((u) => u.text).join(", ")}</p>}
            </Card>
            {res.safe_version && <Card className="p-5"><Label>Safe version</Label><div className="mt-3"><SafeSwaps res={res.safe_version} /></div></Card>}
            <Card className="p-5">
              <Label>Why it works</Label>
              <div className="mt-2 space-y-2">{res.why_it_works.map((w) => <div key={w.a + w.b}><div className="text-[12.5px] text-cream-300">{w.paths[0].label}</div><PathLine text={w.paths[0].text} evidence={w.paths[0].evidence} /></div>)}</div>
            </Card>
            <Card className="p-5">
              <Label hint="reached only through multi-hop paths">Twists the graph suggests</Label>
              <div className="mt-2 space-y-2">{res.twists.map((t) => <div key={t.id}><div className="text-[14px] text-cream-100">Add {t.name}</div><PathLine text={t.path.text} evidence={t.path.evidence} /></div>)}</div>
            </Card>
          </>}
        </div>
      </div>
    </main>
  );
}
