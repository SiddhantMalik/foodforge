"""End-to-end checks of the invention pipeline against a freshly seeded Relate store."""
import pytest

MANGO_REQ = {"text": "I have mango, mushrooms, paneer, and rice. Indian-inspired dinner", "creativity": 3}


@pytest.fixture(scope="module")
def generated(client):
    r = client.post("/api/generate", json=MANGO_REQ)
    assert r.status_code == 200, r.text
    return r.json()


def test_health_and_seed(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["nodes"] > 400
    s = client.get("/api/graph/stats").json()
    assert s["nodes"]["Ingredient"] >= 100
    assert s["total_relationships"] > 5000


def test_parse_resolves_ingredients(client):
    p = client.post("/api/parse", json={"text": MANGO_REQ["text"]}).json()
    assert {"ing:mango", "ing:mushroom", "ing:paneer"} <= set(p["ingredients"])
    assert "indian" in p["cuisines"]


def test_generate_returns_grounded_dishes(generated):
    assert len(generated["dishes"]) >= 1
    for d in generated["dishes"]:
        path_ids = {p["id"] for p in d["paths"]}
        assert d["why_it_works"], "every dish explains itself"
        for claim in d["why_it_works"]:
            assert claim["path_ids"] and set(claim["path_ids"]) <= path_ids, claim
        assert 0 <= d["scores"]["compatibility"] <= 1
        assert d["scores"]["compatibility"] >= 0.42  # validation threshold
    assert generated["graph_queries"], "the trace includes the Cypher that ran"


def test_vegan_constraint_is_hard(client):
    r = client.post("/api/generate", json={"text": "paneer, mango and rice", "diets": ["vegan"]}).json()
    for d in r["dishes"]:
        ids = {i["id"] for i in d["ingredients"]}
        assert "ing:paneer" not in ids and "ing:cream" not in ids and "ing:yogurt" not in ids


def test_dish_graph_and_remix(client, generated):
    dish_id = generated["dishes"][0]["id"]
    g = client.get(f"/api/dishes/{dish_id}/graph").json()
    assert g["nodes"] and g["edges"]
    r = client.post(f"/api/dishes/{dish_id}/remix", json={"modifier": "more_japanese"})
    assert r.status_code == 200, r.text
    assert "diff" in r.json() or "dish" in r.json()


def test_compatibility_explains_pairs(client):
    r = client.post("/api/compatibility", json={"ingredients": ["mango", "mushroom", "paneer"]}).json()
    assert 0 < r["compatibility"]["compatibility"] <= 1
    assert r["pair_paths"]


def test_pairings_split_direct_and_discovered(client):
    r = client.get("/api/graph/pairings/ing:mango").json()
    assert r["direct"] and r["discovered"]


def test_save_writes_back_to_relate(client, generated):
    dish_id = generated["dishes"][0]["id"]
    assert client.post("/api/creations", json={"dish_id": dish_id}).status_code == 200
    ids = [c["id"] for c in client.get("/api/creations").json()["creations"]]
    assert dish_id in ids
    client.delete(f"/api/creations/{dish_id}")
    assert dish_id not in [c["id"] for c in client.get("/api/creations").json()["creations"]]
