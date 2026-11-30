"""Constraint validation and plausibility gates (reject before we ever call an LLM)."""
from __future__ import annotations

from .ontology import DIETS

MIN_COMPATIBILITY = 0.42
MIN_GRAPH_STRENGTH = 0.22
MIN_FLAVOR = 0.25
ALLERGEN_DIETS = {"gluten_free", "dairy_free", "nut_free", "egg_free"}


def ingredient_allowed(props: dict, constraints: dict) -> tuple[bool, str]:
    iid = props["id"]
    if iid in set(constraints.get("avoid", [])):
        return False, f"{props['name']} is on the avoid list"
    for d in constraints.get("diets", []):
        if d in DIETS and d not in props.get("diets", []):
            return False, f"{props['name']} is not {DIETS[d].lower()}"
    # dataset-imported ingredients have heuristic allergen data: never trust it under an allergy filter
    if props.get("allergens_verified") is False and (
            constraints.get("allergens") or set(constraints.get("diets", [])) & ALLERGEN_DIETS):
        return False, f"{props['name']} has unverified allergen data"
    bad = set(constraints.get("allergens", [])) & set(props.get("allergens", []))
    if bad:
        return False, f"{props['name']} contains allergen {', '.join(sorted(bad))}"
    return True, ""


def validate_dish(dish: dict, compat: dict, ctx: dict, constraints: dict) -> list[str]:
    reasons = []
    for i in dish["ingredients"]:
        ok, why = ingredient_allowed(ctx["ingredients"][i], constraints)
        if not ok:
            reasons.append(why)
    for i in constraints.get("must_use", []):
        if i not in dish["ingredients"]:
            reasons.append(f"missing required ingredient {i}")
    if compat["ingredient_conflicts"]:
        reasons.append("contains conflicting ingredients: " +
                       ", ".join(f"{a[4:]}+{b[4:]}" for a, b in compat["ingredient_conflicts"]))
    if not compat["equipment_ok"]:
        reasons.append("needs equipment you don't have")
    s = compat["subscores"]
    if compat["compatibility"] < MIN_COMPATIBILITY:
        reasons.append(f"compatibility {compat['compatibility']:.2f} below plausibility threshold {MIN_COMPATIBILITY}")
    if s["graph_strength"] < MIN_GRAPH_STRENGTH:
        reasons.append("ingredients are too weakly connected in the graph")
    if s["flavor_coherence"] < MIN_FLAVOR:
        reasons.append("flavor profile lacks balance")
    limit = constraints.get("max_minutes")
    if limit and compat["minutes"] > limit:
        reasons.append(f"takes about {compat['minutes']} min, over your {limit} min limit")
    comps = set(dish["components"].values())
    if not ({"base", "protein", "vegetable", "dessert"} & comps):
        reasons.append("no substantial main element (base / protein / vegetable)")
    return reasons
