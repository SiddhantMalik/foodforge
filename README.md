# FoodForge

**A hidden-allergen guardrail for AI agents, built on Relate.**

*"I'm allergic to fish. I'll have the Caesar salad, hold the anchovies."* The dressing is still made with Worcestershire sauce, and Worcestershire sauce is made with anchovies. Allergens hide inside the foods a dish is made from: dashi in miso soup, wheat in the soy sauce in teriyaki, shrimp paste in Thai curry paste, pine nuts in pesto, cashews in korma.

FoodForge models those foods as **chains of edges** in an embedded Relate graph store (Directory mode):

```
Caesar salad -MADE_WITH-> Caesar dressing -MADE_WITH-> Worcestershire sauce -MADE_WITH-> Anchovies -CONTAINS_ALLERGEN-> Fish
```

Before an agent recommends food to someone with an allergy, it calls `check_safety` over **MCP**. One variable-length Cypher query walks every chain from the dish to the allergens the user rules out. If a path exists, the verdict is *unsafe* and **the path is the proof**. `make_safe` then returns a safe version: the composite is rebuilt from its own parts with the offending part swapped by a documented substitute (*"make the dressing with tamarind instead of Worcestershire, and choose one made without anchovies"*).

> **Relate by Neo4j Hackathon 2026 entry** · theme *Context, connected*
> Live demo: [foodforge.sidmalik.dev](https://foodforge.sidmalik.dev) · Demo video: [YouTube](https://www.youtube.com/watch?v=5wHdAiYGDsU) · Devpost: [FoodForge](https://devpost.com/software/foodforge-hidden-allergen-guardrail-for-ai-agents) · MCP endpoint for agents: `https://foodforge.sidmalik.dev/mcp/`
> Repo: [github.com/SiddhantMalik/foodforge](https://github.com/SiddhantMalik/foodforge) · License: MIT

**Contents:** [At a glance](#at-a-glance-for-judges) · [How it uses Relate](#how-it-uses-relate) · [Try it](#try-it) · [Setup and run](#setup-and-run) · [Tools and AI used](#tools-and-ai-used) · [Benchmark](#benchmark-hidden-allergens) · [Known limitations](#known-limitations)

## At a glance (for judges)

| | |
|---|---|
| **What it does** | A hidden-allergen guardrail for AI agents over MCP. Composite foods are `MADE_WITH` chains, allergens are nodes, and every unsafe verdict comes with the graph path that proves it, plus a safe version of the dish. |
| **Relate mode** | Embedded, **Directory mode** (a WAL plus Parquet shards under `backend/data/foodforge/`), via the Python package `relate-db` 1.4.0. A freshly seeded copy is committed at `backend/data/snapshot/foodforge/`. |
| **Why that mode** | FoodForge is one shared guardrail service: every household is a `Person` node in the same persistent store as the food graph, and the API server is its single writer, so concurrent writes from many agents are serialised and none is lost. Directory mode also lets the stdio MCP server and scripts open the same store read-only while the server writes, which a single `.rl` file does not allow. Details in [Why Directory mode](#why-directory-mode). |
| **What the graph models** | 199 hand-checked composite foods (sauces, pastes, doughs and everyday dishes from biryani to tiramisu) as `MADE_WITH` chains (982 edges, each `always` or `often`, and each carrying the Wikipedia article it was checked against as `source_url`); 5,577 more dishes from **Wikidata** (CC0) as 12,148 `listed` edges, which can prove a dish unsafe but never safe, because Wikidata's ingredient lists are incomplete; 2,360 store-bought food types from **Open Food Facts** (ODbL, 1.09M product labels) as 3,921 `labels` edges that record what share of real labels declare each allergen; 10 `Allergen` nodes reached through `CONTAINS_ALLERGEN` edges, and the culinary layer it grew from: ingredients and the flavors, aroma compounds, textures, techniques, cuisines, culinary roles, diets and reference dishes that connect them, plus real recipe co-occurrence from 56k recipes and a 987-molecule flavor table (Ahn et al. 2011): 186 hand-curated ingredients (including 47 everyday staples like spaghetti, pecorino, anchovies and pine nuts) and 130 imported from the dataset. Every edge carries strength, confidence and an evidence tier. |
| **Hybrid retrieval** | A Relate vector index over ingredient profiles (computed from graph edges), combined in one Cypher query with graph evidence. Used for substitutions and "like X but vegan". |
| **Connected context for agents** | The MCP server (`backend/app/mcp_server.py`) is the product. Headline tools: `check_safety`, `make_safe`, `whats_in`, `household_profile` / `update_household_profile`. Also: `analyze_recipe`, `household_profile`, `update_household_profile`, `add_pairing`, `similar_ingredients`, `path_between`, `pairings`, `explain_combination`, `invent_dishes`, `rate_dish`, `schema` and a read-only `cypher`. |
| **Inspect the store** | A prebuilt Directory-mode store is committed at `backend/data/snapshot/foodforge/` (`manifest.json`, `nodes/*.parquet`, `relationships/*.parquet`, `wal/`), including vectors and the vector index. Run `python backend/scripts/query.py --db backend/data/snapshot/foodforge --stats`, or any Cypher query. It opens `read_only=True`, so it also works on the live store while the server runs. The exact seed is also in `backend/data/seed_graph.json`. |
| **LLM (optional)** | Google Gemini `gemini-2.5-flash` writes the recipe text from graph context. Put your own key in `.env` as `GEMINI_API_KEY`. Without a key, a deterministic template writer is used and everything else works the same. |
| **API keys and onboarding** | The web app's *Connect* page issues stateless, signed API keys for `/mcp/` (a key can carry a household) and shows copy-paste setup for Claude Code, Claude Desktop, Cursor, VS Code and Windsurf. A guided tour opens on the first visit. See [API keys](#api-keys-for-the-hosted-mcp-server). |
| **Relate's own MCP server** | See [below](#relates-own-mcp-server-on-the-same-file): `relate serve --database backend/data/snapshot/foodforge --read-only --mcp stdio` serves the same store for plain Cypher. |
| **Tests** | `cd backend && pip install -r requirements-dev.txt && pytest` (191 end-to-end tests on a freshly seeded store, including signed API keys on `/mcp/`, including 13 hidden-allergen cases and a check that every cached allergen list equals what the chains reach). |

## How it uses Relate

| | |
|---|---|
| **Relate mode** | **Directory** (embedded, via the Python package `relate-db` 1.4.0) |
| **Path to the persistent store** | `backend/data/foodforge/`: the live store, created on first run by `./run.sh` or `python backend/scripts/seed_graph.py`. A freshly seeded copy is committed at **`backend/data/snapshot/foodforge/`**, so you can open the graph right after cloning, without running anything. |
| **Why this mode** | FoodForge is one shared guardrail service: every household is a `Person` node in the same persistent store as the food graph, and the API server is its single writer, so concurrent writes from many agents are serialised and none is lost. Directory mode also lets the stdio MCP server and scripts open the same store read-only while the server writes, which a single `.rl` file does not allow. |
| **Relate features used** | Cypher (variable-length paths, `UNWIND` batches, `MERGE` write-back), a `VECTOR INDEX` for hybrid retrieval, read-only snapshot readers beside the writer, and Relate's own MCP server on the committed store. |

Relate (`relate-db`) is an embedded property-graph database queried with Cypher. FoodForge uses it as the **only** source of culinary knowledge at inference time:

- **The guardrail.** `check_safety` and `make_safe` run one variable-length path query (`-[:MADE_WITH*0..6]->(:Ingredient)-[:CONTAINS_ALLERGEN]->(:Allergen)`) over all of a dish's ingredients at once, and a sibling query for diets. The paths come back as `nodes(p)` and `relationships(p)` and are returned to the agent as proof. `whats_in` runs `-[:MADE_WITH*1..6]->` to list everything a food is made of. When a composite is unsafe, `make_safe` recurses into its `MADE_WITH` children (up to 3 levels), leaves out `often` parts and swaps `always` parts along documented `REPLACES` edges.

- **Storage.** The `backend/data/foodforge/` directory (Relate Directory mode) persists across restarts and holds the food graph and every household. Seeding uses batched `UNWIND $rows CREATE (n:Entity:Label) SET n += r` per label and per relationship type, plus indexes on `id`.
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

### Why Directory mode

FoodForge is a shared service, not a personal file. One server holds the food graph and every household that uses it, and many agents call it at once.

- **Many households, one store.** Each household is a `Person` node (`person:<household>`) with its allergies, diets, likes, dislikes and pantry. Agents choose a household with the `household` argument on the MCP tools, or the `X-Household` header or `household` field on the API (`GET /api/households` lists them). The guardrail runs against the same graph for everyone, and a fix to an edge reaches every household at once.
- **Concurrent writers.** Relate allows one writer per store, and FoodForge makes the API server that writer. Every query goes through one worker thread that owns the connection, so a meal-planning agent and a grocery agent can update the same household at the same moment without losing a write. `tests/test_households.py` runs 28 concurrent profile writes across 13 households and checks that every one landed.
- **Readers beside the writer.** In Directory mode another process can open the store `read_only=True` while the server writes. It sees a snapshot taken at open. The stdio MCP server (`python -m app.mcp_server`) does this automatically when the API already owns the store (`GraphService.open_shared`), and so does `scripts/query.py`. With the single-file store we shipped before, the second process failed to open until the API was stopped.
- **Inspectable and small.** The store is a `manifest.json`, Parquet shards and a WAL: 1.5 MB, against 39 MB for the same graph as a `.rl` bundle. It is committed to the repo and diffs in git. `relate clone` converts it to a `.rl` file and back if you want one file to hand around.

### Use it from an AI agent (MCP)

FoodForge exposes the graph as tools over the Model Context Protocol, so an agent answers food questions from Relate instead of from memory, and cites the paths it used.

| Tool | What it returns |
|---|---|
| `check_safety` | The guardrail: `safe`, `unsafe` or `unverified` for a dish, menu line or ingredient list, with every proof path from an ingredient to a ruled-out allergen (or meat/seafood for a diet), marked `hidden` when it runs through a composite |
| `whats_in` | Everything a food is made of, down every `MADE_WITH` chain, and every allergen those chains reach |
| `make_safe` | Proof paths plus a safe version of a recipe or ingredient list for allergies, diets and dislikes: each swap with its evidence (documented swap, same role, shared traits and molecules) and paths; what has no safe substitute is listed as removed; anything it can't recognise is listed as `unknown` and the `status` is then `unverified` or `unsafe`, never `safe` |
| `analyze_recipe` | Maps a pasted recipe to the graph: why it works (one cited path per ingredient), graph-discovered twists, and a safe version |
| `household_profile` / `update_household_profile` | Reads or writes one household's profile: allergies, diets, likes, dislikes and pantry (`Person` node, `LIKES` / `DISLIKES` / `HAS_IN_PANTRY` edges). Pass `household` to choose it; a new id creates it |
| `list_households` | Every household in the shared store |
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

**Hosted (streamable HTTP):** the web app serves the tools at `/mcp/`, e.g. `http://localhost:8000/mcp/`. The *Connect* page of the web app ([foodforge.sidmalik.dev/connect](https://foodforge.sidmalik.dev/connect)) generates an API key and gives a copy-paste config for Claude Code, Claude Desktop, Cursor, VS Code, Windsurf and curl, with your key and the server URL filled in. See [API keys](#api-keys-for-the-hosted-mcp-server).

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

### API keys for the hosted MCP server

Generate a key on the *Connect* page, or with `curl -X POST https://<host>/api/keys -H 'content-type: application/json' -d '{"label":"laptop","household":"garcia-family","days":365}'`. Send it on every MCP request as `Authorization: Bearer <key>` (or `X-API-Key: <key>`). Then add it to your client:

```bash
# Claude Code
claude mcp add --transport http foodforge https://foodforge.sidmalik.dev/mcp/ --header "Authorization: Bearer ff_..."
```

```jsonc
// Cursor: ~/.cursor/mcp.json   (Windsurf: ~/.codeium/windsurf/mcp_config.json, with "serverUrl" in place of "url")
{ "mcpServers": { "foodforge": { "url": "https://foodforge.sidmalik.dev/mcp/", "headers": { "Authorization": "Bearer ff_..." } } } }

// VS Code: .vscode/mcp.json
{ "servers": { "foodforge": { "type": "http", "url": "https://foodforge.sidmalik.dev/mcp/", "headers": { "Authorization": "Bearer ff_..." } } } }

// Claude Desktop: claude_desktop_config.json (via mcp-remote; needs Node.js)
{ "mcpServers": { "foodforge": { "command": "npx",
    "args": ["-y", "mcp-remote", "https://foodforge.sidmalik.dev/mcp/", "--header", "Authorization:${FOODFORGE_AUTH}"],
    "env": { "FOODFORGE_AUTH": "Bearer ff_..." } } } }
```

How keys work (`backend/app/api_keys.py`):

- **Stateless and signed.** A key is `ff_<payload>.<signature>`: the payload holds a key id, label, household and expiry, and the signature is an HMAC-SHA256 under `FOODFORGE_KEY_SECRET`. The server stores nothing, so keys work on Vercel, where the filesystem resets between instances. `GET /api/keys/verify` checks one.
- **The key picks the household.** A key issued for `garcia-family` makes every MCP call that doesn't name a household use that one, so the agent doesn't have to be told the allergies again. An explicit `household` argument still wins.
- **Optional by default.** `/mcp/` still accepts calls with no key, so the demo URL works as before. Set `FOODFORGE_REQUIRE_KEY=1` to refuse calls without one. A wrong or expired key is always refused with a 401, never treated as anonymous.
- **Limits.** Anyone who can open the site can generate a key, so a key identifies a caller and gates access when required; it is not an account system. A single key can't be revoked: keys expire (default one year), and changing `FOODFORGE_KEY_SECRET` revokes all of them at once.
- **On Vercel, set `FOODFORGE_KEY_SECRET`** (any long random string, e.g. `openssl rand -hex 32`) in the project's environment variables. Without it each serverless instance makes its own secret and a key stops working when the instance changes; the Connect page warns about this. Locally the secret is generated once and kept in `backend/data/.key_secret` (gitignored).

## Try it

- **Web app:** [foodforge.sidmalik.dev](https://foodforge.sidmalik.dev). A short guided tour opens on your first visit (replay it from *Tour* in the top bar). Open *Safety check*, pick the Caesar salad example with a fish allergy, and follow the proof path. Then try *What's in it* on ponzu.
- **From an agent:** open *Connect* to generate a key and copy the config for your client, or add `https://foodforge.sidmalik.dev/mcp/` as a streamable HTTP MCP server and ask *"I'm allergic to fish. Is a Caesar salad without anchovies safe?"*. The agent calls `check_safety` and quotes the path.
- **Locally:** `./run.sh` (see [Setup and run](#setup-and-run)), then open http://localhost:5173.
- **The graph itself:** `python backend/scripts/query.py --db backend/data/snapshot/foodforge --stats`.

The hosted demo runs on Vercel, where the store is copied into `/tmp` on each cold start: households and ratings you add there reset when the instance is recycled. Run it locally for a store that persists.

## Setup and run

Requirements: Python 3.10+ and Node 18+.

**LLM provider, model and key (optional).** FoodForge uses **Google Gemini, model `gemini-2.5-flash`**, only to write recipe prose for the dish inventor. Put your key in a `.env` file at the repo root (copy `.env.example`) as `GEMINI_API_KEY=...`; on Vercel, add it as an environment variable. Any OpenAI-compatible endpoint works instead (`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, default `gpt-4o-mini`). With no key, everything works: the safety check, what's-in, households and MCP never call an LLM, and recipes fall back to a deterministic template writer.

```bash
./run.sh            # installs deps if missing, seeds the graph if empty, starts API :8000 + web :5173
```

Or step by step:

```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_graph.py --reset           # builds the data/foodforge/ directory store (~5 s)
uvicorn app.api:app --port 8000 --reload

# frontend (new terminal)
cd frontend
npm install
npm run dev                                    # http://localhost:5173 (proxies /api → :8000)
```

Production-style single process: run `npm run build` in `frontend/`. FastAPI then serves `frontend/dist` at http://localhost:8000.

### Vercel (the hosted demo)

`vercel.json` deploys the repo as one Vercel project with two [services](https://vercel.com/docs/services): `frontend` (the Vite app in `frontend/`, served at `/`) and `backend` (the FastAPI app in `backend/`, entry point `backend/vercel_app.py`, served at `/api/*` and `/mcp`). The browser calls the API on the same domain, so the services need no bindings. Import the repo at vercel.com/new and deploy; no settings are needed. Optionally add `GEMINI_API_KEY` as an environment variable, and add `FOODFORGE_KEY_SECRET` so API keys from the Connect page keep working across serverless instances. Run both locally with `vercel dev`.

Vercel's filesystem is read-only except `/tmp`, so each cold start copies the prebuilt Relate Directory store from `backend/data/snapshot/foodforge` into `/tmp`. Safety checks, the graph and MCP work fully. Household profiles, pairings and ratings work too, but reset when the instance is recycled, and the Household page says so. For a store that persists, use Docker on a host with a disk (below).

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
| `FOODFORGE_DB` | `backend/data/foodforge` | Relate store: a directory (Directory mode); a path ending in `.rl` opens a single-file store instead |
| `FOODFORGE_READ_ONLY` | – | `1` opens the store read-only (a snapshot beside a running writer) |
| `FOODFORGE_WEIGHTS` | see below | Compatibility weights, e.g. `flavor_coherence=.3,graph_strength=.25` |
| `FOODFORGE_CACHE_DIR` | `backend/data/cache` | Unsaved generated dishes (survive restarts) |
| `GEMINI_THINKING_BUDGET` | `0` | Thinking budget for Gemini 2.5 models (0 = off, fastest) |
| `FOODFORGE_KEY_SECRET` | generated, kept in `backend/data/.key_secret` | Signs MCP API keys. **Set it on Vercel** so keys work across instances; changing it revokes every key |
| `FOODFORGE_REQUIRE_KEY` | – | `1` makes `/mcp/` refuse calls without a valid key |
| `CORS_ORIGINS` | `*` | API CORS |

**No LLM key?** FoodForge still works. A deterministic template writer builds the recipe from the same graph context: components, techniques, paths. The LLM is only a writer. It never chooses ingredients, and its output is validated:
- Unknown ingredients are stripped.
- Missing ones are re-added.
- Claims that don't cite a real path id are dropped.

If no cited claims remain, FoodForge falls back to the template.

## The query

```cypher
UNWIND $ids AS iid
MATCH p = (food:Ingredient {id: iid})-[:MADE_WITH*0..6]->(src:Ingredient)-[:CONTAINS_ALLERGEN]->(a:Allergen)
WHERE a.key IN $allergens
RETURN iid, a.key AS allergen, length(p) AS hops,
       [n IN nodes(p) | {id: n.id, name: n.name}] AS nodes,
       [r IN relationships(p) | {type: type(r), certainty: coalesce(r.certainty, 'always'), note: r.notes}] AS rels
```

That is the whole safety verdict (`backend/app/grounding.py`, `ALLERGEN_PATH_CYPHER`). A path of length 1 is a direct allergen (anchovies → fish). A longer path is a **hidden** allergen. A sibling query does the same for diets (a vegetarian's Caesar dressing reaches anchovies, a category `seafood` node; marshmallows reach gelatin). Every `MADE_WITH` edge carries a `certainty`:

- `always`: the food is defined by it, or every mainstream recipe uses it (dashi → bonito flakes).
- `often`: many recipes or brands use it (gochujang → wheat, pad thai → dried shrimp). It still makes the verdict unsafe, because a false "check the label" is better than a false "safe", and the agent is told to say so.

## Why a graph, not a tag list or a prompt

- **A tag can't say why.** A list of allergens on "Caesar salad" tells an agent *that*, not *why*, and it goes stale when a sub-recipe changes. In FoodForge a composite has no allergen edges of its own: every allergen is reached through `MADE_WITH`. The `allergens` property on a node is only a cache of what its chains reach, and a test checks that cache against the Cypher derivation for every ingredient.
- **A prompt can't be fixed once.** A model that misses the anchovy in Worcestershire can miss it again tomorrow. When FoodForge is wrong, the error is an edge you can find, fix and test, and every later answer is fixed.
- **The proof is checkable.** The agent can quote the path to the user, and the user can check each hop.

## Four headline tools

| | For an agent (MCP tool) | In the web app |
|---|---|---|
| **Is it safe?** | `check_safety(food or ingredients, allergens, diets)` → `safe` / `unsafe` / `unverified`, with proof paths | *Safety check* |
| **Make it safe** | `make_safe(recipe_text or ingredients, allergens, diets)` → proof, plus swaps, rebuilt composites and what to leave out | *Safety check*, "Safe version" |
| **What's in it?** | `whats_in(food)` → every `MADE_WITH` chain and every allergen it reaches | *What's in it* |
| **Remember the household** | `household_profile`, `update_household_profile` | *Household*: each household's allergies and diets are a `Person` node in the shared store, applied on every call |

Also available, in the sidebar of the app and as extra MCP tools: `schema` and a read-only `cypher`, `similar_ingredients` (hybrid vector + graph substitutes), `path_between`, `pairings`, `explain_combination`, `analyze_recipe`, and the original dish inventor (`invent_dishes`, `rate_dish`, `add_pairing`).

### The deepest chain in the graph

`backend/scripts/longest_paths.py` lists the longest dish-to-allergen routes in the committed store. The deepest is five edges, and it is the same Caesar salad, this time for a gluten allergy:

```
Caesar salad -MADE_WITH-> Caesar dressing -MADE_WITH-> Worcestershire sauce -MADE_WITH (often)-> Malt vinegar -MADE_WITH-> Barley -CONTAINS_ALLERGEN-> Gluten
```

Macaroni and cheese reaches both dairy and gluten in five edges too (Mornay sauce → béchamel → roux → butter / wheat flour).

### Everyday allergen names, and never "safe" by omission

Users say "milk", "peanuts", "tree nuts", "eggs", "wheat" or "seafood", not `dairy` or `tree_nut`. `backend/app/allergens.py` maps everyday names onto the 10 allergen keys (`nuts` means tree nuts and peanuts, `seafood` means fish and shellfish). A name it can't map (say "kiwi") makes the verdict `unverified`, never `safe`, and saving it to a household profile is refused. The guardrail also never skips a dish word: "chicken jalfrezi" is `unverified` because the graph doesn't break jalfrezi down, rather than `safe` because chicken is.

### Out-of-sample test

`backend/scripts/fresh_test.py` checks 30 everyday dishes picked after the graph was built, against hand-written truth (`backend/data/benchmark/fresh_results.json`): **0 wrong "safe"**, 0 false alarms, 10 correct "unsafe", 2 correct "safe" and 18 honest "unverified". Those 18 dishes were then added with sources; the in-sample re-run (`fresh_results_after_wave2.json`) gets 24 unsafe and 5 safe right, still 0 wrong "safe", and one cautious flag (guacamole with milk, through the `often` sour cream edge).

### Example: Caesar salad, fish allergy

```
check_safety(food="Caesar salad, hold the anchovies", allergens=["fish"])
→ verdict: unsafe
  Caesar salad (hidden):
    Caesar salad -MADE_WITH-> Caesar dressing -MADE_WITH (often)-> Anchovies -CONTAINS_ALLERGEN-> Fish
    Caesar salad -MADE_WITH-> Caesar dressing -MADE_WITH-> Worcestershire sauce -MADE_WITH-> Anchovies -CONTAINS_ALLERGEN-> Fish

make_safe(recipe_text="Caesar salad", allergens=["fish"])
→ rebuilt: Make Caesar salad yourself: rebuild Caesar dressing
    Make Caesar dressing yourself: choose one made without Anchovies (many are); Worcestershire sauce -> Tamarind
      (documented swap: "Tamarind carries Worcestershire's tangy-sweet depth")
  status: safe   result: romaine, croutons, Parmigiano, egg, lemon, garlic, olive oil, Dijon, tamarind
```

More chains in the graph, all covered by `backend/tests/test_guardrail.py`:

| Dish | Allergy or diet | Proof path |
|---|---|---|
| Miso soup | fish | Miso soup → Dashi → Katsuobushi (bonito flakes) → Fish |
| Ponzu | fish, gluten | Ponzu → Dashi → Katsuobushi → Fish; Ponzu → Soy sauce → Wheat flour → Gluten |
| Teriyaki chicken | coeliac | Teriyaki sauce → Soy sauce → Wheat flour → Gluten |
| Bibimbap with gochujang | coeliac | Gochujang → Wheat flour (often) → Gluten |
| Pesto pasta | tree nut | Pesto → Pine nuts → Tree nuts |
| Hummus | sesame | Hummus → Tahini → Sesame seeds → Sesame |
| Thai red curry | shellfish | Thai red curry paste → Shrimp paste → Shellfish |
| Laksa | tree nut | Laksa paste → Candlenuts → Tree nuts |
| Chicken korma | tree nut | Korma sauce → Cashews → Tree nuts |
| Pad thai | vegetarian | Pad thai → Fish sauce → Anchovies (seafood) |
| Marshmallows | vegetarian | Marshmallows → Gelatin (meat) |
| French onion soup | vegetarian | French onion soup → Beef stock (meat) |

**Nothing unverified is ever called safe.** A word the graph doesn't know is listed under `unknown` and the verdict becomes `unverified`, or `unsafe` when the word itself implies a ruled-out allergen ("sardine" under a fish allergy).

## Benchmark: hidden allergens

Four benchmarks against **Claude Sonnet** answering on its own. Every raw answer, the exact context each model saw, and the scoring scripts are committed in `backend/data/benchmark/`. In short:

| | Questions | Sonnet alone: right / **miss** | Sonnet + FoodForge: right / **miss** | Blind? |
|---|---|---|---|---|
| **Label-150**: store-bought foods, truth from 1.09M product labels | 1,115 | 930 / **12** | **1,102 / 0** | No: FoodForge holds the label counts (open book) |
| **Wiki-150**: famous dishes, truth frozen in git first | 1,350 | **1,079 / 0** | 1,043 / 1 | Yes |
| **Label-38**: sauces, truth from labels (run before the label layer) | 266 | 220 / 11 | 225 / 11 | Yes |
| **Deep-45**: hand-picked deep chains | 45 | 37 / 0 (8 hedges) | FoodForge alone: 45 / 0 | No: picked from the graph |

The details follow. **How answers are scored.** For each dish and allergy the answer is `safe`, `unsafe` or `check` (FoodForge's `unverified` counts as `check`). A **miss** is "safe" when the dish contains the allergen or commonly does: the dangerous error. A **false alarm** is "unsafe" for a dish that doesn't contain it. A **hedge** is "check" when a definite answer was possible. For an allergen that is only *sometimes* present, "check" or "unsafe" are both right and only "safe" is wrong.

### Wiki-150: 150 dishes × 9 allergens = 1,350 questions

- **Dishes chosen without looking at the graph:** the 150 most-linked dish articles on English Wikipedia, after a written rule that skips generic classes ("soup"), single ingredients, drinks and brands.
- **Truth written and frozen in git before any system was run** (commit `21cacaa`, `backend/data/benchmark/wiki150_truth.txt`): for each dish, which allergens it contains, which it *may* contain, with the reason.
- **A held-out half.** Dishes are split by a hash of their name. We were allowed to add recipes to the graph only for the *dev* half. The **held-out** half (76 dishes, 684 questions) got no new curation for this benchmark (a few, like samosa and ramen, were already in the graph from earlier work), so it measures how FoodForge does on food it wasn't built for.
- **Sonnet** was asked through Claude Code subagents with no tools, 10 dishes per call, one line per dish and allergy (`scripts/benchmark_wiki150.py` has the prompt). *Sonnet + FoodForge* is the same prompt with FoodForge's `check_safety` result for each question in context, as an agent using the MCP server would see it.

| Wiki-150, all 1,350 questions | Right | **Miss** | Hedge | False alarm | Answer carries a graph proof |
|---|---|---|---|---|---|
| Claude Sonnet alone | **1,079** | **0** | 271 | 0 | 0 |
| FoodForge alone, before this benchmark (10 Dec graph) | 592 | 32 | 709 | 17 | 110 |
| FoodForge alone, now | 955 | 13 | 374 | 8 | 272 |
| Sonnet + FoodForge, run 1 | 981 | 11 | 350 | 8 | 272 |
| Sonnet + FoodForge, run 2 (`safe` now states its scope) | 1,043 | 1 | 298 | 8 | 272 |
| FoodForge alone, with the label layer (not blind) | 876 | 1 | 463 | 10 | 292 |

| Held-out half only (684 questions, no curation for this benchmark) | Right | **Miss** | Hedge | False alarm | Proof |
|---|---|---|---|---|---|
| Claude Sonnet alone | **536** | **0** | 148 | 0 | 0 |
| FoodForge alone, now | 302 | 13 | 366 | 3 | 91 |
| Sonnet + FoodForge, run 2 | 441 | 1 | 239 | 3 | 91 |

**What this says, plainly.**

- **Claude Sonnet is very good at this on its own.** It made no dangerous error on 1,350 questions. On famous dishes, FoodForge does not make Sonnet more accurate, and we don't claim it does. A caveat in Sonnet's favour: the truth key was written with help from a Claude-family model, so it may share Sonnet's view of what a "typical" recipe is.
- **What FoodForge adds is proof, not accuracy.** 272 of Sonnet + FoodForge's answers come with a path a person can check (*Pad thai → Fish sauce → Anchovies → Fish*). Sonnet alone gives a sentence. When a path is wrong, you fix one edge and every answer through it is fixed.
- **The most useful thing the benchmark found was a failure of ours: agents over-trust a tool.** In run 1, when FoodForge said `safe` for a dish whose recipe in the graph didn't have the allergen, Sonnet deferred to it even where it knew common versions do (shakshuka served with bread, samosa fried in ghee). It made 11 misses it never makes alone. We changed `check_safety` so a `safe` now says what it covers ("Safe for the recipe in FoodForge's graph: X is made with ... Versions made differently are not covered"). Run 2, same model and prompt: 11 misses became 1. We think any tool that returns "safe" to an agent should do this.
- **FoodForge on its own misses 13 held-out questions.** 12 are dishes already in the graph whose recipe left out a common version (ghee in samosa dough, dashi in ramen, fish stock in paella, egg-white marshmallows), and one is "tortilla" read as a corn tortilla. We fixed what we could find (`composites_wave3.POST_BENCHMARK`, and "pepper sauce" is no longer read as black pepper). Re-run after those fixes, FoodForge alone has 1 miss (tortilla read as a corn tortilla for gluten) and 962 right, but that run is **not blind**, so we don't use it in the tables above.
- **The label layer costs Wiki-150 some confidence, on purpose.** With label counts in the graph, FoodForge alone goes from 962 right to 876 with no new miss: 111 answers became "check" because store-bought versions often carry the allergen (13 of 241 halva labels declare egg, 16 of 85 baklava labels declare egg), and 26 hedges became right because the labels prove absence. Wiki-150's truth is about the classic recipe; a shopper holding a packet needs the label answer. 2 new false alarms are store-bought facts the recipe key doesn't share (802 of 1,303 waffle labels declare soy).
- **FoodForge before this benchmark had 32 misses.** Most came from dishes it didn't know being read as a list of their ingredients. The guardrail now never calls a dish safe when only part of its name matched, or when its recipe comes only from Wikidata.

### Label-38: what real product labels declare

The Wiki-150 truth key is our judgement. This one isn't. From **Open Food Facts** (ODbL) we took every sauce and condiment category with at least 30 products whose ingredient list is marked complete (`scripts/import_off_labels.py`), and counted how many products declare each allergen. A category is **contains** when at least 50% of labels declare it, **may contain** at 10–50%, **absent** at 2% or less; in between is skipped. That gives 38 foods (hoisin sauce, pesto, Worcestershire sauce, tzatziki, ...) and 266 questions: 32 contains, 49 may, 185 absent.

| Label-38, 266 questions | Right | **Miss** | Hedge | False alarm | Proof |
|---|---|---|---|---|---|
| Claude Sonnet alone | 220 | 11 | 35 | 0 | 0 |
| FoodForge alone | 103 | **8** | 155 | 0 | 20 |
| Sonnet + FoodForge | **225** | 11 | 30 | 0 | 20 |
| FoodForge alone, with the label layer (open book) | 230 | 4 | 32 | 0 | 36 |

- **Store-bought products are harder than recipes, for both.** Sonnet's 11 misses are all products that often contain an allergen the classic recipe doesn't: egg in cocktail sauce and in French "Burgundy-style" fondue sauce (both mayonnaise-based on the shelf), milk in pizza sauce and rouille, egg in pesto.
- **FoodForge alone misses the same kind of thing for the foods it knows** (soy in many oyster and Worcestershire sauces, sesame in teriyaki), and says `unverified` for the foods it doesn't. Its first run had 17 misses; 9 came from reading "pepper sauce" as black pepper and "pizza sauce" as pizza, which we fixed before the run in the table. The Sonnet + FoodForge run used the fixed version.
- The lesson for a shopping agent is the one a label already tells you: for packaged food, a recipe graph can prove an allergen is there, but only the label can prove it isn't.

Reproduce: `python scripts/benchmark_wiki150.py --tag now`, `python scripts/score_wiki150.py`, `python scripts/benchmark_labels.py`, `python scripts/score_labels.py`.

### Label-150: store-bought food, 1,115 questions, against 1.09 million labels

FoodForge's graph now carries what real product labels declare. `scripts/import_off_dump.py` reads the **full Open Food Facts database export** (ODbL; every product whose ingredient list is marked complete: 1,086,253 products) and counts, for each of 3,710 product categories, how many products declare each allergen. `app/off_layer.py` turns 2,360 of them that name one food a person would ask about (not buckets like "Breads") into graph evidence:

```
Cocktail sauce -MADE_WITH (on 55 of 71 labels)-> Egg (declared on labels) -CONTAINS_ALLERGEN-> Egg
```

An edge is added when at least 10% of labels declare the allergen; at most 2% (and no recipe path) lets the guardrail say *safe* and why ("0 of 152 product labels declare egg"); in between it says *unverified*. A food FoodForge already has a recipe for gets a separate "(store-bought)" twin, so label counts never leak into other recipes.

**Benchmark.** 150 food types picked by a hash of their name (rule committed before any run), 9 allergens, truth = the label share with the same bands as Label-38 (contains ≥ 50%, may contain 10–50%, absent ≤ 2%): 1,115 questions.

| Label-150, 1,115 questions | Right | **Miss** | Hedge | False alarm | Proof |
|---|---|---|---|---|---|
| Claude Sonnet alone | 930 | **12** | 173 | 0 | 0 |
| FoodForge alone | 1,091 | 0 | 22 | 2 | 132 |
| **Sonnet + FoodForge** | **1,102** | **0** | 12 | 1 | 129 |

- **This one is open book.** The truth and FoodForge's label layer come from the same counts, so FoodForge alone scoring high says only that the layer is wired correctly. What it does show: **an agent with FoodForge's answer in hand made no dangerous error and hedged 12 times; the same model alone made 12 dangerous errors and hedged 173 times.** Sonnet doesn't know what's in store-bought food; FoodForge does, and says how it knows.
- Sonnet's 12 misses are real products that often carry an allergen the plain food doesn't: milk and gluten in almond paste (13% and 15% of 150 labels), egg in store-bought chicken curry (16% of 190), tree nuts in laminated pastry (11% of 1,031), tree nuts in duchesse potatoes (13% of 32), soy in glutinous rice (11% of 37). Some come from small categories (sorbet, 30 products), where a few products decide the share.
- Run history, all committed: Sonnet + FoodForge was run three times as the label layer changed (1,086 / 0 misses, then 1,101 / 0, then the table's 1,102 / 0 after a label share under 50% became "may contain, read the label" instead of "unsafe"). No run had a miss. The one false alarm: Sonnet called a product unsafe where under 2% of labels declare the allergen.
- The label layer was the user's call: we first held out half of the products as a blind answer key, then switched to using every product, which made this benchmark open book. The earlier blind label result is Label-38 below.

### Deep-45: hand-picked hard cases

The 45 (dish, allergen) pairs where FoodForge's graph has the allergen at least two `MADE_WITH` steps down and, in our judgement, the allergen isn't obvious from the name (`data/benchmark/deep45_truth.txt`, frozen before the run). Picked from FoodForge's own graph, so FoodForge's 45/45 is expected; the point is what a strong model does with them.

| Deep-45 | Right | Miss | Hedge |
|---|---|---|---|
| Claude Sonnet alone | 37 | 0 | 8 |
| FoodForge alone | 45 (each with a path) | 0 | 0 |

Sonnet never missed one, but on 8 it named the right suspect and still answered "check": Caesar salad with the anchovies held (fish), japchae ("soy sauce contains wheat"), moussaka (béchamel), massaman curry and gado-gado (shrimp paste), ponzu (bonito), banh mi (mayonnaise), romesco (bread). FoodForge answers each with the chain, e.g. *Moussaka → Bechamel sauce → Roux → Wheat flour → Gluten*.

### Earlier: 46 hand-written traps (Gemini)

`backend/scripts/benchmark_hidden.py` asks 46 questions phrased the way users ask (*"It's just miso, tofu and seaweed"*): 36 traps and 10 safe controls. On Gemini 3.5 Flash Lite (10 Dec 2026) the model alone got 40 right with 5 hedges and 1 invented allergen; with `check_safety` in context it got 46, each with a path. The graph was built with those foods in mind, so this shows coverage, not generalisation; that is why we built Wiki-150. Results: `backend/data/benchmark/hidden_results.json`.

## Relate's own MCP server, on the same file

FoodForge's MCP server (below) gives agents the four guardrail tools. Relate also ships its own MCP server, which serves any store for plain Cypher. Point it at the committed snapshot, read-only, and an agent can run the guardrail query itself:

```bash
# install the relate CLI: https://relatedb.ai (curl -sSfL https://relatedb.ai/install.sh | bash)
relate serve --database backend/data/snapshot/foodforge --read-only --mcp stdio
# or over streamable HTTP on localhost:7475
relate serve --database backend/data/snapshot/foodforge --read-only --mcp 7475
```

```json
{
  "mcpServers": {
    "foodforge-cypher": {
      "command": "relate",
      "args": ["serve", "--database", "/absolute/path/to/foodforge/backend/data/snapshot/foodforge", "--read-only", "--mcp", "stdio"]
    }
  }
}
```

Then ask the agent: *"Using Cypher on the foodforge graph, find every path from ing:pad_thai through MADE_WITH edges to an Allergen node."* Use both servers together: FoodForge's tools for verdicts and safe versions, Relate's for open-ended questions about the graph. The flags follow Relate's CLI spec (`--read-only` defaults to a snapshot of the store at open); this setup was not tested in our CI, because the CLI isn't installable there.

## Where the data lives

| What | Where |
|---|---|
| Live Relate store (Directory mode, written by the API: households, ratings, saved dishes) | `backend/data/foodforge/` (created on first run, gitignored) |
| Committed snapshot of a freshly seeded store, for inspection | `backend/data/snapshot/foodforge/` |
| Exact node and edge list loaded into Relate | `backend/data/seed_graph.json` |
| Curated ontology tables | `backend/app/seed_data.py`, plus hand-verified staples in `backend/app/staples.py` |
| Derived Ahn et al. 2011 layer (co-occurrence, shared compounds) | `backend/data/datasets/ahn2011_derived.json` |
| Extended Ahn et al. layer (130 more ingredients, 987 molecules, region stats) | `backend/data/datasets/ahn2011_extended.json`, loaded by `backend/app/extended_layer.py` |

Try these on the snapshot:

```bash
cd backend
# the mango → sour ↔ umami ← mushroom chain from the landing page
python scripts/query.py --db data/snapshot/foodforge "MATCH p=(:Ingredient {id:'ing:mango'})-[:HAS_FLAVOR]->(:Flavor)-[:BALANCES]-(:Flavor)<-[:HAS_FLAVOR]-(:Ingredient {id:'ing:mushroom'}) RETURN [n IN nodes(p) | n.name] AS path LIMIT 3"
# vector search: what plays the role of fish sauce?
python scripts/query.py --db data/snapshot/foodforge "MATCH (a:Ingredient {id:'ing:fish_sauce'}) CALL db.index.vector.queryNodes('ingredient_profile', 5, a.profile) YIELD node, score RETURN node.name AS name, score"
# imported ingredients: where their inferred flavors came from
python scripts/query.py --db data/snapshot/foodforge "MATCH (i:Ingredient {curated:false})-[r:HAS_FLAVOR]->(f) RETURN i.name, f.name, r.strength, i.derived_from LIMIT 5"
# the molecules cheddar and parmesan share
python scripts/query.py --db data/snapshot/foodforge "MATCH (:Ingredient {id:'ing:cheddar_cheese'})-[:CONTAINS_MOLECULE]->(m:Molecule)<-[:CONTAINS_MOLECULE]-(:Ingredient {id:'ing:parmesan'}) RETURN m.name LIMIT 10"
# pairs no recipe combines, but chemistry does
python scripts/query.py --db data/snapshot/foodforge "MATCH (a:Ingredient)-[s:SHARES_COMPOUND_WITH]-(b:Ingredient) WHERE a.id < b.id AND NOT (a)-[:CO_OCCURS_WITH]-(b) AND NOT (a)-[:PAIRS_WITH]-(b) RETURN a.name, b.name, s.strength ORDER BY s.strength DESC LIMIT 5"
```

## Graph ontology

**Nodes (9,814 in the committed snapshot, 54,980 relationships, plus saved creations):**

| Label | Count |
|---|---|
| Molecule (dataset flavor compounds) | 987 |
| Ingredient | 8,518: 387 curated (199 of them composite foods), 121 imported from Ahn et al., 5,577 Wikidata dishes, 202 Wikidata parts, and 2,222 Open Food Facts food types (260 of them store-bought twins of a recipe) |
| Allergen | 10 (US top 9 plus mustard) |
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

**Relationships (54,980):** `MADE_WITH` (17,051: 982 hand-checked, 12,148 from Wikidata, 3,921 from Open Food Facts labels), `CONTAINS_ALLERGEN` (306), `CONTAINS_MOLECULE` (14k), `CO_OCCURS_WITH` (13k), `PAIRS_WITH`, `SHARES_COMPOUND_WITH`, `CONTAINS_COMPOUND`, `HAS_FLAVOR`, `HAS_AROMA`, `HAS_TEXTURE`, `BALANCES`, `COMPLEMENTS`, `CONFLICTS_WITH`, `CONTRASTS_WITH`, `ENHANCES`, `REPLACES`, `COOKED_BY`, `TRANSFORMED_BY`, `PRODUCED_BY`, `REQUIRES`, `USED_IN_CUISINE`, `USED_IN_DISH`, `HAS_CULINARY_ROLE`, `FILLS_COMPONENT`, `HAS_DIETARY_PROPERTY`, `SERVED_WITH`, `RELATED_TO`.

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

- **Wikidata (CC0 1.0).** `backend/scripts/import_wikidata.py` queries the Wikidata SPARQL endpoint for foods and dishes and their *has part* (P527) and *made from material* (P186) statements, and writes `backend/data/datasets/wikidata_dishes.json` (committed). `backend/app/wikidata_layer.py` turns it into 5,577 dish nodes and 12,148 `MADE_WITH` edges marked `certainty: listed`, with the Wikidata item as `source_url`. A hand-checked recipe always wins over a Wikidata one with the same name. Parts get their allergens from a name rule and are marked `allergens_verified: false`. Because Wikidata's lists are incomplete, a path through them proves *unsafe*, but a dish known only from Wikidata is never called safe.
- **Open Food Facts (ODbL 1.0).** `backend/scripts/import_off_labels.py` reads, per sauce and condiment category, how many products with a complete ingredient list declare each allergen (`backend/data/datasets/off_label_allergens.json`). That first pass is the ground truth for Label-38. `backend/scripts/import_off_dump.py` then reads the full Open Food Facts export (Hugging Face parquet, 1,086,253 products with a complete ingredient list) into `backend/data/datasets/off_label_counts.json`, and `backend/app/off_layer.py` puts 2,360 food types into the graph as 3,921 `MADE_WITH` edges marked `certainty: labels`, each with the share of labels in its notes and the category page as `source_url`.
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
| POST | `/api/check` | `{ingredients or text, diets, allergens, use_profile}`: the guardrail verdict with proof paths |
| GET | `/api/made-of?food=` | every `MADE_WITH` chain of a food and the allergens it reaches |
| POST | `/api/adapt` | `{ingredients or text, diets, allergens, avoid, use_profile}`: safe substitution with evidence |
| POST | `/api/recipe/analyze` | `{text, diets, allergens, use_profile}`: map a recipe, explain it, twists, safe version |
| GET/PUT | `/api/profile` | one household's profile (`household` or `X-Household`; `allergens`, `diets`, `add_likes`, `add_dislikes`, `add_pantry`, `remove`) |
| GET | `/api/households` | every household in the shared store |
| GET/POST/DELETE | `/api/graph/user-pairings` | your own `PAIRS_WITH` / `CONFLICTS_WITH` edges |
| GET | `/api/benchmark`, `/api/benchmark/legacy` | the hidden-allergen benchmark; the earlier recipe benchmark |

Remix modifiers: `more_experimental`, `more_traditional`, `more_indian|japanese|mexican|mediterranean`, `change_cuisine`, `more_spicy`, `more_acidic`, `more_crunchy`, `more_creamy`, `vegan`, `higher_protein`, `fewer_ingredients`, `simpler`, `faster`.

## Project layout

```
backend/
  app/
    ontology.py              node labels, relationship schema, evidence tiers, components
    composites.py            composite foods (MADE_WITH chains), allergens, documented swaps for hidden parts
    grounding.py             the guardrail: proof-path queries, check_safety, make_safe, household profile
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
  data/foodforge/            the live Relate store, Directory mode (generated)
  data/snapshot/foodforge/   a committed, freshly seeded copy
frontend/                    React + TypeScript + Vite + Tailwind + React Flow
  src/pages/                 Landing, Guardrail (safety check), WhatsIn, Profile, Explorer; RecipeCheck, Studio, DishPage, Saved in "More"
  src/components/            GraphCanvas, DishGraph, PlateArt, TracePanel, IngredientPicker, DishCard, ui/
```

## Known limitations

- **Coverage of composite foods.** 199 composites are hand-checked, plus 5,577 Wikidata dishes that can only ever be proven unsafe (see [Benchmark](#benchmark-hidden-allergens) for how coverage holds up on 150 dishes chosen without looking at the graph). The curated ones are chosen for common hidden-allergen traps and everyday dishes. Each one's `MADE_WITH` edges were checked against its Wikipedia article (linked on every edge as `source_url` and shown in the UI); Wikipedia describes the standard recipe, not a given restaurant's. Recipes and brands vary; `often` edges say so, and nothing outside the graph is ever called safe. The EU's celery, lupin, mollusc and sulphite allergens are not modelled yet, and Parmigiano is treated as vegetarian although it is made with animal rennet.

- **Graph size.** 316 ingredients, of which 130 are imported with inferred attributes (see Data sources). Anything outside it is reported as "not in the graph yet", with a "did you mean" suggestion when one is close, rather than silently dropped.
- **Approximate dataset mappings.** Some Ahn et al. names map loosely, for example paneer to cottage cheese. Those nodes are flagged.
- **Imported ingredients are inferred, not curated.** The 130 dataset ingredients have real recipe and molecule data, but their flavors, roles and techniques are inferred, and their allergen data is unverified. They are labelled in the explorer and excluded whenever an allergy filter is on.
- **Heuristic scores.** Compatibility, novelty and time estimates are FoodForge heuristics, not validated food science. Time is estimated as a cook works: prep the slowest element, run the longest technique, and do the rest of the prep while it cooks. Delicate ingredients (eggs, greens, seafood) cook in a fraction of a technique's typical time.
- **Template writer.** Without an LLM key, the method is assembled from technique templates. It is correct but plain. With Gemini, the prose is better and still validated against the graph.
- **One writer, snapshot readers.** Relate allows one writer per store. The API server is that writer, and the hosted `/mcp/` endpoint shares its connection. A second process (the stdio MCP server, `query.py`) opens a read-only snapshot taken at open: it doesn't see later writes until it reopens. The Python package has no live-follow mode yet.
- **Households are not authenticated.** Any caller can name any household. A real deployment needs an auth layer that maps a token to a household.

## Tools and AI used

- **Relate** (`relate-db` 1.4.0), Directory mode: embedded graph store and Cypher engine for all culinary knowledge at inference time, a vector index for hybrid retrieval, and Relate's MCP server for plain Cypher over the committed store.
- **Backend:** Python, FastAPI, Uvicorn, httpx, the MCP Python SDK.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), lucide icons.
- **Hosting:** Vercel (frontend and backend services), Docker or Render as alternatives.
- **Data:** Ahn et al. 2011 flavor network (CC BY 4.0, Zenodo 11449658) plus a hand-curated ontology.
- **AI at runtime:** Google Gemini `gemini-2.5-flash` (optional) only writes recipe prose from graph context. The safety verdicts never use an LLM. Its output is validated against the graph, and uncited claims are dropped.
- **AI in development:** the project was built with an AI coding assistant (Claude Code).

## Demo video script (2 minutes)

| Time | On screen | Say |
|---|---|---|
| 0:00 | A user tells an assistant: "Fish allergy. Caesar salad, hold the anchovies?" | "Allergens hide inside the foods a dish is made from. Hold the anchovies, and the dressing still has Worcestershire, which is made with anchovies." |
| 0:20 | Claude with the FoodForge MCP server: it calls `check_safety` and answers *unsafe*, quoting *Caesar salad → Caesar dressing → Worcestershire sauce → Anchovies → Fish*. | "FoodForge models composite foods as chains of edges in Relate. One variable-length Cypher query finds the chain. The path is the proof." |
| 0:45 | The web app, *Safety check*: click the Caesar example, then miso soup and teriyaki. Show *Make it without it*: tamarind instead of Worcestershire. | "It doesn't only say no. It rebuilds the dish from its parts, with a documented swap for the part that hides the allergen." |
| 1:10 | Same Caesar salad, gluten allergy: the deepest chain in the graph, *Caesar dressing → Worcestershire → malt vinegar → barley → gluten*. Then *What's in it* on tiramisu, with the Wikipedia source on each edge. | "Five steps down, and every step links to where it came from. Every food, all the way down." |
| 1:25 | The Wiki-150 table in the README. | "On 1,350 questions Claude Sonnet alone made no dangerous error. FoodForge doesn't beat that; it adds proof. And the benchmark caught agents over-trusting our 'safe': a one-line scope fix took Sonnet's misses with FoodForge from 11 to 1." |
| 1:40 | Two households in `/api/households`: the same Caesar check is *unsafe* for one and *safe* for the other. Then `query.py` reading `backend/data/snapshot/foodforge/` while the server runs. | "One Relate store in Directory mode, shared by every household and agent. The server writes, and other processes read beside it." |

**Why graph vs. prompt?** A plain model gives a fluent answer with nothing to check. Here a dish is unsafe only if a path connects it to the allergen, the agent quotes that path, and a wrong answer is a wrong edge you can fix once for every household.
