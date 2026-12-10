import { ArrowRight, Hammer, ShieldAlert, ShieldCheck, ShieldQuestion, TriangleAlert } from "lucide-react";
import { AdaptResult, Rebuilt } from "../lib/api";
import { EVIDENCE_STYLE } from "../lib/theme";
import ProofChain from "./ProofChain";

/** A composite food rebuilt from its own parts, with the part that hides the allergen swapped or left out. */
function RebuiltCard({ rb, depth = 0 }: { rb: Rebuilt; depth?: number }) {
  const r = rb.recipe;
  return (
    <div className={depth ? "mt-2 border-l border-saffron-400/30 pl-3" : "rounded-2xl border border-saffron-400/25 bg-coal-850 p-4"}>
      <div className="flex items-center gap-2 text-[15px]"><Hammer size={15} className="text-saffron-400" />
        <span className="font-serif text-[18px] text-cream-50">Make {rb.replace.name} without it</span></div>
      {depth === 0 && rb.proof.slice(0, 2).map((p) => <div key={p.text} className="mt-2"><ProofChain p={p} compact /></div>)}
      <ul className="mt-2 space-y-1 text-[13px] text-cream-200">
        {rb.leave_out.map((x) => <li key={x.id}>Choose a {rb.replace.name.toLowerCase()} made without <b>{x.name}</b> (many are; check the label).</li>)}
        {r.swaps.map((s) => <li key={s.replace.id}><span className="text-cream-400 line-through">{s.replace.name}</span> → <b>{s.with.name}</b>
          {s.with.documented_swap && <span className="text-cream-400"> · {s.with.documented_swap}</span>}</li>)}
        {r.removed.map((x) => <li key={x.id}>Leave out <b>{x.name}</b>.</li>)}
      </ul>
      {r.rebuilt.map((x) => <RebuiltCard key={x.replace.id} rb={x} depth={depth + 1} />)}
      {depth === 0 && <div className="mt-2 text-[12px] text-cream-400">Kept: {r.kept.map((k) => k.name).join(", ") || "nothing else"}</div>}
    </div>
  );
}

export function PathLine({ text, evidence }: { text: string; evidence: string[] }) {
  return (
    <div className="mt-1.5 rounded-lg bg-coal-900/70 px-2.5 py-1.5 font-mono text-[11px] leading-relaxed text-cream-300">
      {text}
      <span className="ml-2">{evidence.filter(Boolean).map((e) => (
        <span key={e} className={`ml-1 rounded border px-1 text-[10px] ${EVIDENCE_STYLE[e]?.cls ?? "text-cream-400 border-cream-400/30"}`}>{EVIDENCE_STYLE[e]?.label ?? e}</span>))}</span>
    </div>
  );
}

/** The safe version of a recipe: every swap with the graph evidence that justifies it. */
export default function SafeSwaps({ res }: { res: AdaptResult }) {
  const c = res.constraints;
  const label = [...c.allergens.map((a) => `no ${a.replace("_", " ")}`), ...c.diets].join(", ");
  return (
    <div>
      {res.status === "unsafe" ? (
        <div className="flex items-center gap-2 text-[13px] text-ember-300"><ShieldAlert size={16} />Not safe yet for: {label || "no constraints given"}. Something below needs your attention.</div>
      ) : res.status === "unverified" ? (
        <div className="flex items-center gap-2 text-[13px] text-saffron-300"><ShieldQuestion size={16} />Not verified for: {label || "no constraints given"}. FoodForge couldn't check {res.unknown.join(", ")}.</div>
      ) : (
        <div className="flex items-center gap-2 text-[13px] text-forest-300"><ShieldCheck size={16} />Safe for: {label || "no constraints given"}</div>
      )}
      {res.swaps.length === 0 && res.removed.length === 0 && !(res.rebuilt ?? []).length && res.status === "safe" && <p className="mt-3 text-[13.5px] text-cream-300">Nothing needs changing: every ingredient was checked and passes.</p>}
      <div className="mt-3 space-y-3">
        {res.swaps.map((s) => (
          <div key={s.replace.id} className="rounded-2xl border hairline bg-coal-850 p-4">
            <div className="flex flex-wrap items-center gap-2 text-[15px]">
              <span className="text-cream-400 line-through">{s.replace.name}</span><ArrowRight size={15} className="text-saffron-400" />
              <span className="font-serif text-[19px] text-cream-50">{s.with.name}</span>
              {!s.with.curated && <span className="text-[11px] text-cream-500">dataset ingredient</span>}
              {s.with.adds_allergens?.length > 0 && <span className="rounded border border-ember-500/40 px-1.5 text-[11px] text-ember-300">adds {s.with.adds_allergens.join(", ").replace(/_/g, " ")}</span>}
            </div>
            {s.proof?.length ? <div className="mt-1.5"><ProofChain p={s.proof[0]} compact /></div>
              : <div className="mt-0.5 text-[12px] text-ember-300">{s.because}</div>}
            <p className="mt-2 text-[13px] text-cream-300">{s.why.split(": ").slice(1).join(": ") || s.why}</p>
            {s.paths[0] && <PathLine text={s.paths[0].text} evidence={s.paths[0].evidence} />}
            {s.alternatives.length > 0 && <div className="mt-2 text-[12px] text-cream-400">Also works: {s.alternatives.map((a) => a.name).join(", ")}</div>}
          </div>))}
        {(res.rebuilt ?? []).map((rb) => <RebuiltCard key={rb.replace.id} rb={rb} />)}
        {res.removed.map((r) => (
          <div key={r.id} className="flex gap-2 rounded-2xl border border-ember-500/30 bg-coal-850 p-4 text-[13px] text-cream-300">
            <TriangleAlert size={16} className="mt-0.5 shrink-0 text-ember-400" /><span><b className="text-cream-100">{r.name}</b>: {r.because}. {r.note}</span>
          </div>))}
        {(res.flagged_unknown ?? []).map((f) => (
          <div key={f.text} className="flex gap-2 rounded-2xl border border-ember-500/30 bg-coal-850 p-4 text-[13px] text-cream-300">
            <TriangleAlert size={16} className="mt-0.5 shrink-0 text-ember-400" /><span><b className="text-cream-100">{f.text}</b>: {f.note}</span>
          </div>))}
        {res.warnings.filter((w) => !(res.flagged_unknown ?? []).some((f) => f.note === w)).map((w) => <p key={w} className="text-[12.5px] text-saffron-300">{w}</p>)}
      </div>
      {res.result.length > 0 && <div className="mt-4 text-[13px] text-cream-300"><span className="text-cream-400">{res.status === "safe" ? "Safe ingredient list: " : "Adapted ingredient list (check the items above): "}</span>{res.result.map((r) => r.name).join(", ")}</div>}
    </div>
  );
}
