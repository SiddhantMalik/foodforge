"""The extended dataset layer: every common ingredient of the Ahn et al. (2011) flavor network that
FoodForge has not curated, plus the dataset's flavor molecules.

Curated ingredients (seed_data.INGREDIENTS) carry hand-checked flavors, roles and allergens. The
extended ones are imported from data, so they are marked ``curated: False`` and their attributes are
derived, each edge tagged with how it was derived:

* category, cuisines and molecules come straight from the dataset (``evidence: dataset``);
* flavors, aromas and textures are inferred from the curated ingredients that share the most flavor
  molecules with it, blended with a category prior (``evidence: derived``);
* roles and techniques come from category defaults (``evidence: derived``).

Allergens are a heuristic, so these nodes get ``allergens_verified: False`` and no allergen-based diet
tags (gluten_free, dairy_free, nut_free, egg_free). Under any allergy or allergen diet filter they are
excluded rather than trusted (see validation.ingredient_allowed).
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

EXTENDED_PATH = Path(__file__).resolve().parents[1] / "data" / "datasets" / "ahn2011_extended.json"
DERIVED_PATH = Path(__file__).resolve().parents[1] / "data" / "datasets" / "ahn2011_derived.json"

# generic, duplicate or non-food entries of the dataset
EXCLUDE = {
    "fruit", "vegetable", "meat", "nut", "seed", "root", "flower", "wood", "smoke", "starch", "cereal",
    "berry", "citrus", "palm", "bone_oil", "brassica", "pepper", "shellfish", "bean", "cheese", "wine",
    "tea", "liver", "anise_seed", "red_kidney_bean", "roasted_beef", "roasted_pork", "galanga",
    "celery_oil", "lime_peel_oil", "black_mustard_seed_oil", "potato_chip", "milk_fat", "corn_flake",
    "yeast", "malt", "sour_milk", "pimento",
}
DISPLAY = {"enokidake": "Enoki mushroom", "nira": "Garlic chives (nira)", "katsuobushi": "Katsuobushi (bonito flakes)",
           "chayote": "Chayote", "bitter_orange": "Bitter orange", "cane_molasses": "Molasses",
           "red_bean": "Red bean (adzuki)", "whole_grain_wheat_flour": "Wholewheat flour"}

CATEGORY = {  # Ahn category -> FoodForge category
    "vegetable": "vegetable", "fruit": "fruit", "herb": "herb", "spice": "spice", "flower": "flower",
    "meat": "meat", "fish/seafood": "seafood", "dairy": "dairy", "cereal/crop": "grain",
    "nut/seed/pulse": "legume", "alcoholic beverage": "beverage", "animal product": "meat",
    "plant derivative": "condiment", "plant": "vegetable",
}
CATEGORY_OVERRIDE = {
    "macadamia_nut": "nut", "pecan": "nut", "black_sesame_seed": "seed", "maple_syrup": "sweetener",
    "cane_molasses": "sweetener", "vegetable_oil": "oil", "peanut_oil": "oil", "lard": "oil",
    "cacao": "chocolate", "black_tea": "beverage", "cider": "beverage", "grape_juice": "beverage",
    "enokidake": "mushroom", "matsutake": "mushroom", "porcini": "mushroom", "truffle": "mushroom",
    "scallion": "allium", "leek": "allium", "chive": "allium", "nira": "allium", "turkey": "poultry",
    "chicken_liver": "poultry", "chicken_broth": "poultry", "milk": "dairy", "buttermilk": "dairy",
    "sauerkraut": "fermented", "katsuobushi": "seafood", "gelatin": "meat", "beef_broth": "meat",
    "galanga": "spice", "horseradish": "condiment", "oat": "grain", "oatmeal": "grain",
    "kidney_bean": "legume", "lima_bean": "legume", "red_bean": "legume",
}
NON_FOOD_FOR_INVENTION = {"beverage"}  # in the graph, but never added by the inventor

# category prior: flavor weights a cook would expect before looking at molecules
PRIOR = {
    "vegetable": {"green": .6, "earthy": .3, "sweet": .25}, "fruit": {"sweet": .7, "fruity": .8, "sour": .35},
    "herb": {"herbal": .9, "green": .6, "aromatic": .6}, "spice": {"aromatic": .8, "warm_spice": .6, "pungent": .4},
    "flower": {"floral": .9, "aromatic": .6}, "meat": {"meaty": .9, "umami": .6, "fatty": .5},
    "poultry": {"meaty": .8, "umami": .5}, "seafood": {"briny": .8, "umami": .6},
    "dairy": {"lactic": .7, "fatty": .6, "buttery": .4}, "grain": {"toasty": .4, "nutty": .3, "malty": .3},
    "legume": {"earthy": .6, "nutty": .4}, "nut": {"nutty": .9, "fatty": .6, "toasty": .4},
    "seed": {"nutty": .8, "toasty": .6}, "beverage": {"fermented": .6, "fruity": .4},
    "condiment": {"umami": .4, "sour": .3}, "sweetener": {"sweet": 1, "caramelized": .6},
    "oil": {"fatty": 1}, "chocolate": {"bitter": .6, "cocoa": 1, "roasty": .5}, "mushroom": {"umami": .8, "earthy": .8},
    "allium": {"pungent": .6, "sulfurous": .5, "sweet": .2, "green": .4}, "fermented": {"sour": .8, "fermented": .9, "lactic": .5},
}
FLAVOR_OVERRIDE = {
    "cheddar_cheese": {"salty": .6, "umami": .6, "fatty": .7, "lactic": .6}, "blue_cheese": {"funky": .9, "salty": .7, "fatty": .7},
    "goat_cheese": {"lactic": .8, "sour": .4, "fatty": .6}, "swiss_cheese": {"nutty": .6, "fatty": .6, "salty": .4},
    "gruyere_cheese": {"nutty": .7, "umami": .6, "salty": .5}, "romano_cheese": {"salty": .8, "umami": .8},
    "provolone_cheese": {"salty": .5, "fatty": .6, "smoky": .3}, "munster_cheese": {"funky": .6, "fatty": .7},
    "cream_cheese": {"lactic": .6, "fatty": .8, "sour": .3}, "bacon": {"smoky": .9, "salty": .8, "fatty": .8, "meaty": .8},
    "ham": {"salty": .7, "meaty": .7, "smoky": .4}, "cured_pork": {"salty": .8, "meaty": .7, "umami": .6},
    "smoked_sausage": {"smoky": .8, "meaty": .8, "salty": .6}, "katsuobushi": {"umami": 1, "smoky": .7, "briny": .5},
    "caviar": {"salty": .9, "briny": 1, "umami": .6}, "horseradish": {"pungent": 1, "spicy": .6},
    "grapefruit": {"sour": .8, "bitter": .6, "citrusy": 1}, "bitter_orange": {"sour": .8, "bitter": .7, "citrusy": .9},
    "cranberry": {"sour": .9, "fruity": .6, "astringent": .4}, "rhubarb": {"sour": 1, "green": .4},
    "maple_syrup": {"sweet": 1, "caramelized": .8, "woody": .3}, "cane_molasses": {"sweet": .8, "caramelized": .9, "bitter": .3},
    "sauerkraut": {"sour": .9, "fermented": .9, "lactic": .6}, "black_tea": {"bitter": .5, "astringent": .7, "malty": .5},
    "truffle": {"earthy": 1, "umami": .6, "funky": .5}, "lavender": {"floral": 1, "camphor": .4},
    "juniper_berry": {"resinous": .9, "aromatic": .7}, "peppermint": {"cooling": 1, "herbal": .7},
    "tarragon": {"anise": .9, "herbal": .7}, "anise": {"anise": 1, "sweet": .3}, "caraway": {"anise": .6, "warm_spice": .6},
    "watermelon": {"sweet": .7, "fruity": .6, "green": .3}, "kumquat": {"sour": .7, "citrusy": .9, "bitter": .3},
    "buttermilk": {"sour": .5, "lactic": .9}, "milk": {"sweet": .3, "lactic": .5, "fatty": .4},
    "vegetable_oil": {"fatty": 1}, "peanut_oil": {"fatty": 1, "nutty": .5}, "lard": {"fatty": 1, "meaty": .3},
    "gelatin": {}, "red_wine": {"sour": .5, "fruity": .6, "astringent": .6}, "white_wine": {"sour": .6, "fruity": .5},
    "chicken_broth": {"umami": .7, "meaty": .6, "salty": .4}, "beef_broth": {"umami": .8, "meaty": .8, "salty": .4},
    "porcini": {"umami": .9, "earthy": .8, "nutty": .3}, "chicken_liver": {"meaty": .8, "umami": .6, "bitter": .2},
}
TEXTURE = {
    "vegetable": ["firm", "crunchy"], "fruit": ["juicy", "soft"], "herb": ["tender"], "spice": ["grainy"],
    "flower": ["tender"], "meat": ["tender", "chewy"], "poultry": ["tender"], "seafood": ["tender", "flaky"],
    "dairy": ["creamy"], "grain": ["chewy", "fluffy"], "legume": ["creamy", "tender"], "nut": ["crunchy"],
    "seed": ["crunchy"], "condiment": ["smooth"], "sweetener": ["sticky"], "oil": ["silky"],
    "chocolate": ["dense"], "mushroom": ["tender", "chewy"], "allium": ["crunchy"], "fermented": ["crunchy"],
    "beverage": [],
}
TEXTURE_OVERRIDE = {"lettuce": ["crunchy", "juicy"], "watercress": ["tender"], "kale": ["chewy", "crunchy"],
                    "squid": ["chewy", "tender"], "octopus": ["chewy", "tender"], "milk": ["smooth"],
                    "gelatin": ["jelly"], "popcorn": ["airy", "crunchy"], "white_bread": ["soft", "spongy"],
                    "rye_bread": ["dense", "chewy"], "wheat_bread": ["soft", "chewy"], "cream_cheese": ["creamy", "smooth"],
                    "blue_cheese": ["creamy", "crumbly"], "goat_cheese": ["creamy", "crumbly"], "bacon": ["crispy", "chewy"],
                    "maple_syrup": ["sticky"], "oatmeal": ["creamy"], "macaroni": ["chewy"], "egg_noodle": ["chewy", "springy"],
                    "cheddar_cheese": ["firm", "gooey"], "swiss_cheese": ["firm", "gooey"], "gruyere_cheese": ["firm", "gooey"],
                    "romano_cheese": ["grainy", "firm"], "provolone_cheese": ["firm", "gooey"], "munster_cheese": ["soft", "gooey"]}

ROLES = {
    "vegetable": ["vegetable_main"], "fruit": ["sweet_component"], "herb": ["herb_garnish"], "spice": ["warm_spice"],
    "flower": ["herb_garnish"], "meat": ["protein_main"], "poultry": ["protein_main"], "seafood": ["seafood"],
    "dairy": ["dairy_richness"], "grain": ["grain_base"], "legume": ["plant_protein"], "nut": ["nut_crunch"],
    "seed": ["crunch_element"], "condiment": ["umami_booster"], "sweetener": ["sweet_component"], "oil": ["fat_component"],
    "chocolate": ["dessert_base", "bitter_accent"], "mushroom": ["vegetable_main", "umami_booster"],
    "allium": ["aromatic_base", "fresh_lift"], "fermented": ["fermented_acid"], "beverage": ["acid_component"],
}
ROLE_OVERRIDE = {
    "lettuce": ["leafy_green"], "kale": ["leafy_green"], "watercress": ["leafy_green", "fresh_lift"], "endive": ["leafy_green", "bitter_accent"],
    "chicory": ["leafy_green", "bitter_accent"], "grapefruit": ["acid_component", "bitter_accent"],
    "bitter_orange": ["acid_component", "bitter_accent"], "cranberry": ["acid_component", "sweet_component"],
    "sour_cherry": ["acid_component", "sweet_component"], "rhubarb": ["acid_component"], "kumquat": ["acid_component", "fresh_lift"],
    "tangerine": ["sweet_component", "acid_component"], "mandarin": ["sweet_component", "acid_component"], "currant": ["acid_component", "sweet_component"],
    "horseradish": ["heat_source"], "bacon": ["protein_main", "smoky_accent"], "smoked_sausage": ["protein_main", "smoky_accent"],
    "cured_pork": ["protein_main", "salt_source"], "ham": ["protein_main", "salt_source"], "katsuobushi": ["umami_booster", "smoky_accent"],
    "caviar": ["salt_source"], "chicken_broth": ["broth_base"], "beef_broth": ["broth_base"], "milk": ["dairy_richness", "sauce_base"],
    "buttermilk": ["dairy_richness", "acid_component"], "cream_cheese": ["dairy_richness", "dessert_base"],
    "cheddar_cheese": ["dairy_protein", "umami_booster"], "gruyere_cheese": ["dairy_protein", "umami_booster"],
    "swiss_cheese": ["dairy_protein"], "provolone_cheese": ["dairy_protein"], "munster_cheese": ["dairy_protein"],
    "romano_cheese": ["umami_booster", "salt_source"], "blue_cheese": ["dairy_protein", "umami_booster"], "goat_cheese": ["dairy_protein", "dairy_richness"],
    "white_bread": ["bread_base"], "rye_bread": ["bread_base"], "wheat_bread": ["bread_base"], "macaroni": ["noodle_base"],
    "egg_noodle": ["noodle_base"], "wheat": ["grain_base"], "rye_flour": ["pastry_base"], "whole_grain_wheat_flour": ["pastry_base"],
    "popcorn": ["crunch_element"], "black_sesame_seed": ["crunch_element", "nut_crunch"], "lard": ["fat_component"],
    "gelatin": ["dessert_base"], "black_tea": ["bitter_accent"], "red_wine": ["acid_component", "sauce_base"],
    "white_wine": ["acid_component", "sauce_base"], "sherry": ["acid_component"], "sake": ["umami_booster"],
    "cacao": ["dessert_base", "bitter_accent"], "frankfurter": ["protein_main"], "pork_sausage": ["protein_main"],
    "lime_peel_oil": ["fresh_lift"], "scallion": ["fresh_lift", "aromatic_base"], "leek": ["aromatic_base", "vegetable_main"],
    "lavender": ["herb_garnish", "sweet_component"], "juniper_berry": ["warm_spice"], "peppermint": ["herb_garnish", "fresh_lift"],
    "corn_grit": ["starch_base"], "yam": ["starch_base"], "parsnip": ["vegetable_main", "starch_base"],
    "rutabaga": ["vegetable_main", "starch_base"], "turnip": ["vegetable_main"], "chayote": ["vegetable_main"],
    "kidney_bean": ["plant_protein"], "lima_bean": ["plant_protein"], "red_bean": ["plant_protein", "dessert_base"],
    "sauerkraut": ["fermented_acid", "acid_component"],
}
TECHNIQUES = {
    "vegetable": ["roasting", "stir_frying", "steaming", "raw"], "fruit": ["raw", "poaching", "caramelizing"],
    "herb": ["raw", "blending"], "spice": ["toasting", "tempering"], "flower": ["raw"],
    "meat": ["searing", "braising", "roasting"], "poultry": ["roasting", "searing", "braising"],
    "seafood": ["searing", "steaming", "poaching"], "dairy": ["raw", "baking"], "grain": ["simmering", "baking"],
    "legume": ["simmering", "blending"], "nut": ["toasting"], "seed": ["toasting"], "condiment": ["raw"],
    "sweetener": ["raw", "reduction"], "oil": ["frying"], "chocolate": ["baking", "raw"], "mushroom": ["frying", "roasting"],
    "allium": ["frying", "raw", "charring"], "fermented": ["raw"], "beverage": ["reduction"],
}
TECH_OVERRIDE = {"lettuce": ["raw"], "watercress": ["raw"], "endive": ["raw", "grilling"], "chicken_broth": ["simmering"],
                 "beef_broth": ["simmering"], "milk": ["simmering"], "white_bread": ["toasting"], "rye_bread": ["toasting"],
                 "wheat_bread": ["toasting"], "macaroni": ["simmering"], "egg_noodle": ["simmering"], "popcorn": ["puffing"],
                 "bacon": ["frying"], "katsuobushi": ["simmering", "raw"], "caviar": ["raw"], "gelatin": ["gelling"],
                 "cheddar_cheese": ["raw", "baking"], "oatmeal": ["simmering"], "squid": ["searing", "grilling"],
                 "octopus": ["braising", "grilling"], "oyster": ["raw", "grilling"], "clam": ["steaming"], "mussel": ["steaming"]}

ALLERGEN_RULES = [  # (substring or exact name, allergen); heuristic, hence allergens_verified: False
    ("cheese", "dairy"), ("milk", "dairy"), ("buttermilk", "dairy"), ("wheat", "gluten"), ("bread", "gluten"),
    ("rye", "gluten"), ("barley", "gluten"), ("macaroni", "gluten"), ("noodle", "gluten"), ("oat", "gluten"),
    ("beer", "gluten"), ("whiskey", "gluten"), ("egg_noodle", "egg"), ("macadamia", "tree_nut"), ("pecan", "tree_nut"),
    ("peanut", "peanut"), ("sesame", "sesame"), ("frankfurter", "gluten"), ("sausage", "gluten"),
]
FISH = {"catfish", "cod", "haddock", "mackerel", "tuna", "caviar", "katsuobushi"}
SHELLFISH = {"clam", "crab", "lobster", "mussel", "octopus", "oyster", "prawn", "scallop", "squid"}
NON_VEGETARIAN_NAMES = ("broth", "gelatin", "lard")


def _edge(src, rel, dst, strength, confidence, evidence, notes="", provenance=None):
    return {"s": src, "t": dst, "type": rel, "strength": round(float(strength), 3), "confidence": confidence,
            "evidence": evidence, "source": "Ahn et al. 2011 (extended import)", "notes": notes,
            "provenance": provenance or "dataset:ahn2011:extended"}


def _allergens(name: str, cat: str) -> list[str]:
    out = {a for key, a in ALLERGEN_RULES if key in name}
    if cat == "dairy":
        out.add("dairy")
    if name in FISH:
        out.add("fish")
    if name in SHELLFISH:
        out.add("shellfish")
    return sorted(out)


def add_extended_layer(nodes: dict, edges: list) -> dict:
    """Add extended Ingredient nodes, Molecule nodes and their edges. Returns counts."""
    if not EXTENDED_PATH.exists():
        return {}
    data = json.loads(EXTENDED_PATH.read_text())
    n_recipes = data["n_recipes"]
    region_cuisines = data["region_cuisines"]

    # dataset name -> curated FoodForge id
    curated_by_name = {}
    if DERIVED_PATH.exists():
        for fid, info in json.loads(DERIVED_PATH.read_text())["ingredients"].items():
            for nm in info["dataset_names"]:
                curated_by_name.setdefault(nm, f"ing:{fid}")
    curated_mols = defaultdict(set)
    # a hand-verified staple with the same id replaces the imported node but keeps its molecules and edges
    for nm, info in data["ingredients"].items():
        if nodes.get(f"ing:{nm}", {}).get("label") == "Ingredient":
            curated_by_name.setdefault(nm, f"ing:{nm}")
            curated_mols[f"ing:{nm}"] |= set(info["molecules"])
    for nm, mols in data["curated_molecules"].items():
        if nm in curated_by_name and curated_by_name[nm] in nodes:
            curated_mols[curated_by_name[nm]] |= set(mols)

    # curated flavor / texture tables to propagate from
    cur_flav = defaultdict(dict)
    for e in edges:
        if e["type"] in ("HAS_FLAVOR", "HAS_AROMA") and e["s"] in curated_mols:
            cur_flav[e["s"]][e["t"][4:]] = float(e["strength"])

    # molecules
    for mid, m in data["molecules"].items():
        nodes[f"mol:{mid}"] = {"id": f"mol:{mid}", "label": "Molecule", "name": m["name"], "cas": m["cas"] or None,
                               "source": "Ahn et al. 2011 / Fenaroli's handbook"}
    for iid, mols in curated_mols.items():
        for m in sorted(mols, key=int):
            edges.append(_edge(iid, "CONTAINS_MOLECULE", f"mol:{m}", 0.7, 0.8, "dataset",
                               provenance="dataset:ahn2011:ingr_comp"))

    added = {}
    for name, info in data["ingredients"].items():
        if name in EXCLUDE or f"ing:{name}" in nodes:
            continue
        cat = CATEGORY_OVERRIDE.get(name) or CATEGORY.get(info["dataset_category"], "condiment")
        iid = f"ing:{name}"
        mols = set(info["molecules"])
        # flavor: curated neighbours by molecule Jaccard, blended with the category prior
        neigh = []
        for cid, cm in curated_mols.items():
            inter = len(mols & cm)
            if inter:
                neigh.append((inter / len(mols | cm), cid))
        neigh = sorted(neigh, reverse=True)[:5]
        inferred = defaultdict(float)
        tot = sum(j for j, _ in neigh) or 1
        for j, cid in neigh:
            for f, w in cur_flav[cid].items():
                inferred[f] += w * j / tot
        prior = FLAVOR_OVERRIDE.get(name) or PRIOR.get(cat, {})
        flav = {f: 0.65 * prior.get(f, 0) + 0.35 * inferred.get(f, 0) for f in sorted(set(prior) | set(inferred))}
        flav = dict(sorted(((f, round(w, 2)) for f, w in flav.items() if w >= 0.15), key=lambda x: (-x[1], x[0]))[:6])
        textures = TEXTURE_OVERRIDE.get(name) or TEXTURE.get(cat, [])
        roles = ROLE_OVERRIDE.get(name) or ROLES.get(cat, ["umami_booster"])
        techs = TECH_OVERRIDE.get(name) or TECHNIQUES.get(cat, ["raw"])
        cuisines = sorted({c for reg in info["regions"] for c in region_cuisines.get(reg, [])})
        allergens = _allergens(name, cat)
        nonveg = cat in ("meat", "poultry", "seafood") or any(k in name for k in NON_VEGETARIAN_NAMES)
        diets = [] if nonveg else ["vegetarian", "pescatarian"]
        if not nonveg and cat != "dairy" and "egg" not in allergens and cat != "beverage":
            diets.insert(0, "vegan")
        if cat == "seafood":
            diets.append("pescatarian")
        common = info["recipe_count"] >= 60
        nodes[iid] = {
            "id": iid, "label": "Ingredient", "name": DISPLAY.get(name, name.replace("_", " ").capitalize()),
            "category": cat,
            "components": sorted({nodes[f"rol:{r}"]["component"] for r in roles if f"rol:{r}" in nodes}), "flavor_profile": [f"{k}:{v}" for k, v in flav.items()], "textures": textures,
            "cuisines": cuisines, "techniques": techs, "roles": roles, "culinary_role": roles[0],
            "allergens": allergens, "allergens_verified": False, "diets": diets, "season": "year-round",
            "curated": False, "source": "dataset", "invent_ok": common and cat not in NON_FOOD_FOR_INVENTION,
            "recipe_count": info["recipe_count"], "recipe_prevalence": info["recipe_prevalence"],
            "dataset_category": info["dataset_category"], "dataset_regions": sorted(info["regions"], key=lambda r: -info["regions"][r]),
            "dataset_compound_count": len(mols), "derived_from": [c for _, c in neigh],
        }
        nb = ", ".join(c[4:] for _, c in neigh[:3]) or "category"
        for f, w in flav.items():
            edges.append(_edge(iid, "HAS_FLAVOR" if f in _TASTE else "HAS_AROMA", f"fla:{f}", w, 0.5, "derived",
                               f"Inferred from category prior and molecule-similar curated ingredients ({nb})",
                               provenance="derived:molecule_neighbours"))
        for t in textures:
            edges.append(_edge(iid, "HAS_TEXTURE", f"tex:{t}", 0.7, 0.5, "derived", "Category default",
                               provenance="derived:category"))
        for ro in roles:
            edges.append(_edge(iid, "HAS_CULINARY_ROLE", f"rol:{ro}", 0.8, 0.6, "derived", "Category default",
                               provenance="derived:category"))
        for t in techs:
            rel = "TRANSFORMED_BY" if t in ("gelling", "puffing", "pickling", "curing") else "COOKED_BY"
            edges.append(_edge(iid, rel, f"tec:{t}", 0.7, 0.6, "derived", "Category default",
                               provenance="derived:category"))
        for reg, ratio in info["regions"].items():
            for c in region_cuisines.get(reg, []):
                edges.append(_edge(iid, "USED_IN_CUISINE", f"cui:{c}", min(1.0, 0.4 + 0.15 * ratio), 0.7, "dataset",
                                   f"{ratio}x over-represented in {reg} recipes ({n_recipes:,} recipes)",
                                   provenance="dataset:ahn2011:recipes:region"))
        for d in diets:
            edges.append(_edge(iid, "HAS_DIETARY_PROPERTY", f"die:{d}", 1.0, 0.7, "derived",
                               "From category only; allergens not verified"))
        for m in sorted(mols, key=int):
            edges.append(_edge(iid, "CONTAINS_MOLECULE", f"mol:{m}", 0.7, 0.8, "dataset",
                               provenance="dataset:ahn2011:ingr_comp"))
        added[name] = mols

    # recipe co-occurrence between extended and curated/extended ingredients: every pair seen in >= 5 recipes,
    # so a missing edge really means "(almost) never together", which the impossible-pairs query relies on
    name_to_id = {**curated_by_name, **{nm: f"ing:{nm}" for nm in added}}
    keep = {}
    for p in data["cooccurrence"]:
        a, b = name_to_id.get(p["a"]), name_to_id.get(p["b"])
        if a and b and a != b and a in nodes and b in nodes:
            key = tuple(sorted((a, b)))
            if key not in keep or p["count"] > keep[key]["count"]:
                keep[key] = p
    for (a, b), p in keep.items():
        e = _edge(a, "CO_OCCURS_WITH", b, min(1.0, math.log1p(p["count"]) / math.log1p(2000)), 0.9, "dataset",
                  f"Co-occurs in {p['count']} of {n_recipes:,} recipes (lift {p['lift']}); "
                  f"{p['shared_compounds']} shared flavor compounds", provenance="dataset:ahn2011:recipes")
        e.update(count=p["count"], lift=p["lift"], shared_compounds=p["shared_compounds"])
        edges.append(e)

    # shared-molecule neighbours for extended ingredients (top 8 by Jaccard)
    all_mols = {**curated_mols, **{f"ing:{k}": v for k, v in added.items()}}
    sc = {}
    for nm, mols in added.items():
        if not mols:
            continue
        a = f"ing:{nm}"
        cands = []
        for b, bm in all_mols.items():
            if b != a and bm:
                inter = len(mols & bm)
                if inter >= 5:
                    cands.append((inter / len(mols | bm), inter, b))
        for jac, inter, b in sorted(cands, reverse=True)[:8]:
            sc[tuple(sorted((a, b)))] = (jac, inter)
    for (a, b), (jac, inter) in sc.items():
        e = _edge(a, "SHARES_COMPOUND_WITH", b, min(1.0, 0.3 + jac * 2), 0.65, "dataset",
                  f"Share {inter} flavor molecules (Jaccard {jac:.2f}). Food-pairing hypothesis, not proof.",
                  provenance="dataset:ahn2011:ingr_comp")
        e["count"] = inter
        edges.append(e)
    return {"ingredients": len(added), "molecules": len(data["molecules"]), "cooccurrence": len(keep),
            "shared_molecules": len(sc)}


_TASTE = {"sweet", "sour", "salty", "bitter", "umami", "spicy", "pungent", "cooling", "astringent", "fatty"}
