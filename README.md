# FoodForge

**Where ingredients become inventions.**

FoodForge is a culinary invention engine. It is not a recipe chatbot. You give it ingredients and constraints, and it walks a food knowledge graph stored in **Relate**: flavors, aroma compounds, textures, techniques, cuisines, culinary roles, real recipe co-occurrence, and substitutions. It composes, scores and validates candidate dishes, and only then writes recipes. Every "why it works" claim cites a real graph path you can click and trace.

```
ingredients + constraints
   → parse → resolve to ontology nodes → multi-hop graph retrieval (Relate/Cypher)
   → constraint filtering → component-based composition → compatibility + novelty scoring
   → validation & diversity selection → LLM / template writes the recipe FROM the graph context
   → interactive reasoning graph, remixes with path diffs, persistence back into Relate
```

> **Relate by Neo4j Hackathon 2026 entry** · theme *Context, connected*
> Live demo: _coming soon_ · Demo video: _coming soon_ · MCP endpoint for agents: `<demo-url>/mcp/`

## Who it's for

| User | The problem | What FoodForge does |
|---|---|---|
| **Home cooks with a half-full fridge** | "I have chicken, rice, spinach and yogurt. Again." Recipe sites want you to shop for their recipe. | *Cook from my fridge* uses what you have, adds at most N items, and gives a shopping list for the rest. Allergies, diets and time limits are hard rules, not suggestions. |
| **Chefs and menu developers** | Pairing ideas from memory or a chatbot can't be checked. | Every pairing comes with the graph path behind it and its evidence tier (food-science fact, recipe data, curated, or hypothesis), so R&D starts from something verifiable. |
| **AI agents** | LLMs invent plausible food facts. | The MCP server gives agents a grounded food graph: they answer from Relate and cite the paths they used. |

### Case studies (real output, template writer, no LLM)

**1. Vegan, nut allergy, Thai, four things in the fridge.**
*"Vegan dinner, I have a nut allergy. Tofu, spinach, coconut milk and rice, Thai"*
→ the request is parsed to `diets: vegan`, `allergens: peanut, tree_nut`, `cuisine: thai`. The first dish, **Coconut Milk–Mango Steamed Tofu Pilaf**, uses all 4 of your ingredients and is tagged vegan and nut-free. Why it works, path P1: *Coconut milk →CONTAINS_COMPOUND→ δ-lactones →RELATED_TO→ Nutty ←HAS_AROMA← Basmati rice*. You get the nutty note without nuts.

**2. A 20-minute weeknight dinner.**
*"20 minute weeknight dinner: chicken, garlic, lemon, spinach"*
→ `max_minutes: 20` is a hard limit. Slow techniques are swapped for fast ones (seared, not braised) and extras are trimmed. When nothing can honestly fit, FoodForge says so: "these are the quickest we found (25+ min)". It never quietly hands you a 50-minute recipe.

**3. Leftovers, nothing to buy.**
*"leftovers in my fridge: eggs, potato, onion, feta, spinach"*
→ fridge mode turns on from the wording. **Onion–Tomato Seared Egg Hash** uses 5 of your 5 ingredients, and the shopping list is *mushroom, tomato*. Salt, oil and garlic are assumed. Set "buy at most 0" and every dish uses only what you have.

On every dish page you can scale servings, copy the recipe or the shopping list, and print a clean recipe card.

## At a glance (for judges)

| | |
|---|---|
| **What it does** | Turns "I have mango, mushrooms and paneer" into new dishes whose every claim cites a path in a food knowledge graph. |
| **Relate mode** | Embedded, **single file** (`backend/data/foodforge.rl`) via the Python package `relate-db` 1.4.0. |
| **Why that mode** | The whole graph (1,567 nodes, ~35k relationships) is read-heavy and ships with the app. A single file is one artifact to deploy, inspect, copy into Docker and rebuild in about 4 seconds, with no server to run. Saved dishes are written back into the same file. |
| **What the graph models** | Ingredients and the flavors, aroma compounds, textures, techniques, cuisines, culinary roles, diets and reference dishes that connect them, plus real recipe co-occurrence from 56k recipes and a 987-molecule flavor table (Ahn et al. 2011): 139 hand-curated ingredients and 147 imported from the dataset. Every edge carries strength, confidence and an evidence tier. |
| **Hybrid retrieval** | A Relate vector index over ingredient profiles (computed from graph edges), combined in one Cypher query with graph evidence. Used for substitutions and "like X but vegan". |
| **Connected context for agents** | An MCP server (`backend/app/mcp_server.py`) gives any agent the same graph: `find_ingredients`, `similar_ingredients`, `pairings`, `explain_combination`, `invent_dishes` and a read-only `cypher` tool. |
| **Inspect the store** | A prebuilt store is committed at `backend/data/snapshot/foodforge.rl`, including vectors and the vector index. Run `python backend/scripts/query.py --db backend/data/snapshot/foodforge.rl --stats`, or any Cypher query; it opens `read_only=True`. The exact seed is also in `backend/data/seed_graph.json`. |
| **LLM (optional)** | Google Gemini `gemini-2.5-flash` writes the recipe text from graph context. Put your own key in `.env` as `GEMINI_API_KEY`. Without a key, a deterministic template writer is used and everything else works the same. |
| **Tests** | `cd backend && pip install -r requirements-dev.txt && pytest` (62 end-to-end tests on a freshly seeded store, including 12 golden requests). |

---

## Quick start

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

---

## How Relate is used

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

## Use it from an AI agent (MCP)

FoodForge exposes the graph as tools over the Model Context Protocol, so an agent answers food questions from Relate instead of from memory, and cites the paths it used.

| Tool | What it returns |
|---|---|
| `graph_overview` | Node and relationship counts |
| `find_ingredients` | Name → ingredient ids, with category and diet tags |
| `similar_ingredients` | Substitutes by hybrid retrieval (vector index + graph evidence), filtered by diet and allergens |
| `schema` | Labels, relationship patterns, property keys and indexes, read live from Relate |
| `path_between` | The strongest paths between two ingredients, mechanistic first, even for pairs no recipe combines |
| `pairings` | Known partners and partners discovered only through multi-hop paths, with evidence |
| `explain_combination` | Compatibility and novelty scores for a set, plus the strongest path between each pair |
| `invent_dishes` | The full invention pipeline from free text; every claim cites a path |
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

## Where the data lives

| What | Where |
|---|---|
| Live Relate store (single file, written by the app: saved dishes, ratings) | `backend/data/foodforge.rl` (created on first run, gitignored) |
| Committed snapshot of a freshly seeded store, for inspection | `backend/data/snapshot/foodforge.rl` |
| Exact node and edge list loaded into Relate | `backend/data/seed_graph.json` |
| Curated ontology tables | `backend/app/seed_data.py` |
| Derived Ahn et al. 2011 layer (co-occurrence, shared compounds) | `backend/data/datasets/ahn2011_derived.json` |
| Extended Ahn et al. layer (147 more ingredients, 987 molecules, region stats) | `backend/data/datasets/ahn2011_extended.json`, loaded by `backend/app/extended_layer.py` |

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

**Nodes (1,567, plus saved creations):**

| Label | Count |
|---|---|
| Molecule (dataset flavor compounds) | 987 |
| Ingredient | 286 (139 curated, 147 imported) |
| Compound (curated, with flavor links) | 70 |
| Dish (reference) | 42 |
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
  - `--extended` also builds the extended layer from the paper's supplementary files (fetched from a public GitHub mirror when Zenodo is unreachable). It adds every dataset ingredient used in at least 25 recipes that FoodForge has not curated (147 after dropping generic entries like "fruit" or "meat"), with region over-representation mapped to cuisines, `CO_OCCURS_WITH` edges (top 30 per ingredient), `SHARES_COMPOUND_WITH` edges and `CONTAINS_MOLECULE` edges. Imported ingredients get `curated: false`. Their flavors are inferred from the five curated ingredients sharing the most molecules, blended with a category prior, and tagged `evidence: derived`. Their roles and techniques are category defaults. Their allergens are a keyword heuristic, so they carry `allergens_verified: false` and no allergen-free diet tags: under any allergy or allergen diet filter they are excluded from inventions and substitutions. Spirits and rare items stay in the graph but are never added to a dish (`invent_ok: false`).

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

- **Graph size.** 286 ingredients, of which 147 are imported with inferred attributes (see Data sources). Anything outside it is reported as "not in the graph yet", with a "did you mean" suggestion when one is close, rather than silently dropped.
- **Approximate dataset mappings.** Some Ahn et al. names map loosely, for example paneer to cottage cheese. Those nodes are flagged.
- **Imported ingredients are inferred, not curated.** The 147 dataset ingredients have real recipe and molecule data, but their flavors, roles and techniques are inferred, and their allergen data is unverified. They are labelled in the explorer and excluded whenever an allergy filter is on.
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

## Demo script (3 minutes)

1. **Landing.** Show the live node and relationship counts read from Relate, and the mango → sour → umami ← mushroom chain.
2. **Studio.** Click the example *"I have mango, mushrooms, paneer, and rice… Indian-inspired"*, set creativity to Experimental and invent. Point at the novelty, flavor, graph and overall rings. Open **Graph reasoning trace**: the steps, the matched patterns, the rejected inventions, and the actual Cypher.
3. **Dish page.** Click a `P2` citation in *Why it works*; the path lights up in the graph. Click a node, then **Expand connected nodes**.
4. **Remix.** Click *More Japanese*: miso, shiitake, soy and rice vinegar come in through `USED_IN_CUISINE`. Show the green/red edge diff, then try *Vegan* (cream → coconut milk via `REPLACES`).
5. **Explorer.** Search *mango* and compare *Known pairings* with *Discovered through the graph*. Click a discovered path to trace it. Use the compatibility analyzer on mango + mushroom.
6. **Save.** Saving writes a `Creation` node back into Relate. It persists across restarts.

**Why graph vs. prompt?** A plain LLM prompt gives fluent but unverifiable pairings. Here, candidates exist only if a path connects them, scores come from edge metadata, and every explanation cites a path id that can be checked against the graph and its evidence tier. Change the graph and the inventions change.
