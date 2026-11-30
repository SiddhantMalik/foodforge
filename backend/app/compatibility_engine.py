"""FoodForge compatibility scoring: heuristic, graph-derived, configurable.

These are FoodForge's own heuristic scores. They are *not* scientifically validated.
Every sub-score is computed only from relationships retrieved from the Relate
graph (see ``graph_retrieval.GraphRetriever.context``).
"""
from __future__ import annotations

import math
import os
from collections import Counter, defaultdict
from itertools import combinations

from .graph_retrieval import pair_familiarity

DEFAULT_WEIGHTS = {
    "flavor_coherence": 0.25,
    "graph_strength": 0.20,
    "technique_compat": 0.15,
    "texture_balance": 0.15,
    "cuisine_coherence": 0.10,
    "feasibility": 0.15,
}


def load_weights() -> dict:
    """Weights can be overridden with FOODFORGE_WEIGHTS="flavor_coherence=0.3,graph_strength=0.2,..."."""
    w = dict(DEFAULT_WEIGHTS)
    raw = os.getenv("FOODFORGE_WEIGHTS", "")
    for part in filter(None, raw.split(",")):
        k, _, v = part.partition("=")
        if k.strip() in w:
            w[k.strip()] = float(v)
    total = sum(w.values()) or 1
    return {k: v / total for k, v in w.items()}


BASIC = ["sweet", "sour", "salty", "bitter", "umami", "fatty", "spicy"]


def flavor_vector(ids, ctx) -> dict[str, float]:
    vec = defaultdict(float)
    for i in ids:
        for rel in ("HAS_FLAVOR", "HAS_AROMA"):
            for f, p in ctx["attrs"][i].get(rel, {}).items():
                vec[f.split(":", 1)[1]] += float(p.get("strength", 0.5))
    n = max(1, len(ids))
    return {k: v / n for k, v in vec.items()}


def pair_edges(a, b, ctx) -> list[dict]:
    return ctx["pairs"].get(tuple(sorted((a, b))), [])


def indirect_strength(a: str, b: str, ctx, tables) -> tuple[float, str]:
    """2-hop evidence from attributes both ingredients link to (shared compound, balancing flavors)."""
    A, B = ctx["attrs"][a], ctx["attrs"][b]
    best, why = 0.0, ""
    shared_c = set(A.get("CONTAINS_COMPOUND", {})) & set(B.get("CONTAINS_COMPOUND", {}))
    if shared_c:
        s = min(0.75, 0.45 + 0.1 * len(shared_c))
        if s > best:
            best, why = s, "shared compound " + ", ".join(tables["names"].get(c, c) for c in sorted(shared_c)[:2])
    fa = {**A.get("HAS_FLAVOR", {}), **A.get("HAS_AROMA", {})}
    fb = {**B.get("HAS_FLAVOR", {}), **B.get("HAS_AROMA", {})}
    for f, pf in fa.items():
        for g, pg in fb.items():
            rule = tables["flavor_rules"].get((f, g))
            if not rule or rule[0] == "CONFLICTS_WITH":
                continue
            s = rule[1] * min(pf.get("strength", .5), pg.get("strength", .5)) * (0.85 if rule[0] == "BALANCES" else 0.75)
            if s > best:
                best, why = s, f"{tables['names'].get(f, f)} {rule[0].lower()} {tables['names'].get(g, g)}"
    ta, tb = set(A.get("HAS_TEXTURE", {})), set(B.get("HAS_TEXTURE", {}))
    for x in ta:
        for y in tb:
            s = tables["texture_contrasts"].get((x, y))
            if s and s * 0.5 > best:
                best, why = s * 0.5, f"{tables['names'].get(x, x)} contrasts {tables['names'].get(y, y)}"
    return best, why


def pair_connection(a, b, ctx, tables) -> dict:
    edges = pair_edges(a, b, ctx)
    direct = max((e.get("strength", 0) for e in edges if e["type"] in ("PAIRS_WITH", "ENHANCES")), default=0.0)
    co = next((e for e in edges if e["type"] == "CO_OCCURS_WITH"), None)
    co_s = 0.0
    if co and co.get("lift", 0) >= 1.0:
        co_s = min(0.85, 0.4 + 0.15 * math.log10(1 + co.get("count", 0)))
    sc = max((e.get("strength", 0) * 0.7 for e in edges if e["type"] == "SHARES_COMPOUND_WITH"), default=0.0)
    ind, why = indirect_strength(a, b, ctx, tables)
    conflict = max((e.get("strength", 0) for e in edges if e["type"] == "CONFLICTS_WITH"), default=0.0)
    best = max(direct, co_s, sc, ind)
    kind = ("direct" if best == direct and direct > 0 else "cooccurrence" if best == co_s and co_s > 0
            else "compound" if best == sc and sc > 0 else "indirect" if ind > 0 else "none")
    fam, fam_detail = pair_familiarity(edges)
    return {"a": a, "b": b, "strength": round(best, 3), "kind": kind, "why": why, "conflict": conflict,
            "familiarity": round(fam, 3), "cooccurrence": fam_detail["cooccurrence"],
            "shared_compounds": (co or {}).get("shared_compounds")}


def score_dish(dish: dict, ctx: dict, tables: dict, constraints: dict, weights: dict | None = None) -> dict:
    w = weights or load_weights()
    ids = dish["ingredients"]
    names = tables["names"]

    # ---- flavor coherence
    vec = flavor_vector(ids, ctx)
    balance = 0.0
    conflicts = []
    for (f, g), (rtype, s) in tables["flavor_rules"].items():
        if f >= g:
            continue
        a, b = vec.get(f.split(":")[1] if ":" in f else f, 0), vec.get(g.split(":")[1] if ":" in g else g, 0)
        if a > 0.12 and b > 0.12:
            if rtype == "CONFLICTS_WITH":
                conflicts.append(f"{names.get(f, f)} vs {names.get(g, g)}")
                balance -= s * min(a, b)
            else:
                balance += s * min(a, b) * (1.2 if rtype == "BALANCES" else 1.0)
    coverage = sum(1 for k in BASIC if vec.get(k, 0) > 0.12) / 5
    dominant = max(vec.values()) if vec else 0
    ing_conflicts = [(a, b) for a, b in combinations(ids, 2)
                     if any(e["type"] == "CONFLICTS_WITH" for e in pair_edges(a, b, ctx))]
    flavor = (0.55 * (1 - math.exp(-balance * 2.2)) + 0.35 * min(1, coverage) +
              0.10 * (1 - max(0, dominant - 0.9)) - 0.25 * len(ing_conflicts))
    flavor = max(0.0, min(1.0, flavor))

    # ---- graph connection strength
    pairs = [pair_connection(a, b, ctx, tables) for a, b in combinations(ids, 2)]
    per_ing = defaultdict(float)
    for p in pairs:
        per_ing[p["a"]] = max(per_ing[p["a"]], p["strength"])
        per_ing[p["b"]] = max(per_ing[p["b"]], p["strength"])
    connectivity = sum(per_ing[i] for i in ids) / max(1, len(ids))
    anchor_pairs = [p for p in pairs if p["a"] in dish["anchors"] or p["b"] in dish["anchors"]]
    mean_pair = sum(p["strength"] for p in anchor_pairs) / max(1, len(anchor_pairs))
    graph_strength = min(1.0, 0.6 * connectivity + 0.4 * mean_pair * 1.4)

    # ---- technique compatibility
    techs = dish["techniques"]
    tinfo = tables["techniques"]
    distinct = set(techs.values())
    equip_ok = all(_equipment_ok(tinfo[t], constraints.get("equipment")) for t in distinct)
    shared_tech = sum(1 for i, t in techs.items() if f"tec:{t}" in ctx["attrs"][i].get("COOKED_BY", {}) or
                      f"tec:{t}" in ctx["attrs"][i].get("TRANSFORMED_BY", {}) or t == "raw") / max(1, len(techs))
    # technique overlap: ingredients that share a cooking method can be cooked together
    by_tech = Counter(techs.values())
    overlap = sum(n for n in by_tech.values() if n > 1) / max(1, len(techs))
    n_tech_pen = max(0, len(distinct) - 4) * 0.12
    technique = max(0.0, min(1.0, 0.5 * shared_tech + 0.2 * overlap + 0.3 * (1 if equip_ok else 0) - n_tech_pen))

    # ---- texture balance (ingredient textures + textures produced by chosen techniques)
    textures = set()
    for i in ids:
        textures |= {t.split(":")[1] for t in ctx["attrs"][i].get("HAS_TEXTURE", {})}
    for t in distinct:
        textures |= {x.split(":")[1] for x in tinfo[t]["produces"] if x.startswith("tex:")}
    contrast = max((s for (a, b), s in tables["texture_contrasts"].items()
                    if a[4:] in textures and b[4:] in textures), default=0.0)
    contrast_pairs = sorted({tuple(sorted((names.get(a, a), names.get(b, b))))
                             for (a, b), s in tables["texture_contrasts"].items()
                             if a[4:] in textures and b[4:] in textures})
    texture = min(1.0, 0.45 * min(1, len(textures) / 5) + 0.55 * contrast)

    # ---- cuisine coherence
    targets = {c if c.startswith("cui:") else f"cui:{c}" for c in (dish.get("cuisines") or [])}
    related = set()
    for c in targets:
        related |= set(tables["cuisine_related"].get(c, []))
    hits = []
    for i in ids:
        cs = set(ctx["attrs"][i].get("USED_IN_CUISINE", {}))
        hits.append(1.0 if cs & targets else 0.6 if cs & related else 0.0)
    tech_hits = [1.0 if set(tables["technique_cuisines"].get(t, [])) & (targets | related) else 0.4 for t in distinct]
    cuisine = (0.8 * (sum(hits) / max(1, len(hits))) + 0.2 * (sum(tech_hits) / max(1, len(tech_hits)))
               if targets else 0.7)
    # an intentional fusion of two traditions is fine; reward that a clear majority is coherent
    cuisine = min(1.0, cuisine + 0.1)

    # ---- practical feasibility
    max_ing = constraints.get("max_ingredients") or 10
    diff = max((tinfo[t]["difficulty"] for t in distinct), default=2)
    mins = estimate_minutes(dish, tables)
    time_limit = constraints.get("max_minutes")
    feas = 1.0
    feas -= max(0, len(ids) - max_ing) * 0.12
    feas -= max(0, diff - (constraints.get("difficulty_level") or 3)) * 0.15
    if not time_limit and mins > 120:
        feas -= min(0.3, (mins - 120) / 600)
    if time_limit and mins > time_limit:
        feas -= min(0.5, (mins - time_limit) / max(1, time_limit))
    if not equip_ok:
        feas -= 0.4
    feasibility = max(0.0, min(1.0, feas))

    subs = {"flavor_coherence": flavor, "graph_strength": graph_strength, "technique_compat": technique,
            "texture_balance": texture, "cuisine_coherence": cuisine, "feasibility": feasibility}
    total = sum(subs[k] * w[k] for k in w)
    top_balance = []
    for (f, g), (rtype, s) in tables["flavor_rules"].items():
        if f < g and rtype != "CONFLICTS_WITH" and vec.get(f[4:], 0) > 0.12 and vec.get(g[4:], 0) > 0.12:
            top_balance.append({"a": names.get(f, f), "b": names.get(g, g), "type": rtype, "strength": s,
                                "weight": round(min(vec[f[4:]], vec[g[4:]]), 3)})
    top_balance.sort(key=lambda x: -x["strength"] * x["weight"])
    return {
        "compatibility": round(total, 4),
        "subscores": {k: round(v, 4) for k, v in subs.items()},
        "weights": w,
        "flavor_vector": {k: round(v, 3) for k, v in sorted(vec.items(), key=lambda x: -x[1])},
        "flavor_rules_hit": top_balance[:6],
        "flavor_conflicts": conflicts,
        "ingredient_conflicts": ing_conflicts,
        "textures": sorted(textures),
        "texture_contrasts": [list(p) for p in contrast_pairs[:5]],
        "pairs": pairs,
        "equipment_ok": equip_ok,
        "difficulty": diff,
        "minutes": mins,
        "label": "FoodForge heuristic score (not scientifically validated)",
    }


# every kitchen has a fridge, and fermented ingredients (miso, kimchi...) are assumed store-bought
ALWAYS_AVAILABLE = {"equ:refrigerator"}
NO_EQUIPMENT_NEEDED = {"tec:raw", "tec:fermentation", "raw", "fermentation"}


def equipment_ok(tech: dict, equipment: list[str] | None) -> bool:
    """True if the user's equipment (any-of) covers this technique. Empty selection = everything."""
    if not equipment or not tech.get("equipment") or tech.get("id") in NO_EQUIPMENT_NEEDED:
        return True
    have = {e if e.startswith("equ:") else f"equ:{e}" for e in equipment} | ALWAYS_AVAILABLE
    return bool(have & set(tech["equipment"]))


_equipment_ok = equipment_ok


# delicate ingredients cook in a fraction of a technique's typical time (a fried egg is not a 15-min job)
QUICK_COOKING = {"ing:egg", "ing:spinach", "ing:shrimp", "ing:white_fish", "ing:salmon", "ing:tofu", "ing:paneer",
                 "ing:peas", "ing:bell_pepper", "ing:zucchini", "ing:mushroom", "ing:shiitake", "ing:scallop",
                 "ing:prawn", "ing:squid", "ing:watercress", "ing:kale", "ing:rice_noodles", "ing:asparagus",
                 "ing:broccoli", "ing:crab", "ing:clam", "ing:mussel"}
QUICK_TECHNIQUES = {"frying", "searing", "stir_frying", "poaching", "steaming", "simmering", "grilling", "deep_frying"}


def technique_minutes(ingredient: str, tech: str, tinfo: dict) -> float:
    m = tinfo[tech]["minutes"]
    if ingredient in QUICK_COOKING and tech in QUICK_TECHNIQUES:
        return max(3, m * 0.4)
    return m


def estimate_minutes(dish: dict, tables: dict) -> int:
    """Steps run in parallel, as a cook would: prep the slowest element first (3 min), run the longest
    technique, and do the remaining prep (3 min per main element, 1 min per garnish or seasoning) while it
    cooks. Prep only adds time when it outlasts ~60% of the cooking time. Each extra technique that takes
    real time adds 2 min of juggling.

    Fermentation is assumed to use store-bought fermented products, so it adds no time.
    """
    tinfo = tables["techniques"]
    mins = {i: technique_minutes(i, t, tinfo) for i, t in dish["techniques"].items() if t != "fermentation"}
    longest = max(mins.values(), default=10)
    comps = dish.get("components") or {}
    prep = sum(3 if comps.get(i, "protein") in ("protein", "vegetable", "base", "dessert", "sauce") else 1
               for i in dish["ingredients"])
    slow_extra = max(0, len({dish["techniques"][i] for i, m in mins.items() if m > 10}) - 1)
    return int(round(longest + 3 + max(0.0, prep - 3 - 0.6 * longest) + 2 * slow_extra))


def difficulty_label(level: int) -> str:
    return {1: "Easy", 2: "Easy", 3: "Intermediate", 4: "Advanced", 5: "Expert"}.get(level, "Intermediate")
