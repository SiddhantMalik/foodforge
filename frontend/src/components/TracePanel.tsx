import { useState } from "react";
import { ChevronDown, Database } from "lucide-react";
import clsx from "clsx";
import type { GenerateResponse, TraceStep } from "../lib/api";

const STEP_LABEL: Record<string, string> = {
  parse: "Parse requirements", resolve: "Resolve ontology entities", retrieve: "Retrieve & explore graph",
  filter: "Apply constraints", compose: "Compose candidates", score: "Score & validate", select: "Select diverse top dishes",
  write: "Write recipes from graph context",
};

function detail(s: TraceStep) {
  switch (s.step) {
    case "resolve": return `${s.anchors?.length ?? 0} anchors${s.blocked_by_constraints?.length ? ` · ${s.blocked_by_constraints.length} blocked` : ""}`;
    case "retrieve": return `${s.candidates} candidate ingredients via ${s.paths} paths`;
    case "filter": return `${s.kept} kept · ${s.rejected} rejected`;
    case "compose": return `${s.candidates} candidate dishes from a pool of ${s.pool}`;
    case "score": return `${s.passed} passed · ${s.rejected} rejected · novelty target ${s.creativity_target}`;
    case "select": return `${s.chosen} chosen`;
    case "write": return s.generator;
    default: return "";
  }
}

export default function TracePanel({ res }: { res: Pick<GenerateResponse, "trace" | "graph_queries" | "elapsed_ms"> & { rejected?: GenerateResponse["rejected"] } }) {
  const [open, setOpen] = useState(false);
  const retrieve = res.trace.find((t) => t.step === "retrieve");
  return (
    <div className="rounded-2xl border hairline bg-coal-850">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center justify-between px-5 py-4 text-left">
        <div className="flex items-center gap-3">
          <Database size={16} className="text-tealish-400" />
          <div>
            <div className="text-[13px] text-cream-100">Graph reasoning trace</div>
            <div className="font-mono text-[11px] text-cream-400">
              {res.graph_queries.count} Relate queries · {res.graph_queries.total_ms} ms in graph · {res.elapsed_ms} ms total
            </div>
          </div>
        </div>
        <ChevronDown size={16} className={clsx("text-cream-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="border-t hairline px-5 pb-5">
          <ol className="relative mt-4 space-y-3 border-l border-cream-100/10 pl-5">
            {res.trace.map((s) => (
              <li key={s.step} className="relative">
                <span className="absolute -left-[25px] top-1.5 h-2 w-2 rounded-full bg-saffron-400" />
                <div className="flex justify-between text-[13px]"><span className="text-cream-100">{STEP_LABEL[s.step] ?? s.step}</span><span className="font-mono text-[11px] text-cream-400">{s.ms} ms</span></div>
                <div className="text-[12px] text-cream-400">{detail(s)}</div>
              </li>
            ))}
          </ol>
          {retrieve?.patterns && (
            <div className="mt-5">
              <div className="eyebrow mb-2">Path patterns matched</div>
              <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px]">
                {Object.entries(retrieve.patterns as Record<string, number>).map(([k, v]) => (
                  <div key={k} className="flex justify-between rounded-md bg-coal-900 px-2 py-1"><span className="text-cream-300">{k}</span><span className="text-saffron-300">{v}</span></div>
                ))}
              </div>
            </div>
          )}
          {res.rejected && res.rejected.length > 0 && (
            <div className="mt-5">
              <div className="eyebrow mb-2">Rejected inventions (and why)</div>
              <div className="space-y-1.5">
                {res.rejected.slice(0, 4).map((r, i) => (
                  <div key={i} className="rounded-md bg-coal-900 px-3 py-2 text-[12px]">
                    <div className="text-cream-200">{r.ingredients.join(", ")}</div>
                    <div className="text-ember-300">{r.reasons.join(" · ")}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="mt-5">
            <div className="eyebrow mb-2">Cypher sent to Relate (first {Math.min(12, res.graph_queries.queries.length)})</div>
            <div className="max-h-72 space-y-1.5 overflow-auto scroll-thin">
              {res.graph_queries.queries.slice(0, 12).map((q, i) => (
                <details key={i} className="rounded-md bg-coal-900 px-3 py-1.5 font-mono text-[10.5px]">
                  <summary className="cursor-pointer text-cream-300">{q.tag} <span className="text-cream-400">· {q.rows} rows · {q.ms} ms</span></summary>
                  <pre className="mt-1 whitespace-pre-wrap text-tealish-400">{q.cypher}</pre>
                </details>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
