import { useEffect, useMemo } from "react";
import {
  Background, BackgroundVariant, Controls, Edge, Handle, MarkerType, MiniMap, Node, NodeProps, Position, ReactFlow,
  ReactFlowProvider, useReactFlow,
} from "@xyflow/react";
import type { GEdge, GNode } from "../lib/api";
import { kindStyle } from "../lib/theme";

export const edgeKey = (e: GEdge) => `${e.source}|${e.type}|${e.target}`;

const EVIDENCE_COLOR: Record<string, string> = {
  documented: "#5fb3ad", dataset: "#e6b84f", culinary: "#5f9c76", principle: "#b8aa8f",
  derived: "#dc8160", hypothesis: "#dc8160", generated: "#57503f", user: "#b8aa8f",
};

type NodeData = { node: GNode; dim: boolean; hot: boolean; selected: boolean };

function EntityNode({ data }: NodeProps<Node<NodeData>>) {
  const { node, dim, hot, selected } = data;
  const st = kindStyle(node.kind);
  const isDish = node.kind === "Creation";
  return (
    <div
      className="rounded-full border px-3 py-1.5 text-[12px] shadow-lg transition-all duration-300"
      style={{
        background: isDish ? "#f4efe6" : st.bg, color: isDish ? "#161410" : st.color,
        borderColor: selected ? "#f4efe6" : hot ? st.color : `${st.color}44`,
        opacity: dim ? 0.18 : 1, boxShadow: hot ? `0 0 0 3px ${st.color}22, 0 8px 24px #0008` : undefined,
        fontWeight: isDish || node.anchor ? 600 : 500, fontFamily: isDish ? "Fraunces, serif" : undefined,
        fontSize: isDish ? 14 : undefined, maxWidth: 200,
      }}
      title={`${st.label}: ${node.name}`}
    >
      <Handle type="target" position={Position.Top} className="!opacity-0 !pointer-events-none" style={{ top: "50%" }} />
      <div className="flex items-center gap-1.5 whitespace-nowrap">
        {!isDish && <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: st.color }} />}
        <span className="truncate">{node.name}</span>
        {node.anchor && <span className="ml-0.5 rounded-full bg-saffron-400/20 px-1.5 text-[9px] text-saffron-300">yours</span>}
      </div>
      <Handle type="source" position={Position.Bottom} className="!opacity-0 !pointer-events-none" style={{ top: "50%" }} />
    </div>
  );
}
const nodeTypes = { entity: EntityNode };

// ------------------------------------------------------------------ layouts
const COMPONENT_ORDER = ["base", "protein", "vegetable", "dessert", "sauce", "fat", "acid", "aromatic", "crunch", "garnish"];

function circMean(angles: number[]) {
  const x = angles.reduce((s, a) => s + Math.cos(a), 0), y = angles.reduce((s, a) => s + Math.sin(a), 0);
  return Math.atan2(y, x);
}

function spreadRing(items: { id: string; angle: number }[], r: number, minGap = 150) {
  // nudge items on the same ring apart so pills never overlap
  const gap = minGap / r;
  const sorted = [...items].sort((a, b) => a.angle - b.angle);
  for (let pass = 0; pass < 40; pass++) {
    let moved = false;
    for (let i = 0; i < sorted.length; i++) {
      const a = sorted[i], b = sorted[(i + 1) % sorted.length];
      if (sorted.length < 2) break;
      let d = b.angle - a.angle;
      if (i === sorted.length - 1) d += Math.PI * 2;
      if (d < gap) {
        const push = (gap - d) / 2 + 0.001;
        a.angle -= push; b.angle += push; moved = true;
      }
    }
    if (!moved) break;
  }
  return Object.fromEntries(sorted.map((s) => [s.id, { x: Math.cos(s.angle) * r, y: Math.sin(s.angle) * r }]));
}

export function layoutDish(nodes: GNode[], edges: GEdge[], dishNode: string) {
  const pos: Record<string, { x: number; y: number }> = { [dishNode]: { x: 0, y: 0 } };
  const dishIngs = nodes.filter((n) => n.kind === "Ingredient" && n.component)
    .sort((a, b) => COMPONENT_ORDER.indexOf(a.component!) - COMPONENT_ORDER.indexOf(b.component!));
  const ingAngle: Record<string, number> = {};
  dishIngs.forEach((n, i) => (ingAngle[n.id] = (i / dishIngs.length) * Math.PI * 2 - Math.PI / 2));
  const rIng = Math.max(300, dishIngs.length * 42);
  Object.assign(pos, spreadRing(dishIngs.map((n) => ({ id: n.id, angle: ingAngle[n.id] })), rIng, 170));
  const nb: Record<string, string[]> = {};
  edges.forEach((e) => { (nb[e.source] ||= []).push(e.target); (nb[e.target] ||= []).push(e.source); });
  const comps = nodes.filter((n) => n.kind === "Component");
  Object.assign(pos, spreadRing(comps.map((c) => ({
    id: c.id, angle: circMean((nb[c.id] || []).filter((x) => x in ingAngle).map((x) => ingAngle[x])) || 0,
  })), rIng * 0.48, 130));
  const rest = nodes.filter((n) => !(n.id in pos));
  const ringOf = (n: GNode) => (n.kind === "Technique" ? 1.42 : n.kind === "Ingredient" ? 2.05 : 1.75);
  const rings: Record<string, { id: string; angle: number }[]> = {};
  rest.forEach((n) => {
    const linked = (nb[n.id] || []).filter((x) => x in ingAngle).map((x) => ingAngle[x]);
    const second = (nb[n.id] || []).flatMap((x) => nb[x] || []).filter((x) => x in ingAngle).map((x) => ingAngle[x]);
    const angle = linked.length ? circMean(linked) : second.length ? circMean(second) : Math.random() * Math.PI * 2;
    (rings[ringOf(n)] ||= []).push({ id: n.id, angle });
  });
  Object.entries(rings).forEach(([k, items]) => Object.assign(pos, spreadRing(items, rIng * Number(k), 165)));
  return pos;
}

export function layoutRadial(nodes: GNode[], center: string) {
  const pos: Record<string, { x: number; y: number }> = { [center]: { x: 0, y: 0 } };
  const others = nodes.filter((n) => n.id !== center).sort((a, b) => a.kind.localeCompare(b.kind) || a.name.localeCompare(b.name));
  const inner = others.slice(0, 22), outer = others.slice(22);
  const r1 = Math.max(260, inner.length * 30), r2 = r1 + 200;
  inner.forEach((n, i) => { const a = (i / inner.length) * Math.PI * 2; pos[n.id] = { x: Math.cos(a) * r1, y: Math.sin(a) * r1 }; });
  outer.forEach((n, i) => { const a = (i / outer.length) * Math.PI * 2 + 0.1; pos[n.id] = { x: Math.cos(a) * r2, y: Math.sin(a) * r2 }; });
  return pos;
}

// ------------------------------------------------------------------ component
export interface GraphCanvasProps {
  nodes: GNode[];
  edges: GEdge[];
  positions: Record<string, { x: number; y: number }>;
  highlightNodes?: Set<string> | null;
  highlightEdges?: Set<string> | null;
  edgeTone?: Record<string, "added" | "removed">;
  selected?: string | null;
  hiddenKinds?: Set<string>;
  showLabels?: "all" | "highlighted";
  onNodeClick?: (n: GNode) => void;
  onEdgeClick?: (e: GEdge) => void;
  height?: number | string;
  minimap?: boolean;
}

function Inner(p: GraphCanvasProps) {
  const { fitView } = useReactFlow();
  const visible = useMemo(() => p.nodes.filter((n) => !p.hiddenKinds?.has(n.kind)), [p.nodes, p.hiddenKinds]);
  const visibleIds = useMemo(() => new Set(visible.map((n) => n.id)), [visible]);
  const rfNodes: Node<NodeData>[] = useMemo(() => visible.map((n) => {
    const hot = !p.highlightNodes || p.highlightNodes.has(n.id);
    return {
      id: n.id, type: "entity", position: p.positions[n.id] || { x: 0, y: 0 }, origin: [0.5, 0.5] as [number, number],
      data: { node: n, dim: !!p.highlightNodes && !hot, hot: !!p.highlightNodes && hot, selected: p.selected === n.id },
    };
  }), [visible, p.positions, p.highlightNodes, p.selected]);

  const rfEdges: Edge[] = useMemo(() => p.edges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target)).map((e) => {
    const k = edgeKey(e);
    const hot = !p.highlightEdges || p.highlightEdges.has(k);
    const tone = p.edgeTone?.[k];
    const col = tone === "added" ? "#8fbf9f" : tone === "removed" ? "#dc8160" : EVIDENCE_COLOR[e.evidence || "culinary"] || "#57503f";
    const showLabel = p.showLabels === "all" || (!!p.highlightEdges && hot) || !!tone;
    return {
      id: k, source: e.source, target: e.target, type: "default",
      label: showLabel ? e.type.toLowerCase().replace(/_/g, " ") : undefined,
      animated: (!!p.highlightEdges && hot) || tone === "added",
      style: {
        stroke: col, strokeWidth: hot && p.highlightEdges ? 2.4 : 1.2, opacity: p.highlightEdges && !hot ? 0.07 : 0.85,
        strokeDasharray: tone === "removed" || e.evidence === "hypothesis" || e.evidence === "derived" ? "5 4" : undefined,
      },
      markerEnd: { type: MarkerType.ArrowClosed, color: col, width: 14, height: 14 },
      data: e as any,
    };
  }), [p.edges, visibleIds, p.highlightEdges, p.edgeTone, p.showLabels]);

  useEffect(() => { const t = setTimeout(() => fitView({ padding: 0.15, duration: 500 }), 60); return () => clearTimeout(t); },
    [p.nodes.length, fitView]);

  return (
    <ReactFlow
      nodes={rfNodes} edges={rfEdges} nodeTypes={nodeTypes} fitView minZoom={0.15} maxZoom={2.2}
      nodesConnectable={false} proOptions={{ hideAttribution: true }}
      onNodeClick={(_, n) => p.onNodeClick?.((n.data as NodeData).node)}
      onEdgeClick={(_, e) => p.onEdgeClick?.(e.data as unknown as GEdge)}
    >
      <Background variant={BackgroundVariant.Dots} gap={26} size={1} color="#2e2a22" />
      <Controls showInteractive={false} position="bottom-right" />
      {p.minimap && <MiniMap pannable zoomable nodeColor={(n) => kindStyle((n.data as NodeData).node.kind).color} maskColor="#0f0e0cbb" />}
    </ReactFlow>
  );
}

export default function GraphCanvas(p: GraphCanvasProps) {
  return (
    <div style={{ height: p.height ?? 560 }} className="relative w-full">
      <ReactFlowProvider><Inner {...p} /></ReactFlowProvider>
    </div>
  );
}

export function KindLegend({ kinds, hidden, onToggle }: { kinds: string[]; hidden?: Set<string>; onToggle?: (k: string) => void }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {kinds.map((k) => {
        const st = kindStyle(k);
        const off = hidden?.has(k);
        return (
          <button key={k} onClick={() => onToggle?.(k)} type="button"
            className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition-opacity"
            style={{ borderColor: `${st.color}40`, color: st.color, opacity: off ? 0.35 : 1 }}>
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: st.color }} />{st.label}
          </button>
        );
      })}
    </div>
  );
}

export function EvidenceLegend() {
  const items: [string, string, boolean?][] = [
    ["documented", "Documented food science"], ["dataset", "Recipe dataset (57k recipes)"], ["culinary", "Curated culinary knowledge"],
    ["principle", "Culinary principle"], ["hypothesis", "Hypothesis / derived", true],
  ];
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-cream-400">
      {items.map(([k, l, dashed]) => (
        <span key={k} className="flex items-center gap-1.5">
          <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke={EVIDENCE_COLOR[k]} strokeWidth="2" strokeDasharray={dashed ? "4 3" : undefined} /></svg>{l}
        </span>
      ))}
    </div>
  );
}
