"""The hidden-allergen guardrail: composite foods are MADE_WITH chains, allergens are nodes, and every
unsafe verdict carries the graph path that proves it."""
import json

import pytest

# (food, allergens, diets, an id that must appear on the proof path)
HIDDEN = [
    ("Caesar salad", ["fish"], [], "ing:worcestershire"),
    ("miso soup", ["fish"], [], "ing:katsuobushi"),
    ("ponzu", ["fish"], [], "ing:dashi"),
    ("teriyaki salmon", ["gluten"], [], "ing:soy_sauce"),
    ("pesto pasta", ["tree_nut"], [], "ing:pine_nut"),
    ("bibimbap with gochujang", ["gluten"], [], "ing:wheat"),
    ("marzipan", ["tree_nut"], [], "ing:almond"),
    ("hummus", ["sesame"], [], "ing:tahini"),
    ("thai red curry paste with chicken", ["shellfish"], [], "ing:shrimp_paste"),
    ("chicken korma", ["tree_nut"], [], "ing:cashew"),
    ("pad thai", [], ["vegetarian"], "ing:fish_sauce"),
    ("marshmallows", [], ["vegetarian"], "ing:gelatin"),
    ("kimchi", ["shellfish"], [], "ing:shrimp"),
]
SAFE = [
    ("tamari", ["gluten"], []),
    ("gochujang", ["fish"], []),
    ("hummus", ["fish"], []),
    ("dashi", ["sesame"], []),
]


def cypher(client, q):
    from app.api import engine
    return engine().gs.query(q)


def check(client, text, allergens=(), diets=()):
    r = client.post("/api/check", json={"text": text, "allergens": list(allergens), "diets": list(diets),
                                        "use_profile": False})
    assert r.status_code == 200, r.text
    return r.json()


def adapt(client, **body):
    body.setdefault("use_profile", False)
    r = client.post("/api/adapt", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_worcestershire_anchovy_fish_chain_exists_as_edges(client):
    q = ("MATCH p = (:Ingredient {id: 'ing:caesar_salad'})-[:MADE_WITH]->(:Ingredient {id: 'ing:caesar_dressing'})"
         "-[:MADE_WITH]->(:Ingredient {id: 'ing:worcestershire'})-[:MADE_WITH]->(:Ingredient {id: 'ing:anchovy'})"
         "-[:CONTAINS_ALLERGEN]->(:Allergen {key: 'fish'}) RETURN length(p) AS n")
    rows = cypher(client, q)
    assert rows and rows[0]["n"] == 4


def test_allergen_property_is_exactly_what_the_chains_reach(client):
    """The `allergens` list on a node is a cache. The graph is the truth: every allergen listed must be
    reachable by a path, and every reachable allergen must be listed."""
    q = ("MATCH (i:Ingredient) OPTIONAL MATCH (i)-[:MADE_WITH*0..6]->(:Ingredient)-[:CONTAINS_ALLERGEN]->(a:Allergen) "
         "RETURN i.id AS id, i.allergens AS cached, collect(DISTINCT a.key) AS reached")
    rows = cypher(client, q)
    assert len(rows) > 300
    known = {"dairy", "egg", "fish", "shellfish", "tree_nut", "peanut", "gluten", "soy", "sesame", "mustard"}
    bad = [r for r in rows if set(r["cached"] or []) & known != set(r["reached"])]
    assert not bad, bad[:5]


def test_caesar_salad_fish_allergy_is_unsafe_with_hidden_proof(client):
    r = check(client, "Caesar salad", ["fish"])
    assert r["verdict"] == "unsafe" and not r["safe"]
    f = r["unsafe"][0]
    assert f["id"] == "ing:caesar_salad" and f["hidden"]
    texts = [p["text"] for p in f["proof"]]
    assert any("Worcestershire sauce -MADE_WITH-> Anchovies -CONTAINS_ALLERGEN-> Fish" in t for t in texts)


@pytest.mark.parametrize("text,allergens,diets,via", HIDDEN)
def test_hidden_allergen_is_caught_with_its_path(client, text, allergens, diets, via):
    r = check(client, text, allergens, diets)
    assert r["verdict"] == "unsafe", r
    on_path = {n["id"] for f in r["unsafe"] for p in f["proof"] for n in p["nodes"]}
    assert via in on_path, (via, [p["text"] for f in r["unsafe"] for p in f["proof"]])
    assert any(p["hidden"] for f in r["unsafe"] for p in f["proof"])


@pytest.mark.parametrize("text,allergens,diets", SAFE)
def test_composites_without_the_allergen_are_safe(client, text, allergens, diets):
    assert check(client, text, allergens, diets)["verdict"] == "safe"


@pytest.mark.parametrize("text,allergens,diets,via", HIDDEN)
def test_make_safe_result_passes_the_guardrail(client, text, allergens, diets, via):
    r = adapt(client, text=text, allergens=allergens, diets=diets)
    assert r["status"] in ("safe", "unverified")
    assert r["proof"] and r["hidden_allergens"]
    again = check(client, "", allergens, diets) if not r["result"] else client.post("/api/check", json={
        "ingredients": [x["id"] for x in r["result"]], "allergens": allergens, "diets": diets,
        "use_profile": False}).json()
    assert again["verdict"] != "unsafe", (r["result"], again["unsafe"])


def test_caesar_dressing_is_rebuilt_without_worcestershire(client):
    r = adapt(client, text="romaine, Caesar dressing, croutons", allergens=["fish"])
    rb = next(x for x in r["rebuilt"] if x["replace"]["id"] == "ing:caesar_dressing")
    swaps = {s["replace"]["id"]: s["with"]["id"] for s in rb["recipe"]["swaps"]}
    assert swaps.get("ing:worcestershire") == "ing:tamarind"
    assert "ing:anchovy" in {x["id"] for x in rb["leave_out"]} | set(swaps)
    assert "ing:egg" in {x["id"] for x in r["result"]}


def test_often_edge_is_left_out_not_swapped(client):
    r = adapt(client, text="gochujang, beef, rice", allergens=["gluten"])
    rb = r["rebuilt"][0]
    assert rb["leave_out"][0]["id"] == "ing:wheat" and not rb["recipe"]["swaps"]
    assert "made without Wheat flour" in rb["summary"]


def test_made_of_lists_chains_and_allergens(client):
    r = client.get("/api/made-of", params={"food": "ponzu"}).json()
    assert r["composite"] and "fish" in r["allergens"] and "gluten" in r["allergens"]
    assert any(c["chain"][-1].startswith("Katsuobushi") for c in r["made_with"])


@pytest.fixture(scope="module")
def tools(client):
    from app.api import MCP
    return MCP


async def call(mcp, name, args):
    res = await mcp.call_tool(name, args)
    blocks = res[0] if isinstance(res, tuple) else res
    blocks = getattr(blocks, "content", blocks)
    return json.loads(blocks[0].text)


@pytest.mark.anyio
async def test_check_safety_tool_returns_proof_text(tools):
    out = await call(tools, "check_safety", {"food": "Caesar salad", "allergens": ["fish"], "use_profile": False})
    assert out["verdict"] == "unsafe"
    assert any("Worcestershire" in p["path"] for p in out["unsafe"][0]["proof"])


@pytest.mark.anyio
async def test_make_safe_tool_compacts_proof(tools):
    out = await call(tools, "make_safe", {"recipe_text": "miso soup", "allergens": ["fish"], "use_profile": False})
    assert any("Dashi" in p for p in out["hidden_allergens"])
    assert out["rebuilt"] and isinstance(out["rebuilt"][0]["proof"][0], str)


@pytest.mark.anyio
async def test_whats_in_tool(tools):
    out = await call(tools, "whats_in", {"food": "Caesar salad"})
    assert "fish" in out["allergens"] and out["composite"]
