# FoodForge

**Relate gives your AI a palate it can't hallucinate.**

FoodForge is grounded food reasoning for AI agents. It is a food knowledge graph in a single embedded **Relate** file: ingredients, flavors, aroma compounds and 987 flavor molecules, textures, techniques, cuisines, culinary roles, documented substitutions, real recipe co-occurrence from 56k recipes, and your household's own tastes. Agents use it over **MCP**. Before an agent suggests food to someone with a peanut allergy, it calls `make_safe`. It gets back swaps that do the same job in the dish, pass verified allergen data, and cite the graph path behind them.

The web app shows what the agent sees: check and fix a recipe, explore the graph, and invent new dishes whose every claim cites a path.

> **Relate by Neo4j Hackathon 2026 entry** · theme *Context, connected*
> Live demo: _coming soon_ · Demo video: _coming soon_ · MCP endpoint for agents: `<demo-url>/mcp/`

## Use case

An AI agent that suggests food to real people needs answers it can check: is this safe for a nut allergy, what replaces the cream so it stays vegan, is kimchi vegetarian. FoodForge gives agents (over MCP) and people (in the web app) those answers from a Relate graph, with the path behind each one.

### Why a graph, not a prompt

Food questions that matter are constraint questions: *Is this safe for my kid's nut allergy? What can replace the cream so it's vegan without going thin? Is kimchi vegetarian?* A language model answers fluently and is sometimes wrong. With allergies, being wrong is dangerous. FoodForge answers from edges you can inspect:

- A swap must follow a documented `REPLACES` edge or share a culinary role (`HAS_CULINARY_ROLE`) with the original. It must pass the diet and allergen filters with **verified** allergen data. It is ranked by profile similarity (a Relate vector index), shared flavor molecules and how well it connects to the rest of the recipe.
- Diets and allergies are enforced in the graph before any model writes a word. Ingredients whose allergen data is only inferred are excluded whenever an allergy filter is on.
- Every explanation cites a path with its evidence tier: documented food science, recipe dataset, curated culinary knowledge, culinary principle, derived, or *yours*.

**Benchmark, reported honestly.** `backend/scripts/benchmark.py` runs 40 prompts that tempt classic mistakes (satay with a peanut allergy, vegan pad thai, gluten-free Korean, Caesar salad with a fish allergy, 15-minute dinners). Each prompt goes to the same model twice: once plain, and once grounded by FoodForge, where the graph picks and validates the ingredients and the model writes the recipe. An independent keyword checker flags allergens, diet breaks and time overruns in the ingredient list and the method. Every flag was then read by hand. Full answers and audit notes are in `backend/data/benchmark/results.json`.

| Gemini 3.5 Flash Lite, 40 prompts | Plain | With FoodForge |
|---|---|---|
| Keyword flags | 3 | 1 |
| Confirmed after reading | 0 | 0 |
| Ambiguous | 1 (white miso in a "gluten-free" dish: often fine, sometimes barley-based) | 0 |
| Answers that cite checkable evidence | 0 | 40 |

What we learned: a current model rarely breaks a constraint the user states outright, so we don't claim a big drop in error rate. The benchmark did catch two real problems, in FoodForge itself, on its first run. Kimchi was offered to a shellfish-allergic user because the graph tagged it only with fish. Three requests also got no dish, because blocked ingredients were dropped instead of swapped and "fish allergy" was read as the ingredient fish. All of these are fixed and covered by tests. That is the argument for a graph: when an answer is wrong, you can find the edge that made it wrong and fix it once, for every future answer.

### What you can do with it

| | For an agent (MCP tool) | In the web app |
|---|---|---|
| **Make a recipe safe** | `make_safe(recipe_text, allergens, diets)` | *Recipe check*: paste a recipe, tick allergies or diets, and get the safe version with the evidence for each swap |
| **Understand a recipe** | `analyze_recipe(recipe_text)` | The same page: why each ingredient belongs (one cited path each), plus twists reachable only through multi-hop paths |
| **Remember the household** | `household_profile`, `update_household_profile` | *Taste profile*: allergies, diets, likes, dislikes and pantry, stored as a `Person` node in the local file. Ratings turn into likes and dislikes |
| **Teach the graph** | `add_pairing(a, b, "pairs" or "clashes")` | *Taste profile*: add your own `PAIRS_WITH` or `CONFLICTS_WITH` edge, and the next invention changes |
| **Find substitutes** | `similar_ingredients` | *Food graph*: "plays a similar role", filtered by diet |
| **Invent** | `invent_dishes` | *Invent*: new dishes from your ingredients, fridge mode, time limits, every claim cited |
| **Explain anything else** | `path_between`, `pairings`, `explain_combination`, `schema`, read-only `cypher` | *Food graph* explorer |

#### Example: chicken satay for someone with a peanut allergy

```
make_safe(recipe_text="500g chicken thighs, 3 tbsp peanut butter, 200ml coconut milk, lime, soy sauce, garlic, ginger, brown sugar",
          allergens=["peanut"])
→ Peanut → Pumpkin seeds (pepitas)
  documented swap: "Pumpkin seeds replace peanuts for crunch"; same role (nut crunch); shares toasty, nutty, crunchy
  path: Peanut —CONTAINS_COMPOUND→ Alkylpyrazines ←CONTAINS_COMPOUND— Pumpkin seeds
  (tahini is also a documented swap, but it would add sesame, so it isn't offered while a clean option exists)
```

Make the same satay vegan as well and chicken becomes tempeh, from a documented swap (*"Tempeh replaces chicken as a firm protein"*). With the household profile on, the agent applies your stored allergies and dislikes without you repeating them.

#### Example: Caesar salad for someone with a fish allergy

```
make_safe(recipe_text="romaine, anchovies, parmesan, croutons, egg yolk, lemon, garlic, olive oil, colatura",
          allergens=["fish"])
→ Anchovies → Capers
  documented swap: "Capers bring the salty, briny hit of anchovy"; shares salty, briny
  path: Anchovies —HAS_FLAVOR→ Umami —COMPLEMENTS→ Salty ←HAS_FLAVOR— Capers
→ status: "unverified"
  "Couldn't verify colatura: not in the graph, so FoodForge can't check allergens or diets for it."
```

**Nothing unverified is ever called safe.** Every answer carries a `status`:

- `safe` means every ingredient was recognised and checked against verified allergen data.
- `unverified` means something wasn't recognised (it is listed under `unknown`) or a swap had to bring in an allergen the recipe didn't have.
- `unsafe` means an unrecognised word itself implies a ruled-out allergen or meat ("dashi" under a fish allergy, "prosciutto" for a vegetarian).

A swap never quietly adds a major allergen (US top 9 plus mustard) that the recipe didn't already contain, and never makes an ingredient less vegetarian than the one it replaces. Dairy-free mac and cheese gets coconut or oat milk, not peanut.

### At a glance (for judges)

| | |
|---|---|
| **What it does** | Grounded food reasoning for agents over MCP: safe substitution for allergies and diets, recipe analysis, a household taste graph and dish invention, with every claim citing a path in a Relate graph. |
| **Relate mode** | Embedded, **single file** (`backend/data/foodforge.rl`) via the Python package `relate-db` 1.4.0. |
| **Why that mode** | The household taste graph (a `Person` node with allergies, likes, dislikes and pantry) stays in a private local file next to the agent. The food graph (1,602 nodes, ~35k relationships) is read-heavy and ships with the app. One file to deploy, inspect, copy into Docker and rebuild in about 4 seconds, with no server to run. Ratings, saved dishes and your own pairings are written back into the same file. |
| **What the graph models** | Ingredients and the flavors, aroma compounds, textures, techniques, cuisines, culinary roles, diets and reference dishes that connect them, plus real recipe co-occurrence from 56k recipes and a 987-molecule flavor table (Ahn et al. 2011): 186 hand-curated ingredients (including 47 everyday staples like spaghetti, pecorino, anchovies and pine nuts) and 130 imported from the dataset. Every edge carries strength, confidence and an evidence tier. |
| **Hybrid retrieval** | A Relate vector index over ingredient profiles (computed from graph edges), combined in one Cypher query with graph evidence. Used for substitutions and "like X but vegan". |
| **Connected context for agents** | The MCP server (`backend/app/mcp_server.py`) is the product: `make_safe`, `analyze_recipe`, `household_profile`, `update_household_profile`, `add_pairing`, `similar_ingredients`, `path_between`, `pairings`, `explain_combination`, `invent_dishes`, `rate_dish`, `schema` and a read-only `cypher`. |
| **Inspect the store** | A prebuilt store is committed at `backend/data/snapshot/foodforge.rl`, including vectors and the vector index. Run `python backend/scripts/query.py --db backend/data/snapshot/foodforge.rl --stats`, or any Cypher query; it opens `read_only=True`. The exact seed is also in `backend/data/seed_graph.json`. |
| **LLM (optional)** | Google Gemini `gemini-2.5-flash` writes the recipe text from graph context. Put your own key in `.env` as `GEMINI_API_KEY`. Without a key, a deterministic template writer is used and everything else works the same. |
| **Tests** | `cd backend && pip install -r requirements-dev.txt && pytest` (87 end-to-end tests on a freshly seeded store, including 12 golden requests). |

## How it uses Relate

Relate (`relate-db`) is an embedded property-graph database queried with Cypher. FoodForge uses it as the **only** source of culinary knowledge at inference time:

- **Storage.** The `backend/data/foodforge.rl` file persists across restarts. Seeding uses batched `UNWIND $rows CREATE (n:Entity:Label) SET n += r` per label and per relationship type, plus indexes on `id`.
- **Retrieval.** `graph_retrieval.py` holds 12 named multi-hop Cypher path patterns. Each is anchored on the user's ingredients:
  - `direct_pairing`
  - `recipe_cooccurrence` (lift ≥ 1 over 57k recipes)
  - `rare_but_shared`: the recipes rarely combine them, yet they share many compounds
  - `shared_compounds_dataset`
  - `enhances`
  - `bridge_pairing`: A→X→B through a bridge ingredient
  - `flavor_balance`: A→Sour—BALANCES→Umami←B
  - `flavor_harmony`
  - `shared_compound`: via named aroma compounds
  - `compound_to_flavor`
  - `umami_synergy`: glutamate × nucleotides
  - `texture_contrast`

  Candidates are ranked by noisy-or support across all paths that reach them.
- **Hybrid retrieval (vectors + graph).** At seed time every ingredient gets a `profile` vector, built from its own edges: flavors, aromas, textures, compounds and culinary roles, weighted by edge strength. The vector is written back onto the node, and a Relate `VECTOR INDEX` (cosine) is built over it. `similar()` runs one Cypher statement. It calls `db.index.vector.queryNodes`, filters by diet and allergens on the node, and re-ranks with graph evidence: a documented `REPLACES` edge, and the traits both ingredients share. This powers "like cream but vegan" (→ coconut milk, a documented swap that shares sweet, rich and silky), the "or use your lime" swaps on shopping lists, vegan remixes when no curated swap exists, and the `similar_ingredients` MCP tool.
- **Explanation.** `connect_pairs` runs one `UNWIND $pairs` query to find the strongest mechanistic and associative path between every ingredient pair in a dish. Those paths become P1…Pn, which the recipe writer must cite.
- **Impossible pairs.** `/api/graph/impossible-pairs` ranks pairs by surprise × support. Surprise: given how common each ingredient is, the pair should meet in at least 3 of the 56k recipes by chance, yet they share no `CO_OCCURS_WITH` (fewer than 5 recipes) or `PAIRS_WITH` edge. Support: the strength of their `SHARES_COMPOUND_WITH` edge. Rare pairs that never meet, and loosely mapped ingredients like paneer, are skipped. Top results include parmesan + strawberry (80 shared molecules, expected together 58 times) and parmesan + peach. One click in the studio invents dishes around such a pair.
- **Remix.** Remixes re-run traversal under modified constraints:
  - Vegan swaps use `REPLACES` edges tagged with a diet.
  - Cuisine shifts re-weight `USED_IN_CUISINE`.

  The UI then diffs added, removed and kept edges.
- **Learning from ratings.** A thumbs up or down on a dish (in the UI, or the `rate_dish` MCP tool) MERGEs a `RATED_TOGETHER` edge between every pair of its ingredients and accumulates a score. The next invention reads those edges in its context query and nudges ranking by the mean feedback of a dish's pairs. Cards say "Boosted by ratings on N ingredient pairs". The graph remembers what people liked.
- **Write-back.** Saving a dish creates a `Creation` node, with `USED_IN_DISH` edges from its ingredients and a `RELATED_TO` edge to its parent when it is a remix.
- **Transparency.** Each generation returns the Cypher it sent, with timings and row counts. The trace panel in the studio shows them. A typical run is 55–65 Relate queries in ~200 ms.

Relate connections are thread-affine, so `GraphService` funnels every query through a single-worker executor. The connection is closed `atexit`.

### Why the embedded, single-file mode

The taste graph is personal. Allergies, dislikes and pantry live in the same `.rl` file as the food graph, on your device, next to the agent that uses them. Nothing is sent to a server, and the whole thing is one file to back up, copy or delete. The food graph itself (about 1,600 nodes and 35k relationships) is read-heavy and ships with the app, rebuilt from source data in about 4 seconds.

### Use it from an AI agent (MCP)

FoodForge exposes the graph as tools over the Model Context Protocol, so an agent answers food questions from Relate instead of from memory, and cites the paths it used.

| Tool | What it returns |
|---|---|
| `make_safe` | Safe version of a recipe or ingredient list for allergies, diets and dislikes: each swap with its evidence (documented swap, same role, shared traits and molecules) and paths; what has no safe substitute is listed as removed; anything it can't recognise is listed as `unknown` and the `status` is then `unverified` or `unsafe`, never `safe` |
| `analyze_recipe` | Maps a pasted recipe to the graph: why it works (one cited path per ingredient), graph-discovered twists, and a safe version |
| `household_profile` / `update_household_profile` | Reads or writes the household taste graph: allergies, diets, likes, dislikes and pantry (`Person` node, `LIKES` / `DISLIKES` / `HAS_IN_PANTRY` edges) |
| `add_pairing` | Adds your own `PAIRS_WITH` or `CONFLICTS_WITH` edge (evidence `user`); used by the next call |
| `graph_overview` | Node and relationship counts |
| `find_ingredients` | Name → ingredient ids, with category and diet tags |
| `similar_ingredients` | Substitutes by hybrid retrieval (vector index + graph evidence), filtered by diet and allergens |
| `schema` | Labels, relationship patterns, property keys and indexes, read live from Relate |
| `path_between` | The strongest paths between two ingredients, mechanistic first, even for pairs no recipe combines |
| `pairings` | Known partners and partners discovered only through multi-hop paths, with evidence |
| `explain_combination` | Compatibility and novelty scores for a set, plus the strongest path between each pair |
| `invent_dishes` | The full invention pipeline from free text; applies the household profile by default; every claim cites a path |
| `rate_dish` | Thumbs up/down on an invented dish; writes `RATED_TOGETHER` edges that shape future rankings |
| `cypher` | Any read-only Cypher. Relate refuses writes: EXPLAIN must report a read plan, and the statement runs in a rolled-back transaction with a 5 s timeout |

**Hosted (streamable HTTP):** the web app serves the tools at `/mcp/`, e.g. `http://localhost:8000/mcp/`.

**Local (stdio)**, e.g. in Claude Desktop's `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "foodforge": {
      "command": "/absolute/path/to/foodforge/backend/.venv/bin/python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/absolute/path/to/foodforge/backend"
    }
  }
}
```

Relate allows one writer per store, so stop the web API before using stdio on the same file, or set `FOODFORGE_DB` to a copy.

## Setup and run

Requirements: Python 3.10+ and Node 18+. Optionally put `GEMINI_API_KEY=...` in a `.env` file at the repo root.

```bash
./run.sh            # installs deps if missing, seeds the graph if empty, starts API :8000 + web :5173
```

Or step by step:

```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_graph.py --reset           # builds data/foodforge.rl (~0.5 s)
uvicorn app.api:app --port 8000 --reload

# frontend (new terminal)
cd frontend
npm install
npm run dev                                    # http://localhost:5173 (proxies /api → :8000)
```

Production-style single process: run `npm run build` in `frontend/`. FastAPI then serves `frontend/dist` at http://localhost:8000.

### Docker / deploy

The `Dockerfile` builds the frontend, installs the backend, seeds the Relate graph at build time, and serves everything from one process on `$PORT`.

```bash
docker build -t foodforge .
docker run -p 8000:8000 foodforge          # http://localhost:8000
```

**Render (free):** `render.yaml` is a Render Blueprint. In Render, choose *New → Blueprint*, pick this repo, and deploy. Optionally set `GEMINI_API_KEY` in the service's environment. The free disk is ephemeral, so saved creations reset on each redeploy or restart; the seeded graph is rebuilt into the image every deploy.

### Environment variables

Copy `.env.example` to `.env` at the repo root or in `backend/`. Every variable is optional.

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | – | Enables Gemini recipe writing |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model id |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL` | – / OpenAI / `gpt-4o-mini` | Any OpenAI-compatible endpoint (alternative) |
| `LLM_PROVIDER` | auto | `gemini`, `openai` or `none` |
| `FOODFORGE_DB` | `backend/data/foodforge.rl` | Relate database file |
| `FOODFORGE_WEIGHTS` | see below | Compatibility weights, e.g. `flavor_coherence=.3,graph_strength=.25` |
| `FOODFORGE_CACHE_DIR` | `backend/data/cache` | Unsaved generated dishes (survive restarts) |
| `GEMINI_THINKING_BUDGET` | `0` | Thinking budget for Gemini 2.5 models (0 = off, fastest) |
| `CORS_ORIGINS` | `*` | API CORS |

**No LLM key?** FoodForge still works. A deterministic template writer builds the recipe from the same graph context: components, techniques, paths. The LLM is only a writer. It never chooses ingredients, and its output is validated:
- Unknown ingredients are stripped.
- Missing ones are re-added.
- Claims that don't cite a real path id are dropped.

If no cited claims remain, FoodForge falls back to the template.

## Where the data lives

| What | Where |
|---|---|
| Live Relate store (single file, written by the app: saved dishes, ratings) | `backend/data/foodforge.rl` (created on first run, gitignored) |
| Committed snapshot of a freshly seeded store, for inspection | `backend/data/snapshot/foodforge.rl` |
| Exact node and edge list loaded into Relate | `backend/data/seed_graph.json` |
| Curated ontology tables | `backend/app/seed_data.py`, plus hand-verified staples in `backend/app/staples.py` |
| Derived Ahn et al. 2011 layer (co-occurrence, shared compounds) | `backend/data/datasets/ahn2011_derived.json` |
| Extended Ahn et al. layer (130 more ingredients, 987 molecules, region stats) | `backend/data/datasets/ahn2011_extended.json`, loaded by `backend/app/extended_layer.py` |

Try these on the snapshot:

```bash
cd backend
# the mango → sour ↔ umami ← mushroom chain from the landing page
python scripts/query.py --db data/snapshot/foodforge.rl "MATCH p=(:Ingredient {id:'ing:mango'})-[:HAS_FLAVOR]->(:Flavor)-[:BALANCES]-(:Flavor)<-[:HAS_FLAVOR]-(:Ingredient {id:'ing:mushroom'}) RETURN [n IN nodes(p) | n.name] AS path LIMIT 3"
# vector search: what plays the role of fish sauce?
python scripts/query.py --db data/snapshot/foodforge.rl "MATCH (a:Ingredient {id:'ing:fish_sauce'}) CALL db.index.vector.queryNodes('ingredient_profile', 5, a.profile) YIELD node, score RETURN node.name AS name, score"
# imported ingredients: where their inferred flavors came from
python scripts/query.py --db data/snapshot/foodforge.rl "MATCH (i:Ingredient {curated:false})-[r:HAS_FLAVOR]->(f) RETURN i.name, f.name, r.strength, i.derived_from LIMIT 5"
# the molecules cheddar and parmesan share
python scripts/query.py --db data/snapshot/foodforge.rl "MATCH (:Ingredient {id:'ing:cheddar_cheese'})-[:CONTAINS_MOLECULE]->(m:Molecule)<-[:CONTAINS_MOLECULE]-(:Ingredient {id:'ing:parmesan'}) RETURN m.name LIMIT 10"
# pairs no recipe combines, but chemistry does
python scripts/query.py --db data/snapshot/foodforge.rl "MATCH (a:Ingredient)-[s:SHARES_COMPOUND_WITH]-(b:Ingredient) WHERE a.id < b.id AND NOT (a)-[:CO_OCCURS_WITH]-(b) AND NOT (a)-[:PAIRS_WITH]-(b) RETURN a.name, b.name, s.strength ORDER BY s.strength DESC LIMIT 5"
```

## Graph ontology

**Nodes (1,602, plus saved creations):**

| Label | Count |
|---|---|
| Molecule (dataset flavor compounds) | 987 |
| Ingredient | 316 (186 curated, 130 imported) |
| Compound (curated, with flavor links) | 70 |
| Dish (reference) | 47 |
| Flavor | 40 |
| Role | 33 |
| Technique | 31 |
| Texture | 25 |
| Cuisine | 22 |
| Equipment | 14 |
| Component | 10 |
| Diet | 7 |
| Creation | saved dishes |

**Relationships (~35,000):** `CONTAINS_MOLECULE` (14k), `CO_OCCURS_WITH` (13k), `PAIRS_WITH`, `SHARES_COMPOUND_WITH`, `CONTAINS_COMPOUND`, `HAS_FLAVOR`, `HAS_AROMA`, `HAS_TEXTURE`, `BALANCES`, `COMPLEMENTS`, `CONFLICTS_WITH`, `CONTRASTS_WITH`, `ENHANCES`, `REPLACES`, `COOKED_BY`, `TRANSFORMED_BY`, `PRODUCED_BY`, `REQUIRES`, `USED_IN_CUISINE`, `USED_IN_DISH`, `HAS_CULINARY_ROLE`, `FILLS_COMPONENT`, `HAS_DIETARY_PROPERTY`, `SERVED_WITH`, `RELATED_TO`.

Every edge carries `strength`, `confidence`, `evidence`, `source`, `notes` and `provenance`. Evidence tiers are colored in the UI:

| Tier | Meaning |
|---|---|
| `documented` | Food-science facts, e.g. compound content |
| `dataset` | Derived from the Ahn et al. recipe/compound data |
| `culinary` | Curated cookbook-level pairings |
| `principle` | Taste-balance rules |
| `derived` | Computed in-graph, e.g. shared named compounds |
| `hypothesis` | Speculative |
| `user` / `generated` | Saved creations, dish scaffolding |

## Scoring

**Compatibility** is a weighted sum. Weights can be overridden with `FOODFORGE_WEIGHTS`.

| Sub-score | Weight | What it measures |
|---|---|---|
| flavor_coherence | .25 | Taste balance rules hit, conflicts, flavor-vector spread |
| graph_strength | .20 | Mean strongest path strength across ingredient pairs, direct or indirect |
| technique_compat | .15 | Technique ↔ ingredient and technique ↔ cuisine fit |
| texture_balance | .15 | Diversity and `CONTRASTS_WITH` hits |
| cuisine_coherence | .10 | Coherence with the requested cuisine(s) |
| feasibility | .15 | Time, difficulty, equipment |

**Novelty** is separate from compatibility:

| Signal | Weight |
|---|---|
| Pair unfamiliarity (inverse recipe co-occurrence) | .38 |
| Path indirectness | .17 |
| Distance from the 42 reference dishes | .20 |
| Cuisine spread | .10 |
| Technique rarity | .15 |

The creativity slider sets a novelty target: 1 Familiar → .30, 2 Creative → .48, 3 Experimental → .64, 4 Avant-garde → .80. Labels are Familiar, Unexpected, Experimental and Highly unconventional.

A candidate must clear all of these to be shown:
- compatibility ≥ .42
- graph support ≥ .22
- flavor ≥ .25
- every hard constraint (diet, allergens, avoid list, equipment, time)

Rejected candidates and the reasons are shown in the trace.

> These are FoodForge heuristics, not validated food science. Novelty means "unusual relative to this graph and its recipe data", not "never cooked anywhere".

## Data sources

- **Curated ontology (FoodForge v1).** Hand-built tables in `backend/app/seed_data.py`: ingredients, flavors, textures, techniques, cuisines, roles, compounds, ~720 pairings, substitutions, conflicts and reference dishes.
- **Ahn et al. 2011, "Flavor network and the principles of food pairing".** Published in *Sci. Rep.* 1:196, doi:10.1038/srep00196. The data, 56k recipes (57,691 in the dataset) and an ingredient–compound table, comes from [Zenodo 11449658](https://zenodo.org/records/11449658) under **CC BY 4.0**.
  - `backend/scripts/import_datasets.py` downloads it and maps 103 FoodForge ingredients to dataset names. Some mappings are approximate (e.g. paneer → cottage cheese), and those are flagged on the node.
  - It writes `backend/data/datasets/ahn2011_derived.json`, which is committed so seeding works offline. That file holds per-ingredient recipe prevalence, `CO_OCCURS_WITH` edges (count, lift, shared compounds) and the top-10 `SHARES_COMPOUND_WITH` edges by Jaccard.
  - `--extended` also builds the extended layer from the paper's supplementary files (fetched from a public GitHub mirror when Zenodo is unreachable). It adds every dataset ingredient used in at least 25 recipes that FoodForge has not curated (130 after dropping generic entries like "fruit" or "meat" and the staples that are curated by hand), with region over-representation mapped to cuisines, `CO_OCCURS_WITH` edges (top 30 per ingredient), `SHARES_COMPOUND_WITH` edges and `CONTAINS_MOLECULE` edges. Imported ingredients get `curated: false`. Their flavors are inferred from the five curated ingredients sharing the most molecules, blended with a category prior, and tagged `evidence: derived`. Their roles and techniques are category defaults. Their allergens are a keyword heuristic, so they carry `allergens_verified: false` and no allergen-free diet tags: under any allergy or allergen diet filter they are excluded from inventions and substitutions. Spirits and rare items stay in the graph but are never added to a dish (`invent_ok: false`).

```bash
python scripts/import_datasets.py --extended   # re-download and re-derive (optional)
python scripts/seed_graph.py --reset --export  # rebuild the Relate graph and the committed seed_graph.json
```

## API

| Method | Path | |
|---|---|---|
| GET | `/api/health`, `/api/meta`, `/api/graph/stats`, `/api/graph/queries` | status, ontology lists, counts, query log |
| GET | `/api/ingredients`, `/api/ingredients/search?q=`, `/api/ingredients/suggest?ids=&diets=` | ingredient catalog and graph-based suggestions |
| POST | `/api/parse` | free text → structured request |
| POST | `/api/generate` | the full invention pipeline (3 dishes + trace) |
| GET | `/api/dishes/{id}`, `/api/dishes/{id}/graph` | dish detail and reasoning subgraph |
| POST | `/api/dishes/{id}/remix` | `{modifier, cuisine?}`, returns new dish, alternatives and path diff |
| POST | `/api/compatibility` | score any ingredient set and show pair paths |
| GET | `/api/graph/impossible-pairs` | never co-occur in recipes, yet share compounds |
| GET | `/api/graph/similar/{id}?diets=&allergens=` | hybrid vector + graph substitutes |
| GET | `/api/graph/search`, `/api/graph/node/{id}`, `/api/graph/node/{id}/neighborhood`, `/api/graph/pairings/{id}`, `/api/graph/dishes` | explorer |
| POST | `/api/dishes/{id}/rate` | `{rating: 1 or -1}`, written back as `RATED_TOGETHER` edges |
| POST/GET/DELETE | `/api/creations` | saved dishes in Relate |
| POST | `/api/adapt` | `{ingredients or text, diets, allergens, avoid, use_profile}`: safe substitution with evidence |
| POST | `/api/recipe/analyze` | `{text, diets, allergens, use_profile}`: map a recipe, explain it, twists, safe version |
| GET/PUT | `/api/profile` | household taste graph (`allergens`, `diets`, `add_likes`, `add_dislikes`, `add_pantry`, `remove`) |
| GET/POST/DELETE | `/api/graph/user-pairings` | your own `PAIRS_WITH` / `CONFLICTS_WITH` edges |
| GET | `/api/benchmark` | summary of the committed constraint benchmark |

Remix modifiers: `more_experimental`, `more_traditional`, `more_indian|japanese|mexican|mediterranean`, `change_cuisine`, `more_spicy`, `more_acidic`, `more_crunchy`, `more_creamy`, `vegan`, `higher_protein`, `fewer_ingredients`, `simpler`, `faster`.

## Project layout

```
backend/
  app/
    ontology.py              node labels, relationship schema, evidence tiers, components
    seed_data.py             curated tables + dataset layer → seed graph
    graph_service.py         Relate connection, Cypher execution, query log
    graph_retrieval.py       multi-hop path patterns, discovery, pair connection, context
    compatibility_engine.py  compatibility scoring
    novelty_engine.py        novelty scoring and explanation
    validation.py            hard constraints and thresholds
    ingredient_service.py    search, suggestions, free-text parsing
    invention_engine.py      the pipeline, composition, remix, diffs
    recipe_generator.py      Gemini / OpenAI-compatible / template writers + validation
    api.py                   FastAPI routes (+ MCP mounted at /mcp)
    mcp_server.py            MCP tools for agents (stdio or streamable HTTP)
  scripts/seed_graph.py, scripts/import_datasets.py, scripts/query.py
  tests/                     end-to-end pytest suite
  data/foodforge.rl          the Relate database (generated)
frontend/                    React + TypeScript + Vite + Tailwind + React Flow
  src/pages/                 Landing, Studio, DishPage, Explorer, Saved
  src/components/            GraphCanvas, DishGraph, PlateArt, TracePanel, IngredientPicker, DishCard, ui/
```

## Known limitations

- **Graph size.** 316 ingredients, of which 130 are imported with inferred attributes (see Data sources). Anything outside it is reported as "not in the graph yet", with a "did you mean" suggestion when one is close, rather than silently dropped.
- **Approximate dataset mappings.** Some Ahn et al. names map loosely, for example paneer to cottage cheese. Those nodes are flagged.
- **Imported ingredients are inferred, not curated.** The 130 dataset ingredients have real recipe and molecule data, but their flavors, roles and techniques are inferred, and their allergen data is unverified. They are labelled in the explorer and excluded whenever an allergy filter is on.
- **Heuristic scores.** Compatibility, novelty and time estimates are FoodForge heuristics, not validated food science. Time is estimated as a cook works: prep the slowest element, run the longest technique, and do the rest of the prep while it cooks. Delicate ingredients (eggs, greens, seafood) cook in a fraction of a technique's typical time.
- **Template writer.** Without an LLM key, the method is assembled from technique templates. It is correct but plain. With Gemini, the prose is better and still validated against the graph.
- **Single writer.** Relate allows one writer per store, so the stdio MCP server and the web API can't share one `.rl` file at the same time. The hosted `/mcp/` endpoint shares the API's connection instead.

## Tools and AI used

- **Relate** (`relate-db` 1.4.0): embedded graph store and Cypher engine for all culinary knowledge at inference time.
- **Backend:** Python, FastAPI, Uvicorn, httpx, the MCP Python SDK.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), lucide icons.
- **Data:** Ahn et al. 2011 flavor network (CC BY 4.0, Zenodo 11449658) plus a hand-curated ontology.
- **AI at runtime:** Google Gemini (optional) only writes recipe prose from graph context. Its output is validated against the graph, and uncited claims are dropped.
- **AI in development:** the project was built with an AI coding assistant (Claude Code).

## Demo video script (2 minutes)

| Time | On screen | Say |
|---|---|---|
| 0:00 | A plain chatbot asked for "chicken satay, I'm allergic to peanuts". It answers fluently, with nothing you can check. | "Chatbots are fluent about food. When it matters, you can't check them." |
| 0:20 | Claude with the FoodForge MCP server: the same request. It calls `make_safe` and answers with *Peanut → Pumpkin seeds*, the documented swap and the cited path. | "FoodForge gives the agent a food graph in Relate. It answers from edges, not memory." |
| 0:50 | The web app, *Recipe check*: the same satay. Point at the evidence tier on the path, and at *Also works: Tahini*. Tick *Vegan*: chicken becomes tempeh. | "Every swap does the same job in the dish and passes verified allergen data." |
| 1:15 | *Invent*: click *Invent from an impossible pair* (parmesan + strawberry: 80 shared molecules, expected together 58 times in 56k recipes, never seen). | "It can also reason about what no recipe has tried." |
| 1:35 | Thumbs up on a dish, then *Taste profile*: the likes appear. Add "I hate cilantro" and a pairing; invent again and the result changes. | "Change the graph, change the answer." |
| 1:50 | The `.rl` file in the repo, `query.py --stats`. | "One embedded file: the food graph and your household's taste graph, on your device." |

**Why graph vs. prompt?** A plain LLM prompt gives fluent but unverifiable pairings. Here, candidates exist only if a path connects them, scores come from edge metadata, and every explanation cites a path id that can be checked against the graph and its evidence tier. Change the graph and the inventions change.
