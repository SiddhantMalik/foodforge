"""Allergens as people and agents write them. An allergen name the guardrail can't map, or a dish it can't
break down, must never come back "safe"."""
import pytest

from app.allergens import normalize_allergens, normalize_diets


def check(client, text, allergens=(), diets=()):
    r = client.post("/api/check", json={"text": text, "allergens": list(allergens), "diets": list(diets)})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("name,keys", [
    ("peanuts", ["peanut"]), ("Peanut allergy", ["peanut"]), ("milk", ["dairy"]), ("lactose", ["dairy"]),
    ("eggs", ["egg"]), ("tree nuts", ["tree_nut"]), ("tree-nut", ["tree_nut"]), ("tree_nuts", ["tree_nut"]),
    ("nuts", ["peanut", "tree_nut"]), ("wheat", ["gluten"]), ("coeliac", ["gluten"]), ("soya", ["soy"]),
    ("crustaceans", ["shellfish"]), ("molluscs", ["shellfish"]), ("sesame seeds", ["sesame"]),
    ("seafood", ["fish", "shellfish"]), ("FISH", ["fish"]), ("tree_nut", ["tree_nut"]),
])
def test_common_allergen_names_map_to_graph_keys(name, keys):
    assert normalize_allergens([name]) == (keys, [])


def test_unknown_names_are_returned_not_dropped():
    assert normalize_allergens(["peanut", "banana"]) == (["peanut"], ["banana"])
    assert normalize_diets(["gluten-free", "keto"]) == (["gluten_free"], ["keto"])


@pytest.mark.parametrize("text,allergen", [
    ("pad thai", "peanuts"), ("mayonnaise", "eggs"), ("dal makhani", "milk"), ("pesto pasta", "tree nuts"),
    ("teriyaki chicken with rice", "wheat"), ("Caesar salad, hold the anchovies", "Fish"),
])
def test_everyday_allergen_names_find_the_path(client, text, allergen):
    r = check(client, text, [allergen])
    assert r["verdict"] == "unsafe" and r["unsafe"][0]["proof"], r


def test_an_allergen_it_cannot_check_is_never_safe(client):
    r = check(client, "plain basmati rice", ["kiwi"])
    assert r["verdict"] == "unverified" and r["unknown_constraints"] == ["kiwi"] and r["notes"]


def test_a_known_dish_word_is_not_skipped_by_the_guardrail(client):
    # "jalfrezi" is a dish the graph does not break down: checking only the chicken would wrongly say safe
    r = check(client, "chicken jalfrezi", ["milk"])
    assert r["verdict"] == "unverified" and "jalfrezi" in r["unknown"]


def test_an_unknown_dish_alone_is_unverified_not_an_error(client):
    r = check(client, "grandma zorblax", ["egg"])
    assert r["verdict"] == "unverified" and r["unknown"] == ["grandma zorblax"]


def test_a_wikidata_dish_can_be_unsafe_but_never_safe(client):
    # doughnut comes from Wikidata (butter, milk): proof of milk, but its list may be incomplete
    r = check(client, "doughnut", ["milk"])
    assert r["verdict"] == "unsafe" and "Wikidata" in r["unsafe"][0]["proof"][0]["text"]
    r = check(client, "bobotie", ["sesame"])
    assert r["verdict"] == "unverified" and any("Wikidata" in n for n in r["notes"])


def test_label_counts_can_make_a_wikidata_dish_safe_and_say_why(client):
    # pierogi's recipe is only from Wikidata, but 1 of 118 store-bought pierogi labels declares sesame
    r = check(client, "pierogi", ["sesame"])
    assert r["verdict"] == "safe" and "product labels" in r["scope"]
    # cocktail sauce is unsafe for egg because most labels declare it, and the proof says how many
    r = check(client, "cocktail sauce", ["egg"])
    assert r["verdict"] == "unsafe" and "labels" in r["unsafe"][0]["proof"][0]["text"]


def test_a_dish_name_read_as_two_foods_is_never_safe(client):
    # no comma: "banana bread" may be one dish, so banana + bread can't make it safe for eggs
    r = check(client, "chicken jalfrezi tikka", ["sesame"])
    assert r["verdict"] != "safe"


def test_make_safe_reports_an_allergen_it_cannot_check(client):
    r = client.post("/api/adapt", json={"text": "plain basmati rice", "allergens": ["kiwi"]}).json()
    assert r["status"] == "unverified" and r["unknown_constraints"] == ["kiwi"]


def test_household_refuses_an_allergy_it_cannot_check(client):
    r = client.put("/api/profile", json={"household": "names-test", "allergens": ["kiwi"]})
    assert r.status_code == 422 and "kiwi" in r.text
    r = client.put("/api/profile", json={"household": "names-test", "allergens": ["peanuts", "milk"]})
    assert r.status_code == 200 and r.json()["allergens"] == ["dairy", "peanut"]


@pytest.mark.parametrize("text,allergen,via", [
    ("chicken tikka masala", "milk", "ing:yogurt"),
    ("tiramisu", "gluten", "ing:ladyfinger"),
    ("mac and cheese", "gluten", "ing:macaroni"),
    ("Caesar salad", "gluten", "ing:malt_vinegar"),
    ("tom yum", "shellfish", "ing:nam_phrik_phao"),
    ("nasi goreng", "shellfish", "ing:shrimp_paste"),
    ("tteokbokki", "fish", "ing:eomuk"),
    ("waldorf salad", "egg", "ing:mayonnaise"),
    ("moussaka", "gluten", "ing:roux"),
    ("nutella crepe", "soy", "ing:nutella"),
])
def test_sourced_composites_find_the_path(client, text, allergen, via):
    r = check(client, text, [allergen])
    assert r["verdict"] == "unsafe", r
    paths = [n["id"] for f in r["unsafe"] for p in f["proof"] for n in p["nodes"]]
    assert via in paths, paths


def test_every_composite_edge_carries_a_source(client):
    r = client.post("/api/check", json={"text": "Caesar salad", "allergens": ["fish"]}).json()
    rels = [rel for f in r["unsafe"] for p in f["proof"] for rel in p["rels"] if rel["type"] == "MADE_WITH"]
    recipe = [rel for rel in rels if rel.get("certainty") != "labels"]
    labels = [rel for rel in rels if rel.get("certainty") == "labels"]
    assert recipe and all((rel.get("source") or "").startswith("https://en.wikipedia.org/wiki/") for rel in recipe)
    assert all((rel.get("source") or "").startswith("https://world.openfoodfacts.org/") for rel in labels)


@pytest.mark.parametrize("text,allergen,via", [
    ("chicken biryani", "milk", "ing:ghee"),
    ("falafel", "sesame", "ing:tahini"),
    ("mapo tofu", "gluten", "ing:doubanjiang"),
    ("california roll", "fish", "ing:crab_stick"),
    ("quiche lorraine", "wheat", "ing:shortcrust_pastry"),
    ("goi cuon", "fish", "ing:nuoc_cham"),
    ("pad see ew", "gluten", "ing:soy_sauce"),
    ("mushroom risotto", "dairy", "ing:parmesan"),
    ("beef stroganoff", "mustard", "ing:dijon_mustard"),
])
def test_wave_two_dishes_show_the_hidden_route(client, text, allergen, via):
    r = check(client, text, [allergen])
    assert r["verdict"] == "unsafe", r
    assert via in str(r["unsafe"]), r


def test_a_dish_without_the_allergen_is_safe(client):
    assert check(client, "chana masala", ["milk"])["verdict"] == "safe"
