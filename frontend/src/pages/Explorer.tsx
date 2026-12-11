import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Expand, FlaskConical, Search, X } from "lucide-react";
import { api, GEdge, GNode, GPath, Similar } from "../lib/api";
import GraphCanvas, { EvidenceLegend, KindLegend, edgeKey, layoutRadial } from "../components/GraphCanvas";
import { EdgeMeta } from "../components/DishGraph";
import { kindStyle } from "../lib/theme";
import { Badge, Button, Card, ScoreBar, Spinner } from "../components/ui";

type Pairing = { id: string; name: string; support: number; direct: boolean; paths: GPath[] };

export default function Explorer() {
  const [params, setParams] = useSearchParams();
  const center = params.get("node") || "ing:miso";
  const [q, setQ] = useState("");
  const [results, setResults] = useState<GNode[]>([]);
  const [nodes, setNodes] = useState<GNode[]>([]);
  const [edges, setEdges] = useState<GEdge[]>([]);
  const [pos, setPos] = useState<Record<string, { x: number; y: number }>>({});
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [sel, setSel] = useState<GNode | null>(null);
  const [info, setInfo] = useState<{ node: GNode; degree: Record<string, number> } | null>(null);
  const [edgeInfo, setEdgeInfo] = useState<GEdge | null>(null);
  const [pairings, setPairings] = useState<{ direct: Pairing[]; discovered: Pairing[] } | null>(null);
  const [hlPath, setHlPath] = useState<GPath | null>(null);
  const [similar, setSimilar] = useState<Similar[] | null>(null);
  const [simDiet, setSimDiet] = useState("");
  const [stats, setStats] = useState<Awaited<ReturnType<typeof api.stats>> | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => { api.stats().then(setStats).catch(() => {}); }, []);

  useEffect(() => {
    setLoading(true); setHlPath(null); setEdgeInfo(null);
    api.neighborhood(center, [], 44).then((r) => {
      setNodes(r.nodes); setEdges(r.edges); setPos(layoutRadial(r.nodes, center));
      const c = r.nodes.find((n) => n.id === center) || null;
      setSel(c);
    }).finally(() => setLoading(false));
    api.node(center).then(setInfo).catch(() => setInfo(null));
    setPairings(null);
    if (center.startsWith("ing:")) api.pairings(center).then((r) => setPairings(r as any)).catch(() => {});
  }, [center]);

  useEffect(() => {
    setSimilar(null);
    if (center?.startsWith("ing:")) api.similar(center, simDiet).then((r) => setSimilar(r.similar)).catch(() => {});
  }, [center, simDiet]);

  useEffect(() => {
    if (q.trim().length < 2) { setResults([]); return; }
    const t = setTimeout(() => api.graphSearch(q).then((r) => setResults(r.results.slice(0, 12))).catch(() => {}), 160);
    return () => clearTimeout(t);
  }, [q]);

  const go = (id: string) => { setQ(""); setResults([]); setParams({ node: id }); };

  const clickNode = (n: GNode) => {
    setSel(n); setEdgeInfo(null); setHlPath(null);
    api.node(n.id).then(setInfo).catch(() => {});
  };
  const expand = async () => {
    if (!sel) return;
    const r = await api.neighborhood(sel.id, [], 16);
    const origin = pos[sel.id] || { x: 0, y: 0 };
    const fresh = r.nodes.filter((n) => !nodes.some((m) => m.id === n.id));
    const base = Math.atan2(origin.y, origin.x);
    const p = { ...pos };
    fresh.forEach((n, i) => { const a = base + (i - (fresh.length - 1) / 2) * 0.28; p[n.id] = { x: origin.x + Math.cos(a) * 280, y: origin.y + Math.sin(a) * 280 }; });
    const em = new Map(edges.map((e) => [edgeKey(e), e])); r.edges.forEach((e) => em.set(edgeKey(e), e));
    setPos(p); setNodes([...nodes, ...fresh]); setEdges([...em.values()]);
  };
  const showPath = (path: GPath) => {
    // ensure all path nodes/edges are drawn
    const missing = path.nodes.filter((n) => !nodes.some((m) => m.id === n.id));
    if (missing.length) {
      const p = { ...pos };
      missing.forEach((n, i) => { const a = -Math.PI / 2 + (i - (missing.length - 1) / 2) * 0.4; p[n.id] = { x: Math.cos(a) * 620, y: Math.sin(a) * 620 }; });
      setPos(p); setNodes([...nodes, ...missing.map((n) => ({ ...n }))]);
    }
    const em = new Map(edges.map((e) => [edgeKey(e), e])); path.edges.forEach((e) => em.set(edgeKey(e), e));
    setEdges([...em.values()]); setHlPath(path); setSel(null);
    document.getElementById("explorer-graph")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const hl = useMemo(() => {
    if (hlPath) return { n: new Set(hlPath.nodes.map((n) => n.id)), e: new Set(hlPath.edges.map(edgeKey)) };
    if (sel && sel.id !== center) {
      const es = edges.filter((e) => e.source === sel.id || e.target === sel.id);
      return { n: new Set([sel.id, ...es.flatMap((e) => [e.source, e.target])]), e: new Set(es.map(edgeKey)) };
    }
    return null;
  }, [hlPath, sel, edges, center]);

  const kinds = Array.from(new Set(nodes.map((n) => n.kind)));
  const centerNode = nodes.find((n) => n.id === center);

  return (
    <main className="mx-auto max-w-[1500px] px-5 pb-20">
      <section data-tour="explorer" className="flex flex-wrap items-end justify-between gap-6 pt-10">
        <div>
          <p className="eyebrow">Food graph explorer</p>
          <h1 className="text-[30px] font-semibold tracking-tight text-cream-50 md:text-[36px]">Walk the graph</h1>
          <p className="mt-2 max-w-xl text-[14px] text-cream-400">Every node and relationship here lives in the Relate graph that powers invention. Search, click, expand, and trace how ingredients connect.</p>
        </div>
        {stats && (
          <div className="flex gap-6 font-mono text-[12px] text-cream-300">
            <div><div className="font-semibold tracking-tight text-[24px] text-cream-50">{stats.total_nodes.toLocaleString()}</div>nodes</div>
            <div><div className="font-semibold tracking-tight text-[24px] text-cream-50">{stats.total_relationships.toLocaleString()}</div>relationships</div>
            <div><div className="font-semibold tracking-tight text-[24px] text-cream-50">{Object.keys(stats.relationships).length}</div>edge types</div>
          </div>
        )}
      </section>

      <div className="relative mt-8 max-w-xl">
        <Search size={16} className="absolute left-4 top-1/2 -translate-y-1/2 text-cream-400" />
        <input aria-label="Search the food graph" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search ingredients, flavors, compounds, techniques, cuisines…"
          className="h-12 w-full rounded-full border border-cream-100/15 bg-coal-850 pl-11 pr-4 text-[14px] text-cream-100 placeholder:text-cream-400/70 focus:border-saffron-400/50 focus:outline-none" />
        {results.length > 0 && (
          <div className="absolute z-30 mt-2 w-full overflow-hidden rounded-lg border hairline bg-coal-850 shadow-lg">
            {results.map((r) => (
              <button key={r.id} type="button" onClick={() => go(r.id)} className="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-coal-800">
                <span className="text-[14px] text-cream-100">{r.name}</span>
                <span className="text-[11px] font-medium" style={{ color: kindStyle(r.kind).color }}>{kindStyle(r.kind).label}</span>
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-[12px]">
        {["ing:miso", "ing:mango", "fla:umami", "cpd:vanillin", "tec:fermentation", "cui:japanese", "ing:dark_chocolate"].map((id) => (
          <button key={id} type="button" onClick={() => go(id)} className="rounded-full border hairline px-3 py-1 text-cream-300 hover:border-cream-100/30">{id.split(":")[1].replace(/_/g, " ")}</button>
        ))}
      </div>

      <div id="explorer-graph" className="mt-6 scroll-mt-20 overflow-hidden rounded-lg border hairline bg-coal-950">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b hairline px-5 py-3">
          <KindLegend kinds={kinds} hidden={hidden} onToggle={(k) => { const h = new Set(hidden); h.has(k) ? h.delete(k) : h.add(k); setHidden(h); }} />
          <div className="flex items-center gap-2">
            {loading && <Spinner className="text-saffron-400" />}
            {(hlPath || (sel && sel.id !== center)) && <Button size="sm" variant="ghost" onClick={() => { setHlPath(null); setSel(centerNode || null); }}><X size={13} />Clear</Button>}
          </div>
        </div>
        <div className="grid lg:grid-cols-[1fr_340px]">
          <GraphCanvas nodes={nodes} edges={edges} positions={pos} highlightNodes={hl?.n} highlightEdges={hl?.e} hiddenKinds={hidden}
            selected={sel?.id} onNodeClick={clickNode} onEdgeClick={setEdgeInfo} height={680} minimap showLabels="highlighted" />
          <aside className="max-h-[680px] space-y-4 overflow-auto border-l hairline p-4 scroll-thin">
            {edgeInfo && (
              <div className="rounded-md border border-saffron-500/30 bg-coal-850 p-3 text-[12px]">
                <div className="eyebrow mb-1">Relationship</div>
                <div className="font-mono text-cream-100">{nodes.find((n) => n.id === edgeInfo.source)?.name} —{edgeInfo.type}→ {nodes.find((n) => n.id === edgeInfo.target)?.name}</div>
                <EdgeMeta e={edgeInfo} />
              </div>
            )}
            {sel && (
              <div className="rounded-md border hairline bg-coal-850 p-4">
                <div className="text-[11px] font-medium" style={{ color: kindStyle(sel.kind).color }}>{kindStyle(sel.kind).label}</div>
                <div className="font-semibold tracking-tight text-[20px] text-cream-50">{sel.name}</div>
                <div className="font-mono text-[11px] text-cream-400">{sel.id}</div>
                {info?.node.id === sel.id && <Props n={info.node} />}
                {info?.node.id === sel.id && (
                  <div className="mt-3 flex flex-wrap gap-1">
                    {Object.entries(info.degree).sort((a, b) => b[1] - a[1]).slice(0, 10).map(([k, v]) => (
                      <span key={k} className="rounded bg-coal-900 px-1.5 py-0.5 font-mono text-[11px] text-cream-400">{k.toLowerCase()} {v}</span>
                    ))}
                  </div>
                )}
                <div className="mt-3 flex gap-2">
                  <Button size="sm" variant="secondary" onClick={expand}><Expand size={13} />Expand</Button>
                  {sel.id !== center && <Button size="sm" variant="outline" onClick={() => go(sel.id)}>Re-center</Button>}
                </div>
              </div>
            )}
            <EvidenceLegend />
          </aside>
        </div>
      </div>

      {pairings && (
        <section className="mt-10 grid gap-6 lg:grid-cols-2">
          <PairList title={`Known pairings for ${centerNode?.name ?? ""}`} sub="Direct PAIRS_WITH or recipe co-occurrence edges, what a cookbook would tell you."
            items={pairings.direct} onPath={showPath} onGo={go} active={hlPath} />
          <PairList title="Discovered through the graph" sub="No direct edge: reached by multi-hop paths through flavors, compounds and bridge ingredients. This is where invention comes from."
            items={pairings.discovered} onPath={showPath} onGo={go} active={hlPath} accent />
        </section>
      )}

      {similar && (
        <Card className="mt-6 p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2"><h2 className="font-semibold tracking-tight text-[20px] text-cream-50">Plays a similar role</h2><Badge tone="green">vector + graph</Badge></div>
            <div className="flex gap-1.5">{[["", "Any"], ["vegan", "Vegan"], ["dairy_free", "Dairy-free"], ["gluten_free", "Gluten-free"], ["nut_free", "Nut-free"]].map(([v, l]) => (
              <button key={v} type="button" onClick={() => setSimDiet(v)}
                className={`rounded-full px-2.5 py-1 text-[11.5px] ${simDiet === v ? "bg-cream-50 text-coal-900" : "bg-coal-800 text-cream-300 hover:text-cream-100"}`}>{l}</button>))}</div>
          </div>
          <p className="mt-1 text-[12.5px] text-cream-400">Nearest neighbours in Relate's vector index over each ingredient's flavor, aroma, texture, compound and role profile, then filtered by diet and re-ranked with graph evidence: a documented <span className="font-mono">REPLACES</span> swap, and the traits both share. Good for substitutions.</p>
          <div className="mt-4 grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
            {similar.length === 0 && <p className="text-[13px] text-cream-400">Nothing similar passes that filter.</p>}
            {similar.map((x) => (
              <button key={x.id} type="button" onClick={() => go(x.id)} className="rounded-md border hairline bg-coal-900/50 p-3 text-left hover:border-cream-100/20">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[14.5px] text-cream-100">{x.name}</span>
                  <span className="font-mono text-[11px] text-forest-300">{Math.round(x.similarity * 100)}%</span>
                </div>
                <div className="mt-1 text-[11.5px] text-cream-400">{x.documented_swap && <span className="text-saffron-300">documented swap · </span>}
                  {x.curated === false && <span className="text-cream-500">dataset · </span>}
                  {x.shared_traits.length ? `shares ${x.shared_traits.join(", ").toLowerCase()}` : x.category}</div>
              </button>))}
          </div>
        </Card>
      )}

      <Analyzer />
    </main>
  );
}

function PairList({ title, sub, items, onPath, onGo, active, accent }: {
  title: string; sub: string; items: Pairing[]; onPath: (p: GPath) => void; onGo: (id: string) => void; active: GPath | null; accent?: boolean;
}) {
  return (
    <Card className="p-6">
      <div className="flex items-center gap-2"><h2 className="font-semibold tracking-tight text-[20px] text-cream-50">{title}</h2>{accent && <Badge tone="saffron">multi-hop</Badge>}</div>
      <p className="mt-1 text-[12.5px] text-cream-400">{sub}</p>
      <div className="mt-4 space-y-3">
        {items.length === 0 && <p className="text-[13px] text-cream-400">None found.</p>}
        {items.map((it) => (
          <div key={it.id} className="rounded-md border hairline bg-coal-900/50 p-3">
            <div className="flex items-center justify-between">
              <button type="button" onClick={() => onGo(it.id)} className="text-[15px] text-cream-100 hover:text-saffron-300">{it.name}</button>
              <span className="font-mono text-[11px] text-cream-400">support {Math.round(it.support * 100)}</span>
            </div>
            <div className="mt-2 space-y-1">
              {it.paths.slice(0, 2).map((p, i) => (
                <button key={i} type="button" onClick={() => onPath(p)}
                  className={`block w-full rounded-md px-2 py-1 text-left font-mono text-[11px] leading-snug transition-colors ${active === p ? "bg-saffron-400/15 text-saffron-200" : "text-cream-300 hover:bg-coal-800"}`}>
                  <span className="text-cream-400">{p.label}: </span>{p.text}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function Props({ n }: { n: GNode }) {
  const keys = ["source", "category", "description", "aroma", "season", "compound_class", "region", "difficulty", "commonness", "recipe_count", "recipe_prevalence", "dataset_compound_count", "allergens", "diets", "derived_from", "cas", "kind"];
  return (
    <dl className="mt-3 space-y-1 text-[12px]">
      {n.curated === false && <p className="rounded-md border border-saffron-500/40 px-2 py-1 text-[11.5px] text-saffron-300">
        Imported from the Ahn et al. flavor-network dataset. Flavors and roles are inferred from molecule-similar curated
        ingredients; allergens are unverified, so it is excluded whenever an allergy filter is on.</p>}
      {keys.filter((k) => n[k] != null && n[k] !== "" && !(Array.isArray(n[k]) && !n[k].length)).map((k) => (
        <div key={k} className="flex gap-2"><dt className="w-24 shrink-0 text-cream-400">{k.replace(/_/g, " ")}</dt>
          <dd className="text-cream-200">{Array.isArray(n[k]) ? n[k].join(", ").replace(/_/g, " ") : String(n[k])}</dd></div>
      ))}
    </dl>
  );
}

/** Ad-hoc compatibility check: pick any ingredients, see score + graph paths between each pair. */
function Analyzer() {
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState<{ id: string; name: string }[]>([]);
  const [picked, setPicked] = useState<{ id: string; name: string }[]>([{ id: "ing:mango", name: "Mango" }, { id: "ing:mushroom", name: "Mushroom (cremini)" }]);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (q.length < 2) { setOpts([]); return; }
    const t = setTimeout(() => api.search(q).then((r) => setOpts(r.results.slice(0, 8))), 150);
    return () => clearTimeout(t);
  }, [q]);
  const run = async () => { setBusy(true); try { setRes(await api.compatibility(picked.map((p) => p.id))); } finally { setBusy(false); } };

  return (
    <Card className="mt-10 p-6">
      <div className="flex items-center gap-2"><FlaskConical size={18} className="text-saffron-300" /><h2 className="font-semibold tracking-tight text-[20px] text-cream-50">Compatibility analyzer</h2></div>
      <p className="mt-1 text-[12.5px] text-cream-400">Pick 2–6 ingredients. FoodForge scores them with the same graph engine used for invention and shows the paths that connect each pair.</p>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {picked.map((p) => (
          <span key={p.id} className="flex items-center gap-1 rounded-full bg-coal-700 px-3 py-1 text-[13px] text-cream-100">
            {p.name}<button type="button" aria-label={`Remove ${p.name}`} onClick={() => setPicked(picked.filter((x) => x.id !== p.id))}><X size={12} /></button>
          </span>
        ))}
        <div className="relative">
          <input aria-label="Add ingredient" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Add ingredient…"
            className="h-9 w-48 rounded-full border border-cream-100/15 bg-white px-4 text-[13px] text-cream-100 focus:outline-none" />
          {opts.length > 0 && (
            <div className="absolute z-20 mt-1 w-56 rounded-md border hairline bg-coal-850 shadow-xl">
              {opts.map((o) => (
                <button key={o.id} type="button" className="block w-full px-3 py-1.5 text-left text-[13px] text-cream-200 hover:bg-coal-800"
                  onClick={() => { if (!picked.some((p) => p.id === o.id) && picked.length < 6) setPicked([...picked, o]); setQ(""); setOpts([]); }}>{o.name}</button>
              ))}
            </div>
          )}
        </div>
        <Button onClick={run} disabled={picked.length < 2 || busy}>{busy ? <Spinner /> : null}Analyze</Button>
      </div>
      {res && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[300px_1fr]">
          <div className="space-y-2.5">
            <div className="font-semibold tracking-tight text-[28px] text-cream-50">{Math.round(res.compatibility.compatibility * 100)}<span className="text-lg text-cream-400">/100</span></div>
            <div className="text-[11px] text-cream-400">{res.compatibility.label}</div>
            {Object.entries(res.compatibility.subscores as Record<string, number>).map(([k, v]) => <ScoreBar key={k} label={k} value={v} color="#2e8a5a" />)}
            {res.novelty && <div className="pt-2 text-[12.5px] text-cream-300">Novelty: <span className="text-ember-300">{res.novelty.label}</span> ({Math.round(res.novelty.novelty * 100)})</div>}
          </div>
          <div className="space-y-3">
            {res.pair_paths.map((pp: any, i: number) => (
              <div key={i} className="rounded-md border hairline bg-coal-900/50 p-3">
                <div className="text-[13px] text-cream-100">{picked.find((p) => p.id === pp.a)?.name ?? pp.a} × {picked.find((p) => p.id === pp.b)?.name ?? pp.b}</div>
                {pp.paths.length === 0 && <div className="text-[12px] text-ember-300">No supporting path found in the graph.</div>}
                {pp.paths.slice(0, 3).map((p: GPath, j: number) => (
                  <div key={j} className="mt-1 font-mono text-[11px] text-cream-300"><span className="text-cream-400">{p.label}: </span>{p.text}</div>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
