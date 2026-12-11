"""The FoodForge invention pipeline.

 1. parse requirements          (free text + structured form)
 2. resolve ontology entities   (Relate)
 3. retrieve neighborhoods      (Relate: 12 multi-hop discovery patterns)
 4. explore indirect relations  (flavor balance, compounds, umami synergy, texture contrast, bridges)
 5. filter by constraints       (diet, allergens, avoid list, conflicts)
 6. compose candidate dishes    (role/component filling, weighted by graph support x creativity)
 7. score                       (compatibility sub-scores + novelty)
 8. reject implausible dishes   (validation gates, with reasons)
 9. write recipes               (LLM gets only graph context; template fallback)
10. explain                     (concrete Relate paths per ingredient pair; drawn in the UI)
"""
from __future__ import annotations

import math
import random
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from . import recipe_generator as rg
from .compatibility_engine import equipment_ok, technique_minutes, difficulty_label, estimate_minutes, load_weights, pair_connection, score_dish
from .graph_retrieval import GraphRetriever, Path
from .graph_service import GraphService, edge_out
from .ingredient_service import IngredientService
from .novelty_engine import CREATIVITY_TARGET, score_novelty
from .ontology import CREATIVITY_LEVELS
from .validation import ingredient_allowed, validate_dish

DIFFICULTY = {"easy": 2, "intermediate": 3, "advanced": 4}
MAX_ING = {"easy": 6, "intermediate": 8, "advanced": 10}
SAVORY_ORDER = ["protein", "vegetable", "base", "sauce", "acid", "aromatic", "crunch", "fat", "garnish"]
DESSERT_ORDER = ["dessert", "base", "acid", "crunch", "fat", "garnish", "aromatic"]
CRUNCH_TECH = {"toasting", "frying", "deep_frying", "puffing", "dehydration", "candying", "baking"}
QUICK_TECH = {"raw", "toasting", "tempering", "pickling", "frying", "charring", "blending", "reduction",
              "caramelizing", "deep_frying", "puffing", "whipping", "emulsification", "searing", "grilling",
              "simmering", "stir_frying", "candying", "marinating", "steaming", "poaching"}
# what most kitchens already have: never counted as "extra" in fridge mode, left off shopping lists
STAPLES = {"ing:flaky_salt", "ing:black_pepper", "ing:olive_oil", "ing:garlic", "ing:onion", "ing:jaggery",
           "ing:cumin", "ing:turmeric", "ing:chili"}
HARD_REASONS = ("allergen", "is not ", "avoid list", "equipment", "missing required", "conflicting",
                "base (", "drifts away", "unverified")
RAW_UNSAFE = {"meat", "poultry", "egg", "legume", "grain"}
GENERAL_COOKING = ["frying", "simmering", "steaming", "roasting", "baking", "grilling", "poaching", "sous_vide"]
DESSERT_SAFE = {"fruit", "dairy", "nut", "chocolate", "sweetener", "plant_milk", "seed", "egg", "flower", "oil"}
MAIN_COMPONENTS = {"protein", "vegetable", "base", "dessert"}
LAMBDA = {1: 0.08, 2: 0.3, 3: 0.5, 4: 0.7}  # creativity -> weight on unfamiliar candidates


class InventionEngine:
    def __init__(self, gs: GraphService):
        self.gs = gs
        self.r = GraphRetriever(gs)
        self.ingredients = IngredientService(gs, self.r)
        self.cache = DishCache()
        from .grounding import Grounding
        self.grounding = Grounding(self)  # generated dishes, by id (saved ones live in Relate as Creation nodes)

    # ================================================================== public
    def generate(self, req: dict, count: int = 3, prefer: list[str] | None = None,
                 force_cuisine: bool = False) -> dict:
        t0 = time.perf_counter()
        trace = []
        qlog_start = len(self.gs.query_log)

        def step(name, **info):
            trace.append({"step": name, "ms": round((time.perf_counter() - t0) * 1000, 1), **info})

        # 1. parse (and, if asked, merge the household taste graph: allergies, diets, dislikes, likes)
        if req.get("use_profile"):
            req, liked = self.grounding.apply_profile(req)
            prefer = list(dict.fromkeys(list(prefer or []) + liked)) or None
        req = self._normalise(req)
        step("parse", parsed={k: req[k] for k in ("must_use", "have", "avoid", "diets", "cuisines", "creativity",
                                                   "meal_type", "difficulty", "max_minutes")})
        # 2. resolve
        anchors = list(dict.fromkeys(req["must_use"] + req["have"]))
        resolved = self.gs.get_nodes(anchors)
        missing = [a for a in anchors if a not in resolved]
        anchors = [a for a in anchors if a in resolved]
        started_from = []
        if not anchors and not missing and (req["cuisines"] or req["diets"] or req["meal_type"]):
            # "vegan Japanese dinner" with no ingredients: start from that tradition's own staples
            anchors = started_from = self._starter_anchors(req)
            resolved = self.gs.get_nodes(anchors)
            req["must_use"] = list(anchors)
        if not anchors:
            raise ValueError("No recognised ingredients. Add at least one ingredient from the graph.")
        blocked = []
        for a in list(anchors):
            ok, why = ingredient_allowed(resolved[a], req)
            if not ok:
                blocked.append({"id": a, "reason": why})
                anchors.remove(a)
        swapped = []
        if blocked:
            # don't just drop what breaks the constraints: swap it for something that does the same job
            safe = self.grounding.adapt([b["id"] for b in blocked], req["diets"], req["allergens"], req["avoid"])
            for sw in safe["swaps"]:
                new_id = sw["with"]["id"]
                if new_id not in anchors:
                    anchors.append(new_id)
                    resolved.update(self.gs.get_nodes([new_id]))
                    old = sw["replace"]["id"]
                    (req["must_use"] if old in req["must_use"] else req["have"]).append(new_id)
                    swapped.append(sw)
            blocked = [b for b in blocked if b["id"] not in {sw["replace"]["id"] for sw in swapped}]
        req["must_use"] = [m for m in req["must_use"] if m in anchors]
        req["have"] = [h for h in req["have"] if h in anchors]
        step("resolve", anchors=anchors, unknown=missing, blocked_by_constraints=blocked)
        if not anchors:
            raise ValueError("All supplied ingredients violate your constraints: " +
                             "; ".join(b["reason"] for b in blocked))

        # 3-4. retrieve + explore
        disc = self.r.discover(anchors, exclude=set(req["avoid"]))
        step("retrieve", patterns=disc.pattern_counts, candidates=len(disc.support),
             paths=sum(len(v) for v in disc.paths_by_candidate.values()))

        # 5. constraint filtering
        cand_ids = sorted(disc.support, key=lambda c: -disc.support[c])[:90]
        ctx = self.r.context(anchors + cand_ids + list(prefer or []))
        tables = self.r.ontology_tables()
        allowed, rejected_ing = [], []
        for c in cand_ids + list(prefer or []):
            p = ctx["ingredients"].get(c)
            if not p:
                continue
            if p.get("invent_ok") is False and c not in (prefer or []):
                continue  # dataset-only entries (spirits, rare items) stay in the graph, not on the plate
            ok, why = ingredient_allowed(p, req)
            if ok:
                allowed.append(c)
            else:
                rejected_ing.append(why)
        allowed = list(dict.fromkeys(allowed))
        step("filter", kept=len(allowed), rejected=len(rejected_ing), examples=rejected_ing[:5])

        # 6. compose
        pool = self._rank_pool(allowed, anchors, disc, ctx, tables, req, prefer)
        combos = self._compose(pool, anchors, ctx, tables, req, prefer, attempts=48)
        step("compose", pool=len(pool), candidates=len(combos))

        # 7-8. score + validate
        weights = load_weights()
        target = CREATIVITY_TARGET[req["creativity"]]
        scored, rejected = [], []
        for dish in combos:
            compat = score_dish(dish, ctx, tables, req, weights)
            nov = score_novelty(dish, compat, ctx, tables)
            reasons = validate_dish(dish, compat, ctx, req)
            if req["cuisines"]:
                drift = self._cuisine_drift(dish, ctx, tables, req)
                if drift:
                    reasons.append(drift)
            fit = 1 - min(1.0, abs(nov["novelty"] - target) * 2.2)
            rank = 0.62 * compat["compatibility"] + 0.38 * fit
            if req["fridge_mode"]:
                n_extra = len([i for i in dish["ingredients"] if i not in req["have"] + req["must_use"] and i not in STAPLES])
                if n_extra > req["max_extra"]:
                    reasons.append(f"needs {n_extra} ingredients you don't have (limit {req['max_extra']})")
                rank -= 0.05 * n_extra
            fb = self._feedback(dish["ingredients"], ctx)
            if fb["pairs"]:  # the graph remembers what people liked: rated pairs nudge the ranking
                rank += 0.15 * fb["score"]
            if req["have"]:  # dishes that use more of what the user has rank higher
                rank += 0.3 * len(set(dish["ingredients"]) & set(req["have"])) / len(req["have"])
            if req["cuisines"] and force_cuisine:
                rank += 0.35 * compat["subscores"]["cuisine_coherence"]
            if prefer:
                overlap = len(set(dish["ingredients"]) & set(prefer)) / max(1, len(set(prefer)))
                rank += 0.2 * overlap
            rec = {"dish": dish, "compat": compat, "novelty": nov, "rank": rank, "reasons": reasons, "feedback": fb}
            (rejected if reasons else scored).append(rec)
        scored.sort(key=lambda x: -x["rank"])
        step("score", scored=len(scored) + len(rejected), passed=len(scored), rejected=len(rejected),
             weights=weights, creativity_target=target)

        chosen = self._select_diverse(scored, count, ctx)
        warnings = ([f"You didn't name ingredients, so these start from {' and '.join(resolved[a]['name'] for a in started_from)}, "
                     f"staples of the cuisine you asked for."] if started_from else []) + \
            [f"Swapped {sw['replace']['name']} for {sw['with']['name']}, because {sw['because'][0].lower() + sw['because'][1:]}. "
             f"Why it fits: {sw['why'].split(': ', 1)[-1]}." for sw in swapped] + [f"Left out {resolved[b['id']]['name']}: {b['reason'].split(' ', 1)[1] if ' ' in b['reason'] else b['reason']}."
                    for b in blocked]
        if not chosen and req.get("max_minutes"):
            # nothing fits the clock: show the quickest otherwise-valid dishes and say so, rather than nothing
            near = [r for r in rejected if all("min limit" in x for x in r["reasons"])]
            near.sort(key=lambda r: (r["compat"]["minutes"], -r["rank"]))
            chosen = self._select_diverse(near, count, ctx)
            if chosen:
                warnings.append(f"Nothing in the graph fits {req['max_minutes']} min with these ingredients; "
                                f"these are the quickest we found ({chosen[0]['compat']['minutes']}+ min).")
        if not chosen:
            # nothing passed every check: show the closest dish that breaks only soft rules (balance, plausibility,
            # time), and say exactly what is off. Never relax allergens, diets, the avoid list or equipment.
            near = [r for r in rejected if not any(h in x for x in r["reasons"] for h in HARD_REASONS)]
            near.sort(key=lambda r: (len(r["reasons"]), -r["rank"]))
            chosen = self._select_diverse(near, 1, ctx)
            if chosen:
                warnings.append("No dish passed every check. Closest match shown; it " +
                                "; ".join(chosen[0]["reasons"]) + ".")
        if req.get("unknown_constraints"):
            warnings.insert(0, f"Couldn't check the allergy {', '.join(req['unknown_constraints'])}: FoodForge doesn't "
                               "know it. Check every ingredient yourself.")
        step("select", chosen=len(chosen), warnings=warnings)

        # 9-10. explain + write
        dishes = [self._materialise(rec, req, ctx, tables) for rec in chosen]
        with ThreadPoolExecutor(max_workers=3) as ex:
            recipes = list(ex.map(rg.write_recipe, dishes))
        if req["have"]:
            for d in dishes:  # "don't want to buy it? you have something similar" (vector + graph)
                own = [i for i in req["have"] + req["must_use"] if i not in {x["id"] for x in d["ingredients"]}]
                for item in d.get("shopping_list", []):
                    sims = self.r.similar(item["id"], 1, req["diets"], req["allergens"], among=own) if own else []
                    if sims and sims[0]["similarity"] >= 0.6:
                        item["swap_from_your_kitchen"] = {k: sims[0][k] for k in ("id", "name", "similarity", "shared_traits")}
        seen_names = set()
        for d, recipe in zip(dishes, recipes):
            self._merge_recipe(d, recipe)
            if d["name"].lower() in seen_names:  # two dishes can share a template name: tell them apart
                extra = next((i["name"].split(" (")[0] for i in d["ingredients"]
                              if i["name"].split(" (")[0].lower() not in d["name"].lower()), None)
                if extra:
                    d["name"] = f"{d['name']} with {extra}"
                    d["graph"]["nodes"][0]["name"] = d["name"]
            seen_names.add(d["name"].lower())
            self.cache[d["id"]] = d
        step("write", generator=rg.provider_label())

        queries = self.gs.query_log[qlog_start:]
        return {
            "request": req,
            "unrecognised": req.get("unrecognised", []),
            "warnings": warnings,
            "dishes": dishes,
            "rejected": [{"ingredients": [tables["names"].get(i, i) for i in r["dish"]["ingredients"]],
                          "compatibility": r["compat"]["compatibility"], "novelty": r["novelty"]["novelty"],
                          "reasons": r["reasons"]} for r in sorted(rejected, key=lambda x: -x["rank"])[:6]],
            "trace": trace,
            "graph_queries": {"count": len(queries), "total_ms": round(sum(q["ms"] for q in queries), 1),
                              "queries": queries[:40]},
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    @staticmethod
    def _feedback(ids, ctx) -> dict:
        """Mean user feedback over the dish's ingredient pairs, from RATED_TOGETHER edges in the context."""
        vals, liked, disliked = [], [], []
        for a, b in combinations(sorted(ids), 2):
            for e in ctx["pairs"].get((a, b), []):
                if e["type"] == "RATED_TOGETHER" and e.get("count"):
                    v = math.tanh(e["score"] / 2)
                    vals.append(v)
                    (liked if v > 0 else disliked).append([a, b, e["score"]])
        return {"score": round(sum(vals) / len(vals), 3) if vals else 0.0, "pairs": len(vals),
                "liked": liked[:5], "disliked": disliked[:5]}

    def rate(self, dish: dict, rating: int, household: str | None = None) -> dict:
        """Write a thumbs up/down back into the graph: one RATED_TOGETHER edge per ingredient pair,
        accumulating a score that future inventions read when ranking."""
        rating = 1 if rating > 0 else -1
        ids = sorted(i["id"] for i in dish["ingredients"])
        pairs = [{"a": a, "b": b} for a, b in combinations(ids, 2)]
        rows = self.gs.query(
            "UNWIND $pairs AS p MATCH (a:Ingredient {id: p.a}) MATCH (b:Ingredient {id: p.b}) "
            "MERGE (a)-[r:RATED_TOGETHER]->(b) "
            "ON CREATE SET r.score = 0, r.count = 0, r.evidence = 'user', r.source = 'FoodForge ratings', "
            "r.confidence = 0.5, r.provenance = 'user:rating', r.notes = 'thumbs up/down on generated dishes' "
            "SET r.score = r.score + $rating, r.count = r.count + 1, "
            "r.strength = 0.5 + 0.5 * tanh(toFloat(r.score + $rating) / 3.0) "
            "RETURN count(r) AS edges", {"pairs": pairs, "rating": rating}, tag="feedback:rate")
        if dish.get("id"):
            self.gs.query("MATCH (c:Creation {id: $id}) SET c.rating = coalesce(c.rating, 0) + $rating",
                          {"id": f"creation:{dish['id']}", "rating": rating}, tag="feedback:creation")
        self.grounding.learn_from_rating(ids, rating, household)
        dish["rating"] = dish.get("rating", 0) + rating
        self.cache[dish["id"]] = dish
        return {"rating": rating, "pairs_updated": rows[0]["edges"] if rows else 0, "dish_rating": dish["rating"]}

    @staticmethod
    def _signature(rec, ctx) -> tuple:
        """What makes two dishes feel the same: their base (rice, noodles...) and their main technique."""
        d = rec["dish"]
        base = next((i for i in d["ingredients"] if d["components"].get(i) == "base"), None)
        main = next((i for c in ("protein", "vegetable", "dessert") for i in d["ingredients"]
                     if d["components"].get(i) == c), None)
        return base, d["techniques"].get(main) if main else None

    def _select_diverse(self, scored, count, ctx) -> list:
        """Pick the best dishes that differ: low ingredient overlap, and a different base or main
        technique from every dish already picked. Relax the second rule only if that leaves too few."""
        def jaccard(a, b):
            a, b = set(a["dish"]["ingredients"]), set(b["dish"]["ingredients"])
            return len(a & b) / len(a | b)

        def differs(a, b, need):  # need = how many of (base, main technique) must differ
            sa, sb = self._signature(a, ctx), self._signature(b, ctx)
            return sum(x != y or x is None for x, y in zip(sa, sb)) >= need

        chosen = []
        for need, max_overlap in ((2, 0.5), (1, 0.55), (0, 0.6)):
            for rec in scored:
                if len(chosen) == count:
                    break
                if rec in chosen or any(jaccard(rec, c) >= max_overlap or not differs(rec, c, need) for c in chosen):
                    continue
                chosen.append(rec)
        return chosen

    # ================================================================== remix
    REMIXES = {
        "more_experimental": "More experimental", "more_traditional": "More traditional",
        "more_indian": "More Indian", "more_japanese": "More Japanese", "more_mexican": "More Mexican",
        "more_mediterranean": "More Mediterranean", "more_spicy": "More spicy", "more_acidic": "More acidic",
        "more_crunchy": "More crunchy", "more_creamy": "More creamy", "vegan": "Vegan",
        "higher_protein": "Higher protein", "fewer_ingredients": "Fewer ingredients", "faster": "Faster to cook",
        "simpler": "Make it simpler", "change_cuisine": "Change cuisine",
    }

    def remix(self, dish: dict, modifier: str, cuisine: str | None = None) -> dict:
        req = {k: (list(v) if isinstance(v, list) else v) for k, v in dish["request"].items()}
        current = [i["id"] for i in dish["ingredients"]]
        req["text"] = ""  # already parsed into structured fields; don't let it re-add old cuisines
        user_own = [i["id"] for i in dish["ingredients"] if i["anchor"]]
        req["must_use"] = list(user_own)  # a remix keeps the user's own ingredients
        req["have"] = [i for i in current if i not in user_own]
        prefer = list(current)
        force_cuisine = False
        note = self.REMIXES.get(modifier, modifier)
        if modifier == "more_experimental":
            req["creativity"] = min(4, req["creativity"] + 1)
        elif modifier == "more_traditional":
            req["creativity"] = max(1, req["creativity"] - 1)
        elif (modifier.startswith("more_") and modifier[5:] in ("indian", "japanese", "mexican", "mediterranean")) \
                or (modifier == "change_cuisine" and cuisine):
            target = modifier[5:] if modifier.startswith("more_") else cuisine.replace("cui:", "")
            req["cuisines"] = [target]
            req["cuisine_strict"] = True
            force_cuisine = True
            # keep the user's own ingredients, let the graph re-choose everything else for the new tradition
            req["have"] = []
            prefer = list(user_own)
            note = f"More {self.gs.get_nodes([f'cui:{target}']).get(f'cui:{target}', {}).get('name', target)}"
        elif modifier == "more_spicy":
            req["required_flavors"] = ["spicy"]
        elif modifier == "more_acidic":
            req["required_flavors"] = ["sour"]
        elif modifier == "more_crunchy":
            req["required_textures"] = ["crunchy", "crispy"]
        elif modifier == "more_creamy":
            req["required_textures"] = ["creamy", "silky"]
        elif modifier == "vegan":
            req["diets"] = sorted(set(req["diets"]) | {"vegan", "vegetarian"})
            swaps = self.vegan_swaps(current)
            req["have"] = [swaps.get(i, i) for i in req["have"]]
            req["must_use"] = [swaps.get(i, i) for i in req["must_use"]]
            prefer = [swaps.get(i, i) for i in prefer]
            note += " (swaps via REPLACES: " + ", ".join(f"{a[4:]}→{b[4:]}" for a, b in swaps.items()) + ")" if swaps else ""
        elif modifier == "higher_protein":
            req["required_components"] = ["protein"]
            req["protein_bonus"] = True
        elif modifier in ("fewer_ingredients", "simpler"):
            req["max_ingredients"] = max(4, len(current) - 2)
            if modifier == "simpler":
                req["difficulty"] = "easy"
                req["creativity"] = max(1, req["creativity"] - 1)
        elif modifier == "faster":
            req["max_minutes"] = min(req.get("max_minutes") or 999, 30)
            req["difficulty"] = "easy"
        res = self.generate(req, count=3, prefer=prefer, force_cuisine=force_cuisine)
        if not res["dishes"]:
            raise ValueError("No plausible remix found under these constraints")
        new = res["dishes"][0]
        new["parent_id"] = dish["id"]
        new["remix"] = {"modifier": modifier, "label": note}
        return {"original_id": dish["id"], "dish": new, "alternatives": res["dishes"][1:],
                "diff": self.diff(dish, new), "trace": res["trace"], "graph_queries": res["graph_queries"]}

    def vegan_swaps(self, ids: list[str]) -> dict[str, str]:
        rows = self.gs.query(
            "MATCH (s:Ingredient)-[r:REPLACES]->(t:Ingredient) WHERE t.id IN $ids AND 'vegan' IN s.diets "
            "RETURN t.id AS t, s.id AS s, r.strength AS w ORDER BY w DESC", {"ids": ids}, tag="remix:vegan_replaces")
        props = self.gs.get_nodes(ids)
        swaps = {}
        for r in rows:
            if r["t"] not in swaps and "vegan" not in props.get(r["t"], {}).get("diets", []):
                swaps[r["t"]] = r["s"]
        # no documented swap: fall back to hybrid retrieval (nearest vegan profile in the vector index)
        for t in ids:
            if t not in swaps and t in props and "vegan" not in props[t].get("diets", []):
                sims = self.r.similar(t, 1, ["vegan"])
                if sims and sims[0]["similarity"] >= 0.55 and sims[0]["id"] not in ids:
                    swaps[t] = sims[0]["id"]
        return swaps

    @staticmethod
    def diff(old: dict, new: dict) -> dict:
        key = lambda e: (e["source"], e["type"], e["target"])
        oe = {key(e): e for p in old["paths"] for e in p["edges"]}
        ne = {key(e): e for p in new["paths"] for e in p["edges"]}
        oi, ni = {i["id"] for i in old["ingredients"]}, {i["id"] for i in new["ingredients"]}
        names = {i["id"]: i["name"] for i in old["ingredients"] + new["ingredients"]}
        return {
            "ingredients_added": [names[i] for i in ni - oi], "ingredients_removed": [names[i] for i in oi - ni],
            "ingredients_kept": [names[i] for i in oi & ni],
            "edges_added": [ne[k] for k in ne.keys() - oe.keys()],
            "edges_removed": [oe[k] for k in oe.keys() - ne.keys()],
            "edges_kept": [ne[k] for k in ne.keys() & oe.keys()],
            "score_delta": {k: round(new["scores"][k] - old["scores"][k], 3) for k in new["scores"]},
        }

    # ================================================================== compatibility analysis
    def analyze(self, ids: list[str], cuisines: list[str] | None = None) -> dict:
        ids = list(dict.fromkeys(ids))
        ctx = self.r.context(ids)
        tables = self.r.ontology_tables()
        comps = {}
        for i in ids:
            roles = ctx["ingredients"][i].get("components", ["vegetable"])
            comps[i] = roles[0] if roles else "vegetable"
        techs = {i: (ctx["ingredients"][i].get("techniques") or ["raw"])[0] for i in ids}
        dish = {"ingredients": ids, "anchors": ids, "components": comps, "techniques": techs,
                "cuisines": cuisines or []}
        compat = score_dish(dish, ctx, tables, {"equipment": None})
        nov = score_novelty(dish, compat, ctx, tables)
        paths = self.r.connect_pairs(list(combinations(ids, 2)), per_pair=3)
        return {"ingredients": [{"id": i, "name": tables["names"].get(i, i)} for i in ids],
                "compatibility": compat, "novelty": nov,
                "pair_paths": [{"a": a, "b": b, "paths": [p.to_dict() for p in ps]} for (a, b), ps in paths.items()]}

    # ================================================================== internals
    def _normalise(self, req: dict) -> dict:
        r = dict(req)
        parsed = self.ingredients.parse_text(r.get("text") or "") if r.get("text") else {}
        fix = lambda xs, p: [x if x.startswith(p) else f"{p}{x}" for x in (xs or [])]
        r["must_use"] = fix(r.get("must_use") or r.get("want") or [], "ing:")
        r["have"] = fix((r.get("have") or []) + parsed.get("ingredients", []), "ing:")
        r["have"] = [h for h in dict.fromkeys(r["have"]) if h not in r["must_use"]]
        r["avoid"] = fix((r.get("avoid") or []) + parsed.get("avoid", []), "ing:")
        r["diets"] = sorted(set((r.get("diets") or []) + parsed.get("diets", [])))
        if "vegan" in r["diets"]:
            r["diets"] = sorted(set(r["diets"]) | {"vegetarian"})
        from .allergens import normalize_allergens, normalize_diets
        r["allergens"], bad_a = normalize_allergens((r.get("allergens") or []) + parsed.get("allergens", []))
        r["diets"] = sorted({(normalize_diets([d])[0] or [d])[0] for d in r["diets"]})
        r["unknown_constraints"] = bad_a
        r["unrecognised"] = parsed.get("unrecognised", [])
        r["fridge_mode"] = bool(r.get("fridge_mode") or parsed.get("fridge_mode"))
        r["max_extra"] = max(0, min(int(r.get("max_extra") if r.get("max_extra") is not None else 2), 6))
        r["cuisines"] = [c.replace("cui:", "") for c in (r.get("cuisines") or []) + parsed.get("cuisines", [])]
        r["cuisines"] = list(dict.fromkeys(r["cuisines"]))
        r["creativity"] = int(r.get("creativity") or parsed.get("creativity") or 2)
        r["creativity"] = max(1, min(4, r["creativity"]))
        r["meal_type"] = r.get("meal_type") or parsed.get("meal_type") or "dinner"
        r["difficulty"] = r.get("difficulty") or parsed.get("difficulty") or "intermediate"
        r["difficulty_level"] = DIFFICULTY.get(r["difficulty"], 3)
        r["max_minutes"] = r.get("max_minutes") or parsed.get("max_minutes")
        r["max_ingredients"] = r.get("max_ingredients") or MAX_ING.get(r["difficulty"], 8)
        if r["max_minutes"]:
            r["max_minutes"] = max(10, int(r["max_minutes"]))
            # estimate_minutes = longest technique + 3 min prep per ingredient: leave room for a quick technique
            r["max_ingredients"] = max(4, min(r["max_ingredients"], r["max_minutes"] // 3))
        r["restaurant_quality"] = bool(r.get("restaurant_quality") or parsed.get("restaurant_quality"))
        r["equipment"] = fix(r.get("equipment") or [], "equ:") or None
        r["flavors"] = [f.replace("fla:", "") for f in r.get("flavors") or []]
        r["textures"] = [t.replace("tex:", "") for t in r.get("textures") or []]
        r["seed"] = int(r.get("seed") or random.randint(1, 10 ** 6))
        r["text"] = r.get("text") or ""
        return r

    def _rank_pool(self, allowed, anchors, disc, ctx, tables, req, prefer):
        lam = LAMBDA[req["creativity"]]
        max_sup = max((disc.support.get(c, 0) for c in allowed), default=1) or 1
        pool = {}
        for c in allowed:
            if c in anchors:
                continue
            sup = disc.support.get(c, 0) / max_sup
            fam = 0.0
            for a in anchors:
                fam = max(fam, pair_connection(a, c, ctx, tables)["familiarity"])
            score = (1 - lam) * sup + lam * (1 - fam) * min(1.0, sup * 2.5)
            attrs = ctx["attrs"][c]
            if req["cuisines"]:
                hit = any(f"cui:{x}" in attrs.get("USED_IN_CUISINE", {}) for x in req["cuisines"])
                if req.get("cuisine_strict"):  # cuisine remix: the target tradition must dominate
                    if not hit and req["creativity"] < 4:
                        continue
                    score *= 1.9 if hit else 0.45
                elif not hit and req["creativity"] <= 2:
                    continue  # familiar / creative: stay inside the requested tradition(s)
                elif not hit and req["creativity"] == 3:
                    score *= 0.35
                else:  # avant-garde: off-cuisine twists allowed, but the requested tradition leads
                    score *= (1.25 - 0.08 * req["creativity"]) if hit else 0.5
            for f in req["flavors"] + req.get("required_flavors", []):
                fl = {**attrs.get("HAS_FLAVOR", {}), **attrs.get("HAS_AROMA", {})}
                if fl.get(f"fla:{f}", {}).get("strength", 0) >= 0.5:
                    score *= 1.2
            for t in req["textures"] + req.get("required_textures", []):
                if f"tex:{t}" in attrs.get("HAS_TEXTURE", {}):
                    score *= 1.15
            if req.get("protein_bonus") and "protein" in ctx["ingredients"][c].get("components", []):
                score *= 1.4
            if prefer and c in prefer:
                score *= 1.5
            pool[c] = score
        top = dict(sorted(pool.items(), key=lambda x: -x[1])[:45])
        if req.get("fridge_mode"):
            top.update({c: pool[c] for c in STAPLES if c in pool})
        return top

    def _dessert_ok(self, ctx, c) -> bool:
        cat = ctx["ingredients"][c].get("category")
        if cat in DESSERT_SAFE:
            return True
        if cat in ("spice", "herb"):
            return self._flavor(ctx, c, "pungent") < 0.5 and self._flavor(ctx, c, "spicy") < 0.6
        return self._flavor(ctx, c, "sweet") >= 0.45 and cat not in ("meat", "poultry", "seafood", "allium")

    def _compose(self, pool, anchors, ctx, tables, req, prefer, attempts=48) -> list[dict]:
        rng = random.Random(req["seed"])
        order = DESSERT_ORDER if req["meal_type"] == "dessert" else SAVORY_ORDER
        temp = 0.12 + 0.06 * req["creativity"]
        max_ing = req["max_ingredients"]
        seen, out = set(), []
        must = req["must_use"]
        have = [h for h in req["have"] if h in anchors]
        conn_cache = {}

        def conn(a, b):
            k = tuple(sorted((a, b)))
            if k not in conn_cache:
                conn_cache[k] = pair_connection(a, b, ctx, tables)["strength"]
            return conn_cache[k]

        for _ in range(attempts):
            if len(have) <= 2:
                picked = list(have)
            else:
                # the user's ingredients come first: use all of them when they fit, else most of them
                hi = max(2, min(len(have), max_ing - 1))
                lo = min(hi, max(2, -(-len(have) * 3 // 4)))
                k = hi if rng.random() < 0.6 else rng.randint(lo, hi)
                picked = rng.sample(have, k)
            chosen = list(dict.fromkeys(must + picked))
            comps = {}
            for i in chosen:
                comps[i] = self._pick_component(ctx["ingredients"][i], comps, order)
            needed = [c for c in order if c not in comps.values()]
            req_comps = req.get("required_components", [])
            needed = [c for c in req_comps if c in needed] + [c for c in needed if c not in req_comps]
            extras = 0
            for comp in needed:
                if len(chosen) >= max_ing:
                    break
                if req["fridge_mode"] and extras >= req["max_extra"]:
                    # out of shopping budget: only staples may still fill a component
                    opts = [c for c in pool if c in STAPLES and c not in chosen
                            and comp in ctx["ingredients"][c].get("components", [])]
                    if opts:
                        chosen.append(opts[0])
                        comps[opts[0]] = comp
                    continue
                if comp == "fat" and any(self._flavor(ctx, i, "fatty") >= 0.6 for i in chosen):
                    continue  # already rich enough
                if comp == "garnish" and rng.random() < 0.35:
                    continue
                opts = [c for c in pool if c not in chosen and comp in ctx["ingredients"][c].get("components", [])]
                if req["meal_type"] == "dessert":
                    # graph-chosen dessert components must read as sweet-compatible (anchors are the user's call)
                    opts = [c for c in opts if self._dessert_ok(ctx, c)]
                if not opts:
                    continue
                weights = []
                for c in opts:
                    link = sum(conn(c, x) for x in chosen) / max(1, len(chosen))
                    w = pool[c] * (0.35 + link)
                    if any(ctx["ingredients"][c].get("category") == ctx["ingredients"][x].get("category")
                           and ctx["ingredients"][c].get("category") in ("grain", "dairy", "nut") for x in chosen):
                        w *= 0.3  # avoid two rices, two cheeses...
                    weights.append(w)
                c = self._softmax_pick(opts, weights, temp, rng)
                chosen.append(c)
                comps[c] = comp
                extras += c not in STAPLES
            # required flavors / textures (remix)
            for f in req.get("required_flavors", []):
                if not any(self._flavor(ctx, i, f) >= 0.55 for i in chosen):
                    opts = [c for c in pool if c not in chosen and self._flavor(ctx, c, f) >= 0.55]
                    if opts:
                        c = self._softmax_pick(opts, [pool[o] * (0.3 + self._flavor(ctx, o, f)) for o in opts], temp, rng)
                        chosen.append(c)
                        comps[c] = self._pick_component(ctx["ingredients"][c], comps, order, prefer_new=False)
            for t in req.get("required_textures", [])[:1]:
                tex = req["required_textures"]
                if not any(any(f"tex:{x}" in ctx["attrs"][i].get("HAS_TEXTURE", {}) for x in tex) for i in chosen):
                    opts = [c for c in pool if c not in chosen
                            and any(f"tex:{x}" in ctx["attrs"][c].get("HAS_TEXTURE", {}) for x in tex)]
                    if opts:
                        c = self._softmax_pick(opts, [pool[o] for o in opts], temp, rng)
                        chosen.append(c)
                        comps[c] = "crunch" if "crunchy" in tex else self._pick_component(ctx["ingredients"][c], comps, order)
            # trim to max_ingredients keeping anchors that are required and best-connected others
            if len(chosen) > max_ing:
                keep = list(dict.fromkeys(must))
                rest = sorted([c for c in chosen if c not in keep],
                              key=lambda c: -(sum(conn(c, x) for x in chosen if x != c) + (0.5 if c in anchors else 0)))
                chosen = keep + rest[:max_ing - len(keep)]
                comps = {c: comps[c] for c in chosen}
            key = frozenset(chosen)
            if key in seen or len(chosen) < 3:
                continue
            seen.add(key)
            techs = {i: self._pick_technique(ctx, tables, i, comps[i], req, rng) for i in chosen}
            if req.get("max_minutes"):
                chosen, comps, techs = self._fit_time(chosen, comps, techs, req, ctx, tables, anchors)
            out.append({"ingredients": chosen, "anchors": [a for a in chosen if a in anchors],
                        "components": comps, "techniques": techs, "cuisines": req["cuisines"] or
                        self._infer_cuisines(chosen, ctx)})
        return out

    @staticmethod
    def _flavor(ctx, i, f) -> float:
        a = ctx["attrs"][i]
        return max(a.get("HAS_FLAVOR", {}).get(f"fla:{f}", {}).get("strength", 0),
                   a.get("HAS_AROMA", {}).get(f"fla:{f}", {}).get("strength", 0))

    @staticmethod
    def _softmax_pick(opts, weights, temp, rng):
        m = max(weights)
        ex = [math.exp((w - m) / max(temp * max(m, 1e-6), 1e-6)) for w in weights]
        return rng.choices(opts, weights=ex, k=1)[0]

    @staticmethod
    def _pick_component(props, current, order, prefer_new=True):
        comps = props.get("components") or ["vegetable"]
        taken = set(current.values())
        for c in order:
            if c in comps and (c not in taken or not prefer_new):
                return c
        return comps[0]

    def _pick_technique(self, ctx, tables, i, comp, req, rng) -> str:
        attrs = ctx["attrs"][i]
        opts = [t.split(":")[1] for t in list(attrs.get("COOKED_BY", {})) + list(attrs.get("TRANSFORMED_BY", {}))]
        opts = [t for t in opts if t in tables["techniques"]] or ["raw"]
        # only techniques the user's equipment allows; raw needs none
        opts = [t for t in opts if equipment_ok(tables["techniques"][t], req["equipment"])] or \
            self._fallback_techniques(ctx["ingredients"][i].get("category"), tables, req)
        if comp == "crunch":
            opts = [t for t in opts if t in CRUNCH_TECH | {"raw"}] or opts
        elif comp not in MAIN_COMPONENTS:
            # supporting components get quick techniques (dehydration allowed at avant-garde level)
            quick = QUICK_TECH | ({"dehydration", "gelling"} if req["creativity"] >= 4 else set())
            opts = [t for t in opts if t in quick] or ["raw"]
        if req.get("max_minutes"):
            budget = req["max_minutes"] - 4  # the longest technique plus ~3 min of first prep must fit
            fast = [t for t in opts if t == "fermentation" or technique_minutes(i, t, tables["techniques"]) <= budget]
            # nothing fits: fall back to the quickest options this ingredient has (raw always qualifies)
            opts = fast or sorted(opts, key=lambda t: technique_minutes(i, t, tables["techniques"]))[:1]
        lam = LAMBDA[req["creativity"]]
        weights = []
        for t in opts:
            info = tables["techniques"][t]
            ok_equip = not req["equipment"] or not info["equipment"] or (set(req["equipment"]) & set(info["equipment"]))
            if not ok_equip:
                weights.append(0.0)
                continue
            w = (1 - lam) * info["commonness"] + lam * (1 - info["commonness"]) + 0.05
            if req.get("max_minutes") and technique_minutes(i, t, tables["techniques"]) > req["max_minutes"] and t != "fermentation":
                w *= 0.1
            if t == "fermentation":
                w *= 0.6  # assume store-bought fermented products
            if info["difficulty"] > req["difficulty_level"] + 1:
                w *= 0.25
            if comp == "crunch" and t in CRUNCH_TECH:
                w *= 3
            if comp in ("garnish", "acid") and t == "raw":
                w *= 2.5
            weights.append(w)
        if sum(weights) <= 0:
            return opts[0]
        return rng.choices(opts, weights=weights, k=1)[0]

    def _starter_anchors(self, req) -> list[str]:
        """Two well-connected curated ingredients for the request: a main (protein or vegetable) and a
        flavor element, used in the requested cuisine and allowed by the diet and allergen filters."""
        rows = self.gs.query(
            "MATCH (i:Ingredient) WHERE coalesce(i.curated, true) "
            "AND (size($cuisines) = 0 OR any(c IN $cuisines WHERE c IN i.cuisines)) "
            "RETURN properties(i) AS p, COUNT { (i)-[:PAIRS_WITH|CO_OCCURS_WITH]-() } AS degree ORDER BY degree DESC",
            {"cuisines": req["cuisines"]}, tag="starter:anchors")
        ok = [r["p"] for r in rows if ingredient_allowed(r["p"], req)[0]]
        dessert = req["meal_type"] == "dessert"

        def first(pred, skip=None):
            return next((p for p in ok if p is not skip and pred(p)), None)

        comps = lambda p: set(p.get("components", []))
        if dessert:
            main = first(lambda p: "dessert" in comps(p))
            accent = first(lambda p: p.get("category") in ("fruit", "sweetener", "nut", "flower"), main)
        else:
            main = first(lambda p: "protein" in comps(p)) or first(lambda p: "vegetable" in comps(p))
            accent = first(lambda p: comps(p) & {"acid", "sauce", "aromatic"} and p.get("category") != "spice", main)
        return [p["id"] for p in (main, accent) if p]

    @staticmethod
    def _cuisine_drift(dish, ctx, tables, req) -> str:
        """A requested cuisine gates the dish at every creativity level: its base (rice, tortilla, noodles...)
        must belong to that tradition, and at least half of the defining ingredients must too. Staples and
        ingredients with no cuisine data count as neutral."""
        want = {f"cui:{c}" for c in req["cuisines"]}
        ok = set(want)
        for c in want:
            ok |= set(tables["cuisine_related"].get(c, []))
        names = ", ".join(tables["names"].get(c, c) for c in sorted(want))
        counted = hits = 0
        for i in dish["ingredients"]:
            cu = set(ctx["attrs"][i].get("USED_IN_CUISINE", {}))
            if i in STAPLES or not cu:
                continue
            in_c = bool(cu & ok)
            if dish["components"].get(i) == "base" and not in_c and i not in req["have"] + req["must_use"]:
                return f"its base ({tables['names'].get(i, i)}) is not from {names} cooking"
            counted += 1
            hits += in_c
        if counted and hits / counted < 0.5:
            return f"drifts away from {names}: only {hits} of {counted} ingredients belong to it"
        return ""

    @staticmethod
    def _fallback_techniques(category, tables, req) -> list[str]:
        """When none of an ingredient's usual techniques fit the user's equipment: raw where that is safe,
        otherwise any general cooking method their equipment allows."""
        if category not in RAW_UNSAFE:
            return ["raw"]
        general = [t for t in GENERAL_COOKING if t in tables["techniques"] and
                   equipment_ok(tables["techniques"][t], req["equipment"])]
        return general[:1] or ["raw"]

    def _fit_time(self, chosen, comps, techs, req, ctx, tables, anchors):
        """Make a composed dish fit the time limit: first swap the slowest technique for the quickest one
        that ingredient allows, then drop the least important non-user ingredient. Stops when it fits."""
        tinfo = tables["techniques"]
        chosen, comps, techs = list(chosen), dict(comps), dict(techs)

        def minutes():
            return estimate_minutes({"ingredients": chosen, "techniques": techs, "components": comps}, tables)

        for _ in range(12):
            if minutes() <= req["max_minutes"]:
                break
            slow = max(chosen, key=lambda i: technique_minutes(i, techs[i], tinfo) if techs[i] != "fermentation" else 0)
            attrs = ctx["attrs"][slow]
            opts = [t.split(":")[1] for t in list(attrs.get("COOKED_BY", {})) + list(attrs.get("TRANSFORMED_BY", {}))]
            opts = [t for t in opts if t in tinfo and equipment_ok(tinfo[t], req["equipment"])]
            opts += ["raw"] * (comps[slow] not in MAIN_COMPONENTS)
            quickest = min(opts, key=lambda t: technique_minutes(slow, t, tinfo), default=techs[slow])
            if technique_minutes(slow, quickest, tinfo) < technique_minutes(slow, techs[slow], tinfo):
                techs[slow] = quickest
                continue
            if slow not in anchors and len(chosen) > 3:
                # the slowest element can't be made quicker and isn't the user's: leave it out
                chosen.remove(slow)
                comps.pop(slow)
                techs.pop(slow)
                continue
            extras = [i for i in chosen if i not in anchors and comps[i] not in MAIN_COMPONENTS]
            if not extras or len(chosen) <= 3:
                break
            drop = extras[-1]
            chosen.remove(drop)
            comps.pop(drop)
            techs.pop(drop)
        return chosen, comps, techs

    @staticmethod
    def _infer_cuisines(ids, ctx) -> list[str]:
        from collections import Counter
        c = Counter()
        for i in ids:
            for x in ctx["attrs"][i].get("USED_IN_CUISINE", {}):
                c[x[4:]] += 1
        return [k for k, _ in c.most_common(2)]

    def _materialise(self, rec, req, ctx, tables) -> dict:
        dish, compat, nov = rec["dish"], rec["compat"], rec["novelty"]
        names = tables["names"]
        ids = dish["ingredients"]
        # explanation paths: each anchor pair + each non-anchor's strongest link to an anchor
        pairs = list(combinations(dish["anchors"], 2))
        for c in ids:
            if c not in dish["anchors"] and dish["anchors"]:
                best = max(dish["anchors"], key=lambda a: pair_connection(a, c, ctx, tables)["strength"])
                pairs.append((best, c))
        found = self.r.connect_pairs(pairs, per_pair=2)
        paths: list[Path] = []
        def respects_constraints(p: Path) -> bool:
            # don't justify a vegetarian dish through a chicken "bridge", etc.
            for n in p.nodes[1:-1]:
                if n["kind"] == "Ingredient":
                    props = ctx["ingredients"].get(n["id"]) or self.gs.get_nodes([n["id"]]).get(n["id"], {})
                    if props and not ingredient_allowed({**props, "id": n["id"]}, req)[0]:
                        return False
            return True

        for key in [tuple(sorted(p)) for p in pairs]:
            ok_paths = [p for p in found.get(key, []) if respects_constraints(p)]
            for p in ok_paths[:2 if set(key) <= set(dish["anchors"]) else 1]:
                if p not in paths:
                    paths.append(p)
        from .graph_retrieval import MECHANISTIC
        anchor_set = set(dish["anchors"])
        paths.sort(key=lambda p: (not set(p.endpoints) <= anchor_set, p.kind not in MECHANISTIC, -p.score))
        paths = paths[:12]
        for k, p in enumerate(paths, 1):
            p.id = f"P{k}"
        path_dicts = [p.to_dict() for p in paths]

        ing_out = []
        for i in ids:
            props = ctx["ingredients"][i]
            t = dish["techniques"][i]
            ing_out.append({"id": i, "name": props["name"], "category": props.get("category"),
                            "component": dish["components"][i], "technique": t,
                            "technique_name": names.get(f"tec:{t}", t), "anchor": i in dish["anchors"],
                            "quantity": rg.default_quantity(dish["components"][i], props.get("category", "")),
                            "allergens": props.get("allergens", []), "diets": props.get("diets", [])})
        diets = set.intersection(*[set(ctx["ingredients"][i].get("diets", [])) for i in ids]) if ids else set()
        allergens = sorted(set().union(*[set(ctx["ingredients"][i].get("allergens", [])) for i in ids]))
        subs = self.gs.query(
            "MATCH (s:Ingredient)-[r:REPLACES]->(t:Ingredient) WHERE t.id IN $ids "
            "RETURN t.id AS for_id, t.name AS for_name, s.id AS use_id, s.name AS use_name, r.notes AS notes, "
            "r.provenance AS prov", {"ids": ids}, tag="dish:substitutions")
        difficulty = compat["difficulty"]
        d = {
            "id": uuid.uuid4().hex[:10],
            "request": {k: v for k, v in req.items() if k != "difficulty_level"} | {"difficulty_level": req["difficulty_level"]},
            "creativity": req["creativity"], "creativity_name": CREATIVITY_LEVELS[req["creativity"]][0],
            "cuisines": dish["cuisines"], "cuisine_names": [names.get(f"cui:{c}", c) for c in dish["cuisines"]],
            "ingredients": ing_out,
            "scores": {"compatibility": compat["compatibility"], "novelty": nov["novelty"],
                       "flavor_coherence": compat["subscores"]["flavor_coherence"],
                       "graph_support": compat["subscores"]["graph_strength"]},
            "compatibility": compat, "novelty": nov,
            "difficulty": difficulty_label(difficulty), "difficulty_level": difficulty,
            "minutes": compat["minutes"],
            "feedback": rec.get("feedback"),
            "shopping_list": [{"id": i, "name": names.get(i, i)} for i in dish["ingredients"]
                              if i not in req["have"] and i not in req["must_use"] and i not in STAPLES],
            "staples": [names.get(i, i) for i in dish["ingredients"] if i in STAPLES
                        and i not in req["have"] and i not in req["must_use"]],
            "coverage": {"used": [i for i in req["have"] + req["must_use"] if i in dish["ingredients"]],
                         "missing": [names.get(i, i) for i in req["have"] if i not in dish["ingredients"]],
                         "of": len(req["have"] + req["must_use"])},
            "paths": path_dicts,
            "substitutions": [{"for": s["for_name"], "for_id": s["for_id"], "use": s["use_name"], "use_id": s["use_id"],
                               "notes": s["notes"], "diet": s["prov"].split(":")[-1] if s["prov"] else "-"}
                              for s in subs],
            "dietary": {"suitable_for": sorted(diets), "allergens": allergens},
            "rank": round(rec["rank"], 4),
            "created_at": time.time(),
        }
        d["graph"] = self._dish_graph(d, ctx, tables)
        return d

    def _dish_graph(self, d, ctx, tables) -> dict:
        names = tables["names"]
        nodes, edges = {}, []
        dish_node = f"creation:{d['id']}"
        nodes[dish_node] = {"id": dish_node, "name": "This dish", "kind": "Creation"}
        on_path = set()
        for p in d["paths"]:
            for n in p["nodes"]:
                nodes[n["id"]] = {**n}
                on_path.add(n["id"])
            for e in p["edges"]:
                edges.append({**e, "path_id": p["id"]})
        for i in d["ingredients"]:
            nodes.setdefault(i["id"], {"id": i["id"], "name": i["name"], "kind": "Ingredient"})
            nodes[i["id"]]["anchor"] = i["anchor"]
            nodes[i["id"]]["component"] = i["component"]
            cmp_id = f"cmp:{i['component']}"
            nodes[cmp_id] = {"id": cmp_id, "name": names.get(cmp_id, i["component"]), "kind": "Component"}
            edges.append({"source": dish_node, "target": cmp_id, "type": "HAS_COMPONENT", "evidence": "generated",
                          "strength": 1.0, "notes": "Component of this invention"})
            edges.append({"source": i["id"], "target": cmp_id, "type": "FILLS_COMPONENT", "evidence": "generated",
                          "strength": 1.0, "notes": f"{i['name']} plays the {i['component']} role"})
            tid = f"tec:{i['technique']}"
            nodes[tid] = {"id": tid, "name": names.get(tid, i["technique"]), "kind": "Technique"}
            rel = "TRANSFORMED_BY" if tid in ctx["attrs"][i["id"]].get("TRANSFORMED_BY", {}) else "COOKED_BY"
            props = ctx["attrs"][i["id"]].get(rel, {}).get(tid, {"strength": 0.6, "evidence": "culinary"})
            edges.append(edge_out(i["id"], rel, tid, props))
        # dedupe edges
        seen, uniq = set(), []
        for e in edges:
            k = (e["source"], e["type"], e["target"])
            if k not in seen:
                seen.add(k)
                uniq.append(e)
        return {"nodes": list(nodes.values()), "edges": uniq, "dish_node": dish_node}

    @staticmethod
    def _merge_recipe(d, recipe):
        d["name"] = recipe.get("name") or "Untitled invention"
        d["description"] = recipe.get("description", "")
        d["cuisine_inspiration"] = recipe.get("cuisine_inspiration", "")
        qty = {i.get("ingredient_id"): i for i in recipe.get("ingredients", [])}
        for i in d["ingredients"]:
            if i["id"] in qty:
                i["quantity"] = qty[i["id"]].get("quantity") or i["quantity"]
                i["prep"] = qty[i["id"]].get("prep", "")
        d["pantry"] = [i for i in recipe.get("ingredients", []) if i.get("ingredient_id") == "pantry"]
        d["recipe_components"] = recipe.get("components", [])
        d["instructions"] = recipe.get("instructions", [])
        d["plating"] = recipe.get("plating", "")
        d["flavor_profile_text"] = recipe.get("flavor_profile", "")
        d["texture_profile_text"] = recipe.get("texture_profile", "")
        d["why_it_works"] = recipe.get("why_it_works", [])
        try:
            llm_minutes = int(recipe.get("estimated_minutes") or d["minutes"])
            limit = (d.get("request") or {}).get("max_minutes")
            # the graph estimate already passed the time gate; don't let the writer's guess break it
            d["minutes"] = d["minutes"] if limit and llm_minutes > limit else llm_minutes
        except (TypeError, ValueError):
            pass
        d["generator"] = recipe.get("generator")
        d["graph"]["nodes"][0]["name"] = d["name"]


class DishCache(dict):
    """Generated-but-unsaved dishes. Kept in memory and mirrored to data/cache/ so a server restart
    (or uvicorn --reload) doesn't break open dish pages. Saved creations persist in Relate instead."""

    def __init__(self, directory: str | None = None, keep: int = 400):
        super().__init__()
        import os
        self.dir = directory or os.environ.get("FOODFORGE_CACHE_DIR") or os.path.join(
            os.path.dirname(__file__), "..", "data", "cache")
        self.keep = keep
        os.makedirs(self.dir, exist_ok=True)

    def _path(self, k: str) -> str:
        import os, re
        return os.path.join(self.dir, re.sub(r"[^A-Za-z0-9_-]", "", k) + ".json")

    def __setitem__(self, k, v):
        import json, os
        super().__setitem__(k, v)
        try:
            with open(self._path(k), "w") as f:
                json.dump(v, f)
            files = sorted((os.path.join(self.dir, n) for n in os.listdir(self.dir)), key=os.path.getmtime)
            for old in files[:-self.keep]:
                os.remove(old)
        except OSError:
            pass

    def get(self, k, default=None):
        if k in self:
            return super().get(k)
        import json, os
        p = self._path(k)
        if os.path.exists(p):
            try:
                with open(p) as f:
                    v = json.load(f)
                super().__setitem__(k, v)
                return v
            except (OSError, ValueError):
                return default
        return default
