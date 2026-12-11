// Thin client for the FoodForge FastAPI backend (proxied at /api in dev).
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "";

// Many households share one FoodForge store; every request names the active one.
export const getHousehold = () => localStorage.getItem("ff-household") || "me";
export const setHousehold = (h: string) => localStorage.setItem("ff-household", h.trim().toLowerCase() || "me");

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "content-type": "application/json", "X-Household": getHousehold(), ...(init?.headers || {}) },
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch {}
    throw new Error(msg);
  }
  return r.json();
}

export type NodeKind =
  | "Ingredient" | "Flavor" | "Texture" | "Technique" | "Cuisine" | "Compound" | "Molecule" | "Component"
  | "Role" | "Diet" | "Dish" | "Creation" | "Equipment" | "Entity";

export interface GNode { id: string; name: string; kind: NodeKind; anchor?: boolean; component?: string; [k: string]: any }
export interface GEdge {
  source: string; target: string; type: string; strength?: number; confidence?: number;
  evidence?: string; evidence_source?: string; notes?: string; provenance?: string; count?: number; lift?: number;
  shared_compounds?: number; path_id?: string;
}
export interface GPath { id: string; kind: string; label: string; nodes: { id: string; name: string; kind: NodeKind }[]; edges: GEdge[]; score: number; text: string; evidence: string[] }

export interface DishIngredient {
  id: string; name: string; category: string; component: string; technique: string; technique_name: string;
  anchor: boolean; quantity: string; prep?: string; allergens: string[]; diets: string[];
}
export interface Dish {
  id: string; name: string; description: string; cuisine_inspiration: string; cuisines: string[]; cuisine_names: string[];
  creativity: number; creativity_name: string;
  ingredients: DishIngredient[]; pantry?: any[];
  scores: { compatibility: number; novelty: number; flavor_coherence: number; graph_support: number };
  compatibility: {
    compatibility: number; subscores: Record<string, number>; weights: Record<string, number>;
    flavor_vector: Record<string, number>; flavor_rules_hit: { a: string; b: string; type: string; strength: number; weight: number }[];
    textures: string[]; texture_contrasts: string[][]; pairs: any[]; label: string; minutes: number; difficulty: number;
  };
  novelty: { novelty: number; label: string; signals: Record<string, number>; explanation: string; caveat: string;
    closest_reference_dish?: string; closest_reference_similarity?: number };
  difficulty: string; minutes: number; paths: GPath[];
  substitutions: { for: string; for_id: string; use: string; use_id: string; notes: string; diet: string }[];
  dietary: { suitable_for: string[]; allergens: string[] };
  instructions: string[]; plating: string; flavor_profile_text: string; texture_profile_text: string;
  why_it_works: { text: string; path_ids: string[] }[]; recipe_components: any[];
  graph: { nodes: GNode[]; edges: GEdge[]; dish_node: string };
  generator: string; request: any; parent_id?: string; remix?: { modifier: string; label: string };
  coverage?: { used: string[]; missing: string[]; of: number };
  shopping_list?: { id: string; name: string; swap_from_your_kitchen?: { id: string; name: string; similarity: number; shared_traits: string[] } }[];
  staples?: string[]; rating?: number;
  feedback?: { score: number; pairs: number; liked: [string, string, number][]; disliked: [string, string, number][] };
}
export interface Similar { id: string; name: string; category: string; curated?: boolean; similarity: number; documented_swap: boolean; shared_traits: string[]; rank: number }
export interface TraceStep { step: string; ms: number; [k: string]: any }
export interface GenerateResponse {
  request: any; dishes: Dish[]; rejected: { ingredients: string[]; compatibility: number; novelty: number; reasons: string[] }[];
  trace: TraceStep[]; graph_queries: { count: number; total_ms: number; queries: { tag: string; ms: number; rows: number; cypher: string }[] };
  elapsed_ms: number;
  unrecognised?: { text: string; did_you_mean: string | null }[];
  warnings?: string[];
}
export interface RemixResponse {
  original_id: string; dish: Dish; alternatives: Dish[];
  diff: { ingredients_added: string[]; ingredients_removed: string[]; ingredients_kept: string[];
    edges_added: GEdge[]; edges_removed: GEdge[]; edges_kept: GEdge[]; score_delta: Record<string, number> };
  trace: TraceStep[]; graph_queries: GenerateResponse["graph_queries"];
}
export interface Meta {
  cuisines: { id: string; name: string; region: string }[]; diets: { id: string; name: string }[];
  equipment: { id: string; name: string }[]; flavors: { id: string; name: string; kind: string }[];
  textures: { id: string; name: string }[]; techniques: { id: string; name: string; difficulty: number }[];
  allergens: string[]; creativity_levels: { level: number; name: string; description: string }[];
  meal_types: string[]; evidence_tiers: Record<string, string>; weights: Record<string, number>;
  remixes: Record<string, string>; llm: string;
}
export interface IngredientLite { id: string; name: string; category?: string; diets?: string[]; allergens?: string[]; culinary_role?: string }

export interface PathLite { id?: string; kind: string; label: string; text: string; score: number; evidence: string[] }
export interface SwapOption { id: string; name: string; score: number; documented_swap: string | null; profile_similarity: number;
  same_roles: string[]; shared_traits: string[]; shared_molecules: number; fits_rest_of_recipe: number; curated: boolean; adds_allergens: string[] }
export interface ProofPath {
  kind: "allergen" | "diet"; allergen?: string; diet?: string; hops: number; hidden: boolean; certainty: "always" | "often";
  nodes: { id: string | null; name: string }[]; rels: { type: string; certainty: string; note: string | null; source?: string | null }[]; text: string;
  ingredient?: { id: string; name: string };
}
export interface Rebuilt {
  replace: { id: string; name: string }; because: string; proof: ProofPath[]; made_with: string[];
  leave_out: { id: string; name: string }[]; summary: string; recipe: AdaptResult;
}
export interface CheckResult {
  verdict: "safe" | "unsafe" | "unverified"; safe: boolean; constraints: { diets: string[]; allergens: string[] };
  unsafe: { id: string; name: string; because: string; hidden: boolean; proof: ProofPath[] }[];
  flagged_unknown: { text: string; because: string; note: string }[]; unknown: string[];
  checked: { id: string; name: string; made_with: string[] }[]; query: string;
}
export interface MadeOf {
  food: string; id: string; found: boolean; composite: boolean; diets: string[];
  made_with: { chain: string[]; certainty: string; note: string; source?: string | null }[]; source_url?: string | null; allergens: Record<string, string[]>;
}
export interface AdaptResult {
  constraints: { diets: string[]; allergens: string[]; avoid: string[] };
  proof: ProofPath[]; hidden_allergens: ProofPath[]; rebuilt: Rebuilt[];
  kept: { id: string; name: string }[]; result: { id: string; name: string }[]; unknown: string[];
  swaps: { replace: { id: string; name: string }; because: string; with: SwapOption; alternatives: SwapOption[]; paths: PathLite[]; why: string; proof: ProofPath[] }[];
  removed: { id: string; name: string; because: string; note: string; proof: ProofPath[] }[]; warnings: string[];
  status: "safe" | "unverified" | "unsafe"; verified: boolean;
  flagged_unknown: { text: string; because: string; note: string }[];
}
export interface RecipeAnalysis {
  ingredients: { id: string; name: string }[]; unrecognised: { text: string; did_you_mean: string | null }[];
  compatibility: { compatibility: number; minutes?: number }; novelty: { novelty: number; label: string };
  why_it_works: { a: string; b: string; paths: PathLite[] }[];
  twists: { id: string; name: string; support: number; path: PathLite }[];
  safe_version: AdaptResult | null; constraints: { diets: string[]; allergens: string[] };
}
export interface ProfileItem { id: string; name: string; score?: number; source?: string }
export interface Profile { id: string; name: string; allergens: string[]; diets: string[]; likes: ProfileItem[]; dislikes: ProfileItem[]; pantry: ProfileItem[] }
export interface UserEdge { a: string; a_name: string; b: string; b_name: string; relation: string; note: string }

export interface KeyInfo { required: boolean; stable: boolean; scheme: string; max_days: number }
export interface IssuedKey extends KeyInfo { key: string; id: string; label: string; household: string | null; issued_at: number; expires_at: number | null }

export const api = {
  keyInfo: () => req<KeyInfo>("/api/keys/info"),
  createKey: (body: { label: string; household?: string; days: number }) => req<IssuedKey>("/api/keys", { method: "POST", body: JSON.stringify(body) }),
  verifyKey: (key: string) => req<{ valid: boolean; label: string; household: string | null; expires_at: number | null }>("/api/keys/verify", { headers: { authorization: `Bearer ${key}` } }),
  benchmark: () => req<any>("/api/benchmark"),
  adapt: (body: any) => req<AdaptResult>("/api/adapt", { method: "POST", body: JSON.stringify(body) }),
  check: (body: any) => req<CheckResult>("/api/check", { method: "POST", body: JSON.stringify(body) }),
  madeOf: (food: string) => req<MadeOf>(`/api/made-of?food=${encodeURIComponent(food)}`),
  analyzeRecipe: (body: any) => req<RecipeAnalysis>("/api/recipe/analyze", { method: "POST", body: JSON.stringify(body) }),
  profile: () => req<Profile>("/api/profile"),
  households: () => req<{ households: { household: string; name: string; allergens: string[]; diets: string[]; preferences: number }[] }>("/api/households"),
  updateProfile: (body: any) => req<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(body) }),
  userPairings: () => req<{ edges: UserEdge[] }>("/api/graph/user-pairings"),
  addPairing: (a: string, b: string, relation: string) => req<{ edges: UserEdge[] }>("/api/graph/user-pairings", { method: "POST", body: JSON.stringify({ a, b, relation }) }),
  removePairing: (a: string, b: string) => req<{ edges: UserEdge[] }>(`/api/graph/user-pairings?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`, { method: "DELETE" }),
  health: () => req<{ status: string; nodes: number; llm: string; graph_backend: string; persistent?: boolean }>("/api/health"),
  meta: () => req<Meta>("/api/meta"),
  stats: () => req<{ nodes: Record<string, number>; relationships: Record<string, number>; total_nodes: number; total_relationships: number }>("/api/graph/stats"),
  ingredients: () => req<{ ingredients: IngredientLite[] }>("/api/ingredients"),
  search: (q: string) => req<{ results: IngredientLite[] }>(`/api/ingredients/search?q=${encodeURIComponent(q)}`),
  suggest: (ids: string[], diets: string[]) =>
    req<{ suggestions: { id: string; name: string; reason: string; support: number; pattern?: string }[] }>(
      `/api/ingredients/suggest?ids=${encodeURIComponent(ids.join(","))}&diets=${encodeURIComponent(diets.join(","))}&limit=8`),
  parse: (text: string) => req<any>("/api/parse", { method: "POST", body: JSON.stringify({ text }) }),
  generate: (body: any) => req<GenerateResponse>("/api/generate", { method: "POST", body: JSON.stringify(body) }),
  dish: (id: string) => req<Dish>(`/api/dishes/${id}`),
  remix: (id: string, modifier: string, cuisine?: string) =>
    req<RemixResponse>(`/api/dishes/${id}/remix`, { method: "POST", body: JSON.stringify({ modifier, cuisine }) }),
  rate: (id: string, rating: 1 | -1) => req<{ rating: number; pairs_updated: number; dish_rating: number }>(`/api/dishes/${id}/rate`, { method: "POST", body: JSON.stringify({ rating }) }),
  save: (dish_id: string) => req<{ saved: boolean; id: string }>("/api/creations", { method: "POST", body: JSON.stringify({ dish_id }) }),
  creations: () => req<{ creations: { id: string; name: string; saved_at: number; novelty: number; compatibility: number; cuisine: string; ingredients: string[]; plate: DishIngredient[] }[] }>("/api/creations"),
  deleteCreation: (id: string) => req(`/api/creations/${id}`, { method: "DELETE" }),
  graphSearch: (q: string) => req<{ results: GNode[] }>(`/api/graph/search?q=${encodeURIComponent(q)}`),
  neighborhood: (id: string, types: string[] = [], limit = 40) =>
    req<{ center: string; nodes: GNode[]; edges: GEdge[] }>(
      `/api/graph/node/${encodeURIComponent(id)}/neighborhood?limit=${limit}${types.length ? `&types=${types.join(",")}` : ""}`),
  node: (id: string) => req<{ node: GNode; degree: Record<string, number> }>(`/api/graph/node/${encodeURIComponent(id)}`),
  similar: (id: string, diets = "") => req<{ ingredient: string; similar: Similar[] }>(`/api/graph/similar/${encodeURIComponent(id)}?limit=8&diets=${diets}`),
  impossiblePairs: () => req<{ pairs: { a: string; a_name: string; b: string; b_name: string; strength: number }[] }>("/api/graph/impossible-pairs?limit=12"),
  pairings: (id: string) => req<{ direct: any[]; discovered: any[]; pattern_counts: Record<string, number> }>(`/api/graph/pairings/${encodeURIComponent(id)}?limit=10`),
  referenceDishes: () => req<{ dishes: { id: string; name: string; ingredients: string[]; cuisines: string[] }[] }>("/api/graph/dishes"),
  compatibility: (ingredients: string[], cuisines: string[] = []) =>
    req<any>("/api/compatibility", { method: "POST", body: JSON.stringify({ ingredients, cuisines }) }),
};
