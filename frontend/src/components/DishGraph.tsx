import { useEffect, useMemo, useState } from "react";
import { Expand, EyeOff, Eye, X } from "lucide-react";
import { api, GEdge, GNode, GPath } from "../lib/api";
import GraphCanvas, { EvidenceLegend, KindLegend, edgeKey, layoutDish } from "./GraphCanvas";
import { kindStyle, EVIDENCE_STYLE } from "../lib/theme";
import { Button } from "./ui";

/** Focused reasoning subgraph for one dish: paths, components, techniques; expandable on demand. */
export default function DishGraph({ graph, paths, activePath, onActivePath, edgeTone, extraNodes, extraEdges, height = 640 }: {
  graph: { nodes: GNode[]; edges: GEdge[]; dish_node: string }; paths: GPath[];
  activePath: string | null; onActivePath: (id: string | null) => void;
  edgeTone?: Record<string, "added" | "removed">; extraNodes?: GNode[]; extraEdges?: GEdge[]; height?: number;
}) {
  const [added, setAdded] = useState<{ nodes: GNode[]; edges: GEdge[] }>({ nodes: [], edges: [] });
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [focusOnly, setFocusOnly] = useState(false);
  const [sel, setSel] = useState<GNode | null>(null);
  const [selInfo, setSelInfo] = useState<{ degree: Record<string, number>; node: GNode } | null>(null);
  const [edgeInfo, setEdgeInfo] = useState<GEdge | null>(null);

  useEffect(() => { setAdded({ nodes: [], edges: [] }); setSel(null); }, [graph.dish_node]);

  const nodes = useMemo(() => {
    const m = new Map<string, GNode>();
    [...graph.nodes, ...(extraNodes || []), ...added.nodes].forEach((n) => m.set(n.id, { ...(m.get(n.id) || {}), ...n }));
    return [...m.values()];
  }, [graph.nodes, extraNodes, added.nodes]);
  const edges = useMemo(() => {
    const m = new Map<string, GEdge>();
    [...graph.edges, ...(extraEdges || []), ...added.edges].forEach((e) => m.set(edgeKey(e), e));
    return [...m.values()];
  }, [graph.edges, extraEdges, added.edges]);

  const basePos = useMemo(() => layoutDish(nodes.filter((n) => !added.nodes.some((a) => a.id === n.id)), edges, graph.dish_node), [graph, extraNodes, extraEdges]);
  const [pos, setPos] = useState(basePos);
  useEffect(() => setPos(basePos), [basePos]);

  const path = paths.find((p) => p.id === activePath) || null;
  const hlNodes = useMemo(() => {
    if (path) return new Set(path.nodes.map((n) => n.id));
    if (sel) return new Set([sel.id, ...edges.filter((e) => e.source === sel.id || e.target === sel.id).flatMap((e) => [e.source, e.target])]);
    return null;
  }, [path, sel, edges]);
  const hlEdges = useMemo(() => {
    if (path) return new Set(path.edges.map(edgeKey));
    if (sel) return new Set(edges.filter((e) => e.source === sel.id || e.target === sel.id).map(edgeKey));
    return null;
  }, [path, sel, edges]);

  const shownNodes = focusOnly && hlNodes ? nodes.filter((n) => hlNodes.has(n.id)) : nodes;

  const clickNode = async (n: GNode) => {
    onActivePath(null); setSel(n); setEdgeInfo(null); setSelInfo(null);
    if (n.kind !== "Creation") api.node(n.id).then(setSelInfo).catch(() => {});
  };
  const expand = async () => {
    if (!sel) return;
    const r = await api.neighborhood(sel.id, [], 14);
    const origin = pos[sel.id] || { x: 0, y: 0 };
    const fresh = r.nodes.filter((n) => !nodes.some((m) => m.id === n.id));
    const base = Math.atan2(origin.y, origin.x);
    const newPos = { ...pos };
    fresh.forEach((n, i) => {
      const a = base + ((i - (fresh.length - 1) / 2) * 0.32);
      newPos[n.id] = { x: origin.x + Math.cos(a) * 260, y: origin.y + Math.sin(a) * 260 };
    });
    setPos(newPos);
    setAdded({ nodes: [...added.nodes, ...fresh], edges: [...added.edges, ...r.edges] });
  };

  const kinds = Array.from(new Set(nodes.map((n) => n.kind)));

  return (
    <div className="overflow-hidden rounded-lg border hairline bg-coal-950">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b hairline px-5 py-3">
        <KindLegend kinds={kinds} hidden={hidden} onToggle={(k) => { const h = new Set(hidden); h.has(k) ? h.delete(k) : h.add(k); setHidden(h); }} />
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => setFocusOnly(!focusOnly)} disabled={!hlNodes}>
            {focusOnly ? <Eye size={13} /> : <EyeOff size={13} />}{focusOnly ? "Show all" : "Hide unrelated"}
          </Button>
          {(path || sel) && <Button size="sm" variant="ghost" onClick={() => { onActivePath(null); setSel(null); setFocusOnly(false); }}><X size={13} />Clear</Button>}
        </div>
      </div>
      <div className="grid lg:grid-cols-[1fr_300px]">
        <GraphCanvas nodes={shownNodes} edges={edges} positions={pos} highlightNodes={hlNodes} highlightEdges={hlEdges}
          hiddenKinds={hidden} selected={sel?.id} onNodeClick={clickNode} onEdgeClick={(e) => { setEdgeInfo(e); }}
          edgeTone={edgeTone} height={height} showLabels={edges.length < 26 ? "all" : "highlighted"} />
        <aside className="max-h-[640px] space-y-4 overflow-auto border-l hairline p-4 scroll-thin">
          {edgeInfo && (
            <div className="rounded-md border border-saffron-500/30 bg-coal-850 p-3 text-[12px]">
              <div className="eyebrow mb-1">Relationship</div>
              <div className="font-mono text-cream-100">{edgeInfo.type}</div>
              <EdgeMeta e={edgeInfo} />
            </div>
          )}
          {sel ? (
            <div className="rounded-md border hairline bg-coal-850 p-3">
              <div className="text-[11px] font-medium" style={{ color: kindStyle(sel.kind).color }}>{kindStyle(sel.kind).label}</div>
              <div className="font-semibold tracking-tight text-[18px] text-cream-50">{sel.name}</div>
              {selInfo?.node && <NodeProps n={selInfo.node} />}
              {selInfo && <div className="mt-2 flex flex-wrap gap-1">{Object.entries(selInfo.degree).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, v]) => (
                <span key={k} className="rounded bg-coal-900 px-1.5 py-0.5 font-mono text-[11px] text-cream-400">{k.toLowerCase()} {v}</span>))}</div>}
              {sel.kind !== "Creation" && <Button size="sm" variant="secondary" className="mt-3 w-full" onClick={expand}><Expand size={13} />Expand connected nodes</Button>}
            </div>
          ) : (
            <p className="text-[12px] text-cream-400">Click a path to trace it, or a node to inspect and expand it. Edges are colored by evidence tier.</p>
          )}
          <div>
            <div className="eyebrow mb-2">Reasoning paths</div>
            <div className="space-y-1.5">
              {paths.map((p) => (
                <button key={p.id} type="button" onClick={() => { setSel(null); onActivePath(activePath === p.id ? null : p.id); }}
                  className={`w-full rounded-lg border px-2.5 py-2 text-left transition-colors ${activePath === p.id ? "border-saffron-400/60 bg-saffron-400/10" : "hairline bg-coal-850 hover:border-cream-100/20"}`}>
                  <div className="flex items-center justify-between"><span className="font-mono text-[11px] text-saffron-300">{p.id} · {p.label}</span>
                    <span className="font-mono text-[11px] text-cream-400">{Math.round(p.score * 100)}%</span></div>
                  <div className="mt-0.5 text-[11.5px] leading-snug text-cream-200">{p.text}</div>
                </button>
              ))}
            </div>
          </div>
          <EvidenceLegend />
        </aside>
      </div>
    </div>
  );
}

export function EdgeMeta({ e }: { e: GEdge }) {
  const ev = EVIDENCE_STYLE[e.evidence || ""];
  return (
    <div className="mt-1 space-y-0.5 text-cream-300">
      {ev && <span className={`inline-block rounded-full border px-2 py-0.5 text-[11px] ${ev.cls}`}>{ev.label}</span>}
      {e.strength != null && <div>strength {e.strength} · confidence {e.confidence ?? "—"}</div>}
      {e.count != null && <div>{e.count} recipes · lift {e.lift}</div>}
      {e.notes && <div className="text-cream-400">{e.notes}</div>}
      {e.provenance && <div className="font-mono text-[11px] text-cream-400">{e.provenance}</div>}
    </div>
  );
}

function NodeProps({ n }: { n: GNode }) {
  const keys = ["category", "description", "aroma", "season", "compound_class", "region", "difficulty", "commonness", "recipe_count", "allergens", "diets"];
  return (
    <dl className="mt-2 space-y-1 text-[11.5px]">
      {keys.filter((k) => n[k] != null && !(Array.isArray(n[k]) && !n[k].length)).map((k) => (
        <div key={k} className="flex gap-2"><dt className="w-20 shrink-0 text-cream-400">{k.replace("_", " ")}</dt>
          <dd className="text-cream-200">{Array.isArray(n[k]) ? n[k].join(", ").replace(/_/g, " ") : String(n[k])}</dd></div>
      ))}
    </dl>
  );
}
