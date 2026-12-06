"""Grounded reasoning: safe substitution, recipe analysis, the household taste graph and user pairings."""
import json

import pytest


@pytest.fixture
def clean_profile(client):
    yield
    from app.api import STATE
    STATE["gs"].query("MATCH (p:Person) DETACH DELETE p")
    STATE["gs"].query("MATCH ()-[r {provenance: 'user:pairing'}]-() DELETE r")


def test_make_satay_nut_free_and_vegan(client):
    r = client.post("/api/adapt", json={"ingredients": ["chicken", "peanut", "coconut_milk", "lime", "soy_sauce"],
                                        "allergens": ["peanut", "tree_nut"], "diets": ["vegan"]}).json()
    swaps = {s["replace"]["id"]: s["with"] for s in r["swaps"]}
    assert set(swaps) == {"ing:chicken", "ing:peanut"}
    assert swaps["ing:peanut"]["documented_swap"] and swaps["ing:chicken"]["documented_swap"]
    from app.api import STATE
    props = {p["id"]: p for p in STATE["engine"].ingredients.index()}
    for item in r["result"]:
        p = props[item["id"]]
        assert "vegan" in p["diets"] and not {"peanut", "tree_nut"} & set(p["allergens"])
        assert p.get("allergens_verified", True)
    assert all(s["paths"] for s in r["swaps"])


def test_swaps_do_the_same_job(client):
    r = client.post("/api/adapt", json={"ingredients": ["cream", "parmesan", "fish_sauce", "honey"], "diets": ["vegan"]}).json()
    got = {s["replace"]["id"]: s["with"]["id"] for s in r["swaps"]}
    # miso and soy sauce would bring soy and gluten into a recipe that had neither, so cleaner swaps win
    assert got["ing:cream"] == "ing:coconut_milk" and got["ing:honey"] == "ing:jaggery"
    assert got["ing:parmesan"] == "ing:nutritional_yeast" and got["ing:fish_sauce"] not in ("ing:soy_sauce", "ing:miso")
    for s in r["swaps"]:
        assert s["with"]["documented_swap"] or s["with"]["same_roles"]
        assert not s["with"]["adds_allergens"]


def test_paste_a_recipe(client):
    text = ("Chicken satay: 500g chicken thighs, 3 tbsp peanut butter, 200ml coconut milk, 1 lime, "
            "2 tbsp soy sauce, garlic, ginger, brown sugar. I have a nut allergy.")
    r = client.post("/api/recipe/analyze", json={"text": text}).json()
    ids = {i["id"] for i in r["ingredients"]}
    assert {"ing:chicken", "ing:peanut", "ing:coconut_milk", "ing:lime", "ing:soy_sauce"} <= ids
    assert "ing:butter" not in ids  # "peanut butter" is peanut, not butter
    assert r["why_it_works"] and r["twists"]
    assert r["safe_version"]["swaps"][0]["replace"]["id"] == "ing:peanut"


def test_household_profile_shapes_inventions(client, clean_profile):
    p = client.put("/api/profile", json={"allergens": ["shellfish"], "add_dislikes": ["cilantro"],
                                         "add_likes": ["mango"]}).json()
    assert p["allergens"] == ["shellfish"] and p["dislikes"][0]["id"] == "ing:cilantro"
    r = client.post("/api/generate", json={"text": "shrimp, lime, rice noodles, Thai", "use_profile": True, "seed": 1}).json()
    used = {i["id"] for d in r["dishes"] for i in d["ingredients"]}
    assert "ing:shrimp" not in used and "ing:cilantro" not in used
    assert any("Shrimp" in w for w in r["warnings"])
    # without the profile, the same request uses shrimp
    r2 = client.post("/api/generate", json={"text": "shrimp, lime, rice noodles, Thai", "seed": 1}).json()
    assert "ing:shrimp" in {i["id"] for d in r2["dishes"] for i in d["ingredients"]}


def test_ratings_become_likes(client, clean_profile):
    r = client.post("/api/generate", json={"text": "mango, mushroom, paneer", "seed": 2, "count": 1}).json()
    did = r["dishes"][0]["id"]
    for _ in range(2):
        client.post(f"/api/dishes/{did}/rate", json={"rating": 1})
    likes = {l["id"] for l in client.get("/api/profile").json()["likes"]}
    assert {"ing:mango", "ing:mushroom", "ing:paneer"} <= likes


def test_change_the_graph_change_the_answer(client, clean_profile):
    from app.api import STATE
    eng = STATE["engine"]
    before = eng.r.discover(["ing:mango"], patterns=["direct_pairing"]).support
    assert "ing:katsuobushi" not in before
    client.post("/api/graph/user-pairings", json={"a": "mango", "b": "katsuobushi"})
    after = eng.r.discover(["ing:mango"], patterns=["direct_pairing"]).support
    assert "ing:katsuobushi" in after
    edges = client.get("/api/graph/user-pairings").json()["edges"]
    assert edges and edges[0]["relation"] == "PAIRS_WITH"
    # a clash you add rejects dishes that combine the two
    client.post("/api/graph/user-pairings", json={"a": "mango", "b": "lime", "relation": "clashes"})
    res = eng.analyze(["ing:mango", "ing:lime"])
    assert res["compatibility"]["ingredient_conflicts"]
    client.delete("/api/graph/user-pairings", params={"a": "ing:lime", "b": "ing:mango"})


@pytest.mark.anyio
async def test_mcp_make_safe(client):
    from app.api import MCP
    res = await MCP.call_tool("make_safe", {"recipe_text": "chicken satay with peanut butter and coconut milk",
                                            "allergens": ["peanut"], "use_profile": False})
    blocks = res[0] if isinstance(res, tuple) else res
    out = json.loads(getattr(blocks, "content", blocks)[0].text)
    assert out["swaps"][0]["replace"]["id"] == "ing:peanut"
    assert out["swaps"][0]["paths"]


def test_blocked_ingredient_is_swapped_not_dropped(client):
    r = client.post("/api/generate", json={"text": "Dairy-free paneer-style curry", "seed": 1, "count": 1}).json()
    assert r["dishes"]
    used = {i["id"] for i in r["dishes"][0]["ingredients"]}
    # tofu would add soy, so the documented coconut-milk swap is used instead
    assert "ing:paneer" not in used and "ing:coconut_milk" in used
    assert any(w.startswith("Swapped Paneer for Coconut milk") for w in r["warnings"])


def test_allergy_words_are_not_ingredients(client):
    p = client.post("/api/parse", json={"text": "Thai salad, fish allergy, peanut allergy"}).json()
    assert "ing:white_fish" not in p["ingredients"] and "ing:peanut" not in p["ingredients"]
    assert {"fish", "peanut"} <= set(p["allergens"])


def test_kimchi_is_flagged_for_shellfish(client):
    r = client.post("/api/generate", json={"text": "Korean dinner with tofu and cabbage, shellfish allergy", "seed": 1}).json()
    assert all(i["id"] != "ing:kimchi" for d in r["dishes"] for i in d["ingredients"])
