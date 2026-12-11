"""FoodForge HTTP API (FastAPI)."""
from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / ".env")

from . import recipe_generator as rg  # noqa: E402
from .compatibility_engine import load_weights  # noqa: E402
from .graph_service import GraphService, edge_out, node_out  # noqa: E402
from .invention_engine import InventionEngine  # noqa: E402
from .ontology import EVIDENCE  # noqa: E402
from .seed_data import build_seed_graph  # noqa: E402
from .mcp_server import build_server  # noqa: E402
from . import api_keys  # noqa: E402
from mcp.server.transport_security import TransportSecuritySettings  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("foodforge.api")
STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    gs = GraphService()
    if gs.read_only:
        log.info("Read-only snapshot of %s: no seeding, no writes", gs.path)
    elif gs.count_nodes() == 0:
        log.info("Empty graph: seeding FoodForge ontology into Relate ...")
        res = gs.seed(build_seed_graph())
        log.info("Seeded %s nodes / %s relationships in %ss", res["nodes"], res["edges"], res["seconds"])
    elif not gs.has_profiles():  # a store seeded before vectors existed
        log.info("Building ingredient profile vectors: %s", gs.build_profiles())
    STATE["gs"] = gs
    STATE["engine"] = InventionEngine(gs)
    async with MCP.session_manager.run():
        yield
    gs.close()


# The same graph tools agents get over stdio, served at /mcp (streamable HTTP) on the shared connection.
MCP = build_server(lambda: STATE["engine"])
MCP_APP = MCP.streamable_http_app(
    streamable_http_path="/", stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

app = FastAPI(title="FoodForge API", version="1.0.0", lifespan=lifespan,
              description="Graph-guided culinary invention engine built on Relate.")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])


def gs() -> GraphService:
    return STATE["gs"]


def engine() -> InventionEngine:
    return STATE["engine"]


# ------------------------------------------------------------------ models
class GenerateRequest(BaseModel):
    text: Optional[str] = Field(None, description="Free-text request, e.g. 'I have mango, mushrooms...'")
    have: list[str] = []
    want: list[str] = Field([], description="Must-use ingredient ids")
    avoid: list[str] = []
    diets: list[str] = []
    allergens: list[str] = []
    cuisines: list[str] = []
    meal_type: Optional[str] = None
    flavors: list[str] = []
    textures: list[str] = []
    max_minutes: Optional[int] = None
    difficulty: Optional[str] = None
    equipment: list[str] = []
    creativity: int = 2
    restaurant_quality: bool = False
    seed: Optional[int] = None
    count: int = 3
    fridge_mode: bool = Field(False, description="Cook from what I have: at most `max_extra` new ingredients")
    max_extra: int = 2
    use_profile: bool = Field(False, description="Apply the household taste graph (allergies, diets, dislikes, likes)")
    household: Optional[str] = Field(None, description="Household id in the shared store (or send an X-Household header); default 'me'")


class AdaptRequest(BaseModel):
    ingredients: list[str] = []
    text: Optional[str] = Field(None, description="Recipe text, used when `ingredients` is empty")
    diets: list[str] = []
    allergens: list[str] = []
    avoid: list[str] = []
    use_profile: bool = False
    household: Optional[str] = Field(None, description="Household id in the shared store (or send an X-Household header); default 'me'")


class RecipeRequest(BaseModel):
    text: str
    diets: list[str] = []
    allergens: list[str] = []
    avoid: list[str] = []
    use_profile: bool = False
    household: Optional[str] = Field(None, description="Household id in the shared store (or send an X-Household header); default 'me'")


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    allergens: Optional[list[str]] = None
    diets: Optional[list[str]] = None
    add_likes: list[str] = []
    add_dislikes: list[str] = []
    add_pantry: list[str] = []
    remove: list[str] = []
    household: Optional[str] = Field(None, description="Household id in the shared store (or send an X-Household header); default 'me'")


class PairingRequest(BaseModel):
    a: str
    b: str
    relation: str = "pairs"
    note: str = ""


class RemixRequest(BaseModel):
    modifier: str
    cuisine: Optional[str] = None


class CompatRequest(BaseModel):
    ingredients: list[str]
    cuisines: list[str] = []


class SaveRequest(BaseModel):
    dish_id: Optional[str] = None
    dish: Optional[dict] = None
    notes: Optional[str] = None


class KeyRequest(BaseModel):
    label: str = Field("", max_length=60, description="A name to recognise the key by, e.g. 'Claude Desktop'")
    household: Optional[str] = Field(None, description="Household the key's MCP calls default to")
    days: Optional[int] = Field(365, ge=0, le=api_keys.MAX_DAYS, description="Days until it expires; 0 = never")


# ------------------------------------------------------------------ API keys (stateless, signed)
@app.get("/api/keys/info")
def keys_info():
    """Whether /mcp requires a key, and whether keys survive a server restart on this deployment."""
    return api_keys.info()


@app.post("/api/keys")
def create_key(body: KeyRequest):
    """Issue an API key for the MCP endpoint. It is shown once: the server keeps no copy, it only signs it."""
    try:
        return {**api_keys.issue(body.label, body.household, body.days or None), **api_keys.info()}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.get("/api/keys/verify")
def verify_key(authorization: Optional[str] = Header(None), x_api_key: Optional[str] = Header(None)):
    key = api_keys.key_from_headers({"authorization": authorization or "", "x-api-key": x_api_key or ""})
    if not key:
        raise HTTPException(401, "Send the key as 'Authorization: Bearer <key>'.")
    try:
        return {"valid": True, **api_keys.describe(api_keys.verify(key))}
    except api_keys.InvalidKey as e:
        raise HTTPException(401, str(e)) from e


# ------------------------------------------------------------------ meta
@app.get("/api/health")
def health():
    g = gs()
    return {"status": "ok", "graph_backend": f"Relate (relate-db) embedded store at {Path(g.path).name}",
            "relate_mode": g.mode, "persistent": os.getenv("FOODFORGE_EPHEMERAL") != "1", "households": len(engine().grounding.households()),
            "nodes": g.count_nodes(), "llm": rg.provider_label(), "time": time.time()}


@app.get("/api/meta")
def meta():
    m = engine().ingredients.meta()
    m["evidence_tiers"] = EVIDENCE
    m["weights"] = load_weights()
    m["remixes"] = engine().REMIXES
    m["llm"] = rg.provider_label()
    return m


@app.get("/api/benchmark")
def benchmark():
    """Summary of the hidden-allergen benchmark (scripts/benchmark_hidden.py), if one is committed."""
    f = ROOT / "data" / "benchmark" / "hidden_results.json"
    if not f.exists():
        raise HTTPException(404, "No benchmark results yet")
    d = json.loads(f.read_text())
    out = {k: d.get(k) for k in ("model", "n_cases", "n_unsafe", "n_safe", "ran_at", "summary")}
    out["misses"] = [{"question": r["question"], "why": r["why"],
                      "plain": (r.get("plain") or {}).get("reason")} for r in d["rows"]
                     if r["truth"] == "unsafe" and (r.get("plain") or {}).get("verdict") == "safe"]
    return out


@app.get("/api/benchmark/legacy")
def benchmark_legacy():
    """The earlier recipe-writing benchmark (scripts/benchmark.py), kept for reference."""
    f = ROOT / "data" / "benchmark" / "results.json"
    if not f.exists():
        raise HTTPException(404, "No benchmark results yet")
    d = json.loads(f.read_text())
    return {k: d.get(k) for k in ("model", "n_prompts", "ran_at", "summary", "audited", "run_1_foodforge")}


@app.get("/api/graph/stats")
def graph_stats():
    return gs().stats()


@app.get("/api/graph/queries")
def graph_queries(limit: int = 50):
    return {"queries": gs().query_log[-limit:]}


# ------------------------------------------------------------------ ingredients
@app.get("/api/ingredients")
def ingredients():
    return {"ingredients": engine().ingredients.all_ingredients()}


@app.get("/api/ingredients/search")
def ingredient_search(q: str = "", limit: int = 12):
    return {"results": engine().ingredients.search(q, limit)}


@app.get("/api/ingredients/suggest")
def ingredient_suggest(ids: str = "", diets: str = "", limit: int = 10):
    sel = [i if i.startswith("ing:") else f"ing:{i}" for i in ids.split(",") if i]
    return {"suggestions": engine().ingredients.suggest(sel, [d for d in diets.split(",") if d], limit)}


@app.post("/api/parse")
def parse(body: dict):
    return engine().ingredients.parse_text(body.get("text", ""))


# ------------------------------------------------------------------ exploration
@app.get("/api/graph/search")
def graph_search(q: str, kinds: str = "", limit: int = 20):
    labels = [k for k in kinds.split(",") if k]
    rows = gs().query(
        "MATCH (n:Entity) WHERE toLower(n.name) CONTAINS $q "
        + ("AND any(l IN labels(n) WHERE l IN $labels) " if labels else "") +
        "RETURN properties(n) AS p, labels(n) AS l LIMIT $limit",
        {"q": q.lower(), "labels": labels, "limit": limit}, tag="explore:search")
    return {"results": [node_out(r["p"], r["l"]) for r in rows]}


@app.get("/api/graph/node/{node_id:path}/neighborhood")
def neighborhood(node_id: str, types: str = "", limit: int = Query(40, le=150)):
    res = engine().r.neighborhood(node_id, [t for t in types.split(",") if t] or None, limit)
    if not res["nodes"]:
        raise HTTPException(404, f"Unknown node {node_id}")
    return res


@app.get("/api/graph/node/{node_id:path}")
def node_detail(node_id: str):
    n = gs().get_nodes([node_id]).get(node_id)
    if not n:
        raise HTTPException(404, f"Unknown node {node_id}")
    counts = gs().query("MATCH (n:Entity {id: $id})-[r]-() RETURN type(r) AS t, count(*) AS c", {"id": node_id},
                        tag="explore:degree")
    return {"node": n, "degree": {r["t"]: r["c"] for r in counts}}


@app.get("/api/graph/pairings/{ingredient_id:path}")
def pairings(ingredient_id: str, limit: int = 15):
    """Direct pairings and graph-discovered (indirect) pairings, each with its evidence path."""
    d = engine().r.discover([ingredient_id])
    out = []
    for c, s in sorted(d.support.items(), key=lambda x: -x[1]):
        paths = d.paths_by_candidate[c]
        direct = any(p.kind in ("direct_pairing", "recipe_cooccurrence") for p in paths)
        out.append({"id": c, "name": paths[0].nodes[-1]["name"], "support": round(s, 3), "direct": direct,
                    "paths": [p.to_dict() for p in paths[:3]]})
    return {"ingredient": ingredient_id, "direct": [o for o in out if o["direct"]][:limit],
            "discovered": [o for o in out if not o["direct"]][:limit], "pattern_counts": d.pattern_counts}


@app.get("/api/graph/similar/{ingredient_id:path}")
def similar(ingredient_id: str, diets: str = "", allergens: str = "", limit: int = Query(8, le=30)):
    """Hybrid retrieval: Relate vector index over ingredient profiles + graph evidence."""
    iid = ingredient_id if ingredient_id.startswith("ing:") else f"ing:{ingredient_id}"
    return {"ingredient": iid, "similar": engine().r.similar(
        iid, limit, [d for d in diets.split(",") if d], [a for a in allergens.split(",") if a])}


@app.get("/api/graph/impossible-pairs")
def impossible_pairs(limit: int = Query(10, le=40)):
    """Pairs that recipes avoid but chemistry supports, ranked by surprise x support.

    Surprise: how often the two *should* meet by chance in 56k recipes (prevalence a x prevalence b x
    recipes) while they never do (no CO_OCCURS_WITH or PAIRS_WITH edge). Two rare ingredients that never
    meet are not surprising, so pairs expected fewer than 3 times are skipped. "Never" means fewer than 5 recipes. Support: the strength of
    their SHARES_COMPOUND_WITH edge. Approximate dataset mappings (e.g. paneer) are excluded."""
    rows = gs().query(
        "MATCH (a:Ingredient)-[s:SHARES_COMPOUND_WITH]-(b:Ingredient) "
        "WHERE a.id < b.id AND a.category <> b.category "
        "AND a.recipe_prevalence IS NOT NULL AND b.recipe_prevalence IS NOT NULL "
        "AND NOT coalesce(a.dataset_approximate, false) AND NOT coalesce(b.dataset_approximate, false) "
        "AND coalesce(a.invent_ok, true) AND coalesce(b.invent_ok, true) "
        "AND NOT (a)-[:CO_OCCURS_WITH]-(b) AND NOT (a)-[:PAIRS_WITH]-(b) "
        "AND NOT (a.category IN $proteins AND b.category IN $proteins) "
        "AND NOT a.category IN $skip AND NOT b.category IN $skip "
        "WITH a, b, s, $n * a.recipe_prevalence * b.recipe_prevalence AS expected WHERE expected >= 3 "
        "RETURN a.id AS a, a.name AS a_name, b.id AS b, b.name AS b_name, s.strength AS strength, "
        "round(expected * 10) / 10 AS expected_together, s.count AS shared_compounds, "
        "s.strength * log(1 + expected) AS surprise_x_support "
        "ORDER BY surprise_x_support DESC LIMIT $limit",
        {"limit": limit, "n": 56498, "proteins": ["meat", "poultry", "seafood", "fish"],
         "skip": ["herb", "spice", "condiment", "oil", "beverage"]},
        tag="explore:impossible_pairs")
    return {"pairs": rows}


@app.get("/api/graph/dishes")
def reference_dishes():
    rows = gs().query("MATCH (d:Dish) OPTIONAL MATCH (d)-[:USED_IN_CUISINE]->(c:Cuisine) "
                      "RETURN d.id AS id, d.name AS name, d.ingredients AS ingredients, collect(c.name) AS cuisines "
                      "ORDER BY d.name", tag="explore:dishes")
    return {"dishes": rows}


@app.post("/api/compatibility")
def compatibility(body: CompatRequest):
    ids = [i if i.startswith("ing:") else f"ing:{i}" for i in body.ingredients]
    if len(ids) < 2:
        raise HTTPException(400, "Need at least two ingredients")
    return engine().analyze(ids, body.cuisines)


# ------------------------------------------------------------------ generation
@app.post("/api/generate")
def generate(body: GenerateRequest, x_household: Optional[str] = Header(None)):
    try:
        req = body.model_dump()
        req["household"] = req.get("household") or x_household
        count = max(1, min(5, req.pop("count")))
        return engine().generate(req, count=count)
    except ValueError as e:
        raise HTTPException(422, str(e))


# ------------------------------------------------------------------ grounded reasoning
def _with_profile(body, header: Optional[str] = None) -> tuple[list[str], list[str], list[str]]:
    diets, allergens, avoid = list(body.diets), list(body.allergens), list(body.avoid)
    if body.use_profile:
        p = engine().grounding.profile(body.household or header)
        diets += p["diets"]
        allergens += p["allergens"]
        avoid += [d["id"] for d in p["dislikes"]]
    return diets, allergens, avoid


@app.post("/api/adapt")
def adapt(body: AdaptRequest, x_household: Optional[str] = Header(None)):
    """Safe substitution: swap what breaks the diets/allergies for ingredients that do the same job,
    with the graph evidence for each swap."""
    g = engine().grounding
    parsed = engine().ingredients.parse_text(body.text, strict=True) if body.text else None
    items = body.ingredients or (parsed["ingredients"] if parsed else [])
    unrecognised = [u["text"] for u in parsed["unrecognised"]] if parsed and not body.ingredients else []
    if not items and not unrecognised:
        if not (body.text or "").strip():
            raise HTTPException(422, "Give ingredients or recipe text.")
        unrecognised = [body.text.strip()]  # nothing in it is known: the whole text is unverified, never safe
    diets, allergens, avoid = _with_profile(body, x_household)
    if parsed:
        diets, allergens = diets + parsed["diets"], allergens + parsed["allergens"]
    return g.adapt(items, diets, allergens, avoid, unrecognised=unrecognised)


@app.post("/api/check")
def check(body: AdaptRequest, x_household: Optional[str] = Header(None)):
    """The guardrail: is this food safe for these allergies and diets? Unsafe answers come with the graph
    path that proves it (Caesar salad -> Caesar dressing -> Worcestershire sauce -> Anchovies -> Fish)."""
    g = engine().grounding
    parsed = engine().ingredients.parse_text(body.text, strict=True) if body.text else None
    items = body.ingredients or (parsed["ingredients"] if parsed else [])
    unrecognised = [u["text"] for u in parsed["unrecognised"]] if parsed and not body.ingredients else []
    if not items and not unrecognised:
        if not (body.text or "").strip():
            raise HTTPException(422, "Give ingredients or text.")
        unrecognised = [body.text.strip()]  # nothing in it is known: the whole text is unverified, never safe
    diets, allergens, _ = _with_profile(body, x_household)
    if parsed:
        diets, allergens = diets + parsed["diets"], allergens + parsed["allergens"]
    from .grounding import one_phrase
    return g.check(items, diets, allergens, unrecognised=unrecognised, phrase=None if body.ingredients else body.text,
                   ambiguous=bool(parsed) and not body.ingredients and one_phrase(body.text))


@app.get("/api/made-of")
def made_of(food: str):
    """What a food is made of, all the way down the MADE_WITH chains, and every allergen they reach."""
    return engine().grounding.made_of(food)


@app.post("/api/recipe/analyze")
def analyze_recipe(body: RecipeRequest, x_household: Optional[str] = Header(None)):
    diets, allergens, avoid = _with_profile(body, x_household)
    try:
        return engine().grounding.analyze_recipe(body.text, diets, allergens, avoid)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/profile")
def get_profile(household: Optional[str] = None, x_household: Optional[str] = Header(None)):
    """One household's profile. Many households share the store; pick one with ?household= or X-Household."""
    return engine().grounding.profile(household or x_household)


@app.put("/api/profile")
def put_profile(body: ProfileUpdate, x_household: Optional[str] = Header(None)):
    d = body.model_dump()
    d["household"] = d["household"] or x_household
    try:
        return engine().grounding.update_profile(**d)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/households")
def households():
    """Every household in the shared Relate store."""
    return {"households": engine().grounding.households()}


@app.get("/api/graph/user-pairings")
def user_pairings():
    return {"edges": engine().grounding.user_edges()}


@app.post("/api/graph/user-pairings")
def add_user_pairing(body: PairingRequest):
    try:
        return engine().grounding.add_pairing(body.a, body.b, body.relation, body.note)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.delete("/api/graph/user-pairings")
def remove_user_pairing(a: str, b: str):
    return engine().grounding.remove_pairing(a, b)


def _dish(dish_id: str) -> dict:
    d = engine().cache.get(dish_id)
    if d:
        return d
    rows = gs().query("MATCH (c:Creation {id: $id}) RETURN c.payload AS p", {"id": f"creation:{dish_id}"},
                      tag="creations:get")
    if rows:
        d = json.loads(rows[0]["p"])
        engine().cache[dish_id] = d
        return d
    raise HTTPException(404, "Dish not found (generated dishes live in memory until saved)")


@app.get("/api/dishes/{dish_id}")
def dish_detail(dish_id: str):
    return _dish(dish_id)


@app.get("/api/dishes/{dish_id}/graph")
def dish_graph(dish_id: str):
    d = _dish(dish_id)
    return {**d["graph"], "paths": d["paths"]}


@app.post("/api/dishes/{dish_id}/remix")
def remix(dish_id: str, body: RemixRequest):
    try:
        return engine().remix(_dish(dish_id), body.modifier, body.cuisine)
    except ValueError as e:
        raise HTTPException(422, str(e))


# ------------------------------------------------------------------ saved creations (persisted in Relate)
@app.post("/api/creations")
def save(body: SaveRequest):
    d = body.dish or _dish(body.dish_id or "")
    if body.notes:
        d["notes"] = body.notes
    d["saved_at"] = time.time()
    cid = f"creation:{d['id']}"
    g = gs()
    g.query("MATCH (c:Creation {id: $id}) DETACH DELETE c", {"id": cid}, tag="creations:replace")
    g.query("CREATE (c:Entity:Creation {id: $id, name: $name, payload: $payload, saved_at: $t, novelty: $nov, "
            "compatibility: $compat, cuisine: $cuisine})",
            {"id": cid, "name": d.get("name", "Untitled"), "payload": json.dumps(d), "t": d["saved_at"],
             "nov": d["scores"]["novelty"], "compat": d["scores"]["compatibility"],
             "cuisine": d.get("cuisine_inspiration", "")}, tag="creations:create")
    g.query("UNWIND $rows AS r MATCH (i:Ingredient {id: r.id}) MATCH (c:Creation {id: $cid}) "
            "CREATE (i)-[:USED_IN_DISH {strength: 1.0, confidence: 1.0, evidence: 'user', source: 'FoodForge user', "
            "notes: r.component, provenance: 'creation'}]->(c)",
            {"rows": [{"id": i["id"], "component": i["component"]} for i in d["ingredients"]], "cid": cid},
            tag="creations:link_ingredients")
    if d.get("parent_id"):
        g.query("MATCH (a:Creation {id: $a}) MATCH (b:Creation {id: $b}) "
                "CREATE (a)-[:RELATED_TO {strength: 1.0, evidence: 'user', notes: 'remix of', provenance: 'remix'}]->(b)",
                {"a": cid, "b": f"creation:{d['parent_id']}"}, tag="creations:link_parent")
    engine().cache[d["id"]] = d
    return {"saved": True, "id": d["id"]}


@app.get("/api/creations")
def list_creations():
    rows = gs().query(
        "MATCH (c:Creation) OPTIONAL MATCH (i:Ingredient)-[:USED_IN_DISH]->(c) "
        "RETURN c.id AS id, c.name AS name, c.saved_at AS saved_at, c.novelty AS novelty, "
        "c.compatibility AS compatibility, c.cuisine AS cuisine, c.payload AS payload, collect(i.name) AS ingredients "
        "ORDER BY c.saved_at DESC", tag="creations:list")
    for r in rows:
        r["id"] = r["id"].split(":", 1)[1]
        try:  # plate art needs components/categories, which live in the stored payload
            r["plate"] = [{k: i.get(k) for k in ("id", "name", "component", "category")}
                          for i in json.loads(r.pop("payload") or "{}").get("ingredients", [])]
        except ValueError:
            r["plate"] = []
    return {"creations": rows}


@app.delete("/api/creations/{dish_id}")
def delete_creation(dish_id: str):
    gs().query("MATCH (c:Creation {id: $id}) DETACH DELETE c", {"id": f"creation:{dish_id}"}, tag="creations:delete")
    return {"deleted": True}


app.mount("/mcp", api_keys.MCPKeyMiddleware(MCP_APP))


class RateRequest(BaseModel):
    rating: int = Field(..., description="1 = thumbs up, -1 = thumbs down")
    household: Optional[str] = Field(None, description="Household id in the shared store (or send an X-Household header); default 'me'")


@app.post("/api/dishes/{dish_id}/rate")
def rate(dish_id: str, body: RateRequest, x_household: Optional[str] = Header(None)):
    """Thumbs up/down. Writes RATED_TOGETHER edges between the dish's ingredients; later inventions
    read them when ranking, so the graph learns what people like."""
    return engine().rate(_dish(dish_id), body.rating, body.household or x_household)


# ------------------------------------------------------------------ static frontend (production build)
DIST = ROOT.parent / "frontend" / "dist"
DIST_RESOLVED = DIST.resolve()
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        # resolve and keep inside DIST so "../" paths can't read files like .env
        f = (DIST / full_path).resolve()
        if f.is_file() and f.is_relative_to(DIST_RESOLVED):
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
