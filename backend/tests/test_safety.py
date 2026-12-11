"""Safety rules for recipe check and make_safe: nothing unverified is called safe, swaps never quietly
add an allergen, and everyday staples are recognised."""
import json

import pytest


def adapt(client, **body):
    body.setdefault("use_profile", False)
    r = client.post("/api/adapt", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_caesar_under_fish_allergy_swaps_anchovy_and_worcestershire(client):
    r = adapt(client, text="Caesar salad: romaine, anchovies, parmesan, croutons, egg yolk, lemon, garlic, "
                           "olive oil, worcestershire sauce. I have a fish allergy.")
    got = {s["replace"]["id"]: s["with"]["id"] for s in r["swaps"]}
    assert "ing:anchovy" in got and "ing:worcestershire" in got
    assert got["ing:anchovy"] == "ing:capers"
    assert not {"ing:anchovy", "ing:worcestershire"} & {x["id"] for x in r["result"]}
    assert r["status"] == "safe" and r["verified"] and not r["unknown"]


def test_unknown_ingredient_is_never_called_safe(client):
    r = adapt(client, text="romaine, colatura, parmesan, lemon, olive oil", allergens=["fish"])
    assert "colatura" in r["unknown"]
    assert r["status"] == "unverified" and not r["verified"]
    assert any("Couldn't verify colatura" in w for w in r["warnings"])


def test_unknown_word_that_implies_an_allergen_is_unsafe(client):
    r = adapt(client, text="romaine, sardine, lemon, olive oil", allergens=["fish"])
    assert r["status"] == "unsafe" and not r["verified"]
    assert any(f["text"] == "sardine" for f in r["flagged_unknown"])


def test_no_inside_a_word_is_not_an_avoid(client):
    # "pecorino and black pepper" once parsed as "no ... black pepper"
    p = client.post("/api/parse", json={"text": "pecorino and black pepper, casino fish"}).json()
    assert "ing:black_pepper" in p["ingredients"] and not p["avoid"] and "fish" not in p["allergens"]


def test_unknown_meat_word_is_unsafe_for_vegetarians(client):
    r = adapt(client, ingredients=["spaghetti", "egg", "prosciutto"], diets=["vegetarian"])
    # prosciutto is now a Wikidata food (partial list): never safe for a vegetarian
    assert r["status"] != "safe"
    assert any("Wikidata" in w for w in r["warnings"])


def test_recipe_check_carries_unrecognised_words(client):
    r = client.post("/api/recipe/analyze", json={
        "text": "romaine, anchovies, parmesan, croutons, lemon, garlic, olive oil, colatura",
        "allergens": ["fish"], "use_profile": False}).json()
    sv = r["safe_version"]
    assert "colatura" in sv["unknown"] and sv["status"] == "unverified"


def test_swap_never_adds_a_new_allergen(client):
    # dairy-free mac and cheese: milk must not become peanut (or anything else with a new allergen)
    r = adapt(client, text="mac and cheese: macaroni, cheddar, milk, butter", diets=["dairy_free"])
    got = {s["replace"]["id"]: s["with"] for s in r["swaps"]}
    assert {"ing:milk", "ing:cheddar_cheese", "ing:butter"} <= set(got)
    assert got["ing:milk"]["id"] in ("ing:coconut_milk", "ing:oat_milk")
    for s in r["swaps"]:
        assert not s["with"]["adds_allergens"]
        assert s["with"]["id"] != "ing:peanut"
        assert all(a["id"] != "ing:peanut" for a in s["alternatives"])
    assert r["status"] == "safe"


def test_swap_keeps_vegetarian_ingredients_vegetarian(client):
    r = adapt(client, text="macaroni, cheddar, milk, butter", diets=["dairy_free"])
    for s in r["swaps"]:
        for o in [s["with"], *s["alternatives"]]:
            assert o["id"] not in ("ing:bacon", "ing:pork", "ing:chicken")


def test_vegetarian_carbonara_keeps_the_dish(client):
    r = adapt(client, text="spaghetti carbonara with guanciale, eggs, pecorino and black pepper", diets=["vegetarian"])
    result = {x["id"] for x in r["result"]}
    assert {"ing:spaghetti", "ing:egg", "ing:pecorino", "ing:black_pepper"} <= result
    assert "ing:guanciale" not in result and "ing:mushroom" in result
    assert r["status"] == "safe"


def test_pesto_under_tree_nut_allergy_replaces_pine_nuts(client):
    r = adapt(client, text="pesto: basil, pine nuts, parmesan, garlic, olive oil", allergens=["tree_nut"])
    got = {s["replace"]["id"]: s["with"]["id"] for s in r["swaps"]}
    assert got.get("ing:pine_nut") in ("ing:sunflower_seed", "ing:pumpkin_seed")
    assert {"ing:basil", "ing:parmesan", "ing:garlic", "ing:olive_oil"} <= {x["id"] for x in r["result"]}


@pytest.mark.parametrize("text,expected", [
    ("spaghetti, pecorino romano, pine nuts", {"ing:spaghetti", "ing:pecorino", "ing:pine_nut"}),
    ("romaine lettuce, anchovy fillets, croutons", {"ing:romaine", "ing:anchovy", "ing:crouton"}),
    ("guanciale, pancetta, bean sprouts, worcestershire sauce",
     {"ing:guanciale", "ing:pancetta", "ing:bean_sprouts", "ing:worcestershire"}),
])
def test_staples_are_recognised(client, text, expected):
    p = client.post("/api/parse", json={"text": text}).json()
    assert expected <= set(p["ingredients"]) and not p["unrecognised"]


def test_staples_have_verified_allergens(client):
    from app.api import STATE
    rows = STATE["gs"].query(
        "MATCH (i:Ingredient) WHERE i.id IN ['ing:anchovy','ing:pine_nut','ing:pecorino','ing:spaghetti','ing:milk'] "
        "RETURN i.id AS id, i.allergens AS a, i.allergens_verified AS v")
    got = {r["id"]: (r["a"], r["v"]) for r in rows}
    assert got["ing:anchovy"][0] == ["fish"] and got["ing:pine_nut"][0] == ["tree_nut"]
    assert got["ing:pecorino"][0] == ["dairy"] and got["ing:spaghetti"][0] == ["gluten"]
    assert all(v is not False for _, v in got.values())


@pytest.mark.anyio
async def test_mcp_make_safe_reports_unknowns(client):
    from app.api import MCP
    res = await MCP.call_tool("make_safe", {"recipe_text": "romaine, colatura, parmesan, lemon, anchovies",
                                            "allergens": ["fish"], "use_profile": False})
    blocks = res[0] if isinstance(res, tuple) else res
    out = json.loads(getattr(blocks, "content", blocks)[0].text)
    assert "colatura" in out["unknown"] and out["status"] == "unverified" and not out["verified"]
