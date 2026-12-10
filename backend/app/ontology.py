"""FoodForge culinary ontology: node labels, relationship types and evidence tiers.

Every node in Relate carries two labels: ``Entity`` (lets generic lookups work) plus
its specific kind, such as ``Ingredient`` or ``Flavor``.
Every relationship carries the same metadata schema (see ``EDGE_PROPS``) so that
retrieval can always surface provenance next to the reasoning path.
"""
from __future__ import annotations

NODE_LABELS = [
    "Ingredient",    # things you cook with
    "Flavor",        # basic tastes, sensations and aroma families
    "Texture",       # mouthfeel attributes
    "Technique",     # cooking / transformation techniques
    "Equipment",     # what a technique requires
    "Cuisine",       # culinary traditions (overlapping, never exclusive)
    "Role",          # culinary role an ingredient can play in a dish
    "Component",     # dish components (base, sauce, crunch, acid ...)
    "Compound",      # documented aroma / taste compounds
    "Diet",          # dietary properties (vegan, gluten-free ...)
    "Dish",          # reference dishes (used for novelty + dish similarity)
    "Creation",      # user-saved FoodForge inventions (persisted in the graph)
    "Allergen",      # the US top 9 plus mustard; reached from foods through CONTAINS_ALLERGEN
]

REL_TYPES = [
    "HAS_FLAVOR", "HAS_TEXTURE", "HAS_AROMA", "PAIRS_WITH", "CONTRASTS_WITH",
    "COMPLEMENTS", "CONTAINS_COMPOUND", "SHARES_COMPOUND_WITH", "COOKED_BY",
    "TRANSFORMED_BY", "USED_IN_CUISINE", "USED_IN_DISH", "SERVED_WITH",
    "REPLACES", "REQUIRES", "ENHANCES", "BALANCES", "PRODUCED_BY",
    "HAS_CULINARY_ROLE", "HAS_DIETARY_PROPERTY", "CONFLICTS_WITH", "RELATED_TO",
    "FILLS_COMPONENT", "CO_OCCURS_WITH",
    "MADE_WITH",          # composite food -> food it is made from (Caesar dressing -> Worcestershire sauce)
    "CONTAINS_ALLERGEN",  # base food -> Allergen (Anchovies -> Fish)
]

# Uniform metadata stored on every relationship.
EDGE_PROPS = ["strength", "confidence", "evidence", "source", "notes", "provenance"]

# Evidence tiers. The UI shows these so judges can tell documented food science
# apart from curated culinary knowledge and FoodForge's own derived hypotheses.
EVIDENCE = {
    "documented": "Documented food science (general food-chemistry references)",
    "culinary": "Curated culinary knowledge (classic, widely used pairing or practice)",
    "principle": "Culinary principle (taste-balance heuristics taught in cooking practice)",
    "derived": "Derived by FoodForge at seed time from other graph facts",
    "hypothesis": "FoodForge culinary hypothesis (heuristic, not validated)",
    "dataset": "Public dataset: Ahn et al. 2011 flavor network (57,691 recipes; ingredient-compound table), CC BY 4.0",
    "user": "Created by a FoodForge user",
}

COMPONENTS = [
    ("base", "Base", "The starch, grain or structural foundation of the dish"),
    ("sauce", "Sauce", "Liquid or emulsified element that carries flavor"),
    ("protein", "Protein", "Main protein element"),
    ("vegetable", "Vegetable", "Vegetable element"),
    ("garnish", "Garnish", "Finishing herb, flower or visual accent"),
    ("crunch", "Crunch element", "Adds textural contrast"),
    ("acid", "Acid component", "Brightens and balances richness"),
    ("aromatic", "Aromatic component", "Spices, alliums and aromatics"),
    ("fat", "Fat component", "Carries fat-soluble aromas, adds richness"),
    ("dessert", "Dessert component", "Sweet element"),
]

CREATIVITY_LEVELS = {
    1: ("Familiar", "Conventional combinations with small twists"),
    2: ("Creative", "Uncommon but intuitive combinations"),
    3: ("Experimental", "Surprising combinations supported by culinary logic"),
    4: ("Avant-garde", "Unconventional combinations and techniques"),
}

DIETS = {
    "vegan": "Vegan",
    "vegetarian": "Vegetarian",
    "pescatarian": "Pescatarian",
    "gluten_free": "Gluten-free",
    "dairy_free": "Dairy-free",
    "nut_free": "Nut-free",
    "egg_free": "Egg-free",
}
