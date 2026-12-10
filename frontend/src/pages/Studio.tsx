import { useEffect, useState } from "react";
import { RotateCcw, Shuffle } from "lucide-react";
import { api, GenerateResponse, IngredientLite, Meta } from "../lib/api";
import { usePersistent } from "../lib/store";
import IngredientPicker, { PickerState } from "../components/IngredientPicker";
import DishCard from "../components/DishCard";
import TracePanel from "../components/TracePanel";
import { Button, Chip, Label, Spinner } from "../components/ui";

const EXAMPLES = [
  "I have mango, mushrooms, paneer, and rice. Create something unusual, vegetarian, Indian-inspired, and restaurant-quality.",
  "Miso, dark chocolate and hazelnut for an experimental dessert",
  "Quick weeknight dinner with chickpeas, tahini and lemon, vegan, 30 minutes",
  "Salmon, yuzu and beetroot, Nordic meets Japanese",
];
const FLAVOR_PICKS = ["sweet", "sour", "salty", "bitter", "umami", "spicy", "fatty", "smoky", "fermented", "floral", "earthy", "citrusy", "nutty", "herbal"];
const TEXTURE_PICKS = ["crispy", "crunchy", "creamy", "silky", "chewy", "tender", "airy", "juicy", "flaky"];

interface Form {
  text: string; picker: PickerState; cuisines: string[]; diets: string[]; allergens: string[]; meal_type: string;
  flavors: string[]; textures: string[]; max_minutes: number; difficulty: string; equipment: string[]; creativity: number;
  fridge_mode?: boolean; max_extra?: number; unrecognised?: { text: string; did_you_mean: string | null }[];
}
const EMPTY: Form = { text: "", picker: { have: [], want: [], avoid: [] }, cuisines: [], diets: [], allergens: [], meal_type: "dinner",
  flavors: [], textures: [], max_minutes: 0, difficulty: "intermediate", equipment: [], creativity: 2,
  fridge_mode: false, max_extra: 2, unrecognised: [] };

const toggle = (arr: string[], v: string) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);

export default function Studio() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [all, setAll] = useState<IngredientLite[]>([]);
  const [form, setForm] = usePersistent<Form>("ff-form", EMPTY);
  const [res, setRes] = usePersistent<GenerateResponse | null>("ff-results", null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const set = (p: Partial<Form>) => setForm({ ...form, ...p });

  useEffect(() => {
    api.meta().then(setMeta).catch((e) => setErr(`Backend unreachable: ${e.message}`));
    api.ingredients().then((r) => setAll(r.ingredients)).catch(() => {});
  }, []);

  const parseText = async (text: string) => {
    const p = await api.parse(text);
    setForm({
      ...form, text,
      picker: { have: Array.from(new Set([...form.picker.have, ...p.ingredients])).filter((x) => !form.picker.want.includes(x)), want: form.picker.want, avoid: Array.from(new Set([...form.picker.avoid, ...p.avoid])) },
      cuisines: Array.from(new Set([...form.cuisines, ...p.cuisines])), diets: Array.from(new Set([...form.diets, ...p.diets])),
      creativity: p.creativity ?? form.creativity, meal_type: p.meal_type ?? form.meal_type,
      difficulty: p.difficulty ?? form.difficulty, max_minutes: p.max_minutes ?? form.max_minutes,
      allergens: Array.from(new Set([...form.allergens, ...(p.allergens || [])])),
      fridge_mode: form.fridge_mode || !!p.fridge_mode, unrecognised: p.unrecognised || [],
    });
  };

  const [pairs, setPairs] = useState<{ a: string; a_name: string; b: string; b_name: string; strength: number }[]>([]);
  useEffect(() => { api.impossiblePairs().then((r) => setPairs(r.pairs)).catch(() => {}); }, []);
  const [impossible, setImpossible] = useState<string | null>(null);

  // one click: two ingredients that never meet in 57k recipes, but share aroma compounds
  const inventImpossible = async () => {
    if (!pairs.length) return;
    const p = pairs[Math.floor(Math.random() * Math.min(8, pairs.length))];
    const next = { ...EMPTY, creativity: 4, picker: { have: [], want: [p.a, p.b], avoid: [] } };
    setForm(next); setBusy(true); setErr(null); setImpossible(`${p.a_name.split(" (")[0]} × ${p.b_name.split(" (")[0]}`);
    try {
      setRes(await api.generate({ want: [p.a, p.b], creativity: 4, use_profile: true }));
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  const generate = async () => {
    setBusy(true); setErr(null); setImpossible(null);
    try {
      const r = await api.generate({
        use_profile: true, have: form.picker.have, want: form.picker.want, avoid: form.picker.avoid, diets: form.diets, allergens: form.allergens,
        cuisines: form.cuisines, meal_type: form.meal_type, flavors: form.flavors, textures: form.textures,
        max_minutes: form.max_minutes || null, difficulty: form.difficulty, equipment: form.equipment, creativity: form.creativity,
        restaurant_quality: /restaurant|fine dining/i.test(form.text),
        fridge_mode: !!form.fridge_mode, max_extra: form.max_extra ?? 2,
        // typed a request but never pressed Extract: let the server parse it
        ...(form.picker.have.length + form.picker.want.length === 0 && form.text.trim() ? { text: form.text } : {}),
      });
      setRes(r);
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  const nIng = form.picker.have.length + form.picker.want.length;
  const level = meta?.creativity_levels.find((c) => c.level === form.creativity);

  return (
    <main className="mx-auto grid max-w-[1500px] gap-6 px-5 py-6 lg:grid-cols-[400px_1fr]">
      {/* LEFT PANEL */}
      <aside className="h-fit space-y-6 rounded-lg border hairline bg-coal-850 p-6 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-auto scroll-thin">
        <div className="flex items-center justify-between">
          <h1 className="font-semibold tracking-tight text-[20px] text-cream-50">Invention studio</h1>
          <button type="button" onClick={() => { setForm(EMPTY); setRes(null); }} className="text-cream-400 hover:text-cream-100" title="Reset"><RotateCcw size={15} /></button>
        </div>

        <div>
          <Label hint="parsed against the graph">Describe it</Label>
          <textarea aria-label="Describe the dish you want" value={form.text} onChange={(e) => set({ text: e.target.value })} rows={3}
            placeholder="I have mango, mushrooms, paneer and rice…"
            className="w-full resize-none rounded-md border hairline bg-coal-800 p-3 text-sm text-cream-50 placeholder:text-cream-400/60 focus:border-saffron-400/60 focus:outline-none" />
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Button size="sm" variant="outline" disabled={!form.text.trim()} onClick={() => parseText(form.text)}>Extract</Button>
            {!!form.unrecognised?.length && (
              <div className="w-full text-[11.5px] text-cream-300">Not in the graph yet:{" "}
                {form.unrecognised.map((u, i) => (
                  <span key={u.text}>{i > 0 && ", "}<b className="text-cream-100">{u.text}</b>
                    {u.did_you_mean && <> → <button type="button" className="text-saffron-300 underline decoration-dotted"
                      onClick={() => set({ unrecognised: form.unrecognised!.filter((x) => x.text !== u.text),
                        picker: { ...form.picker, have: Array.from(new Set([...form.picker.have, u.did_you_mean!])) } })}>
                      add {u.did_you_mean.replace("ing:", "").replace(/_/g, " ")}?</button></>}
                  </span>))}
              </div>)}
            {!form.text && EXAMPLES.slice(0, 2).map((e) => (
              <button key={e} type="button" onClick={() => parseText(e)} className="truncate rounded-full bg-coal-800 px-2.5 py-1 text-[11px] text-cream-400 hover:text-cream-100" style={{ maxWidth: 160 }}>{e}</button>
            ))}
          </div>
        </div>

        <div>
          <Label hint="★ = must use">Ingredients</Label>
          <IngredientPicker all={all} value={form.picker} onChange={(picker) => set({ picker })} diets={form.diets} />
          <label className="mt-3 flex cursor-pointer items-start gap-2.5 rounded-md border hairline bg-coal-800/60 p-3">
            <input type="checkbox" checked={!!form.fridge_mode} onChange={(e) => set({ fridge_mode: e.target.checked })}
              className="mt-0.5 accent-saffron-400" />
            <span className="text-[12.5px] leading-snug text-cream-200"><b className="text-cream-50">Cook from my fridge</b>
              <span className="block text-cream-400">Use what I have, buy at most{" "}
                <select aria-label="Extra items to buy" value={form.max_extra ?? 2} onClick={(e) => e.stopPropagation()}
                  onChange={(e) => set({ max_extra: Number(e.target.value) })}
                  className="rounded bg-coal-700 px-1 text-cream-100">{[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}</select>
                {" "}extra items (salt, oil, garlic and basic spices are assumed).</span></span>
          </label>
        </div>

        <div>
          <Label hint={level?.description}>Creativity · <span className="text-saffron-300">{level?.name}</span></Label>
          <input type="range" aria-label="Creativity" min={1} max={4} value={form.creativity} onChange={(e) => set({ creativity: Number(e.target.value) })} className="ff-range w-full" />
          <div className="mt-1.5 flex justify-between text-[11px] text-cream-400">{meta?.creativity_levels.map((c) => <span key={c.level}>{c.name}</span>)}</div>
        </div>

        <div>
          <Label>Cuisine inspiration</Label>
          <div className="flex flex-wrap gap-1.5">{meta?.cuisines.map((c) => (
            <Chip key={c.id} active={form.cuisines.includes(c.id.slice(4))} onClick={() => set({ cuisines: toggle(form.cuisines, c.id.slice(4)) })}>{c.name}</Chip>))}</div>
        </div>

        <div>
          <Label>Dietary</Label>
          <div className="flex flex-wrap gap-1.5">{meta?.diets.map((d) => (
            <Chip key={d.id} active={form.diets.includes(d.id)} onClick={() => set({ diets: toggle(form.diets, d.id) })}>{d.name}</Chip>))}</div>
          <div className="mt-3 mb-1.5 text-[11px] text-cream-400">Allergens to exclude</div>
          <div className="flex flex-wrap gap-1.5">{meta?.allergens.map((a) => (
            <Chip key={a} active={form.allergens.includes(a)} onClick={() => set({ allergens: toggle(form.allergens, a) })}>{a.replace("_", " ")}</Chip>))}</div>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <Label>Meal</Label>
            <select aria-label="Meal" value={form.meal_type} onChange={(e) => set({ meal_type: e.target.value })}
              className="h-9 w-full rounded-lg border hairline bg-coal-800 px-2 text-sm text-cream-100">
              {meta?.meal_types.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
          <div>
            <Label>Difficulty</Label>
            <select aria-label="Difficulty" value={form.difficulty} onChange={(e) => set({ difficulty: e.target.value })}
              className="h-9 w-full rounded-lg border hairline bg-coal-800 px-2 text-sm text-cream-100">
              {["easy", "intermediate", "advanced"].map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
        </div>

        <div>
          <Label hint={form.max_minutes ? `${form.max_minutes} min` : "any"}>Cooking time</Label>
          <input type="range" aria-label="Maximum minutes" min={0} max={180} step={15} value={form.max_minutes} onChange={(e) => set({ max_minutes: Number(e.target.value) })} className="ff-range w-full" />
        </div>

        <div>
          <Label>Flavor direction</Label>
          <div className="flex flex-wrap gap-1.5">{FLAVOR_PICKS.map((f) => (
            <Chip key={f} active={form.flavors.includes(f)} onClick={() => set({ flavors: toggle(form.flavors, f) })}>{f}</Chip>))}</div>
          <div className="mt-3 mb-1.5 text-[11px] text-cream-400">Desired texture</div>
          <div className="flex flex-wrap gap-1.5">{TEXTURE_PICKS.map((t) => (
            <Chip key={t} active={form.textures.includes(t)} onClick={() => set({ textures: toggle(form.textures, t) })}>{t}</Chip>))}</div>
        </div>

        <div>
          <Label hint={form.equipment.length ? `${form.equipment.length} selected` : "all available"}>Equipment</Label>
          <div className="flex flex-wrap gap-1.5">{meta?.equipment.map((e) => (
            <Chip key={e.id} active={form.equipment.includes(e.id)} onClick={() => set({ equipment: toggle(form.equipment, e.id) })}>{e.name}</Chip>))}</div>
        </div>

        <Button size="lg" className="sticky bottom-0 w-full shadow-lg" disabled={busy || nIng === 0} onClick={generate}>
          {busy ? <><Spinner /> Traversing the graph…</> : <>Invent dishes</>}
        </Button>
        {nIng === 0 && <p className="-mt-3 text-center text-[11px] text-cream-400">Add at least one ingredient to begin.</p>}
      </aside>

      {/* MAIN */}
      <section className="min-w-0 space-y-6">
        {err && <div className="rounded-md border border-ember-500/40 bg-ember-500/10 p-4 text-sm text-ember-300">{err}</div>}
        {!res && !busy && (
          <div className="flex min-h-[70vh] flex-col items-center justify-center rounded-lg border border-dashed border-cream-100/10 p-10 text-center">
            <p className="eyebrow mb-4">Nothing invented yet</p>
            <h2 className="max-w-xl text-[28px] font-semibold tracking-tight text-cream-50 md:text-[32px]">Give FoodForge a few ingredients and a direction.</h2>
            <p className="mt-4 max-w-lg text-cream-400">It will traverse Relate for flavor, compound, texture and technique relationships, then return three scored inventions with the paths that justify them.</p>
            {pairs.length > 0 && (
              <button type="button" onClick={inventImpossible}
                className="mt-8 flex w-full max-w-2xl items-center gap-3 rounded-lg border border-saffron-400/40 bg-saffron-400/10 px-5 py-4 text-left hover:bg-saffron-400/15">
                <Shuffle size={18} className="shrink-0 text-saffron-300" />
                <span><b className="text-cream-50">Invent from an impossible pair</b>
                  <span className="block text-[13px] text-cream-300">Two ingredients that never appear together in 57,691 recipes, yet share aroma compounds, like {pairs.slice(3, 5).map((p) => `${p.a_name.split(" (")[0].toLowerCase()} + ${p.b_name.split(" (")[0].toLowerCase()}`).join(" or ")}.</span></span>
              </button>)}
            <div className="mt-3 grid w-full max-w-2xl gap-2">
              {EXAMPLES.map((e) => (
                <button key={e} type="button" onClick={() => parseText(e)} className="rounded-md border hairline bg-coal-850 px-4 py-3 text-left text-sm text-cream-300 hover:border-saffron-400/40 hover:text-cream-50">“{e}”</button>
              ))}
            </div>
          </div>
        )}
        {busy && (
          <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 text-cream-400">
            <Spinner className="h-8 w-8 text-saffron-400" />
            <div className="font-mono text-xs">retrieving neighborhoods → exploring indirect paths → scoring → writing recipes</div>
          </div>
        )}
        {res && !busy && (
          <>
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="eyebrow">{impossible ? `Impossible pair · ${impossible} · never together in 57k recipes` : <>Three inventions · {res.request.creativity && meta?.creativity_levels[res.request.creativity - 1]?.name}</>}</p>
                <h2 className="mt-1 font-semibold tracking-tight text-[24px] text-cream-50">From {res.dishes[0]?.ingredients.filter((i) => i.anchor).map((i) => i.name.toLowerCase()).join(", ") || "your ingredients"}</h2>
              </div>
              <div className="font-mono text-[11px] text-cream-400">{res.dishes[0]?.generator}</div>
            </div>
            {(res.warnings?.length || res.unrecognised?.length) ? (
              <div className="space-y-1.5 rounded-md border border-saffron-400/30 bg-saffron-400/5 p-4 text-[13px] text-cream-200">
                {res.warnings?.map((w) => <div key={w}>{w}</div>)}
                {!!res.unrecognised?.length && (
                  <div>Not in the graph yet, so not used:{" "}
                    {res.unrecognised.map((u, i) => (
                      <span key={u.text}>{i > 0 && ", "}<b className="text-cream-50">{u.text}</b>
                        {u.did_you_mean && <> (did you mean{" "}
                          <button className="text-saffron-300 underline decoration-dotted"
                            onClick={() => set({ picker: { ...form.picker, have: [...new Set([...form.picker.have, u.did_you_mean!])] } })}>
                            {u.did_you_mean.replace("ing:", "").replace(/_/g, " ")}</button>?)</>}
                      </span>))}
                  </div>)}
              </div>) : null}
            {res.dishes.length === 0 && <div className="rounded-md border hairline p-6 text-cream-300">No plausible dish passed validation. Try relaxing constraints or adding an ingredient.</div>}
            <div className="grid gap-5 xl:grid-cols-3 md:grid-cols-2">
              {res.dishes.map((d, i) => <DishCard key={d.id} dish={d} index={i} />)}
            </div>
            <TracePanel res={res} />
            <p className="text-[11.5px] text-cream-400">{res.dishes[0]?.novelty.caveat} Compatibility scores are FoodForge heuristics, not validated science.</p>
          </>
        )}
      </section>
    </main>
  );
}
