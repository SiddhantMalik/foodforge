"""Hybrid retrieval: Relate's vector index over ingredient profiles, plus graph evidence."""


def test_vector_index_exists(client):
    from app.api import STATE
    idx = STATE["gs"].query("SHOW INDEXES")
    assert any(i["name"] == "ingredient_profile" and i["type"] == "VECTOR" for i in idx)


def test_similar_respects_diet_and_prefers_documented_swaps(client):
    r = client.get("/api/graph/similar/cream?diets=vegan").json()["similar"]
    assert r, "vegan alternatives to cream"
    assert r[0]["id"] == "ing:coconut_milk" and r[0]["documented_swap"]
    from app.api import STATE
    props = STATE["gs"].get_nodes([x["id"] for x in r])
    assert all("vegan" in props[x["id"]]["diets"] for x in r)


def test_similar_finds_sensible_neighbours(client):
    names = {x["id"] for x in client.get("/api/graph/similar/fish_sauce").json()["similar"][:4]}
    assert "ing:soy_sauce" in names
    names = {x["id"] for x in client.get("/api/graph/similar/tamarind").json()["similar"][:5]}
    assert names & {"ing:amchur", "ing:lime", "ing:rice_vinegar", "ing:sumac"}


def test_profile_vectors_not_leaked_to_json(client):
    n = client.get("/api/graph/node/ing:mango").json()["node"]
    assert "profile" not in n


def test_vegan_remix_removes_animal_products(client):
    g = client.post("/api/generate", json={"have": ["paneer", "cream", "mango", "basmati"], "seed": 2}).json()
    d = g["dishes"][0]
    r = client.post(f"/api/dishes/{d['id']}/remix", json={"modifier": "vegan"}).json()
    new = r.get("dish", r)
    ids = {i["id"] for i in new["ingredients"]}
    assert not ids & {"ing:paneer", "ing:cream"}
