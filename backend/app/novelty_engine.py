"""Novelty engine. Novelty is computed from graph structure, never from an LLM opinion.

Signals:
  * pair novelty: 1 - familiarity, where familiarity comes from curated PAIRS_WITH
    edges and real recipe co-occurrence across 57,691 recipes (CO_OCCURS_WITH, Ahn et al. 2011)
  * indirectness: the share of pairs connected only through multi-hop paths
  * reference-dish distance: 1 - the maximum Jaccard similarity to the 42 seeded classic dishes
  * cuisine spread: how many traditions the ingredients draw on
  * technique rarity: 1 - the mean commonness of the chosen techniques

Novelty is relative to FoodForge's seeded graph and that recipe dataset, not to every
recipe ever written. The UI states this caveat.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations

LABELS = [(0.38, "Familiar"), (0.55, "Unexpected"), (0.72, "Experimental"), (1.01, "Highly unconventional")]

# creativity level -> target novelty centre
CREATIVITY_TARGET = {1: 0.30, 2: 0.48, 3: 0.64, 4: 0.80}


def novelty_label(score: float) -> str:
    for th, label in LABELS:
        if score < th:
            return label
    return LABELS[-1][1]


def score_novelty(dish: dict, compat: dict, ctx: dict, tables: dict) -> dict:
    ids = dish["ingredients"]
    names = tables["names"]
    pairs = compat["pairs"]

    fam = [p["familiarity"] for p in pairs]
    pair_novelty = 1 - (sum(fam) / max(1, len(fam)))

    connected_indirect = [p for p in pairs if p["kind"] in ("indirect", "compound") and p["familiarity"] < 0.35]
    indirectness = len(connected_indirect) / max(1, len(pairs))

    best_dish, best_j = None, 0.0
    s = set(i[4:] for i in ids)
    for did, d in ctx["dishes"].items():
        ds = set(d["ingredients"])
        j = len(s & ds) / max(1, len(s | ds))
        if j > best_j:
            best_dish, best_j = d["name"], j
    dish_distance = 1 - best_j

    cuisines = Counter()
    for i in ids:
        for c in ctx["attrs"][i].get("USED_IN_CUISINE", {}):
            cuisines[c] += 1
    primary = [c for c, n in cuisines.items() if n >= max(2, len(ids) // 3)]
    spread = min(1.0, max(0, len(primary) - 1) / 4)

    techs = set(dish["techniques"].values())
    rarity = 1 - sum(tables["techniques"][t]["commonness"] for t in techs) / max(1, len(techs))

    score = 0.38 * pair_novelty + 0.17 * indirectness + 0.20 * dish_distance + 0.10 * spread + 0.15 * rarity
    score = max(0.0, min(1.0, score))

    # explanation: the anchor pair that is least familiar yet still connected
    both = [p for p in pairs if p["a"] in dish["anchors"] and p["b"] in dish["anchors"] and p["familiarity"] < 0.5]
    others = [p for p in pairs if (p["a"] in dish["anchors"] or p["b"] in dish["anchors"]) and p not in both]
    by_fam = lambda ps: sorted(ps, key=lambda p: (p["familiarity"], -p["strength"]))
    cands = by_fam([p for p in both if p["strength"] > 0.08]) + by_fam(others)
    explanation_bits = []
    surprising = None
    for p in cands:
        if p["strength"] > 0.08:
            surprising = p
            break
    if surprising:
        a, b = names.get(surprising["a"]), names.get(surprising["b"])
        co = surprising.get("cooccurrence")
        if co:
            freq = f"appear together in only {co['count']} of 57,691 recipes in the Ahn et al. dataset"
        else:
            freq = "have no direct culinary association in the current graph"
        bridge = surprising["why"] or "multi-hop flavor pathways"
        sc = surprising.get("shared_compounds")
        chem = f", share {sc} flavor compounds," if sc else ""
        explanation_bits.append(f"{a} and {b} {freq}{chem} but are connected through {bridge}.")
    if best_dish and best_j > 0.25:
        explanation_bits.append(f"Closest reference dish: {best_dish} ({round(best_j * 100)}% ingredient overlap).")
    elif best_dish:
        explanation_bits.append(f"Low overlap with every reference dish (closest: {best_dish}, {round(best_j * 100)}%).")
    rare_t = [names.get(t, t) for t in techs if tables["techniques"][t]["commonness"] < 0.45]
    if rare_t:
        explanation_bits.append(f"Uses less common techniques: {', '.join(rare_t)}.")

    return {
        "novelty": round(score, 4),
        "label": novelty_label(score),
        "signals": {"pair_novelty": round(pair_novelty, 3), "indirectness": round(indirectness, 3),
                    "reference_dish_distance": round(dish_distance, 3), "cuisine_spread": round(spread, 3),
                    "technique_rarity": round(rarity, 3)},
        "closest_reference_dish": best_dish, "closest_reference_similarity": round(best_j, 3),
        "explanation": " ".join(explanation_bits) or "Novelty derived from graph pair familiarity.",
        "caveat": "Novelty is relative to FoodForge's seeded knowledge graph (139 ingredients, 42 reference dishes) "
                  "and 57,691 recipes from Ahn et al. (2011). It is not an exhaustive survey of world cuisine.",
    }
