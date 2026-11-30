"""Ingredient search, suggestions and free-text request parsing (grounded in graph entities)."""
from __future__ import annotations

import re

from .graph_retrieval import GraphRetriever
from .graph_service import GraphService
from .ontology import CREATIVITY_LEVELS, DIETS

ALIASES = {
    "rice": "basmati", "mushrooms": "mushroom", "chilli": "chili", "chillies": "chili", "chilies": "chili",
    "chiles": "chili", "green chili": "chili", "coriander": "cilantro", "coriander leaves": "cilantro",
    "aubergine": "eggplant", "brinjal": "eggplant", "chickpea": "chickpeas", "garbanzo": "chickpeas",
    "prawn": "shrimp", "prawns": "shrimp", "curd": "yogurt", "dahi": "yogurt", "cottage cheese": "paneer",
    "chocolate": "dark_chocolate", "dark chocolate": "dark_chocolate", "lentil": "lentils", "dal": "lentils",
    "parmesan": "parmesan", "parmigiano": "parmesan", "tomatoes": "tomato", "potatoes": "potato",
    "onions": "onion", "peanuts": "peanut", "cashews": "cashew", "almonds": "almond", "walnuts": "walnut",
    "pistachios": "pistachio", "hazelnuts": "hazelnut", "dates": "date", "eggs": "egg", "noodles": "rice_noodles",
    "tortilla": "corn_tortilla", "tortillas": "corn_tortilla", "naan": "flatbread", "pita": "flatbread",
    "bread": "sourdough", "fish": "white_fish", "seaweed": "nori", "palm sugar": "jaggery",
    "sugar": "jaggery", "salt": "flaky_salt", "pepper": "black_pepper", "sesame seeds": "sesame",
    "coconut cream": "coconut_milk", "squash": "pumpkin", "beet": "beetroot", "beets": "beetroot",
    "scallop": "shrimp", "jalapeno": "chili", "cream cheese": "cream", "kaffir lime": "lime_leaf",
    "methi": "fenugreek", "hing": "asafoetida", "mint leaves": "mint", "green tea": "matcha",
    "sticky rice": "jasmine_rice", "jasmine rice": "jasmine_rice", "basmati rice": "basmati",
}
CUISINE_WORDS = {
    "indian": "indian", "south indian": "south_indian", "japanese": "japanese", "korean": "korean",
    "chinese": "chinese", "sichuan": "sichuan", "szechuan": "sichuan", "thai": "thai", "vietnamese": "vietnamese",
    "indonesian": "indonesian", "malaysian": "indonesian", "mediterranean": "mediterranean", "italian": "italian",
    "greek": "greek", "spanish": "spanish", "french": "french", "nordic": "nordic", "scandinavian": "nordic",
    "mexican": "mexican", "peruvian": "peruvian", "latin": "latin_american", "levantine": "levantine",
    "lebanese": "levantine", "middle eastern": "levantine", "persian": "persian", "iranian": "persian",
    "turkish": "turkish", "moroccan": "north_african", "north african": "north_african",
}
CREATIVITY_WORDS = [
    (4, ["avant-garde", "avant garde", "wild", "crazy", "molecular", "radical", "unconventional"]),
    (3, ["unusual", "experimental", "surprising", "unexpected", "bold", "weird", "inventive"]),
    (2, ["creative", "twist", "fun", "fresh take"]),
    (1, ["classic", "familiar", "traditional", "comfort", "simple"]),
]
DIET_WORDS = {"vegan": "vegan", "vegetarian": "vegetarian", "veggie": "vegetarian", "pescatarian": "pescatarian",
              "gluten-free": "gluten_free", "gluten free": "gluten_free", "dairy-free": "dairy_free",
              "dairy free": "dairy_free", "nut-free": "nut_free", "nut free": "nut_free", "egg-free": "egg_free"}
MEALS = ["breakfast", "brunch", "lunch", "dinner", "dessert", "snack", "appetizer", "starter", "main"]


class IngredientService:
    def __init__(self, gs: GraphService, retriever: GraphRetriever):
        self.gs, self.r = gs, retriever
        self._index = None

    def index(self) -> list[dict]:
        if self._index is None:
            rows = self.gs.query("MATCH (i:Ingredient) RETURN properties(i) AS p ORDER BY i.name", tag="ingredients:index")
            self._index = [r["p"] for r in rows]
        return self._index

    def all_ingredients(self) -> list[dict]:
        keep = ("id", "name", "category", "roles", "components", "diets", "allergens", "cuisines", "textures",
                "flavor_profile", "season", "aroma", "recipe_count", "culinary_role")
        return [{k: p.get(k) for k in keep} for p in self.index()]

    def search(self, q: str, limit: int = 12) -> list[dict]:
        q = q.strip().lower()
        if not q:
            return self.all_ingredients()[:limit]
        rows = self.gs.query(
            "MATCH (i:Ingredient) WHERE toLower(i.name) CONTAINS $q OR i.id CONTAINS $q OR i.category CONTAINS $q "
            "RETURN properties(i) AS p ORDER BY coalesce(i.recipe_count, 0) DESC LIMIT $limit",
            {"q": q, "limit": limit},
            tag="ingredients:search")
        res = [r["p"] for r in rows]
        alias = ALIASES.get(q)
        if alias and not any(r["id"] == f"ing:{alias}" for r in res):
            res = [p for p in self.index() if p["id"] == f"ing:{alias}"] + res
        keep = ("id", "name", "category", "diets", "allergens", "culinary_role")
        return [{k: p.get(k) for k in keep} for p in res[:limit]]

    def suggest(self, ids: list[str], diets: list[str] | None = None, limit: int = 10) -> list[dict]:
        """Graph-driven suggestions: the strongest multi-hop discoveries from the current selection."""
        if not ids:
            popular = sorted(self.index(), key=lambda p: -(p.get("recipe_count") or 0))[:limit]
            return [{"id": p["id"], "name": p["name"], "reason": "Frequently used ingredient", "support": 0}
                    for p in popular]
        d = self.r.discover(ids, patterns=["direct_pairing", "flavor_balance", "shared_compound",
                                           "umami_synergy", "bridge_pairing"])
        props = {p["id"]: p for p in self.index()}
        out = []
        for c, s in sorted(d.support.items(), key=lambda x: -x[1]):
            p = props.get(c)
            if not p or any(x not in p.get("diets", []) for x in (diets or [])):
                continue
            path = d.paths_by_candidate[c][0]
            out.append({"id": c, "name": p["name"], "support": round(s, 3), "reason": path.text(),
                        "pattern": path.kind})
            if len(out) >= limit:
                break
        return out

    # ------------------------------------------------------------------ text parsing
    def parse_text(self, text: str) -> dict:
        t = " " + text.lower() + " "
        found = []
        idx = self.index()
        names = []
        for p in idx:
            base = re.sub(r"\(.*?\)", "", p["name"]).strip().lower()
            names.append((base, p["id"]))
            names.append((p["id"][4:].replace("_", " "), p["id"]))
        for k, v in ALIASES.items():
            names.append((k, f"ing:{v}"))
        names.sort(key=lambda x: -len(x[0]))
        consumed = t
        for name, iid in names:
            if len(name) < 3:
                continue
            pat = r"(?<![a-z])" + re.escape(name) + r"(?:e?s)?(?![a-z])"
            if re.search(pat, consumed):
                if iid not in found:
                    found.append(iid)
                consumed = re.sub(pat, " ", consumed)
        avoid = []
        for m in re.finditer(r"(?:no|without|avoid|not|hate)\s+([a-z ]+?)(?:[,.;]|$| and )", t):
            for name, iid in names:
                if name in m.group(1) and iid not in avoid:
                    avoid.append(iid)
        found = [f for f in found if f not in avoid]
        cuisines = [v for k, v in CUISINE_WORDS.items() if re.search(r"(?<![a-z])" + re.escape(k), t)]
        diets = sorted({v for k, v in DIET_WORDS.items() if k in t})
        creativity = None
        for lvl, words in CREATIVITY_WORDS:
            if any(w in t for w in words):
                creativity = lvl
                break
        meal = next((m for m in MEALS if m in t), None)
        difficulty = "advanced" if any(w in t for w in ["restaurant", "fine dining", "impressive", "chef"]) else \
            "easy" if any(w in t for w in ["easy", "quick", "weeknight", "simple"]) else None
        mins = None
        m = re.search(r"(\d+)\s*(?:min|minutes)", t)
        if m:
            mins = int(m.group(1))
        return {"ingredients": found, "avoid": avoid, "cuisines": sorted(set(cuisines)), "diets": diets,
                "creativity": creativity, "meal_type": meal, "difficulty": difficulty, "max_minutes": mins,
                "restaurant_quality": "restaurant" in t}

    # ------------------------------------------------------------------ meta
    def meta(self) -> dict:
        def listing(label, extra=""):
            return self.gs.query(f"MATCH (n:{label}) RETURN n.id AS id, n.name AS name {extra} ORDER BY n.name",
                                 tag=f"meta:{label.lower()}")
        return {
            "cuisines": listing("Cuisine", ", n.region AS region"),
            "diets": [{"id": k, "name": v} for k, v in DIETS.items()],
            "equipment": listing("Equipment"),
            "flavors": listing("Flavor", ", n.kind AS kind"),
            "textures": listing("Texture"),
            "techniques": listing("Technique", ", n.difficulty AS difficulty"),
            "allergens": ["dairy", "egg", "gluten", "soy", "tree_nut", "peanut", "sesame", "fish", "shellfish", "mustard"],
            "creativity_levels": [{"level": k, "name": v[0], "description": v[1]} for k, v in CREATIVITY_LEVELS.items()],
            "meal_types": MEALS,
        }
