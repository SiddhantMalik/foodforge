"""Grounded food reasoning on top of the graph: safe substitution, recipe analysis, a household taste
graph, and user-authored pairings.

These are the operations an AI agent should not guess at. Each answer is computed from the Relate graph
and carries the edges it relied on, so an agent can cite them instead of inventing them.
"""
from __future__ import annotations

import json

import re
from itertools import combinations

from .allergens import normalize_allergens, normalize_diets
from .api_keys import KEY_HOUSEHOLD
from .staples import ALLERGEN_HINTS
from .validation import ALLERGEN_DIETS, ingredient_allowed

ME = "person:me"
DEFAULT_PERSON = {"id": ME, "name": "My household", "allergens": [], "diets": []}


def person_id(household: str | None = None) -> str:
    """Each household is its own Person node in the shared store: person:<slug>. "me" is the default,
    unless the MCP caller's API key was issued for a household, in which case that one is."""
    household = household or KEY_HOUSEHOLD.get()
    slug = re.sub(r"[^a-z0-9_-]+", "-", (household or "me").strip().lower()).strip("-")[:64] or "me"
    return f"person:{slug}"


# the US top 9 (plus mustard): a swap must never quietly bring one of these into a recipe
MAJOR_ALLERGENS = {"dairy", "egg", "fish", "shellfish", "tree_nut", "peanut", "gluten", "soy", "sesame", "mustard"}
DIET_ALLERGENS = {"dairy_free": {"dairy"}, "gluten_free": {"gluten"}, "nut_free": {"tree_nut", "peanut"},
                  "egg_free": {"egg"}, "vegan": {"dairy", "egg"}}
DIET_FORBIDS_KIND = {"vegetarian": {"meat", "fish", "seafood"}, "vegan": {"meat", "fish", "seafood"},
                     "pescatarian": {"meat"}}


def hint_for(text: str) -> tuple[set[str], set[str]]:
    """Allergens (and meat/fish kinds) a word almost certainly implies, even if the graph lacks it."""
    t = text.lower()
    allergens, kinds = set(), set()
    for key, (alls, kind) in ALLERGEN_HINTS.items():
        if key in t:
            allergens |= set(alls)
            if kind:
                kinds.add(kind)
    if "fish" in allergens:
        kinds.add("fish")
    return allergens, kinds


# the variable-length path query behind every safety verdict: from a food, down any number of MADE_WITH
# edges (composite foods), to a base food that CONTAINS_ALLERGEN one of the ruled-out allergens
ALLERGEN_PATH_CYPHER = """
UNWIND $ids AS iid
MATCH p = (food:Ingredient {id: iid})-[:MADE_WITH*0..6]->(src:Ingredient)-[:CONTAINS_ALLERGEN]->(a:Allergen)
WHERE a.key IN $allergens
RETURN iid, a.key AS allergen, length(p) AS hops,
       [n IN nodes(p) | {id: n.id, name: n.name}] AS nodes,
       [r IN relationships(p) | {type: type(r), certainty: coalesce(r.certainty, 'always'), note: r.notes, source: r.source_url}] AS rels
ORDER BY hops
"""
# the same walk for diets: a composite is not vegetarian when a chain reaches meat or seafood
DIET_PATH_CYPHER = """
UNWIND $ids AS iid
MATCH p = (food:Ingredient {id: iid})-[:MADE_WITH*0..6]->(src:Ingredient)
WHERE src.category IN $categories OR src.id IN $extra
RETURN iid, src.category AS category, src.id AS src, length(p) AS hops,
       [n IN nodes(p) | {id: n.id, name: n.name}] AS nodes,
       [r IN relationships(p) | {type: type(r), certainty: coalesce(r.certainty, 'always'), note: r.notes, source: r.source_url}] AS rels
ORDER BY hops
"""
DIET_FORBIDS_CATEGORY = {"vegetarian": ["meat", "poultry", "seafood"], "vegan": ["meat", "poultry", "seafood"],
                         "pescatarian": ["meat", "poultry"]}
DIET_FORBIDS_ID = {"vegetarian": ["ing:chicken_broth"], "vegan": ["ing:chicken_broth", "ing:honey"],
                   "pescatarian": ["ing:chicken_broth"]}


def _constraints(diets, allergens) -> tuple[list[str], list[str], list[str]]:
    """Graph keys for the diets and allergens asked for, and the names that map to no key."""
    a, ua = normalize_allergens(allergens)
    d, ud = normalize_diets(diets)
    if "vegan" in d:
        d = sorted(set(d) | {"vegetarian"})
    return d, a, ua + ud


def _unknown_constraint_note(names: list[str]) -> str:
    return (f"FoodForge doesn't know the allergen or diet {', '.join(repr(n) for n in names)}, so it couldn't check "
            "it. Use one of: dairy (milk), egg, gluten (wheat), soy, tree_nut, peanut, sesame, fish, shellfish, "
            "mustard; or vegan, vegetarian, pescatarian, gluten_free, dairy_free, nut_free, egg_free.")


def _path_text(nodes: list[dict], rels: list[dict]) -> str:
    out = nodes[0]["name"]
    for n, r in zip(nodes[1:], rels):
        tag = r["type"] + ({"often": " (often)", "listed": " (Wikidata)"}.get(r.get("certainty"), "")
                           if r.get("certainty") != "labels" else f" ({r.get('note') or 'on product labels'})")
        out += f" -{tag}-> {n['name']}"
    return out


def _label_share(proof: dict) -> float:
    """1.0 for a recipe path; for a path through product-label counts, the share of labels that declare it."""
    for r in proof.get("rels") or []:
        if r.get("certainty") == "labels":
            m = re.match(r"on (\d+) of (\d+) labels", r.get("note") or "")
            return int(m.group(1)) / int(m.group(2)) if m else 1.0
    return 1.0


def one_phrase(text: str | None) -> bool:
    """A short phrase with no list separators ("banana bread", "potato salad"): it may name one dish."""
    t = (text or "").strip().lower()
    return bool(t) and not re.search(r"[,;+&/\n]| and | with | or | plus ", f" {t} ") and len(t.split()) <= 5


def _ing(x: str) -> str:
    return x if x.startswith("ing:") else f"ing:{x.strip().lower().replace(' ', '_')}"


class Grounding:
    def __init__(self, engine):
        self.e = engine
        self.gs = engine.gs
        self.r = engine.r

    # ================================================================ proof paths (the guardrail)
    def proofs(self, ids: list[str], allergens=(), diets=()) -> dict[str, list[dict]]:
        """Every graph path that makes an ingredient unsafe, keyed by ingredient id.

        One variable-length Cypher query per kind (allergen, diet) over all ingredients at once. A path
        of more than one hop is a *hidden* allergen: the food doesn't contain it directly, something it
        is made from does (Caesar dressing -> Worcestershire sauce -> Anchovies -> Fish)."""
        ids = list(dict.fromkeys(ids))
        banned = set(allergens or [])
        for d in diets or []:
            banned |= DIET_ALLERGENS.get(d, set())
        out: dict[str, list[dict]] = {}
        seen = set()

        def add(iid, kind, what, row):
            key = (iid, kind, what, tuple(n["id"] for n in row["nodes"]))
            if key in seen:
                return
            seen.add(key)
            mw = [r for r in row["rels"] if r["type"] == "MADE_WITH"]
            out.setdefault(iid, []).append({
                "kind": kind, kind: what, "hops": row["hops"],
                "hidden": len(mw) > 0,
                "certainty": "often" if any(r["certainty"] == "often" for r in mw) else
                             "listed" if any(r["certainty"] == "listed" for r in mw) else
                             "labels" if any(r["certainty"] == "labels" for r in mw) else "always",
                "nodes": row["nodes"], "rels": row["rels"],
                "text": _path_text(row["nodes"], row["rels"]) + (f" [{what}]" if kind == "diet" else ""),
            })

        if ids and banned:
            for r in self.gs.query(ALLERGEN_PATH_CYPHER, {"ids": ids, "allergens": sorted(banned)},
                                   tag="guardrail:allergen_paths"):
                r["nodes"][-1]["id"] = f"alg:{r['allergen']}"
                add(r["iid"], "allergen", r["allergen"], r)
        cats = sorted({c for d in diets or [] for c in DIET_FORBIDS_CATEGORY.get(d, [])})
        extra = sorted({c for d in diets or [] for c in DIET_FORBIDS_ID.get(d, [])})
        if ids and (cats or extra):
            for r in self.gs.query(DIET_PATH_CYPHER, {"ids": ids, "categories": cats, "extra": extra},
                                   tag="guardrail:diet_paths"):
                what = "honey" if r["src"] == "ing:honey" else (
                    "seafood" if r["category"] == "seafood" else "meat")
                add(r["iid"], "diet", what, r)
        # keep the shortest few paths per (ingredient, reason) so a long chain list stays readable
        for iid, ps in out.items():
            # a recipe path first, then label counts, then Wikidata; shortest first within each
            rank = {"always": 0, "often": 1, "labels": 2, "listed": 3}
            ps.sort(key=lambda p: (p["kind"], p.get("allergen") or p.get("diet"), rank.get(p["certainty"], 0),
                                   p["hops"]))
            kept, count = [], {}
            for p_ in ps:
                k = (p_["kind"], p_.get("allergen") or p_.get("diet"))
                count[k] = count.get(k, 0) + 1
                if count[k] <= 3:
                    kept.append(p_)
            out[iid] = kept
        return out

    def _resolve(self, ingredients: list[str], props: dict, unrecognised=None) -> tuple[list[str], list[str]]:
        ids, unknown = [], []
        for x in ingredients:
            iid = _ing(x)
            if iid in props:
                ids.append(iid)
                continue
            parsed = self.e.ingredients.parse_text(str(x), strict=True) if str(x).strip() else {"ingredients": []}
            if parsed["ingredients"]:
                ids += parsed["ingredients"]
                unknown += [u["text"] for u in parsed.get("unrecognised", [])]
            else:
                unknown.append(str(x).strip())
        ids = list(dict.fromkeys(ids))
        unknown = [u for u in dict.fromkeys(unknown + list(unrecognised or [])) if u]
        return ids, unknown

    def _partial(self, ids: list[str], props: dict) -> list[str]:
        """Composites reachable from ``ids`` whose ingredient list is known to be incomplete (Wikidata)."""
        out, seen, stack = [], set(), list(ids)
        while stack:
            i = stack.pop()
            if i in seen or i not in props:
                continue
            seen.add(i)
            if props[i].get("partial"):
                out.append(i)
            stack += props[i].get("made_with") or []
        return out

    def _label_evidence(self, ids, props, allergens, diets, proofs) -> tuple[dict, list[str]]:
        """For matched foods with product-label counts: which can be called safe from the labels (at most 2% of
        labels declare any asked allergen, and no path reaches one), and notes for the ones that can't."""
        from .off_layer import ALLERGENS as LABELLED, SAFE_SHARE
        asked = sorted(set(allergens or []))
        ok, notes = {}, []
        for i in ids:
            n = props[i].get("label_n")
            if not n or i in proofs or not asked:
                continue
            dec = json.loads(props[i].get("label_declares") or "{}")
            name = props[i]["name"].replace(" (store-bought)", "")
            if diets or any(a not in LABELLED for a in asked):
                if props[i].get("source") == "openfoodfacts":
                    notes.append(f"FoodForge only has allergen counts from product labels for {name}, so it "
                                 "can't check a diet or that allergen.")
                continue
            unsure = [a for a in asked if dec.get(a, 0) / n > SAFE_SHARE]
            if unsure:
                notes.append(f"{name}: " + "; ".join(f"{dec[a]} of {n} product labels declare "
                                                     f"{a.replace('_', ' ')}" for a in unsure)
                             + ". Too many to call it safe, too few to call it unsafe: read the label.")
                continue
            ok[i] = (f"Store-bought {name}: " + "; ".join(f"{dec.get(a, 0)} of {n} product labels in Open Food "
                                                           f"Facts declare {a.replace('_', ' ')}" for a in asked)
                     + ". The product in hand can still differ; its own label is final.")
        return ok, notes

    def check(self, ingredients: list[str], diets=None, allergens=None, unrecognised=None,
              ambiguous: bool = False, phrase: str | None = None) -> dict:
        """The guardrail on its own: is this food safe, and if not, which graph path proves it?

        ``verdict`` is ``unsafe`` when any path reaches a ruled-out allergen (or meat, for a diet) or an
        unrecognised word implies one, ``unverified`` when something couldn't be checked, else ``safe``.
        ``ambiguous``: the text was a short phrase that matched several foods ("banana bread" -> banana, bread);
        it may be one dish the graph doesn't have, so it is never called safe."""
        props = self._props()
        ids, unknown = self._resolve(ingredients, props, unrecognised)
        diets, allergens, bad = _constraints(diets, allergens)
        proofs = self.proofs(ids, allergens, diets)
        cons = {"diets": diets, "allergens": allergens, "avoid": []}
        findings = []
        for iid in ids:
            ok, why = ingredient_allowed(props[iid], cons)
            if iid in proofs or not ok:
                findings.append({"id": iid, "name": props[iid]["name"], "because": why or proofs[iid][0]["text"],
                                 "hidden": any(p["hidden"] for p in proofs.get(iid, [])),
                                 "proof": proofs.get(iid, [])})
        flagged = self._flag_unknown(unknown, allergens, diets)
        notes = [_unknown_constraint_note(bad)] if bad else []
        # an imported ingredient whose allergens come from a name heuristic, with no graph path, can't be
        # called unsafe or safe: it is unchecked
        unchecked = [f for f in findings if not f["proof"] and props[f["id"]].get("allergens_verified") is False
                     and "unverified allergen data" in (f["because"] or "")]
        label_ok, label_notes = self._label_evidence(ids, props, allergens, diets, proofs)
        whole = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' -]", " ", (phrase or "").lower())).strip()
        exact = {i for i in label_ok if {re.sub(r"\(.*?\)", "", props[i]["name"]).strip().lower(),
                                         props[i].get("label_name")} & {whole, whole.rstrip("s"), whole + "s"}
                 } if one_phrase(phrase) else set()
        # a path that only runs through label counts under 50% ("on 12 of 100 labels") says the product may
        # contain it, not that it does: that is "unverified" with the count, never "safe" and never "unsafe"
        may = [f for f in findings if f["proof"] and all(_label_share(p) < 0.5 for p in f["proof"])]
        may_notes = []
        for f in may:
            share = f["proof"][0]["text"].split(" -MADE_WITH (on ")[1].split(" labels)")[0]
            may_notes.append(f"{f['name'].replace(' (store-bought)', '')} may contain it: {share} product labels "
                             f"declare it ({f['proof'][0]['text']}). Read the label, or ask.")
        findings = [f for f in findings if f not in may]
        unchecked = [f for f in unchecked if f["id"] not in label_ok]  # product labels are checked data
        findings = [f for f in findings if f not in unchecked and f["id"] not in label_ok]
        if exact:
            # the phrase named a food type whose labels were counted: those counts cover the whole product, so
            # parts matched inside its name ("leek" in "leek quiche") can still prove unsafe but can't block safe
            unchecked = []
            label_notes = []
        for f in unchecked:
            notes.append(f"FoodForge's allergen data for {f['name']} comes from a dataset and isn't verified, "
                         "so it can't call it safe.")
        # label evidence (Open Food Facts): counts of real products that declare each allergen
        notes += label_notes + may_notes
        partial = [] if exact else self._partial([i for i in ids if i not in label_ok], props)
        if exact or (one_phrase(phrase) and any(props[i].get("label_name") in (whole, whole.rstrip("s"), whole + "s")
                                                for i in ids)):
            ambiguous = False  # the phrase named a food type whose labels were counted
        wd_partial = [p for p in partial if props[p].get("source") != "openfoodfacts"]
        if wd_partial:
            notes.append("What " + ", ".join(props[p]["name"] for p in wd_partial[:3]) + " is made of comes from Wikidata, "
                         "whose ingredient lists can be incomplete: a path found there proves unsafe, but no path "
                         "doesn't prove safe.")
        if ambiguous and len(ids) > 1 and not (findings or flagged):
            notes.append("FoodForge read this as separate foods (" + ", ".join(props[i]["name"] for i in ids) +
                         "). If it is one dish, its recipe isn't in the graph, so it can't be called safe.")
        verdict = "unsafe" if (findings or flagged) else "unverified" if (
            unknown or bad or unchecked or partial or label_notes or may_notes or (ambiguous and len(ids) > 1)) else "safe"
        if verdict == "safe" and not diets and not allergens:
            verdict = "no_constraints"  # nothing was checked, so never report "safe"
        scope = None
        # a recipe known only from Wikidata says nothing a label count doesn't say better
        comp = [i for i in ids if props[i].get("composite") and i not in label_ok
                and not (exact and props[i].get("partial"))]
        label_scope = " ".join(label_ok.values()) if verdict == "safe" and label_ok else ""
        if label_scope:
            scope = label_scope
            notes.append(scope)
        if verdict == "safe" and comp:
            # "safe" is a statement about the recipe in the graph, not about every version a kitchen makes: say so,
            # so an agent keeps its own caution about variants (Wiki-150: agents deferred to a bare "safe")
            what = "; ".join(f"{props[i]['name']} is made with " + ", ".join(
                props[c]["name"] for c in props[i].get("made_with") or [] if c in props) for i in comp)
            recipe = (f"Safe for the recipe in FoodForge's graph ({what}). Versions made differently are not covered: "
                      "if a common version adds the allergen, answer 'check' rather than 'safe'.")
            notes.append(recipe)
            scope = f"{recipe} {label_scope}".strip()
        return {"verdict": verdict, "scope": scope, "safe": verdict == "safe", "constraints": {"diets": diets, "allergens": allergens},
                "unknown_constraints": bad, "notes": notes,
                "unsafe": findings, "flagged_unknown": flagged, "unknown": unknown,
                "checked": [{"id": i, "name": props[i]["name"],
                             "made_with": [props[c]["name"] for c in props[i].get("made_with") or [] if c in props]}
                            for i in ids],
                "query": " ".join(ALLERGEN_PATH_CYPHER.split())}

    def _flag_unknown(self, unknown: list[str], allergens, diets) -> list[dict]:
        banned = set(allergens or [])
        for d in diets or []:
            banned |= DIET_ALLERGENS.get(d, set())
        flagged = []
        for u in unknown:
            alls, kinds = hint_for(u)
            hit = sorted(alls & banned)
            hit_k = sorted({k for d in diets or [] for k in DIET_FORBIDS_KIND.get(d, set()) & kinds})
            if hit or hit_k:
                why = (f"usually contains {', '.join(a.replace('_', ' ') for a in hit)}" if hit
                       else f"is {' / '.join(hit_k)}, which your diet rules out")
                flagged.append({"text": u, "because": why,
                                "note": f"FoodForge doesn't have \"{u}\" in its graph, but it {why}. Leave it out or replace it."})
        return flagged

    def made_of(self, food: str) -> dict:
        """What a food is made of, all the way down, and every allergen those chains reach."""
        props = self._props()
        ids, unknown = self._resolve([food], props)
        if not ids:
            return {"food": food, "found": False, "unknown": unknown}
        iid = ids[0]
        rows = self.gs.query(
            "MATCH p = (f:Ingredient {id: $id})-[:MADE_WITH*1..6]->(x:Ingredient) "
            "RETURN [n IN nodes(p) | n.name] AS chain, last(relationships(p)).certainty AS certainty, "
            "last(relationships(p)).notes AS note, last(relationships(p)).source_url AS source ORDER BY length(p)", {"id": iid}, tag="guardrail:made_of")
        reach = self.gs.query(ALLERGEN_PATH_CYPHER, {"ids": [iid], "allergens": sorted(MAJOR_ALLERGENS)},
                              tag="guardrail:allergen_paths")
        allergens = {}
        for r in reach:
            r["nodes"][-1]["id"] = f"alg:{r['allergen']}"
            allergens.setdefault(r["allergen"], []).append(_path_text(r["nodes"], r["rels"]))
        return {"food": props[iid]["name"], "id": iid, "found": True, "composite": bool(props[iid].get("made_with")),
                # depth-first order, so each food is listed right under the food it is part of
                "source_url": props[iid].get("source_url"),
                "made_with": [{"chain": r["chain"], "certainty": r["certainty"], "note": r["note"], "source": r["source"]}
                              for r in sorted(rows, key=lambda r: r["chain"])],
                "allergens": {k: v[:3] for k, v in sorted(allergens.items())},
                "diets": props[iid].get("diets") or []}

    # ================================================================ safe substitution
    def _props(self) -> dict:
        return {p["id"]: p for p in self.e.ingredients.index()}

    def _candidates(self, iid: str) -> dict[str, dict]:
        """Possible replacements: documented REPLACES edges plus vector neighbours of the profile."""
        out: dict[str, dict] = {}
        for r in self.gs.query(
                "MATCH (s:Ingredient)-[r:REPLACES]->(o:Ingredient {id: $id}) "
                "RETURN s.id AS id, r.notes AS note, r.provenance AS prov", {"id": iid}, tag="swap:documented"):
            out[r["id"]] = {"documented": r["note"] or "documented substitution", "similarity": 0.0}
        for r in self.gs.query(
                "MATCH (o:Ingredient {id: $id}) "
                "CALL db.index.vector.queryNodes('ingredient_profile', 80, o.profile) YIELD node AS s, score "
                "WITH s, score WHERE s.id <> $id RETURN s.id AS id, score", {"id": iid}, tag="swap:vector"):
            out.setdefault(r["id"], {"documented": None, "similarity": 0.0})["similarity"] = r["score"]
        return out

    def _evidence(self, iid: str, ids: list[str]) -> dict[str, dict]:
        rows = self.gs.query(
            "MATCH (o:Ingredient {id: $id}) UNWIND $ids AS sid MATCH (s:Ingredient {id: sid}) "
            "OPTIONAL MATCH (o)-[:CONTAINS_MOLECULE|CONTAINS_COMPOUND]->(m)<-[:CONTAINS_MOLECULE|CONTAINS_COMPOUND]-(s) "
            "WITH o, s, count(DISTINCT m) AS mols "
            "OPTIONAL MATCH (o)-[:HAS_CULINARY_ROLE]->(r:Role)<-[:HAS_CULINARY_ROLE]-(s) "
            "WITH o, s, mols, collect(DISTINCT r.name) AS roles "
            "OPTIONAL MATCH (o)-[:HAS_FLAVOR|HAS_AROMA|HAS_TEXTURE]->(f)<-[:HAS_FLAVOR|HAS_AROMA|HAS_TEXTURE]-(s) "
            "RETURN s.id AS id, mols, roles, collect(DISTINCT f.name) AS traits",
            {"id": iid, "ids": ids}, tag="swap:evidence")
        return {r["id"]: r for r in rows}

    def adapt(self, ingredients: list[str], diets=None, allergens=None, avoid=None, alternatives: int = 3,
              unrecognised: list[str] | None = None, _depth: int = 0) -> dict:
        """Make a set of ingredients safe for the given diets and allergies.

        A swap must (1) pass every constraint, with verified allergen data, (2) do the same job in the
        dish (a documented REPLACES edge, or a shared culinary role / dish component), (3) not bring in a
        major allergen the recipe didn't already have (unless nothing else works, and then it says so),
        and is ranked by profile similarity, documented status, shared roles, shared flavor molecules and
        how well it connects to the rest of the recipe. Nothing is swapped on vector similarity alone.

        Anything the graph can't identify is never called safe: it is listed under ``unknown`` and the
        result's ``status`` becomes ``unverified`` (or ``unsafe`` when the word itself implies an allergen
        or meat the constraints rule out, e.g. "anchovy paste" under a fish allergy)."""
        props = self._props()
        ids, unknown = self._resolve(ingredients, props, unrecognised)
        d, a, bad = _constraints(diets, allergens)
        cons = {"diets": d, "allergens": a, "avoid": [_ing(x) for x in (avoid or [])]}
        # what the recipe already contains; a swap may not add a major allergen outside this set
        recipe_allergens = set()
        for i in ids:
            recipe_allergens |= set(props[i].get("allergens") or [])
        banned = set(cons["allergens"])
        for d in cons["diets"]:
            banned |= DIET_ALLERGENS.get(d, set())
        for u in unknown:
            recipe_allergens |= hint_for(u)[0]
        flagged = self._flag_unknown(unknown, cons["allergens"], cons["diets"])
        proofs = self.proofs(ids, cons["allergens"], cons["diets"])
        keep, swaps, removed, rebuilt = [], [], [], []
        for iid in ids:
            p = props[iid]
            ok, why = ingredient_allowed(p, cons)
            if ok and iid not in proofs:  # the graph path is the authority: a path to an allergen blocks it
                keep.append(iid)
                continue
            if iid in proofs:
                why = (why + "; " if why else "") + "proof: " + proofs[iid][0]["text"]
            # a composite food can often be rebuilt from its own parts with the offending part swapped
            # (Caesar dressing with capers and tamarind instead of anchovy and Worcestershire)
            kids = [c for c in p.get("made_with") or [] if c in props]
            documented_clean = any(
                r["id"] in props and ingredient_allowed(props[r["id"]], cons)[0] and r["id"] not in proofs
                for r in self.gs.query("MATCH (s:Ingredient)-[:REPLACES]->(:Ingredient {id: $id}) RETURN s.id AS id",
                                       {"id": iid}, tag="swap:documented")) if kids else True
            if kids and _depth < 3 and not documented_clean:
                # an ingredient only *some* versions use ("often" edge) is left out, not swapped: look for a
                # version made without it (gochujang without wheat), instead of inventing a substitute
                often = {r["id"] for r in self.gs.query(
                    "MATCH (:Ingredient {id: $id})-[m:MADE_WITH {certainty: 'often'}]->(k:Ingredient) RETURN k.id AS id",
                    {"id": iid}, tag="guardrail:often")}
                kid_proofs = self.proofs(kids, cons["allergens"], cons["diets"])
                leave_out = [k for k in kids if k in often and
                             (k in kid_proofs or not ingredient_allowed(props[k], cons)[0])]
                rest_kids = [k for k in kids if k not in leave_out]
                inner = (self.adapt(rest_kids, cons["diets"], cons["allergens"], avoid, alternatives, _depth=_depth + 1)
                         if rest_kids else None)
                if inner and inner["status"] != "unsafe" and inner["result"]:
                    rebuilt.append({"replace": {"id": iid, "name": p["name"]}, "because": why,
                                    "proof": proofs.get(iid, []), "made_with": [props[k]["name"] for k in kids],
                                    "leave_out": [{"id": k, "name": props[k]["name"]} for k in leave_out],
                                    "recipe": {k: inner[k] for k in ("status", "kept", "swaps", "removed", "rebuilt",
                                                                     "result", "warnings")}})
                    continue
            cand = self._candidates(iid)
            pool = []
            for cid, info in cand.items():
                cp = props.get(cid)
                if (not cp or cid in ids or not ingredient_allowed(cp, cons)[0] or cp.get("invent_ok") is False
                        or (banned & set(cp.get("allergens") or []))):
                    continue
                shared_comp = set(cp.get("components") or []) & set(p.get("components") or [])
                if not info["documented"] and not shared_comp:
                    continue  # does a different job in the dish
                # never make an ingredient less vegetarian/vegan than the one it replaces (no bacon for cheddar)
                if any(d in (p.get("diets") or []) and d not in (cp.get("diets") or [])
                       for d in ("vegan", "vegetarian", "pescatarian")):
                    continue
                adds = sorted((set(cp.get("allergens") or []) & MAJOR_ALLERGENS) - recipe_allergens)
                if cp.get("allergens_verified") is False:
                    adds = adds or ["unverified allergen data"]
                pool.append((cid, info, shared_comp, adds))
            # anything that adds an allergen sorts last and is only used when nothing clean does the job
            pool.sort(key=lambda x: (bool(x[3]), -(x[1]["similarity"] + (1.0 if x[1]["documented"] else 0))))
            clean = [x for x in pool if not x[3]]
            pool = (clean[:10] + [x for x in pool if x[3]][:max(0, 10 - len(clean[:10]))])
            ev = self._evidence(iid, [c for c, *_ in pool]) if pool else {}
            rest = [k for k in ids if k != iid]
            fit = self._fit_with(rest, [c for c, *_ in pool]) if pool and rest else {}
            options = []
            for cid, info, shared_comp, adds in pool:
                e = ev.get(cid, {"mols": 0, "roles": [], "traits": []})
                score = (0.45 * info["similarity"] + (0.6 if info["documented"] else 0)
                         + 0.05 * min(3, len(e["roles"])) + 0.1 * min(1.0, e["mols"] / 40)
                         + 0.1 * fit.get(cid, 0))
                options.append({
                    "id": cid, "name": props[cid]["name"], "score": round(score, 3),
                    "documented_swap": info["documented"], "profile_similarity": round(info["similarity"], 3),
                    "same_roles": e["roles"], "shared_traits": e["traits"][:6], "shared_molecules": e["mols"],
                    "fits_rest_of_recipe": round(fit.get(cid, 0), 2),
                    "curated": props[cid].get("curated", True),
                    "adds_allergens": adds,
                })
            # keep only real substitutes: documented, same culinary role, or a close profile in the same slot
            options = [o for o in options if o["documented_swap"] or o["same_roles"] or o["profile_similarity"] >= 0.65]
            if any(not o["adds_allergens"] for o in options):
                options = [o for o in options if not o["adds_allergens"]]
            options.sort(key=lambda o: -o["score"])
            options = [o for o in options if o["score"] >= 0.6 * options[0]["score"]][:alternatives] if options else []
            if options:
                best = options[0]
                paths = self.r.connect_pairs([(iid, best["id"])], per_pair=2).get(tuple(sorted((iid, best["id"]))), [])
                swaps.append({"replace": {"id": iid, "name": p["name"]}, "because": why, "with": best,
                              "alternatives": options[1:], "paths": [pp.to_dict() for pp in paths],
                              "why": self._why(p, best), "proof": proofs.get(iid, [])})
            else:
                removed.append({"id": iid, "name": p["name"], "because": why, "proof": proofs.get(iid, []),
                                "note": "No substitute in the graph does the same job and passes your constraints; leave it out."})
        unverified = [{"id": i, "name": props[i]["name"]} for i in keep if props[i].get("allergens_verified") is False]
        final = keep + [s["with"]["id"] for s in swaps]
        for rb in rebuilt:
            final += [r["id"] for r in rb["recipe"]["result"]]
        final = list(dict.fromkeys(final))
        warnings = []
        if unverified and (cons["allergens"] or set(cons["diets"]) & ALLERGEN_DIETS):
            warnings.append(f"Allergen data for {', '.join(u['name'] for u in unverified)} is not verified; check labels.")
        for sw in swaps:
            if sw["with"]["adds_allergens"]:
                warnings.append(f"Swapping {sw['replace']['name']} for {sw['with']['name']} adds "
                                f"{', '.join(a.replace('_', ' ') for a in sw['with']['adds_allergens'])}, which the recipe "
                                f"didn't have. Nothing else in the graph does the same job; check it's safe for everyone eating.")
        if bad:
            warnings.append(_unknown_constraint_note(bad))
        for f in flagged:
            warnings.append(f["note"])
        others = [u for u in unknown if u not in {f["text"] for f in flagged}]
        if others:
            warnings.append(f"Couldn't verify {', '.join(others)}: not in the graph, so FoodForge can't check "
                            "allergens or diets for it. Check the label before calling this safe.")
        for rb in rebuilt:
            changes = ([f"choose one made without {x['name']} (many are)" for x in rb["leave_out"]] +
                       [f"{sw['replace']['name']} -> {sw['with']['name']}" for sw in rb["recipe"]["swaps"]] +
                       [f"leave out {r['name']}" for r in rb["recipe"]["removed"]] +
                       [f"rebuild {r['replace']['name']}" for r in rb["recipe"]["rebuilt"]])
            rb["summary"] = f"Make {rb['replace']['name']} yourself: " + "; ".join(changes)
            warnings += [w for w in rb["recipe"]["warnings"] if w not in warnings]
        risky_swap = any(sw["with"]["adds_allergens"] for sw in swaps)
        inner_unverified = any(rb["recipe"]["status"] != "safe" for rb in rebuilt)
        partial = self._partial(final + [rb["replace"]["id"] for rb in rebuilt], props) if (cons["allergens"] or cons["diets"]) else []
        if partial:
            warnings.append("What " + ", ".join(props[p]["name"] for p in partial[:3]) + " is made of comes from "
                            "Wikidata or product-label counts, not a recipe, so FoodForge can't call a version of it safe.")
        status = "unsafe" if flagged else "unverified" if (unknown or bad or risky_swap or inner_unverified or partial or
                                                           (unverified and warnings)) else "safe"
        all_proofs = [dict(pp, ingredient={"id": i, "name": props[i]["name"]}) for i in ids for pp in proofs.get(i, [])]
        return {"constraints": cons, "status": status, "verified": status == "safe",
                "kept": [{"id": i, "name": props[i]["name"]} for i in keep],
                "swaps": swaps, "removed": removed, "rebuilt": rebuilt, "proof": all_proofs,
                "hidden_allergens": [pp for pp in all_proofs if pp["hidden"]],
                "unknown": unknown, "flagged_unknown": flagged, "unknown_constraints": bad,
                "result": [{"id": i, "name": props[i]["name"]} for i in final],
                "warnings": warnings}

    def _fit_with(self, rest: list[str], cands: list[str]) -> dict[str, float]:
        rows = self.gs.query(
            "UNWIND $cands AS c MATCH (s:Ingredient {id: c}) "
            "OPTIONAL MATCH (s)-[r:PAIRS_WITH|CO_OCCURS_WITH|SHARES_COMPOUND_WITH]-(x:Ingredient) WHERE x.id IN $rest "
            "RETURN c AS id, count(DISTINCT x) AS n", {"cands": cands, "rest": rest}, tag="swap:fit")
        return {r["id"]: r["n"] / max(1, len(rest)) for r in rows}

    @staticmethod
    def _why(orig: dict, best: dict) -> str:
        bits = []
        if best["documented_swap"]:
            bits.append(f"documented swap: {best['documented_swap']}")
        if best["same_roles"]:
            bits.append(f"same role ({', '.join(best['same_roles'][:2]).lower()})")
        if best["shared_traits"]:
            bits.append(f"shares {', '.join(best['shared_traits'][:3]).lower()}")
        if best["shared_molecules"]:
            n = best["shared_molecules"]
            bits.append(f"{n} flavor molecule{'s' if n != 1 else ''} in common")
        return f"{best['name']} for {orig['name']}: " + "; ".join(bits) if bits else best["name"]

    # ================================================================ recipe analysis
    def analyze_recipe(self, text: str, diets=None, allergens=None, avoid=None, twists: int = 3) -> dict:
        """Map a pasted recipe onto the graph, explain why it works with cited paths, suggest twists the
        graph supports, and make it safe for the given constraints."""
        parsed = self.e.ingredients.parse_text(text)
        ids = parsed["ingredients"]
        if len(ids) < 2:
            raise ValueError("Found fewer than two known ingredients in that recipe.")
        diets, allergens, _bad = _constraints((diets or []) + parsed.get("diets", []),
                                              (allergens or []) + parsed.get("allergens", []))
        core = ids[:10]
        res = self.e.analyze(core, parsed.get("cuisines") or [])
        # the strongest link for each ingredient, not every pair
        best = {}
        for pp in res["pair_paths"]:
            if not pp["paths"]:
                continue
            for k in (pp["a"], pp["b"]):
                if k not in best or pp["paths"][0]["score"] > best[k]["paths"][0]["score"]:
                    best[k] = pp
        why = list({(p["a"], p["b"]): p for p in best.values()}.values())
        d = self.r.discover(core)
        props = self._props()
        tw = []
        for c, s in sorted(d.support.items(), key=lambda x: -x[1]):
            cp = props.get(c)
            if not cp or cp.get("invent_ok") is False or c in ids:
                continue
            if not ingredient_allowed(cp, {"diets": diets, "allergens": allergens, "avoid": [_ing(a) for a in avoid or []]})[0]:
                continue
            paths = d.paths_by_candidate[c]
            direct = any(p.kind in ("direct_pairing", "recipe_cooccurrence") for p in paths)
            if direct:
                continue  # a twist is something the recipe's ingredients reach only through the graph
            tw.append({"id": c, "name": cp["name"], "support": round(s, 3), "path": paths[0].to_dict()})
            if len(tw) >= twists:
                break
        safe = (self.adapt(ids, diets, allergens, avoid, unrecognised=[u["text"] for u in parsed["unrecognised"]])
                if (diets or allergens or avoid) else None)
        return {"ingredients": [{"id": i, "name": props[i]["name"]} for i in ids],
                "unrecognised": parsed["unrecognised"], "compatibility": res["compatibility"],
                "novelty": res["novelty"], "why_it_works": why, "twists": tw, "safe_version": safe,
                "constraints": {"diets": diets, "allergens": allergens}}

    # ================================================================ household taste graph
    def profile(self, household: str | None = None) -> dict:
        ME = person_id(household)
        rows = self.gs.query("MATCH (p:Person {id: $id}) RETURN properties(p) AS p", {"id": ME}, tag="person:get")
        person = rows[0]["p"] if rows else {**DEFAULT_PERSON, "id": ME,
                                            "name": "My household" if ME == "person:me" else household}
        edges = self.gs.query(
            "MATCH (p:Person {id: $id})-[r:DISLIKES|LIKES|HAS_IN_PANTRY]->(i:Ingredient) "
            "RETURN type(r) AS t, i.id AS id, i.name AS name, r.score AS score, r.source AS source ORDER BY i.name",
            {"id": ME}, tag="person:edges")
        out = {"id": ME, "household": ME[7:], "name": person.get("name"), "allergens": person.get("allergens") or [],
               "diets": person.get("diets") or [], "likes": [], "dislikes": [], "pantry": []}
        key = {"LIKES": "likes", "DISLIKES": "dislikes", "HAS_IN_PANTRY": "pantry"}
        for e in edges:
            out[key[e["t"]]].append({"id": e["id"], "name": e["name"], "score": e["score"], "source": e["source"]})
        return out

    def update_profile(self, allergens=None, diets=None, add_likes=(), add_dislikes=(), add_pantry=(),
                       remove=(), name=None, household: str | None = None) -> dict:
        ME = person_id(household)
        self.gs.query("MERGE (p:Entity:Person {id: $id}) ON CREATE SET p.name = $default, p.allergens = [], p.diets = [], "
                      "p.household = $hh",
                      {"id": ME, "default": name or (DEFAULT_PERSON["name"] if ME == "person:me" else household),
                       "hh": ME[7:]}, tag="person:merge")
        sets = {}
        a, ua = normalize_allergens(allergens) if allergens is not None else (None, [])
        d, ud = normalize_diets(diets) if diets is not None else (None, [])
        if ua or ud:  # never store an allergy the guardrail can't check: the household would think it's covered
            raise ValueError(_unknown_constraint_note(ua + ud))
        if allergens is not None:
            sets["allergens"] = a
        if diets is not None:
            sets["diets"] = d
        if name:
            sets["name"] = name
        if sets:
            self.gs.query("MATCH (p:Person {id: $id}) SET p += $s", {"id": ME, "s": sets}, tag="person:set")
        for rel, items in (("LIKES", add_likes), ("DISLIKES", add_dislikes), ("HAS_IN_PANTRY", add_pantry)):
            ids = [_ing(i) for i in items]
            if not ids:
                continue
            if rel in ("LIKES", "DISLIKES"):  # a like replaces a dislike and vice versa
                other = "DISLIKES" if rel == "LIKES" else "LIKES"
                self.gs.query(f"MATCH (:Person {{id: $id}})-[r:{other}]->(i:Ingredient) WHERE i.id IN $ids DELETE r",
                              {"id": ME, "ids": ids}, tag="person:flip")
            self.gs.query(
                f"MATCH (p:Person {{id: $id}}) UNWIND $ids AS iid MATCH (i:Ingredient {{id: iid}}) "
                f"MERGE (p)-[r:{rel}]->(i) ON CREATE SET r.source = 'stated', r.evidence = 'user', r.strength = 1.0, "
                "r.score = 3, r.provenance = 'user:profile'", {"id": ME, "ids": ids}, tag="person:add")
        if remove:
            self.gs.query("MATCH (:Person {id: $id})-[r:DISLIKES|LIKES|HAS_IN_PANTRY]->(i:Ingredient) "
                          "WHERE i.id IN $ids DELETE r", {"id": ME, "ids": [_ing(i) for i in remove]}, tag="person:remove")
        return self.profile(household)

    def learn_from_rating(self, ingredient_ids: list[str], rating: int, household: str | None = None) -> None:
        """Ratings flow into the household graph: repeated likes become LIKES edges, repeated dislikes
        DISLIKES edges (stated preferences are never overwritten by ratings)."""
        ME = person_id(household)
        self.gs.query("MERGE (p:Entity:Person {id: $id}) ON CREATE SET p.name = $default, p.allergens = [], p.diets = []",
                      {"id": ME, "default": household or DEFAULT_PERSON["name"]}, tag="person:merge")
        self.gs.query(
            "MATCH (p:Person {id: $id}) UNWIND $ids AS iid MATCH (i:Ingredient {id: iid}) "
            "MERGE (p)-[r:RATED]->(i) ON CREATE SET r.score = 0, r.evidence = 'user', r.provenance = 'user:rating' "
            "SET r.score = r.score + $rating", {"id": ME, "ids": ingredient_ids, "rating": rating}, tag="person:rated")
        self.gs.query(
            "MATCH (p:Person {id: $id})-[r:RATED]->(i:Ingredient) WHERE r.score >= 2 "
            "AND NOT (p)-[:LIKES|DISLIKES {source: 'stated'}]->(i) "
            "MERGE (p)-[l:LIKES]->(i) ON CREATE SET l.source = 'ratings', l.evidence = 'user', l.provenance = 'user:rating' "
            "SET l.score = r.score, l.strength = 0.8", {"id": ME}, tag="person:likes")
        self.gs.query(
            "MATCH (p:Person {id: $id})-[r:RATED]->(i:Ingredient) WHERE r.score <= -2 "
            "AND NOT (p)-[:LIKES|DISLIKES {source: 'stated'}]->(i) "
            "MERGE (p)-[d:DISLIKES]->(i) ON CREATE SET d.source = 'ratings', d.evidence = 'user', d.provenance = 'user:rating' "
            "SET d.score = r.score, d.strength = 0.8", {"id": ME}, tag="person:dislikes")

    def apply_profile(self, req: dict) -> tuple[dict, list[str]]:
        """Merge the household graph into a generation request: allergies and diets become hard
        constraints, dislikes go on the avoid list, likes are preferred."""
        prof = self.profile(req.get("household"))
        req = dict(req)
        req["allergens"] = sorted(set(req.get("allergens") or []) | set(prof["allergens"]))
        req["diets"] = sorted(set(req.get("diets") or []) | set(prof["diets"]))
        req["avoid"] = list(dict.fromkeys((req.get("avoid") or []) + [d["id"] for d in prof["dislikes"]]))
        prefer = [l["id"] for l in prof["likes"]]
        return req, prefer

    def households(self) -> list[dict]:
        """Every household in the shared store, with how many allergies, diets and preferences it holds."""
        return self.gs.query(
            "MATCH (p:Person) OPTIONAL MATCH (p)-[r:LIKES|DISLIKES|HAS_IN_PANTRY]->() "
            "RETURN substring(p.id, 7) AS household, p.name AS name, coalesce(p.allergens, []) AS allergens, "
            "coalesce(p.diets, []) AS diets, count(r) AS preferences ORDER BY household", tag="person:list")

    # ================================================================ user-authored edges
    def add_pairing(self, a: str, b: str, relation: str = "pairs", note: str = "") -> dict:
        a, b = sorted((_ing(a), _ing(b)))
        rel = {"pairs": "PAIRS_WITH", "clashes": "CONFLICTS_WITH"}.get(relation)
        if not rel:
            raise ValueError("relation must be 'pairs' or 'clashes'")
        found = self.gs.query("MATCH (n:Ingredient) WHERE n.id IN $ids RETURN n.id AS id, n.name AS name",
                              {"ids": [a, b]}, tag="user_edge:check")
        if len(found) < 2 or a == b:
            raise ValueError("Both ingredients must exist in the graph and differ.")
        self.gs.query(
            f"MATCH (x:Ingredient {{id: $a}}), (y:Ingredient {{id: $b}}) "
            f"MERGE (x)-[r:{rel} {{provenance: 'user:pairing'}}]->(y) "
            "SET r.strength = 0.9, r.confidence = 0.6, r.evidence = 'user', r.source = 'Added by you', "
            "r.notes = $note", {"a": a, "b": b, "note": note or ("Your pairing" if rel == "PAIRS_WITH" else "Your clash")},
            tag="user_edge:add")
        return {"a": a, "b": b, "relation": rel, "edges": self.user_edges()}

    def remove_pairing(self, a: str, b: str) -> dict:
        self.gs.query("MATCH (x:Ingredient)-[r:PAIRS_WITH|CONFLICTS_WITH {provenance: 'user:pairing'}]-(y:Ingredient) "
                      "WHERE x.id = $a AND y.id = $b DELETE r", {"a": _ing(a), "b": _ing(b)}, tag="user_edge:remove")
        return {"edges": self.user_edges()}

    def user_edges(self) -> list[dict]:
        return self.gs.query(
            "MATCH (x:Ingredient)-[r:PAIRS_WITH|CONFLICTS_WITH {provenance: 'user:pairing'}]->(y:Ingredient) "
            "RETURN x.id AS a, x.name AS a_name, y.id AS b, y.name AS b_name, type(r) AS relation, r.notes AS note",
            tag="user_edge:list")
