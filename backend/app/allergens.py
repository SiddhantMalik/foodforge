"""Allergen and diet names as people and agents actually write them.

The graph has ten Allergen keys. Callers say "peanuts", "milk", "tree nuts" or "wheat". Every name is mapped
to its keys here. A name that maps to nothing is returned as unknown, so the guardrail can say it could not
check it. An allergen it can't check must never be dropped quietly: that would turn "pad thai, peanuts"
into a "safe" answer.
"""
from __future__ import annotations

import re

ALLERGEN_KEYS = ("dairy", "egg", "gluten", "soy", "tree_nut", "peanut", "sesame", "fish", "shellfish", "mustard")
DIET_KEYS = ("vegan", "vegetarian", "pescatarian", "gluten_free", "dairy_free", "nut_free", "egg_free")

_ALLERGEN_NAMES = {
    # dairy
    "dairy": ["dairy"], "milk": ["dairy"], "milks": ["dairy"], "cow milk": ["dairy"], "cows milk": ["dairy"],
    "lactose": ["dairy"], "casein": ["dairy"], "whey": ["dairy"], "dairy products": ["dairy"],
    # egg
    "egg": ["egg"], "eggs": ["egg"],
    # gluten
    "gluten": ["gluten"], "wheat": ["gluten"], "celiac": ["gluten"], "coeliac": ["gluten"],
    "celiac disease": ["gluten"], "coeliac disease": ["gluten"], "cereals containing gluten": ["gluten"],
    "barley": ["gluten"], "rye": ["gluten"], "spelt": ["gluten"],
    # soy
    "soy": ["soy"], "soya": ["soy"], "soybean": ["soy"], "soybeans": ["soy"], "soy beans": ["soy"],
    # nuts
    "tree nut": ["tree_nut"], "tree nuts": ["tree_nut"], "treenut": ["tree_nut"], "treenuts": ["tree_nut"],
    "nut": ["tree_nut", "peanut"], "nuts": ["tree_nut", "peanut"], "all nuts": ["tree_nut", "peanut"],
    "peanut": ["peanut"], "peanuts": ["peanut"], "groundnut": ["peanut"], "groundnuts": ["peanut"],
    # sesame
    "sesame": ["sesame"], "sesame seed": ["sesame"], "sesame seeds": ["sesame"],
    # fish and shellfish (the graph's shellfish covers crustaceans and molluscs)
    "fish": ["fish"], "finned fish": ["fish"],
    "shellfish": ["shellfish"], "crustacean": ["shellfish"], "crustaceans": ["shellfish"],
    "crustacean shellfish": ["shellfish"], "mollusc": ["shellfish"], "molluscs": ["shellfish"],
    "mollusk": ["shellfish"], "mollusks": ["shellfish"], "shrimp": ["shellfish"], "prawn": ["shellfish"],
    "prawns": ["shellfish"], "crab": ["shellfish"], "lobster": ["shellfish"],
    "seafood": ["fish", "shellfish"],
    # mustard
    "mustard": ["mustard"],
}

_DIET_NAMES = {
    "vegan": "vegan", "plant based": "vegan", "vegetarian": "vegetarian", "veggie": "vegetarian",
    "pescatarian": "pescatarian", "pescetarian": "pescatarian",
    "gluten free": "gluten_free", "dairy free": "dairy_free", "lactose free": "dairy_free",
    "nut free": "nut_free", "egg free": "egg_free",
}


def _clean(x: str) -> str:
    t = re.sub(r"[-_/]+", " ", str(x).strip().lower())
    t = re.sub(r"\b(?:allerg(?:y|ies|ic|en|ens)|intoleran(?:ce|t))\b", " ", t)
    t = t.replace("'", "")
    return re.sub(r"\s+", " ", t).strip()


def normalize_allergens(values) -> tuple[list[str], list[str]]:
    """Map allergen names to graph keys. Returns (keys, names it could not map)."""
    keys, unknown = [], []
    for v in values or []:
        if v is None or not str(v).strip():
            continue
        c = _clean(v)
        hit = _ALLERGEN_NAMES.get(c) or ([c.replace(" ", "_")] if c.replace(" ", "_") in ALLERGEN_KEYS else None)
        if hit:
            keys += hit
        else:
            unknown.append(str(v).strip())
    return sorted(set(keys)), list(dict.fromkeys(unknown))


def normalize_diets(values) -> tuple[list[str], list[str]]:
    """Map diet names to graph keys. Returns (keys, names it could not map)."""
    keys, unknown = [], []
    for v in values or []:
        if v is None or not str(v).strip():
            continue
        c = _clean(v)
        hit = _DIET_NAMES.get(c) or (c.replace(" ", "_") if c.replace(" ", "_") in DIET_KEYS else None)
        if hit:
            keys.append(hit)
        else:
            unknown.append(str(v).strip())
    return sorted(set(keys)), list(dict.fromkeys(unknown))
