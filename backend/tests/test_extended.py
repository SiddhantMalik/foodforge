"""The extended dataset layer: Ahn et al. (2011) ingredients and flavor molecules imported into Relate,
with derived attributes and conservative allergen handling."""


def q(client, cypher):
    from app.api import STATE
    return STATE["gs"].query(cypher)


def test_graph_is_bigger(client):
    s = client.get("/api/graph/stats").json()
    assert s["nodes"]["Ingredient"] >= 250
    assert s["nodes"]["Molecule"] >= 900
    rows = q(client, "MATCH (i:Ingredient {curated: false})-[:CONTAINS_MOLECULE]->(m:Molecule) RETURN count(*) AS c")
    assert rows[0]["c"] > 5000


def test_imported_ingredients_are_marked_and_derived(client):
    rows = q(client, "MATCH (i:Ingredient {id: 'ing:cheddar_cheese'})-[r:HAS_FLAVOR|HAS_AROMA]->(f) "
                     "RETURN i.allergens_verified AS v, i.allergens AS a, i.diets AS d, collect(r.evidence) AS ev")
    assert rows and rows[0]["v"] is False and "dairy" in rows[0]["a"]
    assert set(rows[0]["ev"]) == {"derived"}
    assert "dairy_free" not in rows[0]["d"] and "vegan" not in rows[0]["d"]


def test_unverified_allergens_excluded_under_allergy(client):
    r = client.post("/api/generate", json={"text": "potato, leek, cheddar cheese, I'm allergic to nuts", "seed": 5}).json()
    ids = {i["id"] for d in r["dishes"] for i in d["ingredients"]}
    rows = q(client, "MATCH (i:Ingredient) WHERE i.allergens_verified = false RETURN collect(i.id) AS ids")
    assert not ids & set(rows[0]["ids"])
    sim = client.get("/api/graph/similar/ing:cheddar_cheese?allergens=tree_nut").json()["similar"]
    assert sim and all(x["curated"] for x in sim)


def test_imported_ingredients_usable_without_filters(client):
    r = client.post("/api/generate", json={"text": "bacon, leek and cheddar cheese", "seed": 5}).json()
    assert r["dishes"] and not r["unrecognised"]
    used = {i["id"] for d in r["dishes"] for i in d["ingredients"]}
    assert {"ing:bacon", "ing:leek"} <= used
    spirits = q(client, "MATCH (i:Ingredient {category: 'beverage', curated: false}) RETURN collect(i.id) AS ids")[0]["ids"]
    assert not used & set(spirits)
