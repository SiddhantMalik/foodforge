"""Thousands of dishes from Wikidata (CC0) as MADE_WITH chains, marked partial.

``data/datasets/wikidata_dishes.json`` (from ``scripts/import_wikidata.py``) lists what each dish, sauce or
condiment on Wikidata is made of. This layer turns it into the same graph shape as the curated composites:

    Wikidata dish -MADE_WITH (listed)-> part -...-> base food -CONTAINS_ALLERGEN-> Allergen

* A part that is a food FoodForge already knows (curated or dataset) links to that node.
* A part that is itself a Wikidata dish links to that dish, so chains nest (lasagna -> bechamel -> roux ...).
* Any other part whose name says it carries a major allergen ("cheese", "prawn", "wheat flour") becomes a
  small base node with that allergen, marked ``allergens_verified: False`` (a name rule, not a label check).
* Parts that carry no allergen and that we can't map are left out.

Every Wikidata dish is ``partial: True``. Wikidata ingredient lists are incomplete, so a path from one of these
dishes to an allergen is proof that it is unsafe, but the absence of a path is not proof that it is safe: the
guardrail answers "unverified" there, never "safe". Curated composites (app/composites.py) always win: a
Wikidata dish whose name matches a curated food is not added.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "datasets" / "wikidata_dishes.json"
WD = "https://www.wikidata.org/wiki/"

# Wikidata part label (lower case) -> FoodForge ingredient slug, for names that don't match directly
SYNONYMS = {
    "chicken egg": "egg", "egg as food": "egg", "egg yolk": "egg", "egg white": "egg", "hard-boiled egg": "egg",
    "boiled egg": "egg", "eggs": "egg", "cow's milk": "milk", "whole milk": "milk", "fresh cream": "cream",
    "whipped cream": "cream", "heavy cream": "cream", "smetana": "sour_cream", "curd": "yogurt", "dahi": "yogurt",
    "shrimp and prawn as food": "shrimp", "shrimps": "shrimp", "prawns": "prawn", "sesamum indicum": "sesame",
    "sesame seed": "sesame", "sesame seeds": "sesame", "tehina": "tahini", "tahina": "tahini", "soy bean": "soybean",
    "soya bean": "soybean", "soybeans": "soybean", "pistachio nut": "pistachio", "pistacia": "pistachio",
    "pistacia vera": "pistachio", "aleurites moluccanus": "candlenut", "engraulidae": "anchovy",
    "european anchovy": "anchovy", "anchovies": "anchovy", "thunnus": "tuna", "skipjack tuna": "tuna",
    "thunnus tonggol": "tuna", "gadus morhua": "cod", "dried and salted cod": "cod", "stockfish": "cod",
    "phyllo": "filo", "filo pastry": "filo", "béchamel": "bechamel", "béchamel sauce": "bechamel",
    "kecap": "kecap_manis", "sweet soy sauce": "kecap_manis", "wheat flour": "wheat", "all-purpose flour": "wheat",
    "flour": "wheat", "durum flour": "wheat", "durum wheat": "wheat", "durum wheat semolina": "wheat",
    "semolina": "wheat", "bread crumbs": "breadcrumbs", "breadcrumb": "breadcrumbs", "peanuts": "peanut",
    "groundnut": "peanut", "arachis hypogaea": "peanut", "almonds": "almond", "prunus dulcis": "almond",
    "walnuts": "walnut", "juglans regia": "walnut", "cashew nut": "cashew", "corylus avellana": "hazelnut",
    "hazelnuts": "hazelnut", "pine nuts": "pine_nut", "pine nut": "pine_nut", "fish sauce": "fish_sauce",
    "soy sauce": "soy_sauce", "oyster sauce": "oyster_sauce", "shrimp paste": "shrimp_paste", "terasi": "shrimp_paste",
    "belacan": "shrimp_paste", "dried shrimp": "dried_shrimp", "mayonnaise": "mayonnaise", "allium sativum": "garlic",
    "allium cepa": "onion", "allium ascalonicum": "shallot", "cymbopogon citratus": "lemongrass", "alpinia galanga": "galangal",
    "curcuma longa": "turmeric", "turmeric rhizome": "turmeric", "zingiber officinale": "ginger", "coriandrum sativum": "cilantro",
    "cocos nucifera": "coconut", "grated coconut": "coconut", "tamarindus indica": "tamarind", "table salt": None,
    "salt": None, "water": None, "drinking water": None, "sugar": "sugar", "granulated sugar": "sugar",
    "white sugar": "sugar", "lontong": None, "rice": "jasmine_rice", "cooked rice": "jasmine_rice",
    "oryza sativa": "jasmine_rice", "glutinous rice": "short_grain_rice", "lamb meat": "lamb", "goat meat": None,
    "minced meat": "beef", "ground beef": "beef", "beef": "beef", "pork": "pork", "chicken as food": "chicken",
    "chicken meat": "chicken", "duck meat": None, "solanum lycopersicum": "tomato", "solanum tuberosum": "potato",
    "capsicum": "bell_pepper", "chili pepper": "chili", "bird's eye chili": "chili", "lime juice": "lime",
    "lemon juice": "lemon", "citrus × aurantiifolia": "lime", "coconut cream": "coconut_milk", "ghee": "ghee",
    "clarified butter": "ghee", "paneer": "paneer", "khoa": "milk", "khoya": "milk", "chhena": "paneer",
    "condensed milk": "milk", "sweetened condensed milk": "milk", "milk powder": "milk", "powdered milk": "milk",
    "rice noodle": "rice_noodles", "rice vermicelli": "rice_noodles", "kombu": "kombu", "nori": "nori",
    "katsuobushi": "katsuobushi", "bonito flakes": "katsuobushi", "miso": "miso", "gochujang": "gochujang",
    "tofu": "tofu", "tempeh": "tempeh", "bulgur": "bulgur", "couscous": "couscous", "tahini": "tahini",
}

# Name rules for parts we can't map: (allergen, words that mark it, words that rule it out)
RULES = [
    ("dairy", r"milk|cheese|butter|cream|yogh?urt|ghee|whey|kefir|smetana|paneer|chhena|khoa|khoya|mascarpone|ricotta|"
              r"feta|mozzarella|parmesan|pecorino|custard|curd|quark|casein|lactose|buttermilk|dulce de leche",
     r"coconut|soy|almond|oat|rice milk|peanut butter|cocoa butter|shea|bean curd|apple butter|cream of tartar|"
     r"butternut|butterfly|butterfish|butter bean|milkfish|milk thistle|milkweed"),
    ("egg", r"\beggs?\b|mayonnaise|meringue|custard|omelet|albumen|yolk", r"eggplant|egg-free|eggless"),
    ("fish", r"fish|anchov|tuna|thunnus|salmon|\bcod\b|gadus|sardin|mackerel|herring|bonito|katsuobushi|chanos|"
             r"channa|trout|seafood|\bcarp\b|catfish|pollock|haddock|\beel\b|surimi|milkfish|tilapia|snapper|caviar|roe\b",
     r"shellfish|fish sauce substitute|vegan|starfish|cuttlefish|jellyfish|crayfish|fish mint"),
    ("shellfish", r"shrimp|prawn|crab|lobster|crayfish|crawfish|langoustine|\bclams?\b|mussel|oyster|scallop|squid|"
                  r"octopus|cuttlefish|krill|terasi|belacan|rebon|petis|cockle|abalone|sea snail|whelk|shellfish|seafood",
     r"oyster mushroom|oyster sauce substitute|crab apple|crabapple"),
    ("tree_nut", r"almond|walnut|juglans|cashew|pistachio|pistacia|hazelnut|corylus|pecan|macadamia|pine nut|"
                 r"brazil nut|candlenut|aleurites|chestnut|praline|marzipan|nougat|gianduja|frangipane|^nuts?$",
     r"water chestnut|nutmeg|coconut|peanut|butternut|doughnut|tiger nut|almond extract flavou?r"),
    ("peanut", r"peanut|groundnut|arachis", r"peanut-free"),
    ("gluten", r"wheat|\bflour\b|bread|semolina|durum|barley|\brye\b|bulgur|couscous|seitan|spelt|\bdough\b|pasta|"
               r"spaghetti|macaroni|biscuit|cracker|\bcake\b|pastry|phyllo|\bfilo\b|\bmalt|soy sauce|\bbeer\b|crouton|"
               r"\bbuns?\b|wafer|cookie|noodle|vermicelli|toast|batter|udon|ramen|farro|freekeh|tortilla|\bpita\b|\bnaan\b|\broti\b",
     r"rice|corn|maize|chickpea|gram|besan|cassava|tapioca|sago|potato|coconut|buckwheat|almond|millet|sorghum|teff|"
     r"soy flour|soya flour|banana|arrowroot|lentil|urad|mung|cellophane|glass noodle|sweet potato|yam|cornbread|shortbread fruit|"
     r"breadfruit|tortilla chip|tortilla de maíz|sweetbread|maltose|maltotriose|maltodextrin|maltitol|gluten-free|tortilla de maíz|corn tortilla"),
    ("soy", r"\bsoy|soya|tofu|tempeh|miso|edamame|kecap|natto|nattō|doenjang|tauco|douchi|yuba|okara", r"soy-free"),
    ("sesame", r"sesam|tahini|tehina|tahina|halva|halwa", r"semolina halva"),
]
_RULES = [(a, re.compile(p, re.I), re.compile(x, re.I)) for a, p, x in RULES]


def allergens_from_name(label: str) -> list[str]:
    out = []
    for a, pat, ex in _RULES:
        if pat.search(label) and not ex.search(label):
            out.append(a)
    return out


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def add_wikidata_layer(nodes: dict, edges: list, edge_factory) -> dict:
    """Add the Wikidata dishes to ``nodes``/``edges`` in place. Returns counts for the README."""
    if not DATA.exists():
        return {}
    data = json.loads(DATA.read_text(encoding="utf-8"))
    foods, labels = data["foods"], data["labels"]
    ing = {k: v for k, v in nodes.items() if v.get("label") == "Ingredient"}
    by_name: dict[str, str] = {}
    for nid, n in ing.items():
        base = re.sub(r"\(.*?\)", "", n["name"]).strip().lower()
        by_name.setdefault(base, nid)
        by_name.setdefault(nid[4:].replace("_", " "), nid)

    def known(label: str):
        k = label.lower().replace(" as food", "").strip()
        if k in SYNONYMS:
            s = SYNONYMS[k]
            return (f"ing:{s}" if s and f"ing:{s}" in nodes else None), True
        for cand in (k, k.rstrip("s"), k + "s", k[:-2] if k.endswith("es") else k):
            if cand in by_name:
                return by_name[cand], True
        return None, False

    # 1. which Wikidata foods become dish nodes: not a curated/known food by name, a usable English name
    dish_id: dict[str, str] = {}
    for q, f in foods.items():
        lab = f["label"].strip()
        nid, hit = known(lab)
        if hit and nid:
            dish_id[q] = nid  # FoodForge already knows this food: point references at it, don't duplicate
            continue
        if len(lab) < 4 or re.match(r"^Q\d+$", lab):
            continue
        dish_id[q] = f"ing:wd_{q.lower()}"

    # 2. part nodes made from name rules
    made_parts: dict[str, str] = {}

    def part_target(pq: str):
        if pq in dish_id:
            return dish_id[pq]
        lab = labels.get(pq, "")
        nid, hit = known(lab)
        if hit:
            return nid
        alls = allergens_from_name(lab)
        if not alls:
            return None
        if pq not in made_parts:
            pid = f"ing:wdp_{pq.lower()}"
            nodes[pid] = {"id": pid, "label": "Ingredient", "name": lab[:1].upper() + lab[1:], "category": "other",
                          "allergens": alls, "allergens_verified": False, "diets": [], "invent_ok": False,
                          "source": "wikidata", "source_url": WD + pq, "curated": False, "flavor_profile": [],
                          "textures": [], "cuisines": [], "techniques": [], "roles": [], "components": [],
                          "compounds": [], "season": "year-round", "aroma": ""}
            made_parts[pq] = pid
        return made_parts[pq]

    # 3. dish nodes and MADE_WITH edges
    added = 0
    kids: dict[str, list[str]] = {}
    for q, f in foods.items():
        nid = dish_id.get(q)
        if not nid or not nid.startswith("ing:wd_"):
            continue
        targets = []
        for pq in f["parts"]:
            t = part_target(pq)
            if t and t != nid and t not in targets:
                targets.append(t)
        if not targets:
            continue
        kids[nid] = targets
        lab = f["label"].strip()
        nodes[nid] = {"id": nid, "label": "Ingredient", "name": lab[:1].upper() + lab[1:], "category": "dish",
                      "composite": True, "partial": True, "invent_ok": False, "source": "wikidata",
                      "source_url": WD + q, "wikidata": q, "curated": False, "flavor_profile": [], "textures": [],
                      "cuisines": [], "techniques": [], "roles": [], "components": [], "compounds": [],
                      "season": "year-round", "aroma": "", "made_with": targets, "allergens": [], "diets": []}
        added += 1
    # a dish that points at a Wikidata dish we didn't add (no usable parts) loses that edge
    for nid, ts in kids.items():
        kids[nid] = [t for t in ts if t in nodes]
        nodes[nid]["made_with"] = kids[nid]

    # 4. derived allergens (cycle-safe), CONTAINS_ALLERGEN on part nodes, MADE_WITH edges
    memo: dict[str, frozenset] = {}

    def reach(nid, stack=()):
        if nid in memo:
            return memo[nid]
        if nid in stack:
            return frozenset()
        n = nodes[nid]
        if nid in kids:
            out = frozenset().union(*[reach(t, stack + (nid,)) for t in kids[nid]]) if kids[nid] else frozenset()
        else:
            out = frozenset(n.get("allergens") or [])
        memo[nid] = out
        return out

    # break cycles: drop an edge that closes a loop
    def has_path(a, b, seen=None):
        seen = seen or set()
        if a == b:
            return True
        if a in seen:
            return False
        seen.add(a)
        return any(has_path(t, b, seen) for t in kids.get(a, []))

    n_edges = 0
    final: dict[str, list[str]] = {}
    for nid, ts in kids.items():
        keep = []
        for t in ts:
            if t.startswith("ing:wd_") and has_path(t, nid):
                continue
            keep.append(t)
        final[nid] = keep
    kids.clear()
    kids.update(final)
    for nid, ts in kids.items():
        nodes[nid]["made_with"] = ts
        nodes[nid]["allergens"] = sorted(reach(nid))
        q = nodes[nid]["wikidata"]
        for t in ts:
            e = edge_factory(nid, "MADE_WITH", t, 0.6, 0.6, "dataset",
                             f"Wikidata lists {nodes[t]['name']} as a part of {nodes[nid]['name']}",
                             provenance="wikidata:P527/P186")
            e.update(certainty="listed", certainty_rank=1, source_url=WD + q)
            edges.append(e)
            n_edges += 1
    for pid in made_parts.values():
        for a in nodes[pid]["allergens"]:
            if f"alg:{a}" in nodes:
                edges.append(edge_factory(pid, "CONTAINS_ALLERGEN", f"alg:{a}", 1.0, 0.5, "dataset",
                                          f"Name rule: '{nodes[pid]['name']}' is a {a.replace('_', ' ')} food; not hand-verified",
                                          provenance="wikidata:name_rule"))
    return {"dishes": added, "part_nodes": len(made_parts), "made_with_edges": n_edges}
