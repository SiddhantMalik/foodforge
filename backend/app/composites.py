"""Composite foods as edge chains, and allergens as nodes.

This is the part of the graph that makes FoodForge a hidden-allergen guardrail. Many foods are made
from other foods, and that is where allergens hide:

    Caesar salad -MADE_WITH-> Caesar dressing -MADE_WITH-> Worcestershire sauce -MADE_WITH-> Anchovies
        -CONTAINS_ALLERGEN-> Fish

A list of tags on each node cannot show *why* a food is unsafe. A chain of edges can: the path is the
proof. ``make_safe`` and ``check_safety`` find these chains with one variable-length Cypher query
(``-[:MADE_WITH*0..6]->(:Ingredient)-[:CONTAINS_ALLERGEN]->(:Allergen)``) and return them.

Rules for the data below:

* Base foods (anchovy, wheat flour, almonds ...) carry ``CONTAINS_ALLERGEN`` edges to ``Allergen`` nodes.
* Composite foods carry no allergen edges of their own. Every allergen they have is reached through
  ``MADE_WITH`` edges. A composite's ``allergens`` property is only a cache of what those chains reach
  (``tests/test_guardrail.py`` checks the cache against the Cypher derivation for every ingredient).
* ``MADE_WITH`` edges carry a ``certainty``: ``always`` (the food is defined by it, or every mainstream
  recipe and product uses it) or ``often`` (many recipes or brands use it, so check the label). Both
  count as unsafe under an allergy: a false "check the label" is better than a false "safe".

Recipes follow mainstream versions (e.g. Lea & Perrins Worcestershire, Lee Kum Kee hoisin, typical
Thai curry pastes made with shrimp paste). Products vary; the graph says so on every ``often`` edge.
"""
from __future__ import annotations

# Allergen nodes: the US top 9 plus mustard (the EU 14 overlaps; celery, lupin, molluscs and sulphites
# are not modelled yet).
ALLERGENS = {
    "dairy": "Milk / dairy",
    "egg": "Egg",
    "fish": "Fish",
    "shellfish": "Crustacean shellfish and molluscs",
    "tree_nut": "Tree nuts",
    "peanut": "Peanuts",
    "gluten": "Gluten (wheat, barley, rye)",
    "soy": "Soy",
    "sesame": "Sesame",
    "mustard": "Mustard",
}

# Base foods that are either new or that replace an imported node whose data was only heuristic
# (buckwheat was imported as containing gluten; it doesn't). Same format as seed_data.INGREDIENTS.
BASE_INGREDIENTS = """
wheat|Wheat flour|grain|malty:.3 sweet:.1|grainy|italian french indian|baking frying|bread_base pastry_base|gluten|year-round|-|wheaty
barley|Barley|grain|malty:.6 nutty:.3 sweet:.2|chewy|nordic korean japanese|simmering|grain_base|gluten|year-round|-|malty
buckwheat|Buckwheat|grain|earthy:.5 nutty:.5|grainy|japanese french nordic|simmering toasting|grain_base|-|year-round|-|earthy, nutty
soybean|Soybeans|legume|nutty:.4 sweet:.2 earthy:.3|firm|japanese chinese korean|simmering fermentation|plant_protein|soy|year-round|-|beany
katsuobushi|Katsuobushi (bonito flakes)|seafood|umami:1 smoky:.7 briny:.5 meaty:.4|flaky|japanese|smoking dehydration|umami_booster smoky_accent|fish|year-round|-|smoky, oceanic
oyster|Oysters|seafood|briny:1 umami:.6 sweet:.3|soft|french chinese|raw grilling|seafood|shellfish|winter|-|oceanic
shrimp_paste|Shrimp paste (kapi, belacan)|seafood|umami:1 salty:1 funky:.9 briny:.8|sticky|thai indonesian vietnamese|fermentation toasting|umami_booster fermented_seasoning|shellfish|year-round|-|pungent, oceanic
dried_shrimp|Dried shrimp|seafood|umami:.9 salty:.7 briny:.8 sweet:.3|chewy|thai chinese vietnamese|dehydration|umami_booster seafood|shellfish|year-round|-|oceanic
candlenut|Candlenuts|nut|nutty:.6 fatty:.8|firm|indonesian|toasting blending|nut_crunch fat_component|tree_nut|year-round|-|nutty
gelatin|Gelatin (from pork or beef)|meat|meaty:.1|jelly|french italian|gelling|dessert_base|-|year-round|-|neutral
lard|Lard|meat|fatty:1 meaty:.3|soft|mexican chinese|frying|fat_component|-|year-round|-|porky
beef_broth|Beef stock|meat|umami:.8 meaty:.8 salty:.3|smooth|french vietnamese|simmering|broth_base|-|year-round|-|beefy
mirin|Mirin|condiment|sweet:.8 umami:.3|sticky|japanese|simmering reduction|sweet_component|-|year-round|-|sweet, sake-like
agar_agar|Agar-agar|seaweed|sweet:.05|jelly|japanese|gelling|dessert_base|-|year-round|-|neutral
scallion|Scallion (spring onion)|allium|pungent:.5 green:.7 sulfurous:.3|crunchy|chinese japanese korean vietnamese|raw stir_frying|fresh_lift aromatic_base|-|year-round|-|green, oniony
"""

# New composite foods. The allergen column is always "-": allergens come from the MADE_WITH chains.
COMPOSITE_INGREDIENTS = """
caesar_dressing|Caesar dressing|condiment|umami:.8 salty:.7 sour:.5 fatty:.8 pungent:.3|creamy|italian mexican|emulsification|emulsion_base sauce_base|-|year-round|-|savory, garlicky
caesar_salad|Caesar salad|vegetable|umami:.6 salty:.6 green:.5 fatty:.5 toasty:.3|crunchy creamy|italian mexican|raw|leafy_green|-|year-round|-|savory, green
pesto|Pesto alla genovese|condiment|herbal:.9 nutty:.6 fatty:.7 salty:.5 umami:.4|smooth grainy|italian|blending|sauce_base herb_garnish|-|summer|-|basil, garlicky
dashi|Dashi|condiment|umami:1 smoky:.4 briny:.4|smooth|japanese|simmering|broth_base umami_booster|-|year-round|-|smoky, oceanic
miso_soup|Miso soup|condiment|umami:.9 salty:.7 fermented:.5|smooth|japanese|simmering|broth_base|-|year-round|-|savory
ponzu|Ponzu|condiment|sour:.8 umami:.7 salty:.6 citrusy:.8|smooth|japanese|raw|acid_component sauce_base|-|year-round|-|citrus, savory
teriyaki_sauce|Teriyaki sauce|condiment|sweet:.7 umami:.7 salty:.7|sticky|japanese|reduction|sauce_base|-|year-round|-|sweet, savory
tamari|Tamari|fermented|umami:1 salty:1 fermented:.6|smooth|japanese|fermentation|fermented_seasoning umami_booster salt_source|-|year-round|-|savory
hoisin|Hoisin sauce|condiment|sweet:.8 umami:.6 salty:.5 warm_spice:.3|sticky|chinese vietnamese|marinating|sauce_base|-|year-round|-|sweet, savory
thai_red_curry_paste|Thai red curry paste|condiment|spicy:.9 aromatic:.8 umami:.6 citrusy:.4|smooth|thai|blending|aromatic_base heat_source|-|year-round|-|chili, lemongrass
thai_green_curry_paste|Thai green curry paste|condiment|spicy:.8 herbal:.8 aromatic:.8 umami:.5 citrusy:.5|smooth|thai|blending|aromatic_base heat_source|-|year-round|-|green chili, herbal
laksa_paste|Laksa paste|condiment|spicy:.8 aromatic:.8 umami:.7 nutty:.3|smooth|indonesian|blending|aromatic_base heat_source|-|year-round|-|chili, shrimp
sambal_belacan|Sambal belacan|condiment|spicy:1 umami:.7 funky:.6 salty:.6|smooth|indonesian|blending|heat_source umami_booster|-|year-round|-|chili, pungent
nuoc_cham|Nuoc cham|condiment|sour:.7 sweet:.6 salty:.7 umami:.5 spicy:.4|smooth|vietnamese|raw|acid_component sauce_base|-|year-round|-|lime, fish sauce
pad_thai|Pad thai|grain|sweet:.5 sour:.5 umami:.6 nutty:.4|chewy|thai|stir_frying|noodle_base|-|year-round|-|tamarind, savory
som_tam|Som tam (green papaya salad)|vegetable|sour:.7 spicy:.8 salty:.6 sweet:.4|crunchy|thai|raw|vegetable_main|-|year-round|-|lime, chili
xo_sauce|XO sauce|condiment|umami:1 salty:.7 spicy:.5|grainy|chinese|frying|umami_booster|-|year-round|-|seafood, chili
satay_sauce|Satay (peanut) sauce|condiment|nutty:.9 sweet:.5 salty:.5 fatty:.7 spicy:.3|creamy|indonesian thai|simmering blending|sauce_base|-|year-round|-|peanut
mole_poblano|Mole poblano|condiment|cocoa:.6 spicy:.6 sweet:.4 nutty:.5 smoky:.5|smooth|mexican|blending simmering|sauce_base|-|year-round|-|chocolate, chili
romesco|Romesco|condiment|nutty:.8 smoky:.5 sweet:.4 sour:.3|grainy|spanish|blending roasting|sauce_base|-|year-round|-|roasted pepper, almond
hummus|Hummus|condiment|nutty:.6 sour:.4 fatty:.5 earthy:.3|creamy smooth|levantine|blending|sauce_base plant_protein|-|year-round|-|chickpea, sesame
baba_ganoush|Baba ganoush|vegetable|smoky:.7 nutty:.5 sour:.4|creamy|levantine|charring blending|sauce_base|-|summer|-|smoky eggplant
halva|Halva|sweetener|sweet:.9 nutty:.8|crumbly|levantine turkish|candying|dessert_base sweet_component|-|year-round|-|sesame, sweet
marzipan|Marzipan|sweetener|sweet:.9 nutty:.8|dense|french spanish nordic|blending|dessert_base sweet_component|-|year-round|-|almond
frangipane|Frangipane|sweetener|sweet:.8 nutty:.7 buttery:.6|dense|french|baking|dessert_base|-|year-round|-|almond, buttery
gianduja|Gianduja (hazelnut chocolate)|chocolate|sweet:.8 nutty:.8 cocoa:.7|smooth|italian|blending|dessert_base sweet_component|-|year-round|-|hazelnut, cocoa
aioli|Aioli|condiment|fatty:1 pungent:.6|creamy|spanish french|emulsification|emulsion_base|-|year-round|-|garlicky
hollandaise|Hollandaise|condiment|fatty:1 buttery:.9 sour:.3|silky|french|emulsification|emulsion_base sauce_base|-|year-round|-|buttery
tempura_batter|Tempura batter|grain|malty:.2|crispy|japanese|deep_frying|crunch_element|-|year-round|-|neutral
gnocchi|Potato gnocchi|grain|sweet:.1 earthy:.2|soft|italian|simmering|starch_base|-|year-round|-|potato
marshmallow|Marshmallows|sweetener|sweet:1 vanilla:.4|airy|french|whipping|dessert_base|-|year-round|-|vanilla
panna_cotta|Panna cotta|dairy|sweet:.7 lactic:.6 vanilla:.5|silky jelly|italian|gelling|dessert_base|-|year-round|-|creamy vanilla
korma_sauce|Korma sauce|condiment|nutty:.7 sweet:.4 warm_spice:.6 fatty:.7|creamy|indian|simmering blending|sauce_base|-|year-round|-|nutty, spiced
makhani_sauce|Butter chicken (makhani) sauce|condiment|fatty:.8 buttery:.7 sour:.4 warm_spice:.6 sweet:.3|creamy|indian|simmering blending|sauce_base|-|year-round|-|tomato, buttery
french_onion_soup|French onion soup|condiment|umami:.8 sweet:.6 meaty:.5 caramelized:.7|smooth|french|caramelizing simmering|broth_base|-|winter|-|caramelized onion
"""

# Documented swaps for the parts that hide allergens (same format as seed_data.REPLACES).
COMPOSITE_REPLACES = """
agar_agar gelatin vegan Agar-agar sets desserts the way gelatin does, from seaweed
shiitake katsuobushi vegan Dried shiitake with kombu is the standard vegan dashi
sunflower_seed sesame - Sunflower seed butter replaces tahini for a sesame allergy
tamari soy_sauce gluten_free Tamari replaces soy sauce; many brands are certified gluten-free
"""

# parent: children. A trailing "?" marks an "often" edge (many recipes or brands; check the label).
COMPOSITION = """
worcestershire: anchovy tamarind cane_molasses white_wine_vinegar onion garlic
fish_sauce: anchovy
oyster_sauce: oyster wheat?
soy_sauce: soybean wheat
tamari: soybean
miso: soybean jasmine_rice barley?
gochujang: chili soybean jasmine_rice wheat?
kimchi: cabbage chili garlic ginger scallion fish_sauce shrimp?
tahini: sesame
mayonnaise: egg olive_oil lemon
crouton: wheat olive_oil
breadcrumbs: wheat
panko: wheat
spaghetti: wheat
macaroni: wheat
penne: wheat
udon: wheat
couscous: wheat
egg_noodle: wheat egg
soba: buckwheat wheat?
sourdough: wheat
flatbread: wheat
oat_milk: oats
caesar_dressing: worcestershire anchovy? egg parmesan lemon garlic olive_oil dijon_mustard
caesar_salad: romaine caesar_dressing crouton parmesan
pesto: basil pine_nut parmesan pecorino? garlic olive_oil
dashi: katsuobushi kombu
miso_soup: dashi miso tofu scallion
ponzu: soy_sauce dashi yuzu
teriyaki_sauce: soy_sauce mirin sugar
hoisin: soybean wheat? sesame? garlic sugar chili
thai_red_curry_paste: chili lemongrass galangal garlic shrimp_paste
thai_green_curry_paste: chili lemongrass galangal garlic cilantro shrimp_paste
laksa_paste: chili lemongrass galangal shrimp_paste candlenut dried_shrimp?
sambal_belacan: chili shrimp_paste lime
nuoc_cham: fish_sauce lime sugar chili garlic
pad_thai: rice_noodles tamarind fish_sauce peanut egg dried_shrimp? bean_sprouts
som_tam: papaya chili lime fish_sauce dried_shrimp peanut
xo_sauce: dried_shrimp scallop chili garlic
satay_sauce: peanut coconut_milk soy_sauce? tamarind chili
mole_poblano: chili dark_chocolate almond peanut? sesame wheat?
romesco: almond hazelnut? bell_pepper tomato garlic olive_oil sourdough
hummus: chickpeas tahini lemon garlic olive_oil
baba_ganoush: eggplant tahini lemon garlic
halva: tahini sugar
marzipan: almond sugar
frangipane: almond butter egg sugar wheat
gianduja: hazelnut dark_chocolate sugar
aioli: garlic olive_oil egg?
hollandaise: egg butter lemon
tempura_batter: wheat egg?
gnocchi: potato wheat egg?
marshmallow: sugar gelatin
panna_cotta: cream sugar gelatin
korma_sauce: cashew almond? cream yogurt onion garlic ginger
makhani_sauce: tomato butter cream cashew? garlic ginger
french_onion_soup: onion beef_broth butter
"""

# Notes on the edges that carry the story; every other edge gets a generic note.
EDGE_NOTES = {
    ("worcestershire", "anchovy"): "Anchovies are a listed ingredient of mainstream Worcestershire sauce (e.g. Lea & Perrins)",
    ("caesar_dressing", "worcestershire"): "Classic Caesar dressing is seasoned with Worcestershire sauce",
    ("caesar_dressing", "anchovy"): "Most recipes also add anchovy fillets or paste",
    ("caesar_salad", "caesar_dressing"): "Caesar salad is dressed with Caesar dressing",
    ("pesto", "pine_nut"): "Pesto alla genovese is made with pine nuts (a tree nut for allergy labelling in the US)",
    ("pesto", "parmesan"): "Pesto alla genovese is made with Parmigiano",
    ("gochujang", "wheat"): "Many commercial gochujang pastes contain wheat or barley; check the label",
    ("dashi", "katsuobushi"): "Standard dashi is kombu simmered with bonito (fish) flakes",
    ("miso_soup", "dashi"): "Miso soup is made with dashi",
    ("ponzu", "dashi"): "Ponzu is often made with dashi or bonito",
    ("soy_sauce", "wheat"): "Standard soy sauce is brewed from soybeans and wheat",
    ("tamari", "soybean"): "Tamari is brewed with little or no wheat; many brands are certified gluten-free",
    ("teriyaki_sauce", "soy_sauce"): "Teriyaki is soy sauce reduced with mirin and sugar",
    ("marzipan", "almond"): "Marzipan is almond paste and sugar",
    ("fish_sauce", "anchovy"): "Fish sauce is fermented anchovy and salt",
    ("kimchi", "fish_sauce"): "Most kimchi is seasoned with fish sauce",
    ("kimchi", "shrimp"): "Many kimchi recipes add salted fermented shrimp (saeujeot)",
    ("thai_red_curry_paste", "shrimp_paste"): "Thai curry pastes are traditionally made with shrimp paste (kapi)",
    ("thai_green_curry_paste", "shrimp_paste"): "Thai curry pastes are traditionally made with shrimp paste (kapi)",
    ("laksa_paste", "candlenut"): "Laksa paste is thickened with candlenuts",
    ("hummus", "tahini"): "Hummus is made with tahini (sesame paste)",
    ("baba_ganoush", "tahini"): "Baba ganoush is made with tahini (sesame paste)",
    ("tahini", "sesame"): "Tahini is ground sesame seeds",
    ("hoisin", "sesame"): "Many hoisin sauces contain sesame",
    ("hoisin", "wheat"): "Many hoisin sauces contain wheat flour",
    ("oyster_sauce", "wheat"): "Many oyster sauces are thickened with wheat flour",
    ("miso", "barley"): "Barley miso (mugi miso) contains gluten; rice miso usually doesn't",
    ("marshmallow", "gelatin"): "Marshmallows are set with gelatin (pork or beef)",
    ("panna_cotta", "gelatin"): "Panna cotta is set with gelatin",
    ("korma_sauce", "cashew"): "Korma is thickened with ground cashews",
    ("makhani_sauce", "cashew"): "Many butter chicken sauces are thickened with cashew paste",
    ("french_onion_soup", "beef_broth"): "French onion soup is made with beef stock",
    ("pad_thai", "fish_sauce"): "Pad thai is seasoned with fish sauce",
    ("pad_thai", "peanut"): "Pad thai is served with crushed peanuts",
    ("satay_sauce", "peanut"): "Satay sauce is a peanut sauce",
    ("mole_poblano", "peanut"): "Many mole poblano recipes grind in peanuts",
    ("mole_poblano", "almond"): "Mole poblano is thickened with ground almonds",
    ("romesco", "almond"): "Romesco is thickened with almonds",
    ("gnocchi", "wheat"): "Potato gnocchi are bound with wheat flour",
    ("frangipane", "almond"): "Frangipane is almond cream",
    ("gianduja", "hazelnut"): "Gianduja is chocolate with hazelnut paste",
    ("xo_sauce", "dried_shrimp"): "XO sauce is made from dried shrimp and dried scallop",
    ("laksa_paste", "shrimp_paste"): "Laksa paste is made with shrimp paste (belacan)",
    ("sambal_belacan", "shrimp_paste"): "Sambal belacan is chili pounded with shrimp paste (belacan)",
    ("nuoc_cham", "fish_sauce"): "Nuoc cham is built on fish sauce",
    ("som_tam", "fish_sauce"): "Som tam is dressed with fish sauce",
    ("som_tam", "dried_shrimp"): "Som tam is pounded with dried shrimp",
}

# Composite foods that are a whole dish or a prepared food, not something to invent with.
NOT_FOR_INVENTION = {
    "caesar_dressing", "caesar_salad", "pesto", "dashi", "miso_soup", "ponzu", "teriyaki_sauce", "hoisin",
    "thai_red_curry_paste", "thai_green_curry_paste", "laksa_paste", "sambal_belacan", "nuoc_cham", "pad_thai",
    "som_tam", "xo_sauce", "satay_sauce", "mole_poblano", "romesco", "hummus", "baba_ganoush", "halva",
    "marzipan", "frangipane", "gianduja", "aioli", "hollandaise", "tempura_batter", "gnocchi",
    "marshmallow", "panna_cotta", "korma_sauce", "makhani_sauce", "french_onion_soup",
    "katsuobushi", "shrimp_paste", "dried_shrimp", "candlenut", "gelatin", "lard", "beef_broth", "mirin",
    "soybean", "oyster", "barley", "buckwheat",
}

NON_VEG_CATEGORIES = {"meat", "poultry", "seafood"}
CERTAINTY_RANK = {"always": 2, "often": 1}


def parse_composition() -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for line in COMPOSITION.strip().splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        parent, _, rest = line.partition(":")
        out[parent.strip()] = [(c.rstrip("?"), "often" if c.endswith("?") else "always") for c in rest.split()]
    return out


def composition_notes(parent: str, child: str, certainty: str, names: dict[str, str]) -> str:
    note = EDGE_NOTES.get((parent, child))
    if note:
        return note
    p, c = names.get(parent, parent), names.get(child, child)
    return (f"{c} is a standard ingredient of {p}" if certainty == "always"
            else f"Many recipes or brands of {p} include {c}; check the label")
