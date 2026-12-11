"""FoodForge as an MCP server: the food knowledge graph as connected context for AI agents.

An agent (Claude Desktop, Claude Code, Cursor, ...) gets tools that answer from the Relate graph
instead of from model memory. Every answer carries the graph paths and evidence tiers behind it.

Two transports:

* stdio (local):  ``python -m app.mcp_server``  (run from ``backend/``; opens the ``data/foodforge`` directory)
* streamable HTTP (hosted): the FastAPI app mounts the same tools at ``/mcp``, sharing its connection.

Relate's Directory mode allows one writer per store and any number of read-only openers. If the web API
is already running on the same directory, the stdio server opens a read-only snapshot beside it, so
check_safety, make_safe and whats_in work while writes (household updates, ratings) go through the API.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

INSTRUCTIONS = """FoodForge is a hidden-allergen guardrail for AI agents. Before you suggest, order or describe food for
someone with an allergy or diet, call check_safety (or make_safe to also get a safe version). Do not answer
allergy questions from memory: allergens hide inside composite foods (Caesar salad -> Caesar dressing ->
Worcestershire sauce -> Anchovies -> Fish; miso soup -> dashi -> bonito flakes -> Fish; teriyaki -> soy sauce ->
wheat -> Gluten). FoodForge finds those chains with one variable-length Cypher path query over a Relate graph and
returns the path as proof. Quote the proof path to the user. A path marked "often" means many recipes or brands
contain it: tell the user to check the label. Only verdict/status 'safe' means every ingredient was checked.

Headline tools: check_safety (verdict + proof paths), make_safe (verdict + safe version with evidence for every
swap), whats_in (what a food is made of, all the way down, and every allergen it reaches), household_profile /
update_household_profile (remember a household's allergies so you never have to be told twice). Many households
share this store: pass household="<id>" (e.g. "garcia-family") to every call for that household; list_households
shows them. If your API key was issued for a household, calls that don't name one use it.
Other tools: schema and a read-only cypher for anything else; similar_ingredients, path_between, pairings,
explain_combination, analyze_recipe, invent_dishes, rate_dish and add_pairing for culinary questions.
The graph: Ingredient -MADE_WITH-> Ingredient (composite foods, with certainty 'always' or 'often'),
Ingredient -CONTAINS_ALLERGEN-> Allergen (US top 9 plus mustard), plus flavors, compounds, molecules, roles,
techniques and cuisines. Ids are prefixed: ing:anchovy, alg:fish, fla:sour, cui:indian.
Ingredients with curated=false were imported from the Ahn et al. (2011) flavor network: their allergens are
unverified (allergens_verified=false), so FoodForge never calls them safe under an allergy filter."""


def _compact_path(p: dict) -> dict:
    return {
        **({"id": p["id"]} if p.get("id") else {}),
        "pattern": p.get("kind"),
        "path": " -> ".join(f"{n['name']} ({n['kind']})" for n in p.get("nodes", [])),
        "relationships": [f"{e['type']} [{e.get('evidence', '?')}, strength {e.get('strength', '?')}]"
                          for e in p.get("edges", [])],
        "score": p.get("score"),
    }


def _compact_dish(d: dict) -> dict:
    return {
        "id": d["id"],
        "name": d.get("name"),
        "description": d.get("description"),
        "cuisine": d.get("cuisine_inspiration"),
        "ingredients": [i.get("name") for i in d.get("ingredients", [])],
        "scores": d.get("scores"),
        "novelty": d.get("novelty", {}).get("label"),
        "minutes": d.get("minutes"),
        "uses_your_ingredients": d.get("coverage"),
        "difficulty": d.get("difficulty"),
        "why_it_works": d.get("why_it_works"),
        "instructions": d.get("instructions"),
        "evidence_paths": [_compact_path(p) for p in d.get("paths", [])[:8]],
    }


def _compact_safe(res: dict) -> dict:
    """Agents need the proof paths as text, not node lists."""
    for s_ in res["swaps"]:
        s_["paths"] = [_compact_path(p) for p in s_["paths"]]
    for key in ("swaps", "removed", "rebuilt"):
        for x in res.get(key, []):
            x["proof"] = [p["text"] for p in x.get("proof", [])]
    for rb in res.get("rebuilt", []):
        _compact_safe(rb["recipe"])
    res["proof"] = [{"ingredient": p["ingredient"]["name"], "path": p["text"], "hidden": p["hidden"],
                     "certainty": p["certainty"]} for p in res.get("proof", [])]
    res["hidden_allergens"] = [p["text"] for p in res.get("hidden_allergens", [])]
    return res


def build_server(get_engine: Callable[[], Any]) -> MCPServer:
    """Register the FoodForge tools. ``get_engine`` returns a live InventionEngine."""
    mcp = MCPServer("foodforge", instructions=INSTRUCTIONS, version="1.0.0")

    @mcp.tool()
    def graph_overview() -> dict:
        """Node and relationship counts by label/type in the FoodForge Relate graph."""
        s = get_engine().gs.stats()
        s.pop("path", None)
        return s

    @mcp.tool()
    def schema() -> dict:
        """The graph's schema, read live from Relate: node labels with counts, relationship types with
        the labels they connect, property keys, and indexes. Read this before writing Cypher."""
        gs = get_engine().gs
        rels = gs.query("MATCH (a)-[r]->(b) WITH type(r) AS t, [l IN labels(a) WHERE l <> 'Entity'][0] AS f, "
                        "[l IN labels(b) WHERE l <> 'Entity'][0] AS to, count(*) AS c "
                        "RETURN t, f, to, c ORDER BY c DESC")
        return {
            "labels": {r["label"]: r["c"] for r in gs.query(
                "MATCH (n:Entity) UNWIND labels(n) AS label WITH label WHERE label <> 'Entity' "
                "RETURN label, count(*) AS c ORDER BY c DESC")},
            "relationships": [f"(:{r['f']})-[:{r['t']}]->(:{r['to']}) x{r['c']}" for r in rels],
            "property_keys": [r["propertyKey"] for r in gs.query("CALL db.propertyKeys() YIELD propertyKey RETURN propertyKey")],
            "indexes": [{k: i[k] for k in ("name", "type", "labelsOrTypes", "properties")}
                        for i in gs.query("SHOW INDEXES") if i["type"] != "LOOKUP"],
            "conventions": "Every node also has label Entity and a unique `id` (ing:, fla:, cpd:, mol:, tex:, tec:, cui:). "
                           "Molecule nodes are the dataset's 1,107-compound flavor table, linked by CONTAINS_MOLECULE. "
                           "Edges carry strength, confidence, evidence (documented|dataset|culinary|principle|derived|"
                           "hypothesis|user), source, notes, provenance. Ingredient.profile is a vector (index "
                           "ingredient_profile) for db.index.vector.queryNodes.",
        }

    @mcp.tool()
    def path_between(a: str, b: str, max_paths: int = 3) -> dict:
        """Why two ingredients go together (or how they could): the strongest graph paths between them,
        mechanistic first (shared compounds, flavor balance, umami synergy), then associative
        (recipe co-occurrence, bridge ingredients). Works for pairs that never co-occur in recipes."""
        ids = [x if x.startswith("ing:") else f"ing:{x.lower().replace(' ', '_')}" for x in (a, b)]
        paths = get_engine().r.connect_pairs([tuple(ids)], per_pair=max(1, min(max_paths, 6)))
        found = paths.get(tuple(sorted(ids)), [])
        return {"a": ids[0], "b": ids[1], "paths": [_compact_path(p.to_dict()) for p in found],
                "connected": bool(found)}

    @mcp.tool()
    def find_ingredients(query: str, limit: int = 10) -> list[dict]:
        """Resolve a name (e.g. 'shiitake', 'chili') to FoodForge ingredient ids, with category and diet tags."""
        return get_engine().ingredients.search(query, max(1, min(limit, 30)))

    @mcp.tool()
    def pairings(ingredient: str, limit: int = 8) -> dict:
        """Partners for one ingredient: 'direct' ones (curated pairings, recipe co-occurrence) and
        'discovered' ones reached only through multi-hop paths (shared compounds, flavor balance,
        bridge ingredients). Each comes with its best evidence paths."""
        eng = get_engine()
        iid = ingredient if ingredient.startswith("ing:") else f"ing:{ingredient}"
        d = eng.r.discover([iid])
        out = []
        for c, s in sorted(d.support.items(), key=lambda x: -x[1]):
            paths = d.paths_by_candidate[c]
            direct = any(p.kind in ("direct_pairing", "recipe_cooccurrence") for p in paths)
            out.append({"id": c, "name": paths[0].nodes[-1]["name"], "support": round(s, 3), "direct": direct,
                        "paths": [_compact_path(p.to_dict()) for p in paths[:2]]})
        limit = max(1, min(limit, 25))
        return {"ingredient": iid,
                "direct": [o for o in out if o["direct"]][:limit],
                "discovered": [o for o in out if not o["direct"]][:limit],
                "patterns_matched": d.pattern_counts}

    @mcp.tool()
    def similar_ingredients(ingredient: str, diets: list[str] | None = None, allergens: list[str] | None = None,
                            limit: int = 8) -> dict:
        """Ingredients that play a similar role, e.g. 'like cream but vegan' or 'tamarind substitute'.
        Hybrid retrieval: Relate's vector index over flavor/aroma/texture/compound profiles, filtered by
        diet and allergens, re-ranked by graph evidence (documented REPLACES swaps, shared traits).
        diets: vegan, vegetarian, gluten_free, dairy_free, nut_free...; allergens: dairy, gluten, tree_nut..."""
        iid = ingredient if ingredient.startswith("ing:") else f"ing:{ingredient.lower().replace(' ', '_')}"
        return {"ingredient": iid,
                "similar": get_engine().r.similar(iid, max(1, min(limit, 25)), diets or [], allergens or [])}

    @mcp.tool()
    def explain_combination(ingredients: list[str], cuisines: list[str] | None = None) -> dict:
        """Score a set of 2+ ingredients (ids or names like 'mango') for compatibility and novelty,
        and return the strongest graph path connecting each pair."""
        ids = [i if i.startswith("ing:") else f"ing:{i.lower().replace(' ', '_')}" for i in ingredients]
        if len(ids) < 2:
            raise ToolError("Give at least two ingredients.")
        res = get_engine().analyze(ids, cuisines or [])
        pairs = res.get("pair_paths")
        if isinstance(pairs, list):
            res["pair_paths"] = [{**pp, "paths": [_compact_path(p) for p in pp.get("paths", [])[:2]]}
                                 if isinstance(pp, dict) and "paths" in pp else pp for pp in pairs]
        return res

    @mcp.tool()
    def invent_dishes(request: str, creativity: int = 2, diets: list[str] | None = None,
                      cuisines: list[str] | None = None, count: int = 2, use_profile: bool = True,
                      household: str | None = None) -> dict:
        """Run the full FoodForge invention pipeline from a free-text request, e.g.
        'I have mango, mushrooms and paneer, Indian-inspired dinner'. creativity: 1 familiar .. 4 avant-garde.
        Returns dishes whose every 'why it works' claim cites an evidence path (P1, P2...)."""
        eng = get_engine()
        # the engine parses the free text itself and merges it with these explicit constraints
        req = {"text": request, "creativity": max(1, min(int(creativity), 4)),
               "diets": diets or [], "cuisines": cuisines or [], "use_profile": use_profile, "household": household}
        res = eng.generate(req, count=max(1, min(int(count), 3)))
        return {"dishes": [_compact_dish(d) for d in res["dishes"]],
                "rejected": [{"name": r.get("name"), "reasons": r.get("reasons")} for r in res.get("rejected", [])[:5]],
                "unrecognised": res.get("unrecognised", []),
                "warnings": res.get("warnings", []),
                "graph_queries": (res.get("graph_queries") or {}).get("count"),
                "used_household_profile": bool(use_profile),
                "elapsed_ms": res.get("elapsed_ms"),
                "view_in_app": [f"/dish/{d['id']}" for d in res["dishes"]]}

    def _items(ingredients, text, diets, allergens, avoid, use_profile, household=None):
        g, eng = get_engine().grounding, get_engine()
        items = list(ingredients or [])
        diets, allergens, avoid = list(diets or []), list(allergens or []), list(avoid or [])
        unrecognised = []
        if text:
            parsed = eng.ingredients.parse_text(text, strict=True)
            items += parsed["ingredients"]
            diets += parsed["diets"]
            allergens += parsed["allergens"]
            unrecognised = [u["text"] for u in parsed["unrecognised"]]
        if use_profile:
            p = g.profile(household)
            diets += p["diets"]
            allergens += p["allergens"]
            avoid += [d["id"] for d in p["dislikes"]]
        if not items and not unrecognised:
            if not (text or "").strip():
                raise ToolError("Give ingredients or text.")
            unrecognised = [text.strip()]  # nothing in it is known: unverified, never safe
        return items, diets, allergens, avoid, unrecognised

    @mcp.tool()
    def check_safety(food: str | None = None, ingredients: list[str] | None = None,
                     diets: list[str] | None = None, allergens: list[str] | None = None,
                     use_profile: bool = True, household: str | None = None) -> dict:
        """Guardrail: is this food safe for these allergies and diets? Give a dish or food name ("Caesar salad",
        "miso soup"), a menu line, or an ingredient list. Returns verdict 'safe', 'unsafe' or 'unverified'.
        'safe' means no path to the allergen in the recipe FoodForge has (listed in 'scope'); it does not cover
        versions made differently, so if you know a common version that adds the allergen, tell the user to check.
        Every
        unsafe ingredient comes with proof: the graph path from the food to the allergen, found by a
        variable-length Cypher query over MADE_WITH and CONTAINS_ALLERGEN edges, e.g.
        "Caesar salad -MADE_WITH-> Caesar dressing -MADE_WITH-> Worcestershire sauce -MADE_WITH-> Anchovies
        -CONTAINS_ALLERGEN-> Fish". 'hidden': true means the allergen is inside something the food is made from.
        Allergen keys: dairy, egg, fish, shellfish, tree_nut, peanut, gluten, soy, sesame, mustard (common names
        such as "milk", "peanuts", "tree nuts" or "wheat" are accepted; a name it can't map makes the verdict
        'unverified', never 'safe').
        Diets: vegan, vegetarian, pescatarian, gluten_free, dairy_free, nut_free, egg_free.
        use_profile adds the stored allergies and diets of `household` (default "me"; many households share
        one FoodForge store, each its own Person node)."""
        items, diets, allergens, _, unrecognised = _items(ingredients, food, diets, allergens, [], use_profile,
                                                          household)
        from .grounding import one_phrase
        res = get_engine().grounding.check(items, diets, allergens, unrecognised=unrecognised,
                                           phrase=None if ingredients else food,
                                           ambiguous=not ingredients and one_phrase(food))
        for f in res["unsafe"]:
            f["proof"] = [{"path": p["text"], "hidden": p["hidden"], "certainty": p["certainty"]} for p in f["proof"]]
        return res

    @mcp.tool()
    def whats_in(food: str) -> dict:
        """What a food is made of, all the way down the MADE_WITH chains (with 'always' or 'often'), and every
        allergen those chains reach, each with its proof path. Example: whats_in("ponzu")."""
        res = get_engine().grounding.made_of(food)
        if not res.get("found"):
            raise ToolError(f"'{food}' isn't in the graph. Treat it as unverified.")
        return res

    @mcp.tool()
    def make_safe(ingredients: list[str] | None = None, recipe_text: str | None = None,
                  diets: list[str] | None = None, allergens: list[str] | None = None,
                  avoid: list[str] | None = None, use_profile: bool = True, household: str | None = None) -> dict:
        """Make a recipe or dish safe for allergies and diets, with the proof for what was unsafe. Give ingredient
        names/ids, a dish name or the recipe text. 'proof' lists every graph path from an ingredient to a ruled-out
        allergen (variable-length MADE_WITH chains, so hidden allergens like the anchovy in Worcestershire sauce are
        found); 'hidden_allergens' are the ones inside composite foods. A composite food is 'rebuilt' from its own
        parts with the offending part swapped or left out (Caesar dressing with tamarind instead of Worcestershire).
        Every swap must pass the constraints with verified allergen data and do the same
        job in the dish (documented REPLACES edge or shared culinary role); each comes with its evidence
        (documented swap, shared roles, shared flavors, shared molecules) and graph paths. Ingredients with
        no safe substitute are listed under 'removed'. Anything it can't identify is listed under 'unknown'
        and the answer's 'status' is then 'unverified' (or 'unsafe' if the word implies a ruled-out allergen):
        only status 'safe' means every ingredient was checked. use_profile adds the household's stored allergies,
        diets and dislikes. Example: ingredients=['chicken','peanut','coconut milk'], allergens=['peanut']."""
        items, diets, allergens, avoid, unrecognised = _items(ingredients, recipe_text, diets, allergens, avoid,
                                                              use_profile, household)
        res = get_engine().grounding.adapt(items, diets, allergens, avoid, unrecognised=unrecognised)
        _compact_safe(res)
        return res

    @mcp.tool()
    def analyze_recipe(recipe_text: str, diets: list[str] | None = None, allergens: list[str] | None = None,
                       use_profile: bool = True, household: str | None = None) -> dict:
        """Map a pasted recipe onto the graph: which ingredients it recognises, why they work together
        (one cited path per ingredient), graph-discovered twists, and a safe version for the given (or
        household) allergies and diets."""
        g = get_engine().grounding
        avoid = []
        diets, allergens = list(diets or []), list(allergens or [])
        if use_profile:
            p = g.profile(household)
            diets += p["diets"]
            allergens += p["allergens"]
            avoid = [d["id"] for d in p["dislikes"]]
        try:
            res = g.analyze_recipe(recipe_text, diets, allergens, avoid)
        except ValueError as e:
            raise ToolError(str(e)) from e
        res["why_it_works"] = [{"a": w["a"], "b": w["b"], "path": _compact_path(w["paths"][0])} for w in res["why_it_works"]]
        res["twists"] = [{**t, "path": _compact_path(t["path"])} for t in res["twists"]]
        if res.get("safe_version"):
            _compact_safe(res["safe_version"])
        res["compatibility"] = {k: res["compatibility"].get(k) for k in ("compatibility", "subscores", "minutes")}
        res["novelty"] = {k: res["novelty"].get(k) for k in ("novelty", "label")}
        return res

    @mcp.tool()
    def household_profile(household: str | None = None) -> dict:
        """A household's profile in the shared Relate store: allergies, diets, liked and disliked ingredients
        (stated or learned from ratings) and pantry. Read it before suggesting food. `household` is an id such as
        "smith-family" (default "me"); each household is its own Person node."""
        return get_engine().grounding.profile(household)

    @mcp.tool()
    def list_households() -> dict:
        """Every household in the shared store, with its allergies and diets."""
        return {"households": get_engine().grounding.households()}

    @mcp.tool()
    def update_household_profile(allergens: list[str] | None = None, diets: list[str] | None = None,
                                 add_likes: list[str] | None = None, add_dislikes: list[str] | None = None,
                                 add_pantry: list[str] | None = None, remove: list[str] | None = None,
                                 household: str | None = None) -> dict:
        """Write to the household taste graph (a Person node with LIKES / DISLIKES / HAS_IN_PANTRY edges).
        allergens and diets replace the stored lists when given; ingredients are names or ids. `household` picks
        the household (default "me"); a new id creates it. Several agents can write to one household at once."""
        try:
            return get_engine().grounding.update_profile(allergens, diets, add_likes or [], add_dislikes or [],
                                                         add_pantry or [], remove or [], household=household)
        except ValueError as e:
            raise ToolError(str(e))

    @mcp.tool()
    def add_pairing(a: str, b: str, relation: str = "pairs", note: str = "") -> dict:
        """Teach the graph: add your own PAIRS_WITH ('pairs') or CONFLICTS_WITH ('clashes') edge between
        two ingredients (evidence 'user'). Future inventions and pairings use it immediately."""
        try:
            return get_engine().grounding.add_pairing(a, b, relation, note)
        except ValueError as e:
            raise ToolError(str(e)) from e

    @mcp.tool()
    def rate_dish(dish_id: str, liked: bool, household: str | None = None) -> dict:
        """Record that the user liked (or disliked) a dish from invent_dishes. This writes RATED_TOGETHER
        edges between its ingredients in Relate, and future inventions rank those pairings up or down."""
        eng = get_engine()
        dish = eng.cache.get(dish_id)
        if not dish:
            raise ToolError(f"Unknown dish id {dish_id}; use an id returned by invent_dishes.")
        return eng.rate(dish, 1 if liked else -1, household)

    @mcp.tool()
    def cypher(query: str, params: dict | None = None, limit: int = 50) -> dict:
        """Run a read-only openCypher query against the Relate store. Writes are refused by the engine
        (EXPLAIN must report a read plan, and the statement runs in a rolled-back transaction).
        Every node has label Entity plus its kind, and an `id` property. Edges carry strength,
        confidence, evidence, source, notes and provenance."""
        try:
            res = get_engine().gs.read_only_query(query, params or {}, limit=max(1, min(limit, 200)))
        except PermissionError as e:
            raise ToolError(str(e)) from e
        except Exception as e:  # syntax errors etc.: give the agent the engine's message so it can fix the query
            raise ToolError(f"{type(e).__name__}: {e}") from e
        # make sure everything is JSON-serialisable (temporal/vector values become strings)
        return json.loads(json.dumps(res, default=str))

    return mcp


def main():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.graph_service import GraphService
    from app.invention_engine import InventionEngine
    from app.seed_data import build_seed_graph

    gs = GraphService.open_shared()  # read-only beside a running web API, which owns writes
    if not gs.read_only and gs.count_nodes() == 0:
        gs.seed(build_seed_graph())
    eng = InventionEngine(gs)
    try:
        build_server(lambda: eng).run("stdio")
    finally:
        gs.close()


if __name__ == "__main__":
    main()
