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


def test_ratings_write_back_and_change_ranking(client):
    from app.api import STATE
    body = {"have": ["tofu", "mushroom", "ginger"], "seed": 9}
    first = client.post("/api/generate", json=body).json()
    liked = first["dishes"][-1]  # rate the lowest-ranked dish up a few times
    for _ in range(4):
        r = client.post(f"/api/dishes/{liked['id']}/rate", json={"rating": 1}).json()
    assert r["pairs_updated"] >= 3
    n = STATE["gs"].query("MATCH ()-[r:RATED_TOGETHER]->() WHERE r.score >= 4 RETURN count(r) AS c")[0]["c"]
    assert n >= 3
    again = client.post("/api/generate", json=body).json()
    top = again["dishes"][0]
    assert top["feedback"]["pairs"] > 0 and top["feedback"]["score"] > 0


def test_impossible_pairs_never_cooccur(client):
    from app.api import STATE
    pairs = client.get("/api/graph/impossible-pairs").json()["pairs"]
    assert len(pairs) >= 5
    for p in pairs:
        n = STATE["gs"].query("MATCH (a {id:$a})-[r:CO_OCCURS_WITH|PAIRS_WITH]-(b {id:$b}) RETURN count(r) AS c",
                              {"a": p["a"], "b": p["b"]})[0]["c"]
        assert n == 0
    r = client.post("/api/generate", json={"want": [pairs[0]["a"], pairs[0]["b"]], "creativity": 4}).json()
    assert r["dishes"] and all({pairs[0]["a"], pairs[0]["b"]} <= {i["id"] for i in d["ingredients"]} for d in r["dishes"])
