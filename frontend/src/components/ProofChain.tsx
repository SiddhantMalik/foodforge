import clsx from "clsx";
import { ProofPath } from "../lib/api";

/** A proof path as the graph returned it: food -MADE_WITH-> ... -CONTAINS_ALLERGEN-> allergen. */
export default function ProofChain({ p, compact }: { p: ProofPath; compact?: boolean }) {
  const last = p.nodes.length - 1;
  return (
    <div className={clsx("flex flex-wrap items-center gap-x-1 gap-y-1.5 font-mono", compact ? "text-[11px]" : "text-[11.5px]")}>
      {p.nodes.map((n, i) => (
        <span key={i} className="flex items-center gap-1">
          {i > 0 && (
            <span className={clsx("px-0.5", p.rels[i - 1]?.certainty === "often" || p.rels[i - 1]?.certainty === "labels" ? "text-saffron-300" : "text-cream-400")}
              title={p.rels[i - 1]?.note ?? ""}>
              —{p.rels[i - 1]?.type}{p.rels[i - 1]?.certainty === "often" ? " (often)" : p.rels[i - 1]?.certainty === "labels" && p.rels[i - 1]?.note ? ` (${p.rels[i - 1]?.note})` : ""}→
            </span>)}
          <span className={clsx("rounded-full border px-2 py-0.5",
            i === last && p.kind === "allergen" ? "border-ember-500/60 bg-ember-500/15 text-ember-200"
              : i === last ? "border-ember-500/50 text-ember-200"
              : i === 0 ? "border-cream-100/30 text-cream-50" : "border-saffron-400/40 text-saffron-200")}>{n.name}</span>
        </span>))}
      {p.kind === "diet" && <span className="ml-1 text-[11px] text-ember-300">({p.diet})</span>}
      {p.rels.some((r) => r.certainty === "labels") ? <span className="ml-1 rounded border border-saffron-400/40 px-1 text-[11px] text-saffron-300">product labels</span>
        : p.hidden && <span className="ml-1 rounded border border-saffron-400/40 px-1 text-[11px] text-saffron-300">hidden · {p.hops} hops</span>}
    </div>
  );
}
