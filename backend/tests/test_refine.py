"""Regressions from the independent review: partial names, substitutes that do the same job, empty
results, cuisine gating at every creativity level, quick dishes that are still dishes, impossible pairs."""


def gen(client, **body):
    r = client.post("/api/generate", json={"seed": 1, **body})
    assert r.status_code == 200, r.text
    return r.json()


def test_partial_names_match(client):
    p = client.post("/api/parse", json={"text": "cheddar, apple and gruyere"}).json()
    assert {"ing:cheddar_cheese", "ing:gruyere_cheese", "ing:apple"} <= set(p["ingredients"])


def test_substitutes_do_the_same_job(client):
    sims = client.get("/api/graph/similar/ing:paneer?diets=vegan&limit=6").json()["similar"]
    names = [s["id"] for s in sims]
    assert "ing:tofu" in names[:2], names
    assert "ing:dark_chocolate" not in names and "ing:corn" not in names, names


def test_blocked_ingredient_and_empty_results_are_explained(client):
    r = gen(client, text="eggs, spinach, feta, 15 min, no dairy")
    assert r["dishes"]
    assert any("Feta" in w for w in r["warnings"])
    for d in r["dishes"]:
        assert "dairy" not in d["dietary"]["allergens"]
        assert len(d["ingredients"]) >= 4


def test_cuisine_gates_avant_garde(client):
    r = gen(client, text="vegan Japanese dinner with mushrooms and tofu", creativity=4)
    assert r["dishes"]
    for d in r["dishes"]:
        assert "Tacos" not in d["name"]
        assert all(i["id"] != "ing:corn_tortilla" for i in d["ingredients"])


def test_no_ingredients_starts_from_cuisine(client):
    r = gen(client, text="vegan Japanese dinner")
    assert r["dishes"] and r["warnings"]
    assert all("vegan" in d["dietary"]["suitable_for"] for d in r["dishes"])


def test_quick_dishes_are_full_dishes(client):
    r = gen(client, text="beef, potatoes, carrots, Mexican, under 20 min")
    assert r["dishes"] and not r["warnings"]
    for d in r["dishes"]:
        assert d["minutes"] <= 20 and len(d["ingredients"]) >= 5


def test_impossible_pairs_are_surprising(client):
    pairs = client.get("/api/graph/impossible-pairs?limit=10").json()["pairs"]
    assert pairs
    assert all(p["expected_together"] >= 3 for p in pairs)
    got = {frozenset((p["a"], p["b"])) for p in pairs}
    assert frozenset(("ing:clam", "ing:milk")) not in got  # chowder is not impossible
    scores = [p["surprise_x_support"] for p in pairs]
    assert scores == sorted(scores, reverse=True)
