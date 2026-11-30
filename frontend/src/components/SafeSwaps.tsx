import { ArrowRight, ShieldCheck, TriangleAlert } from "lucide-react";
import { AdaptResult } from "../lib/api";
import { EVIDENCE_STYLE } from "../lib/theme";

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
      <div className="flex items-center gap-2 text-[13px] text-forest-300"><ShieldCheck size={16} />Safe for: {label || "no constraints given"}</div>
      {res.swaps.length === 0 && res.removed.length === 0 && <p className="mt-3 text-[13.5px] text-cream-300">Nothing needs changing: every ingredient already passes.</p>}
      <div className="mt-3 space-y-3">
        {res.swaps.map((s) => (
          <div key={s.replace.id} className="rounded-2xl border hairline bg-coal-850 p-4">
            <div className="flex flex-wrap items-center gap-2 text-[15px]">
              <span className="text-cream-400 line-through">{s.replace.name}</span><ArrowRight size={15} className="text-saffron-400" />
              <span className="font-serif text-[19px] text-cream-50">{s.with.name}</span>
              {!s.with.curated && <span className="text-[11px] text-cream-500">dataset ingredient</span>}
            </div>
            <div className="mt-0.5 text-[12px] text-ember-300">{s.because}</div>
            <p className="mt-2 text-[13px] text-cream-300">{s.why.split(": ").slice(1).join(": ") || s.why}</p>
            {s.paths[0] && <PathLine text={s.paths[0].text} evidence={s.paths[0].evidence} />}
            {s.alternatives.length > 0 && <div className="mt-2 text-[12px] text-cream-400">Also works: {s.alternatives.map((a) => a.name).join(", ")}</div>}
          </div>))}
        {res.removed.map((r) => (
          <div key={r.id} className="flex gap-2 rounded-2xl border border-ember-500/30 bg-coal-850 p-4 text-[13px] text-cream-300">
            <TriangleAlert size={16} className="mt-0.5 shrink-0 text-ember-400" /><span><b className="text-cream-100">{r.name}</b>: {r.because}. {r.note}</span>
          </div>))}
        {res.warnings.map((w) => <p key={w} className="text-[12.5px] text-saffron-300">{w}</p>)}
      </div>
      {res.result.length > 0 && <div className="mt-4 text-[13px] text-cream-300"><span className="text-cream-400">Safe ingredient list: </span>{res.result.map((r) => r.name).join(", ")}</div>}
    </div>
  );
}
