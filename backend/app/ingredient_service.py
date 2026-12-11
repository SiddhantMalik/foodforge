"""Ingredient search, suggestions and free-text request parsing (grounded in graph entities)."""
from __future__ import annotations

import re

from .graph_retrieval import GraphRetriever
from .graph_service import GraphService
from .ontology import CREATIVITY_LEVELS, DIETS

ALIASES = {
    "beans": "black_beans", "noodle bowl": "rice_noodles",
    "peanut butter": "peanut", "brown sugar": "jaggery", "palm sugar": "jaggery", "chicken thighs": "chicken",
    "chicken breast": "chicken", "spring onion": "scallion", "spring onions": "scallion", "green onion": "scallion",
    "double cream": "cream", "heavy cream": "cream", "cilantro leaves": "cilantro", "plain flour": "wheat",
    "all-purpose flour": "wheat", "flour": "wheat", "parmesan cheese": "parmesan", "maple": "maple_syrup",
    "rice": "basmati", "mushrooms": "mushroom", "chilli": "chili", "chillies": "chili", "chilies": "chili",
    "chiles": "chili", "green chili": "chili", "coriander": "cilantro", "coriander leaves": "cilantro",
    "aubergine": "eggplant", "brinjal": "eggplant", "chickpea": "chickpeas", "garbanzo": "chickpeas",
    "curd": "yogurt", "dahi": "yogurt", "cottage cheese": "paneer",
    "chocolate": "dark_chocolate", "dark chocolate": "dark_chocolate", "lentil": "lentils", "dal": "lentils",
    "parmesan": "parmesan", "parmigiano": "parmesan", "tomatoes": "tomato", "potatoes": "potato",
    "onions": "onion", "peanuts": "peanut", "cashews": "cashew", "almonds": "almond", "walnuts": "walnut",
    "pistachios": "pistachio", "hazelnuts": "hazelnut", "dates": "date", "eggs": "egg",
    "tortilla": "corn_tortilla", "tortillas": "corn_tortilla", "naan": "naan", "pita": "flatbread",
    "bread": "sourdough", "fish": "white_fish", "seaweed": "nori", "palm sugar": "jaggery",
    "sugar": "sugar", "salt": "flaky_salt", "pepper": "black_pepper", "sesame seeds": "sesame",
    "coconut cream": "coconut_milk", "squash": "pumpkin", "beet": "beetroot", "beets": "beetroot",
    "scallop": "shrimp", "jalapeno": "chili", "cream cheese": "cream_cheese", "kaffir lime": "lime_leaf",
    "methi": "fenugreek", "hing": "asafoetida", "mint leaves": "mint", "green tea": "matcha",
    "sticky rice": "jasmine_rice", "jasmine rice": "jasmine_rice", "basmati rice": "basmati",
    # staples; an unspecified "noodles" is assumed to be wheat and egg, so it is never wrongly called gluten-free
    "noodles": "egg_noodle", "pasta": "spaghetti", "linguine": "spaghetti", "fettuccine": "egg_pasta",
    "tagliatelle": "egg_pasta", "bucatini": "spaghetti", "rigatoni": "penne", "fusilli": "penne",
    "elbow macaroni": "macaroni", "pecorino romano": "pecorino", "romaine lettuce": "romaine",
    "anchovies": "anchovy", "anchovy fillets": "anchovy", "pignoli": "pine_nut", "worcestershire sauce": "worcestershire",
    "lea & perrins": "worcestershire", "mayo": "mayonnaise", "dijon": "dijon_mustard", "mustard": "dijon_mustard",
    "chicken stock": "chicken_broth", "vegetable broth": "vegetable_stock", "veg stock": "vegetable_stock",
    "bread crumbs": "breadcrumbs", "oatmeal": "oats", "porridge oats": "oats", "whole milk": "milk",
    "skim milk": "milk", "caster sugar": "sugar", "granulated sugar": "sugar", "white sugar": "sugar",
    "parmigiano-reggiano": "parmesan", "nooch": "nutritional_yeast", "string beans": "green_beans",
    "egg yolk": "egg", "egg yolks": "egg", "yolk": "egg", "yolks": "egg", "egg white": "egg", "egg whites": "egg",
    # composite foods (their allergens are reached through MADE_WITH chains)
    "teriyaki": "teriyaki_sauce", "red curry paste": "thai_red_curry_paste", "green curry paste": "thai_green_curry_paste",
    "red curry": "thai_red_curry_paste", "green curry": "thai_green_curry_paste", "curry paste": "thai_red_curry_paste",
    "satay": "satay_sauce", "peanut sauce": "satay_sauce", "korma": "korma_sauce", "butter chicken": "makhani_sauce",
    "makhani": "makhani_sauce", "mole": "mole_poblano", "papaya salad": "som_tam", "laksa": "laksa_paste",
    "sambal": "sambal_belacan", "baba ghanoush": "baba_ganoush", "baba ghanouj": "baba_ganoush", "bonito": "katsuobushi",
    "bonito flakes": "katsuobushi", "belacan": "shrimp_paste", "kapi": "shrimp_paste", "tempura": "tempura_batter",
    "nutella": "nutella", "hoisin sauce": "hoisin", "caesar": "caesar_dressing", "agar": "agar_agar",
    "marshmallows": "marshmallow", "xo": "xo_sauce",
    # dishes and prepared foods added with sources (app/composites.py SOURCES)
    "tikka masala": "chicken_tikka_masala", "mac and cheese": "mac_and_cheese", "macaroni cheese": "mac_and_cheese",
    "mac n cheese": "mac_and_cheese", "phở": "pho", "bánh mì": "banh_mi", "pad kra pao": "pad_kra_pao",
    "pad krapow": "pad_kra_pao", "kra pao": "pad_kra_pao", "phat kaphrao": "pad_kra_pao", "gyoza": "gyoza",
    "jiaozi": "gyoza", "potstickers": "gyoza", "dumplings": "gyoza", "tom yam": "tom_yum", "massaman": "massaman_curry",
    "kung pao": "kung_pao_chicken", "alfredo": "fettuccine_alfredo", "lasagna": "lasagne", "margherita pizza": "pizza_margherita",
    "margherita": "pizza_margherita", "pizza": "pizza_margherita", "bechamel": "bechamel", "béchamel": "bechamel",
    "white sauce": "bechamel", "mornay": "mornay_sauce", "cheese sauce": "mornay_sauce", "pie crust": "shortcrust_pastry",
    "pastry crust": "shortcrust_pastry", "phyllo": "filo", "fillo": "filo", "ladyfingers": "ladyfinger", "savoiardi": "ladyfinger",
    "sweet soy sauce": "kecap_manis", "shaoxing": "shaoxing_wine", "imitation crab": "crab_stick", "surimi": "crab_stick",
    "crab sticks": "crab_stick", "fish cake": "eomuk", "fish cakes": "eomuk", "nam prik pao": "nam_phrik_phao",
    "thai chili jam": "nam_phrik_phao", "chili jam": "nam_phrik_phao", "massaman paste": "massaman_curry_paste",
    "macarons": "macaron", "chowder": "clam_chowder", "laab": "larb", "gado gado": "gado_gado", "fresh pasta": "egg_pasta",
    "egg pasta": "egg_pasta", "dangmyeon": "glass_noodles", "rice cakes": "garae_tteok", "tteok": "garae_tteok",
    "dal makhni": "dal_makhani", "daal makhani": "dal_makhani", "pralines": "praline", "carbonara": "carbonara",
    "anchovy paste": "anchovy", "beansprouts": "bean_sprouts", "gluten-free pasta": "gluten_free_pasta", "gluten free pasta": "gluten_free_pasta",
    # wave 2 dishes (app/composites.py SOURCES)
    "biryani": "biryani", "chana masala": "chana_masala", "chole": "chana_masala", "shakshuka": "shakshuka",
    "shakshouka": "shakshuka", "guacamole": "guacamole", "guac": "guacamole", "ceviche": "ceviche", "cebiche": "ceviche",
    "greek salad": "greek_salad", "horiatiki": "greek_salad", "tabbouleh": "tabbouleh", "tabouli": "tabbouleh",
    "tabouleh": "tabbouleh", "ratatouille": "ratatouille", "risotto": "risotto", "caprese": "caprese_salad",
    "caprese salad": "caprese_salad", "cacio e pepe": "cacio_e_pepe", "pancakes": "pancake", "pancake": "pancake",
    "french toast": "french_toast", "brownies": "brownie", "brownie": "brownie", "beef stroganoff": "beef_stroganoff",
    "stroganoff": "beef_stroganoff", "paella": "paella", "apple pie": "apple_pie", "al pastor": "tacos_al_pastor",
    "tacos al pastor": "tacos_al_pastor", "falafel": "falafel", "felafel": "falafel", "samosa": "samosa",
    "samosas": "samosa", "croissant": "croissant", "croissants": "croissant", "quiche": "quiche",
    "quiche lorraine": "quiche_lorraine", "crepe": "crepe", "crepes": "crepe", "crêpe": "crepe", "crêpes": "crepe",
    "cheesecake": "cheesecake", "chocolate chip cookie": "chocolate_chip_cookie", "chocolate chip cookies": "chocolate_chip_cookie",
    "mapo tofu": "mapo_tofu", "california roll": "california_roll", "california rolls": "california_roll",
    "goi cuon": "goi_cuon", "gỏi cuốn": "goi_cuon", "summer rolls": "goi_cuon", "fresh spring rolls": "goi_cuon",
    "pad see ew": "pad_see_ew", "phat si io": "pad_see_ew", "doubanjiang": "doubanjiang", "chili bean paste": "doubanjiang",
    "chilli bean paste": "doubanjiang", "douban": "doubanjiang", "douchi": "douchi", "fermented black beans": "douchi",
    "gai lan": "gai_lan", "chinese broccoli": "gai_lan", "rice paper": "rice_paper", "annatto": "achiote",
    "achiote": "achiote", "bomba rice": "short_grain_rice", "sushi rice": "short_grain_rice", "fava beans": "fava_bean",
    "broad beans": "fava_bean", "fava": "fava_bean",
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
ALLERGEN_WORDS = {
    "nut": ["tree_nut", "peanut"], "nuts": ["tree_nut", "peanut"], "tree nut": ["tree_nut"], "tree nuts": ["tree_nut"],
    "peanut": ["peanut"], "peanuts": ["peanut"], "dairy": ["dairy"], "lactose": ["dairy"], "milk": ["dairy"],
    "egg": ["egg"], "eggs": ["egg"], "gluten": ["gluten"], "wheat": ["gluten"], "celiac": ["gluten"],
    "coeliac": ["gluten"], "soy": ["soy"], "soya": ["soy"], "sesame": ["sesame"], "fish": ["fish"],
    "shellfish": ["shellfish"], "seafood": ["fish", "shellfish"], "mustard": ["mustard"],
}
_ALLERGEN_ALT = "|".join(sorted((re.escape(k) for k in ALLERGEN_WORDS), key=len, reverse=True))
ALLERGY_PATTERNS = [
    rf"(?<![a-z])({_ALLERGEN_ALT})[\s-]*(?:allerg(?:y|ies|ic)|intoleran(?:t|ce))",
    rf"allergic to (?:all |any )?({_ALLERGEN_ALT})(?![a-z])",
    rf"(?<![a-z])({_ALLERGEN_ALT})[\s-]free(?![a-z])",
    rf"(?<![a-z])(?:no|without|avoid|avoiding|zero) ({_ALLERGEN_ALT})(?![a-z])",
    rf"(?:can'?t|cannot|can not|don'?t|do not|mustn'?t) (?:have|eat|tolerate|do) (?:any )?({_ALLERGEN_ALT})(?![a-z])",
    r"(celiac|coeliac)",
]
# words that are part of a request but not ingredients (so they are not reported as unrecognised)
STOPWORDS = set("""i im i'm ive i've have got some a an the and or with my me we our want would like make
cook cooking need something dish dishes meal recipe recipes for in of to that is are it this please can
you using use left leftover leftovers fridge pantry also plus just only under less than within about
around minute minutes min mins hour hours hr quick easy simple fast something inspired style styled
flavour flavor flavors flavours taste tasty dinner lunch breakfast brunch dessert snack starter main
appetizer tonight today allergy allergic allergies intolerant intolerance free no without avoid not
hate creative fun twist bold unusual experimental wild crazy classic familiar traditional comfort
restaurant quality fine dining impressive chef weeknight healthy light spicy sweet sour savory savoury
crunchy creamy fresh new some few bit lot lots food foods idea ideas people person kids family
guests guest serve serves serving servings party night week anything everything stuff things
tbsp tsp tablespoon tablespoons teaspoon teaspoons cup cups gram grams kg ml litre liter oz lb lbs pound pounds
pinch handful large small medium chopped sliced minced diced grated crushed ground whole finely roughly
thighs breast breasts fillet fillets cloves clove piece pieces bunch can tin to taste juice zest of
serve garnish optional room temperature heat oil pan bowl stir add mix cook until golden minutes
recipe ingredients method step steps thumb knob splash dash drizzle salad soup sauce dressing paste stew
bake casserole topping filling side hold skip""".split())
DISH_FORMS = {"sauce", "sauces", "dressing", "paste", "stew", "soup", "salad", "casserole", "topping", "filling",
              "dip", "spread", "gravy", "curry", "pie", "cake", "bread"}
HEAD_SUFFIXES = {"cheese", "sausage"}
AMBIGUOUS_HEADS = {"goat", "cream", "blue", "pork", "smoked"}
MEALS = ["breakfast", "brunch", "lunch", "dinner", "dessert", "snack", "appetizer", "starter", "main"]


def _one_phrase(text: str | None) -> bool:
    """A short phrase with no list separators ("banana bread"): it may name one dish."""
    t = (text or "").strip().lower()
    return bool(t) and not re.search(r"[,;+&/\n:]| with | or | plus ", f" {t} ") and len(t.split()) <= 5


class IngredientService:
    def __init__(self, gs: GraphService, retriever: GraphRetriever):
        self.gs, self.r = gs, retriever
        self._index = None
        self._dish_words = None

    def index(self) -> list[dict]:
        if self._index is None:
            rows = self.gs.query("MATCH (i:Ingredient) RETURN properties(i) AS p ORDER BY i.name", tag="ingredients:index")
            self._index = [r["p"] for r in rows]
        return self._index

    def dish_words(self) -> set[str]:
        """Words from reference dish names ("caesar", "carbonara", "pesto"): a dish name in a pasted recipe
        is not an unknown ingredient. Words that imply an allergen ("cheese") are never skipped."""
        if self._dish_words is None:
            from .staples import ALLERGEN_HINTS
            rows = self.gs.query("MATCH (d:Dish) RETURN d.name AS n", tag="ingredients:dishes")
            words = {w for r in rows for w in re.findall(r"[a-z]+", (r["n"] or "").lower()) if len(w) > 2}
            self._dish_words = {w for w in words if not any(k in w for k in ALLERGEN_HINTS)}
        return self._dish_words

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
    def parse_text(self, text: str, strict: bool = False) -> dict:
        """Map free text to graph ingredients and constraints.

        ``strict`` is for the guardrail: unless the text already lists three or more ingredients, a word from a
        known dish name ("tikka", "tiramisu") that matches no ingredient is reported as unrecognised instead
        of skipped, so a dish the graph can't break down is never checked as if it were only its known parts."""
        t = " " + text.lower() + " "
        # quantities like "2 cloves garlic" are units, not the spice
        t = re.sub(r"\bmac(?:aroni)?\s*(?:and|&|n'?)\s*cheese\b", " mac and cheese ", t)
        t = re.sub(r"\b(\d+|a|few|two|three|four)\s+cloves?\s+(of\s+)?(?=garlic)", " ", t)
        found = []
        idx = self.index()
        names, wd_names = [], []
        for p in idx:
            if p.get("source") in ("wikidata", "openfoodfacts"):
                # Wikidata dishes name a dish being asked about ("lasagna"), never an ingredient in a list; their
                # part nodes are internal and never matched from text
                if p["id"].startswith(("ing:wd_", "ing:off_")):
                    wd_names.append((re.sub(r"\(.*?\)", "", p["name"]).strip().lower(), p["id"]))
                continue
            base = re.sub(r"\(.*?\)", "", p["name"]).strip().lower()
            names.append((base, p["id"]))
            names.append((p["id"][4:].replace("_", " "), p["id"]))
            # "cheddar" -> Cheddar cheese, "gruyere" -> Gruyere cheese (head word is unambiguous)
            head, _, tail = base.rpartition(" ")
            if tail in HEAD_SUFFIXES and head and head not in AMBIGUOUS_HEADS and " " not in head:
                names.append((head, p["id"]))
        for k, v in ALIASES.items():
            names.append((k, f"ing:{v}"))
        names.sort(key=lambda x: -len(x[0]))
        consumed = t
        # a short dish name that is exactly a Wikidata dish ("potato pancake") is that dish, even when a curated
        # food matches part of it ("pancake"); an exact curated name still wins
        exact_hit = None
        if wd_names and _one_phrase(text):
            whole = re.sub(r"[^a-z0-9' -]", " ", t).strip()
            whole = re.sub(r"\s+", " ", whole)
            exact = {n: i for n, i in names}
            if whole not in exact and whole.rstrip("s") not in exact:
                for name, iid in wd_names:
                    if name in (whole, whole.rstrip("s"), whole + "s"):
                        # keep matching curated foods inside it too ("chicken biryani" -> also Biryani): a path
                        # from either proves unsafe, and the partial Wikidata dish keeps it from being called safe
                        found.append(iid)
                        exact_hit = iid
                        break
        # "fish allergy", "no dairy", "nut-free": the allergen word is a constraint, not an ingredient
        for pat in ALLERGY_PATTERNS:
            consumed = re.sub(pat, " ", consumed)
        for name, iid in names:
            if len(name) < 3:
                continue
            pat = r"(?<![a-z])" + re.escape(name) + r"(?:e?s)?(?![a-z])"
            if re.search(pat, consumed):
                if iid not in found:
                    found.append(iid)
                consumed = re.sub(pat, " ", consumed)
        if wd_names and _one_phrase(text):
            for name, iid in sorted(wd_names, key=lambda x: -len(x[0])):
                if len(name) < 4 or name not in consumed:  # cheap substring test before the regex
                    continue
                pat = r"(?<![a-z])" + re.escape(name) + r"(?:e?s)?(?![a-z])"
                if re.search(pat, consumed):
                    if iid not in found:
                        found.append(iid)
                    consumed = re.sub(pat, " ", consumed)
        avoid = []
        for m in re.finditer(r"(?<![a-z])(?:no|without|avoid|not|hate|hold(?: the)?|skip(?: the)?)\s+([a-z ]+?)(?:[,.;)]|$| and )", t):
            for name, iid in names:
                if name in m.group(1) and iid not in avoid:
                    avoid.append(iid)
        found = [f for f in found if f not in avoid]
        allergens = []
        for pat in ALLERGY_PATTERNS:
            for m in re.finditer(pat, t):
                for a in ALLERGEN_WORDS.get(m.group(1), ["gluten"] if m.group(1) in ("celiac", "coeliac") else []):
                    if a not in allergens:
                        allergens.append(a)
        # a dish name next to a full ingredient list ("carbonara with guanciale, eggs, pecorino") adds nothing;
        # a dish name on its own ("chicken tikka masala") is the dish, and the guardrail must not skip it
        unrecognised = self._unrecognised(consumed, names, strict and len(found) < 3)
        # "mushroom sauce" is not mushroom: a dish-form word left over in a short dish name means the dish itself
        # isn't in the graph, only a part of its name is (Label-38: "pepper sauce" was checked as black pepper)
        # a food with a store-bought twin carrying label counts ("Pesto" -> "Pesto (store-bought)"): when the
        # phrase names exactly that food, check the twin too
        if _one_phrase(text):
            whole = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' -]", " ", t)).strip()
            byid = {p["id"]: p for p in idx}
            for f in list(found):
                tw = byid.get(f, {}).get("store_bought")
                if tw and tw in byid and tw not in found and byid[tw].get("label_name") in (whole, whole + "s",
                                                                                           whole.rstrip("s")):
                    found.append(tw)
                    exact_hit = exact_hit or tw
        if exact_hit:
            unrecognised = []  # the whole phrase is a known food ("banana nectar"): no word of it is unknown
        elif strict and found and _one_phrase(text):
            left = set(re.findall(r"[a-z]+", consumed)) & DISH_FORMS
            if left and not any(u["text"] == text.strip().lower() for u in unrecognised):
                unrecognised.append({"text": text.strip().lower(), "did_you_mean": None})
                # "pizza sauce" holds no pizza: a whole dish matched inside the name is not a part of it
                props = {q["id"]: q for q in idx}
                whole = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' -]", " ", text.lower())).strip()
                found = [f for f in found if not props.get(f, {}).get("composite") or (
                    props[f].get("source") in ("wikidata", "openfoodfacts")
                    and re.sub(r"\(.*?\)", "", props[f]["name"]).strip().lower() in (whole, whole.rstrip("s")))]
        cuisines = [v for k, v in CUISINE_WORDS.items() if re.search(r"(?<![a-z])" + re.escape(k), t)]
        # "vegetarian sauce" named as one known food is that food, not a request for a vegetarian diet
        diets = [] if exact_hit else sorted({v for k, v in DIET_WORDS.items() if k in t})
        creativity = None
        for lvl, words in CREATIVITY_WORDS:
            if any(w in t for w in words):
                creativity = lvl
                break
        meal = next((m for m in MEALS if m in t), None)
        difficulty = "advanced" if any(w in t for w in ["restaurant", "fine dining", "impressive", "chef"]) else \
            "easy" if any(w in t for w in ["easy", "quick", "weeknight", "simple"]) else None
        mins = None
        m = re.search(r"(\d+)\s*(?:min|mins|minute|minutes)(?![a-z])", t)
        if m:
            mins = int(m.group(1))
        m = re.search(r"(\d+(?:\.\d+)?|an?|one)\s*(?:hour|hours|hr|hrs)(?![a-z])", t)
        if m and not mins:
            mins = int(60 * (1 if m.group(1) in ("a", "an", "one") else float(m.group(1))))
        if "half an hour" in t or "half hour" in t:
            mins = 30
        fridge = bool(re.search(r"fridge|leftover|only (?:what|these|the things) i have|nothing else|"
                                r"don'?t want to (?:shop|go shopping)|no shopping", t))
        return {"ingredients": found, "avoid": avoid, "allergens": allergens, "unrecognised": unrecognised,
                "fridge_mode": fridge, "cuisines": sorted(set(cuisines)), "diets": diets,
                "creativity": creativity, "meal_type": meal, "difficulty": difficulty, "max_minutes": mins,
                "restaurant_quality": "restaurant" in t}

    def _unrecognised(self, leftover: str, names: list[tuple[str, str]], strict: bool = False) -> list[dict]:
        """Words left after matching that look like ingredients the graph doesn't know.

        Returned with the closest graph ingredient, if any, so the UI can say "did you mean ...?"
        instead of silently dropping them."""
        import difflib
        words = set(CUISINE_WORDS) | set(DIET_WORDS) | set(MEALS) | set(ALLERGEN_WORDS)
        for _, ws in CREATIVITY_WORDS:
            words |= set(ws)
        known = {n for n, _ in names}
        out, seen = [], set()
        for seg in re.split(r"[,;.:!?()/]| and | or | with | plus |&|\n", leftover):
            toks = [w for w in re.findall(r"[a-z][a-z'-]*", seg)
                    if w not in STOPWORDS and w not in words and not w.endswith("-inspired") and len(w) > 2]
            if not toks or (len(toks) > 3 and not strict):
                continue
            phrase = " ".join(toks)
            if phrase in seen or phrase in known or (not strict and all(w in self.dish_words() for w in toks)):
                continue
            seen.add(phrase)
            close = difflib.get_close_matches(phrase, list(known), n=1, cutoff=0.78)
            sugg = next((iid for n, iid in names if close and n == close[0]), None)
            if not sugg:  # a word of a longer name, e.g. "sesame" -> "black sesame seed"
                sugg = next((iid for n, iid in sorted(names, key=lambda x: len(x[0]))
                             if re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", n)), None)
            out.append({"text": phrase, "did_you_mean": sugg})
        return out if strict else out[:8]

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
