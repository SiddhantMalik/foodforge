"""What real product labels declare, from Open Food Facts (ODbL), as graph edges with their counts.

``data/datasets/off_label_counts.json`` (from ``scripts/import_off_dump.py``) holds, for every Open Food Facts
category with at least 30 products whose ingredient list is complete, how many of those products declare each
major allergen. It is built from the full Open Food Facts database export, every product, not a sample.

For each food type a person might ask about (cocktail sauce, pesto, brioche, lasagne, ...):

    Cocktail sauce -MADE_WITH {certainty: 'labels', notes: 'on 48 of 61 labels'}-> Egg (declared on labels)
                   -CONTAINS_ALLERGEN-> Egg

An edge is added when at least 10% of the labels declare the allergen, so a path is real evidence that the product
you pick up may well contain it. The node also keeps every count (``label_n``, ``label_declares``): when at most
2% of labels declare an allergen and no path reaches it, the guardrail can say "safe" and say why
("0 of 85 labels declare it"); between 2% and 10% it answers "unverified". If FoodForge already knows the food
by name (a curated recipe or a Wikidata dish), the label edges go on a "(store-bought)" twin of it, matched when
the question names that food, so label counts never leak into other recipes made with it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "datasets" / "off_label_counts.json"
OFF = "https://world.openfoodfacts.org/category/"
MIN_PRODUCTS = 30
EDGE_SHARE = 0.10
SAFE_SHARE = 0.02
MAX_SUBCATEGORIES = 4
ALLERGENS = ["dairy", "egg", "fish", "shellfish", "tree_nut", "peanut", "gluten", "soy", "sesame"]
CARRIER = {"dairy": "Milk", "egg": "Egg", "fish": "Fish", "shellfish": "Crustaceans or molluscs",
           "tree_nut": "Tree nuts", "peanut": "Peanuts", "gluten": "Gluten cereals (wheat, barley, rye)",
           "soy": "Soy", "sesame": "Sesame"}
# names that are buckets, not a food someone asks about
BUCKET = re.compile(r"^(products|foods|other|meals|dishes|snacks|desserts|sweets|specialities|specialties|"
                    r"condiments|groceries|beverages|drinks|sauces|spreads|plant-based foods)$|"
                    r"\b(and|or|based|products|other|without|with|free|variety|assortment|frozen|organic|canned|"
                    r"dehydrated|refrigerated|shelf|stable|unsweetened|sweetened|reduced|light|low|non)\b", re.I)
IE_WORDS = {"cookies", "brownies", "pies", "smoothies", "veggies", "rotis", "biryanis", "rillettes", "lassies",
            "sortie", "goodies", "madeleines", "brioches"}


def singular(name: str) -> str:
    """'Cocktail sauces' -> 'Cocktail sauce', 'Chocolate chip cookies' -> 'Chocolate chip cookie'."""
    words = name.strip().split(" ")
    w = words[-1]
    lw = w.lower()
    if lw in IE_WORDS:
        w = w[:-1]
    elif lw.endswith("ies") and len(lw) > 4:
        w = w[:-3] + "y"
    elif re.search(r"(ches|shes|sses|xes|zzes|oes)$", lw):
        w = w[:-2]
    elif lw.endswith("s") and not lw.endswith(("ss", "us", "is")) and len(lw) > 3:
        w = w[:-1]
    words[-1] = w
    return " ".join(words)


def usable(name: str) -> bool:
    return bool(name) and not BUCKET.search(name) and len(name) <= 40 and not re.search(r"[0-9%:/()]", name)


def load() -> dict:
    if not DATA.exists():
        return {}
    return json.loads(DATA.read_text(encoding="utf-8"))["categories"]


def food_types() -> dict[str, dict]:
    """Usable food types, by singular English name (the category with most products wins a name clash)."""
    out = {}
    for key, c in sorted(load().items(), key=lambda kv: -kv[1]["products"]):
        if not usable(c["name"]) or c.get("subcategories", 0) > MAX_SUBCATEGORIES:
            continue  # a broad bucket ("Breads", "Dairies") is not one food a person asks about
        name = singular(c["name"])
        if name.lower() in out:
            continue
        out[name.lower()] = {"key": key, "name": name, "n": c["products"], "declares": c["declares"]}
    return out


def add_off_layer(nodes: dict, edges: list, edge_factory) -> dict:
    """Add label evidence for every usable food type. Returns counts for the README."""
    from .ingredient_service import ALIASES
    types = food_types()
    if not types:
        return {}
    by_name: dict[str, str] = {}
    for nid, n in nodes.items():
        if n.get("label") != "Ingredient":
            continue
        base = re.sub(r"\(.*?\)", "", n["name"]).strip().lower()
        by_name.setdefault(base, nid)
        if n.get("source") is None:
            by_name.setdefault(nid[4:].replace("_", " "), nid)  # ing:pesto -> "pesto"
    carriers = {}
    for a, label in CARRIER.items():
        cid = f"ing:offa_{a}"
        nodes[cid] = {"id": cid, "label": "Ingredient", "name": f"{label} (declared on labels)", "category": "other",
                      "allergens": [a], "allergens_verified": True, "diets": [], "invent_ok": False,
                      "source": "openfoodfacts", "curated": False, "flavor_profile": [], "textures": [],
                      "cuisines": [], "techniques": [], "roles": [], "components": [], "compounds": [],
                      "season": "year-round", "aroma": ""}
        carriers[a] = cid
    n_nodes = n_edges = n_attached = 0
    for low, t in types.items():
        n, dec = t["n"], t["declares"]
        if n < MIN_PRODUCTS:
            continue
        nid = by_name.get(low) or by_name.get(low + "s")
        if not nid and f"ing:{ALIASES.get(low, '')}" in nodes:
            nid = f"ing:{ALIASES[low]}"  # "pesto" -> Pesto alla genovese
        if nid and not nodes[nid].get("composite") and nodes[nid].get("allergens_verified") is not False:
            continue  # a hand-curated base ingredient ("Tahini", "Mustard"): its own data wins
        if nid and not nodes[nid].get("composite"):
            # an imported ingredient whose allergens were only guessed from its name: the label counts are
            # better evidence, so they go on it, but it gets no MADE_WITH edges (it is used inside recipes)
            nodes[nid]["label_n"] = n
            nodes[nid]["label_declares"] = json.dumps(dec)
            nodes[nid]["label_source_url"] = OFF + t["key"]
            n_attached += 1
            continue
        twin_of = nid
        nid = f"ing:off_{t['key'][3:].replace('-', '_')}"
        # a food FoodForge already has a recipe for ("Pesto") gets a store-bought twin ("Pesto (store-bought)")
        # instead of edges on the recipe itself, so label counts never leak into other recipes made with it
        name = f"{nodes[twin_of]['name'].split(' (')[0]} (store-bought)" if twin_of else t["name"]
        nodes[nid] = {"id": nid, "label": "Ingredient", "name": name, "category": "dish", "composite": True,
                      "partial": True, "invent_ok": False, "source": "openfoodfacts", "curated": False,
                      "flavor_profile": [], "textures": [], "cuisines": [], "techniques": [], "roles": [],
                      "components": [], "compounds": [], "season": "year-round", "aroma": "", "made_with": [],
                      "allergens": [], "diets": [], "label_name": t["name"].lower()}
        if twin_of:
            nodes[twin_of]["store_bought"] = nid
            n_attached += 1
        else:
            n_nodes += 1
        node = nodes[nid]
        node["label_n"] = n
        node["label_declares"] = json.dumps(dec)
        node["label_source_url"] = OFF + t["key"]
        for a in ALLERGENS:
            if dec[a] / n >= EDGE_SHARE:
                e = edge_factory(nid, "MADE_WITH", carriers[a], round(dec[a] / n, 3), 0.9, "dataset",
                                 f"on {dec[a]} of {n} labels", provenance="openfoodfacts:labels")
                e.update(certainty="labels", certainty_rank=1, source_url=OFF + t["key"])
                edges.append(e)
                node.setdefault("made_with", []).append(carriers[a])
                if a not in node.setdefault("allergens", []):
                    node["allergens"] = sorted(set(node["allergens"]) | {a})
                n_edges += 1
    for a, cid in carriers.items():
        edges.append(edge_factory(cid, "CONTAINS_ALLERGEN", f"alg:{a}", 1.0, 0.95, "dataset",
                                  f"Declared on the label as {CARRIER[a].lower()}", provenance="openfoodfacts:labels"))
    return {"off_nodes": n_nodes, "off_attached": n_attached, "off_edges": n_edges}
