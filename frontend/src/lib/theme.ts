import type { NodeKind } from "./api";

// One color per ontology category, shared by the graph, legends and badges.
export const KIND_STYLE: Record<string, { color: string; bg: string; label: string }> = {
  Creation: { color: "#111110", bg: "#ffffff", label: "Dish" },
  Dish: { color: "#7a4b00", bg: "#fdf3e1", label: "Reference dish" },
  Ingredient: { color: "#1d6b42", bg: "#ecf6f0", label: "Ingredient" },
  Flavor: { color: "#8a5600", bg: "#fbf1dc", label: "Flavor" },
  Texture: { color: "#4d4c47", bg: "#f1f1ef", label: "Texture" },
  Technique: { color: "#a3260f", bg: "#fcece7", label: "Technique" },
  Cuisine: { color: "#5c3f7d", bg: "#f2edf8", label: "Cuisine" },
  Compound: { color: "#0f6f69", bg: "#e6f4f3", label: "Compound" },
  Molecule: { color: "#13827a", bg: "#eef7f6", label: "Flavor molecule (dataset)" },
  Component: { color: "#4d4c47", bg: "#f6f6f4", label: "Dish component" },
  Role: { color: "#64625c", bg: "#f6f6f4", label: "Culinary role" },
  Diet: { color: "#64625c", bg: "#f6f6f4", label: "Diet" },
  Equipment: { color: "#64625c", bg: "#f6f6f4", label: "Equipment" },
  Entity: { color: "#64625c", bg: "#f6f6f4", label: "Entity" },
};
export const kindStyle = (k?: NodeKind | string) => KIND_STYLE[k || "Entity"] ?? KIND_STYLE.Entity;

export const EVIDENCE_STYLE: Record<string, { label: string; cls: string }> = {
  documented: { label: "Documented science", cls: "text-tealish-400 border-tealish-500/40" },
  dataset: { label: "Recipe dataset", cls: "text-saffron-300 border-saffron-500/40" },
  culinary: { label: "Culinary knowledge", cls: "text-forest-300 border-forest-500/40" },
  principle: { label: "Culinary principle", cls: "text-cream-300 border-cream-400/30" },
  derived: { label: "Derived hypothesis", cls: "text-ember-300 border-ember-500/40" },
  hypothesis: { label: "Hypothesis", cls: "text-ember-300 border-ember-500/40" },
  generated: { label: "Invention structure", cls: "text-cream-400 border-cream-400/20" },
  user: { label: "User", cls: "text-cream-300 border-cream-400/20" },
};

// Ingredient category -> plate colors for the procedural "plating" illustration.
export const CATEGORY_COLORS: Record<string, string[]> = {
  fruit: ["#e9a23b", "#f2c14e", "#d9653b"], vegetable: ["#5f9c76", "#7fae5b", "#a23f3a"], mushroom: ["#8a6a4f", "#a98463"],
  allium: ["#e7dcc0", "#c9a7c7"], herb: ["#4f8f5a", "#6fb06f"], spice: ["#c0632b", "#d99a2b", "#8a3b22"],
  dairy: ["#f3ecd9", "#efe3c2"], egg: ["#f6d36b", "#f3ecd9"], poultry: ["#d7a36f"], meat: ["#8a3b2e", "#a4523f"],
  seafood: ["#f0a07a", "#f3c0a6"], soy: ["#efe7cf"], legume: ["#c79a4a", "#b5823b"], fermented: ["#7a4a24", "#a0612d"],
  condiment: ["#5b2a1e", "#3b1c14"], seaweed: ["#1f3a2c", "#2b4a36"], grain: ["#efe3c2", "#e3d1a3"], nut: ["#b9874f", "#d2a86a"],
  seed: ["#d8c08a", "#2b2a26"], oil: ["#c9b04a"], sweetener: ["#b8742d"], chocolate: ["#4a2b1d", "#5b3424"],
  beverage: ["#3b2418", "#7da35a"], flower: ["#e7a1b0"], plant_milk: ["#f4efe6"],
};

export const pct = (x: number) => `${Math.round(x * 100)}`;
export const SUBSCORE_LABEL: Record<string, string> = {
  flavor_coherence: "Flavor coherence", graph_strength: "Graph connection", technique_compat: "Technique fit",
  texture_balance: "Texture balance", cuisine_coherence: "Cuisine coherence", feasibility: "Practical feasibility",
};
