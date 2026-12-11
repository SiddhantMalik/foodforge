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
mascarpone|Mascarpone|dairy|fatty:1 lactic:.5 sweet:.3|creamy silky|italian|raw whipping|dairy_richness dessert_base|dairy|year-round|-|milky
scallion|Scallion (spring onion)|allium|pungent:.5 green:.7 sulfurous:.3|crunchy|chinese japanese korean vietnamese|raw stir_frying|fresh_lift aromatic_base|-|year-round|-|green, oniony
short_grain_rice|Short-grain rice (bomba, sushi rice)|grain|sweet:.2|sticky soft|spanish japanese|simmering steaming|grain_base|-|year-round|-|starchy
fava_bean|Broad beans (fava)|legume|earthy:.5 green:.4 nutty:.3|creamy|levantine north_african sichuan|simmering|plant_protein|-|spring|-|beany
rice_paper|Rice paper (banh trang)|grain|sweet:.1|chewy|vietnamese|raw|starch_base|-|year-round|-|neutral
gai_lan|Gai lan (Chinese broccoli)|vegetable|bitter:.4 green:.7|crunchy|chinese thai|stir_frying|vegetable_main|-|year-round|-|green
achiote|Achiote (annatto)|spice|earthy:.6 smoky:.2|grainy|mexican latin_american|marinating|aromatic_base|-|year-round|-|earthy, peppery
douchi|Douchi (fermented black soybeans)|fermented|umami:.9 salty:.9 fermented:.7|soft|chinese sichuan|fermentation|umami_booster fermented_seasoning|soy|year-round|-|pungent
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
malt_vinegar|Malt vinegar|condiment|sour:.9 malty:.5|smooth|nordic|fermentation|acid_component|-|year-round|-|malty, sharp
roux|Roux|grain|toasty:.4 buttery:.4 malty:.3|smooth|french|frying|sauce_base|-|year-round|-|toasty
bechamel|Bechamel sauce|dairy|lactic:.6 buttery:.5 fatty:.6 warm_spice:.1|creamy smooth|french italian greek|simmering|sauce_base dairy_richness|-|year-round|-|milky
mornay_sauce|Mornay sauce|dairy|lactic:.6 umami:.6 fatty:.7 salty:.4|creamy gooey|french|simmering|sauce_base dairy_richness|-|year-round|-|cheesy
shortcrust_pastry|Shortcrust pastry (pie crust)|grain|buttery:.7 toasty:.4|crumbly flaky|french|baking|pastry_base|-|year-round|-|buttery
filo|Filo (phyllo) pastry|grain|toasty:.5 malty:.2|flaky crispy|greek turkish levantine|baking|pastry_base|-|year-round|-|toasty
egg_pasta|Fresh egg pasta (fettuccine, tagliatelle, lasagne sheets)|grain|sweet:.1 malty:.2 fatty:.2|chewy|italian|simmering baking|noodle_base starch_base|-|year-round|-|wheaty
ramen_noodles|Ramen noodles|grain|malty:.2 sweet:.1|springy chewy|japanese|simmering|noodle_base|-|year-round|-|wheaty
pizza_dough|Pizza dough|grain|malty:.3 toasty:.4|chewy crispy|italian|baking|bread_base|-|year-round|-|yeasty
english_muffin|English muffin|grain|malty:.3 toasty:.4|spongy|french|toasting baking|bread_base|-|year-round|-|toasty
banh_mi_bread|Vietnamese baguette (banh mi bread)|grain|toasty:.5 malty:.2|crispy airy|vietnamese|baking|bread_base|-|year-round|-|toasty
ladyfinger|Ladyfingers (savoiardi)|grain|sweet:.7 toasty:.3 vanilla:.2|airy crispy|italian|baking|dessert_base|-|year-round|-|sweet
cannoli_shell|Cannoli shells|grain|toasty:.6 sweet:.3|crispy|italian|deep_frying|pastry_base crunch_element|-|year-round|-|toasty
fish_batter|Fish and chips batter|grain|toasty:.5 malty:.3|crispy|nordic|deep_frying|crunch_element|-|year-round|-|toasty
glass_noodles|Glass noodles (dangmyeon)|grain|sweet:.1|chewy springy|korean chinese|simmering|noodle_base|-|year-round|-|neutral
garae_tteok|Garae-tteok (rice cakes)|grain|sweet:.2|chewy|korean|simmering|starch_base|-|year-round|-|rice
gyoza_wrapper|Dumpling wrappers (jiaozi, gyoza)|grain|malty:.2|chewy|chinese japanese|steaming frying|pastry_base|-|year-round|-|wheaty
kecap_manis|Kecap manis (sweet soy sauce)|condiment|sweet:.9 umami:.7 salty:.6 caramelized:.5|sticky|indonesian|fermentation reduction|sauce_base umami_booster|-|year-round|-|sweet, savory
shaoxing_wine|Shaoxing wine|beverage|umami:.4 sweet:.3 fermented:.6|smooth|chinese sichuan|fermentation|acid_component|-|year-round|-|sherry-like
crab_stick|Crab sticks (imitation crab, surimi)|seafood|sweet:.5 briny:.4 umami:.4|springy|japanese korean|steaming|seafood|-|year-round|-|sweet, oceanic
eomuk|Eomuk (Korean fish cake)|seafood|umami:.6 briny:.4 sweet:.3|springy chewy|korean|frying|seafood|-|year-round|-|oceanic
nam_phrik_phao|Nam phrik phao (Thai chili jam)|condiment|sweet:.6 spicy:.6 umami:.8 smoky:.4|sticky|thai|frying|heat_source umami_booster|-|year-round|-|roasted chili
massaman_curry_paste|Massaman curry paste|condiment|warm_spice:.8 spicy:.5 umami:.6 aromatic:.7|smooth|thai|blending toasting|aromatic_base|-|year-round|-|spiced
gado_gado_sauce|Gado-gado peanut sauce (bumbu kacang)|condiment|nutty:.9 sweet:.5 spicy:.4 umami:.5|creamy|indonesian|blending|sauce_base|-|year-round|-|peanut, shrimp
nutella|Hazelnut cocoa spread (Nutella)|chocolate|sweet:1 nutty:.7 cocoa:.6 lactic:.2|smooth|italian|blending|dessert_base sweet_component|-|year-round|-|hazelnut, cocoa
nougat|Nougat|sweetener|sweet:.9 nutty:.7 honeyed:.5|chewy|french italian spanish|whipping candying|dessert_base|-|year-round|-|honey, almond
praline|Praline|sweetener|sweet:.9 nutty:.8 caramelized:.8|brittle crunchy|french|candying|dessert_base nut_crunch|-|year-round|-|caramel, nutty
macaron|Macarons|sweetener|sweet:.9 nutty:.6|crispy chewy|french|baking whipping|dessert_base|-|year-round|-|almond
tiramisu|Tiramisu|dairy|sweet:.7 bitter:.4 roasty:.6 fatty:.6 cocoa:.5|creamy airy|italian|whipping|dessert_base|-|year-round|-|coffee, cocoa
baklava|Baklava|sweetener|sweet:1 nutty:.8 buttery:.6 honeyed:.5|flaky crispy|turkish greek levantine|baking|dessert_base|-|year-round|-|honey, nutty
pecan_pie|Pecan pie|sweetener|sweet:1 nutty:.7 caramelized:.6 buttery:.5|gooey crumbly|french|baking|dessert_base|-|autumn|-|caramel, pecan
cannoli|Cannoli|dairy|sweet:.8 lactic:.5 toasty:.4|crispy creamy|italian|deep_frying|dessert_base|-|year-round|-|sweet ricotta
waldorf_salad|Waldorf salad|vegetable|sweet:.5 sour:.3 fatty:.5 nutty:.5|crunchy creamy|french|raw|vegetable_main|-|autumn|-|apple, walnut
carbonara|Spaghetti alla carbonara|grain|umami:.7 salty:.7 fatty:.8 peppery:.5|creamy chewy|italian|simmering emulsification|noodle_base|-|year-round|-|cheesy, porky
fettuccine_alfredo|Fettuccine Alfredo|grain|buttery:.8 umami:.6 salty:.5 fatty:.8|creamy chewy|italian|simmering emulsification|noodle_base|-|year-round|-|buttery, cheesy
lasagne|Lasagne alla bolognese|grain|umami:.8 meaty:.7 lactic:.5 fatty:.6|soft creamy|italian|baking braising|starch_base|-|year-round|-|meaty, cheesy
pizza_margherita|Pizza Margherita|grain|umami:.5 sour:.3 lactic:.5 herbal:.3|chewy gooey|italian|baking|bread_base|-|year-round|-|tomato, basil
mac_and_cheese|Macaroni and cheese|grain|lactic:.6 umami:.6 salty:.5 fatty:.8|creamy gooey|french|baking simmering|starch_base|-|year-round|-|cheesy
moussaka|Moussaka|vegetable|meaty:.7 umami:.6 lactic:.4 warm_spice:.3|soft creamy|greek turkish|baking|vegetable_main|-|year-round|-|spiced lamb
croque_monsieur|Croque monsieur|grain|umami:.6 salty:.6 fatty:.7 toasty:.6|crispy gooey|french|toasting baking|bread_base|-|year-round|-|toasty, cheesy
eggs_benedict|Eggs Benedict|egg|buttery:.8 fatty:.8 salty:.5 sour:.2|soft crispy|french|poaching emulsification|protein_main|-|year-round|-|buttery
gumbo|Gumbo|condiment|umami:.8 smoky:.5 spicy:.4 meaty:.6 toasty:.5|smooth|french|simmering|broth_base|-|year-round|-|dark roux
clam_chowder|New England clam chowder|dairy|briny:.6 lactic:.5 fatty:.6 umami:.5|creamy|french|simmering|broth_base|-|winter|-|briny, milky
fish_and_chips|Fish and chips|seafood|salty:.5 toasty:.6 fatty:.6|crispy flaky|nordic|deep_frying|seafood protein_main|-|year-round|-|fried
bloody_mary|Bloody Mary|beverage|sour:.5 salty:.5 umami:.5 spicy:.4|smooth|french|raw|acid_component|-|year-round|-|tomato, savory
chicken_tikka_masala|Chicken tikka masala|condiment|warm_spice:.7 lactic:.5 sour:.4 fatty:.6|creamy|indian|marinating grilling simmering|sauce_base|-|year-round|-|spiced tomato
dal_makhani|Dal makhani|legume|buttery:.8 earthy:.6 fatty:.7 warm_spice:.5|creamy|indian|simmering|plant_protein|-|year-round|-|buttery lentils
massaman_curry|Massaman curry|condiment|warm_spice:.8 sweet:.5 nutty:.6 fatty:.6|creamy|thai|simmering|sauce_base|-|year-round|-|spiced, peanut
tom_yum|Tom yum|condiment|sour:.9 spicy:.8 aromatic:.8 umami:.6|smooth|thai|simmering|broth_base|-|year-round|-|lemongrass, lime
pad_kra_pao|Pad kra pao (holy basil stir-fry)|condiment|spicy:.8 umami:.7 salty:.6 herbal:.6|tender|thai|stir_frying|protein_main|-|year-round|-|basil, chili
larb|Larb|condiment|sour:.7 spicy:.6 umami:.6 herbal:.7 toasty:.4|tender|thai|stir_frying|protein_main|-|year-round|-|lime, toasted rice
pho|Pho|condiment|umami:.8 warm_spice:.6 meaty:.6 aromatic:.6|smooth|vietnamese|simmering|broth_base|-|year-round|-|star anise, beefy
banh_mi|Banh mi|grain|sour:.4 umami:.5 fatty:.5 herbal:.4|crispy|vietnamese|toasting|bread_base|-|year-round|-|pickled, herbal
kung_pao_chicken|Kung Pao chicken|condiment|spicy:.8 nutty:.6 sweet:.4 umami:.6|tender crunchy|sichuan chinese|stir_frying|protein_main|-|year-round|-|numbing chili
japchae|Japchae|grain|umami:.6 sweet:.4 nutty:.5|chewy|korean|stir_frying|noodle_base|-|year-round|-|sesame
tteokbokki|Tteokbokki|grain|spicy:.8 sweet:.6 umami:.6|chewy|korean|simmering|starch_base|-|year-round|-|chili
bibimbap|Bibimbap|grain|umami:.6 spicy:.5 nutty:.5|soft crispy|korean|steaming|grain_base|-|year-round|-|sesame, chili
gyoza|Gyoza / jiaozi (dumplings)|grain|umami:.7 meaty:.6|chewy crispy|chinese japanese|steaming frying|protein_main|-|year-round|-|savory
ramen|Ramen|grain|umami:.9 salty:.7 meaty:.6 fatty:.5|springy smooth|japanese|simmering|noodle_base broth_base|-|year-round|-|savory broth
nasi_goreng|Nasi goreng|grain|sweet:.5 umami:.7 smoky:.4 spicy:.4|soft|indonesian|stir_frying|grain_base|-|year-round|-|sweet soy
gado_gado|Gado-gado|vegetable|nutty:.8 sweet:.4 spicy:.3|crunchy|indonesian|raw|vegetable_main|-|year-round|-|peanut
french_onion_soup|French onion soup|condiment|umami:.8 sweet:.6 meaty:.5 caramelized:.7|smooth|french|caramelizing simmering|broth_base|-|winter|-|caramelized onion
doubanjiang|Doubanjiang (chili bean paste)|condiment|spicy:.8 umami:.8 salty:.8 fermented:.6|grainy|sichuan chinese|fermentation|fermented_seasoning heat_source|-|year-round|-|chili, fermented
biryani|Biryani|grain|warm_spice:.8 aromatic:.8 fatty:.5|soft|indian|steaming|grain_base|-|year-round|-|spiced rice
chana_masala|Chana masala|legume|warm_spice:.7 sour:.4 spicy:.5|tender|indian|simmering|plant_protein|-|year-round|-|spiced tomato
shakshuka|Shakshuka|egg|sour:.4 spicy:.5 umami:.5 warm_spice:.4|soft|north_african levantine|simmering poaching|protein_main|-|year-round|-|tomato, cumin
guacamole|Guacamole|vegetable|fatty:.8 sour:.5 green:.6 spicy:.3|creamy|mexican|raw|sauce_base|-|year-round|-|lime, avocado
ceviche|Ceviche|seafood|sour:.9 briny:.6 spicy:.4 green:.4|tender|peruvian latin_american|curing raw|seafood protein_main|-|year-round|-|lime, oceanic
greek_salad|Greek salad|vegetable|salty:.6 sour:.4 green:.6 fatty:.5|crunchy crumbly|greek|raw|vegetable_main|-|summer|-|tomato, oregano
tabbouleh|Tabbouleh|vegetable|herbal:.9 sour:.6 green:.8|grainy|levantine|raw|vegetable_main|-|summer|-|parsley, lemon
ratatouille|Ratatouille|vegetable|sweet:.4 herbal:.5 umami:.4|soft|french|simmering|vegetable_main|-|summer|-|tomato, herbs
risotto|Risotto|grain|umami:.6 fatty:.6 lactic:.4|creamy|italian|simmering|grain_base|-|year-round|-|cheesy rice
caprese_salad|Caprese salad|dairy|lactic:.6 sweet:.4 herbal:.5 fatty:.5|soft|italian|raw|vegetable_main|-|summer|-|basil, tomato
cacio_e_pepe|Cacio e pepe|grain|salty:.7 lactic:.6 spicy:.4 fatty:.5|creamy|italian|simmering|noodle_base|-|year-round|-|pecorino, pepper
pancake|Pancakes|grain|sweet:.4 buttery:.5|fluffy soft|french|frying|bread_base|-|year-round|-|buttery
french_toast|French toast|grain|sweet:.5 buttery:.5|soft crispy|french|frying|bread_base|-|year-round|-|eggy, buttery
brownie|Chocolate brownie|chocolate|sweet:.8 bitter:.4 fatty:.6|dense gooey||baking|dessert_base|-|year-round|-|chocolate
beef_stroganoff|Beef Stroganoff|meat|umami:.7 lactic:.5 meaty:.8 sour:.3|tender creamy||simmering|protein_main|-|year-round|-|sour cream, beefy
paella|Paella|grain|umami:.7 aromatic:.5 briny:.4|soft crispy|spanish|simmering|grain_base|-|year-round|-|saffron
apple_pie|Apple pie|fruit|sweet:.8 sour:.3 warm_spice:.4 buttery:.5|flaky soft||baking|dessert_base|-|autumn|-|apple, cinnamon
tacos_al_pastor|Tacos al pastor|meat|spicy:.5 sweet:.4 smoky:.4 meaty:.7|tender|mexican|grilling marinating|protein_main|-|year-round|-|chili, pineapple
falafel|Falafel|legume|earthy:.5 herbal:.6 warm_spice:.4|crispy|levantine|deep_frying|plant_protein|-|year-round|-|herby, cumin
samosa|Samosa|grain|warm_spice:.6 spicy:.4|crispy flaky|indian|deep_frying|pastry_base|-|year-round|-|spiced potato
croissant|Croissant|grain|buttery:.9 sweet:.2 toasty:.4|flaky airy|french|baking|bread_base pastry_base|-|year-round|-|buttery
quiche|Quiche|egg|lactic:.4 fatty:.6 buttery:.5|soft flaky|french|baking|protein_main|-|year-round|-|eggy, buttery
quiche_lorraine|Quiche Lorraine|egg|smoky:.5 meaty:.4 fatty:.6|soft flaky|french|baking|protein_main|-|year-round|-|bacon, eggy
crepe|Crepe|grain|sweet:.3 buttery:.5|soft|french|frying|bread_base|-|year-round|-|buttery
cheesecake|Cheesecake|dairy|sweet:.7 lactic:.7 fatty:.7|creamy dense||baking|dessert_base|-|year-round|-|creamy
chocolate_chip_cookie|Chocolate chip cookie|grain|sweet:.8 buttery:.6|chewy crispy||baking|dessert_base|-|year-round|-|buttery chocolate
naan|Naan|grain|toasty:.5 lactic:.3 buttery:.4|soft chewy|indian|baking|bread_base|-|year-round|-|toasty
mapo_tofu|Mapo tofu|soy|spicy:.9 umami:.8 salty:.6 meaty:.5|silky soft|sichuan chinese|braising|plant_protein|-|year-round|-|numbing chili
california_roll|California roll|grain|sweet:.3 fatty:.5 briny:.3|soft creamy|japanese|raw|grain_base|-|year-round|-|seaweed, avocado
goi_cuon|Goi cuon (fresh spring rolls)|grain|green:.5 sweet:.3 briny:.3|chewy|vietnamese|raw|starch_base|-|year-round|-|fresh, herbal
pad_see_ew|Pad see ew|grain|umami:.7 sweet:.4 salty:.6 smoky:.4|chewy|thai|stir_frying|noodle_base|-|year-round|-|soy, wok smoke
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
worcestershire: anchovy tamarind cane_molasses white_wine_vinegar malt_vinegar? onion garlic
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
# added with sources (see SOURCES)
malt_vinegar: barley
roux: wheat butter?
bechamel: roux butter milk nutmeg
mornay_sauce: bechamel gruyere_cheese? parmesan? egg?
shortcrust_pastry: wheat butter
filo: wheat
egg_pasta: wheat egg
ramen_noodles: wheat
pizza_dough: wheat
english_muffin: wheat
banh_mi_bread: wheat
ladyfinger: egg sugar wheat
cannoli_shell: wheat
fish_batter: wheat
glass_noodles: sweet_potato
garae_tteok: jasmine_rice
gyoza_wrapper: wheat
kecap_manis: soybean jaggery wheat?
shaoxing_wine: jasmine_rice wheat
crab_stick: white_fish wheat? egg? crab?
eomuk: white_fish wheat? onion? carrot?
nam_phrik_phao: chili shallot garlic shrimp_paste tamarind fish_sauce jaggery
massaman_curry_paste: chili shallot garlic shrimp_paste cardamom cinnamon clove cumin coriander_seed
gado_gado_sauce: peanut shrimp_paste chili jaggery garlic
nutella: sugar hazelnut cacao milk soybean
nougat: egg? honey sugar almond? pistachio? hazelnut? walnut?
praline: sugar almond? pecan? hazelnut? cream?
macaron: almond egg sugar butter? cream?
tiramisu: ladyfinger egg sugar coffee mascarpone cacao
baklava: filo walnut? pistachio? butter honey? sugar
pecan_pie: pecan egg butter sugar shortcrust_pastry
cannoli: cannoli_shell ricotta sugar pistachio?
waldorf_salad: celery apple walnut grape mayonnaise
carbonara: spaghetti egg pecorino guanciale black_pepper parmesan?
fettuccine_alfredo: egg_pasta butter parmesan cream?
lasagne: egg_pasta beef tomato onion carrot celery bechamel parmesan
pizza_margherita: pizza_dough tomato mozzarella basil olive_oil
mac_and_cheese: macaroni cheddar_cheese mornay_sauce? milk?
moussaka: eggplant lamb tomato onion bechamel
croque_monsieur: white_bread ham gruyere_cheese bechamel?
eggs_benedict: english_muffin ham egg hollandaise
gumbo: roux okra? onion bell_pepper celery smoked_sausage? chicken? shrimp? crab? oyster?
clam_chowder: clam milk butter potato cured_pork onion cream? wheat?
fish_and_chips: white_fish fish_batter potato beer? malt_vinegar?
bloody_mary: tomato worcestershire
chicken_tikka_masala: chicken yogurt tomato cream? almond? garlic ginger cilantro
dal_makhani: lentils kidney_bean butter cream? ghee tomato garlic ginger
massaman_curry: massaman_curry_paste coconut_milk chicken potato onion peanut fish_sauce? cashew?
tom_yum: lemongrass galangal lime_leaf chili lime fish_sauce nam_phrik_phao? shrimp? milk?
pad_kra_pao: chicken thai_basil chili garlic soy_sauce fish_sauce oyster_sauce? sugar egg?
larb: pork fish_sauce lime jasmine_rice shallot mint cilantro chili
pho: rice_noodles beef_broth beef fish_sauce onion ginger star_anise cinnamon hoisin? lime thai_basil bean_sprouts
banh_mi: banh_mi_bread mayonnaise pork cucumber cilantro carrot radish chili
kung_pao_chicken: chicken peanut chili sichuan_pepper shaoxing_wine garlic ginger scallion
japchae: glass_noodles soy_sauce sesame_oil sugar garlic scallion spinach?
tteokbokki: garae_tteok eomuk gochujang egg? scallion
bibimbap: jasmine_rice spinach bean_sprouts carrot gochujang sesame_oil egg?
gyoza: gyoza_wrapper pork cabbage garlic ginger soy_sauce? rice_vinegar?
ramen: ramen_noodles chicken_broth soy_sauce? miso? egg? nori? scallion
nasi_goreng: jasmine_rice kecap_manis shrimp_paste egg shallot garlic chili
gado_gado: cabbage spinach bean_sprouts tofu tempeh egg gado_gado_sauce
doubanjiang: fava_bean chili soybean? wheat
biryani: basmati chicken? yogurt? ghee?
chana_masala: chickpeas onion garlic ginger chili tomato
shakshuka: egg tomato olive_oil bell_pepper onion garlic cumin smoked_paprika feta?
guacamole: avocado lime cilantro onion chili sour_cream? tomato?
ceviche: white_fish lime onion chili cilantro shrimp?
greek_salad: tomato cucumber onion feta olive oregano olive_oil
tabbouleh: parsley bulgur tomato mint onion olive_oil lemon
ratatouille: tomato onion garlic zucchini eggplant bell_pepper olive_oil thyme?
risotto: arborio onion white_wine chicken_broth? butter parmesan
caprese_salad: mozzarella tomato basil olive_oil
cacio_e_pepe: spaghetti pecorino black_pepper
pancake: wheat egg milk butter?
french_toast: white_bread egg milk? butter?
brownie: wheat butter egg sugar dark_chocolate walnut?
beef_stroganoff: beef sour_cream dijon_mustard? roux? onion? mushroom?
paella: short_grain_rice saffron olive_oil tomato? chicken? shrimp? mussel? squid?
apple_pie: shortcrust_pastry apple sugar lemon? cinnamon? egg?
tacos_al_pastor: pork corn_tortilla pineapple chili achiote onion cilantro
falafel: chickpeas fava_bean? parsley scallion garlic cumin coriander_seed wheat? tahini?
samosa: wheat potato peas onion vegetable_oil
croissant: wheat butter sugar
quiche: shortcrust_pastry egg milk? cream? gruyere_cheese?
quiche_lorraine: quiche bacon
crepe: wheat egg milk butter buckwheat?
cheesecake: cream_cheese sugar egg? cream? wheat?
chocolate_chip_cookie: wheat butter sugar egg dark_chocolate walnut? milk?
naan: wheat yogurt ghee milk? butter?
mapo_tofu: tofu doubanjiang douchi beef chili sichuan_pepper garlic ginger scallion
california_roll: short_grain_rice nori cucumber avocado crab_stick sesame?
goi_cuon: rice_paper shrimp pork rice_noodles hoisin? peanut? nuoc_cham?
pad_see_ew: rice_noodles soy_sauce egg garlic gai_lan tofu? chicken?
"""


# Where each composite's recipe comes from: the Wikipedia article that describes its standard ingredients.
# Every MADE_WITH edge out of a composite carries this URL as ``source_url``; the edges added on
# 2026-12-11 were each checked against the article text that day (see EDGE_NOTES for the exact claim).
W = "https://en.wikipedia.org/wiki/"
SOURCES = {
    "worcestershire": W + "Worcestershire_sauce",
    "fish_sauce": W + "Fish_sauce",
    "oyster_sauce": W + "Oyster_sauce",
    "soy_sauce": W + "Soy_sauce",
    "tamari": W + "Tamari",
    "miso": W + "Miso",
    "gochujang": W + "Gochujang",
    "kimchi": W + "Kimchi",
    "tahini": W + "Tahini",
    "mayonnaise": W + "Mayonnaise",
    "crouton": W + "Crouton",
    "breadcrumbs": W + "Breadcrumbs",
    "panko": W + "Breadcrumbs#Panko",
    "spaghetti": W + "Spaghetti",
    "macaroni": W + "Macaroni",
    "penne": W + "Penne",
    "udon": W + "Udon",
    "couscous": W + "Couscous",
    "egg_noodle": W + "Noodles#Egg",
    "soba": W + "Soba",
    "sourdough": W + "Sourdough",
    "flatbread": W + "Flatbread",
    "oat_milk": W + "Oat_milk",
    "caesar_dressing": W + "Caesar_salad",
    "caesar_salad": W + "Caesar_salad",
    "pesto": W + "Pesto",
    "dashi": W + "Dashi",
    "miso_soup": W + "Miso_soup",
    "ponzu": W + "Ponzu",
    "teriyaki_sauce": W + "Teriyaki",
    "hoisin": W + "Hoisin_sauce",
    "thai_red_curry_paste": W + "Red_curry",
    "thai_green_curry_paste": W + "Green_curry",
    "laksa_paste": W + "Laksa",
    "sambal_belacan": W + "Sambal",
    "nuoc_cham": W + "N%C6%B0%E1%BB%9Bc_ch%E1%BA%A5m",
    "pad_thai": W + "Pad_thai",
    "som_tam": W + "Green_papaya_salad",
    "xo_sauce": W + "XO_sauce",
    "satay_sauce": W + "Peanut_sauce",
    "mole_poblano": W + "Mole_(sauce)#Puebla",
    "romesco": W + "Romesco",
    "hummus": W + "Hummus",
    "baba_ganoush": W + "Baba_ghanoush",
    "halva": W + "Halva",
    "marzipan": W + "Marzipan",
    "frangipane": W + "Frangipane",
    "gianduja": W + "Gianduja",
    "aioli": W + "Aioli",
    "hollandaise": W + "Hollandaise_sauce",
    "tempura_batter": W + "Tempura",
    "gnocchi": W + "Gnocchi",
    "marshmallow": W + "Marshmallow",
    "panna_cotta": W + "Panna_cotta",
    "korma_sauce": W + "Korma",
    "makhani_sauce": W + "Butter_chicken",
    "french_onion_soup": W + "French_onion_soup",
    "malt_vinegar": W + "Vinegar#Malt",
    "roux": W + "Roux",
    "bechamel": W + "B%C3%A9chamel_sauce",
    "mornay_sauce": W + "Mornay_sauce",
    "shortcrust_pastry": W + "Shortcrust_pastry",
    "filo": W + "Filo",
    "egg_pasta": W + "Pasta",
    "ramen_noodles": W + "Ramen",
    "pizza_dough": W + "Neapolitan_pizza",
    "english_muffin": W + "English_muffin",
    "banh_mi_bread": W + "B%C3%A1nh_m%C3%AC",
    "ladyfinger": W + "Ladyfingers_(biscuits)",
    "cannoli_shell": W + "Cannoli",
    "fish_batter": W + "Fish_and_chips",
    "glass_noodles": W + "Glass_noodles",
    "garae_tteok": W + "Garae-tteok",
    "gyoza_wrapper": W + "Jiaozi",
    "kecap_manis": W + "Sweet_soy_sauce",
    "shaoxing_wine": W + "Shaoxing_wine",
    "crab_stick": W + "Crab_stick",
    "eomuk": W + "Fishcake#Korea",
    "nam_phrik_phao": W + "Nam_phrik_phao",
    "massaman_curry_paste": W + "Massaman_curry",
    "gado_gado_sauce": W + "Gado-gado",
    "nutella": W + "Nutella",
    "nougat": W + "Nougat",
    "praline": W + "Praline_(nut_confection)",
    "macaron": W + "Macaron",
    "tiramisu": W + "Tiramisu",
    "baklava": W + "Baklava",
    "pecan_pie": W + "Pecan_pie",
    "cannoli": W + "Cannoli",
    "waldorf_salad": W + "Waldorf_salad",
    "carbonara": W + "Carbonara",
    "fettuccine_alfredo": W + "Fettuccine_Alfredo",
    "lasagne": W + "Lasagna",
    "pizza_margherita": W + "Pizza_Margherita",
    "mac_and_cheese": W + "Macaroni_and_cheese",
    "moussaka": W + "Moussaka",
    "croque_monsieur": W + "Croque_monsieur",
    "eggs_benedict": W + "Eggs_Benedict",
    "gumbo": W + "Gumbo",
    "clam_chowder": W + "Clam_chowder",
    "fish_and_chips": W + "Fish_and_chips",
    "bloody_mary": W + "Bloody_Mary_(cocktail)",
    "chicken_tikka_masala": W + "Chicken_tikka_masala",
    "dal_makhani": W + "Dal_makhani",
    "massaman_curry": W + "Massaman_curry",
    "tom_yum": W + "Tom_yum",
    "pad_kra_pao": W + "Phat_kaphrao",
    "larb": W + "Larb",
    "pho": W + "Pho",
    "banh_mi": W + "B%C3%A1nh_m%C3%AC",
    "kung_pao_chicken": W + "Kung_Pao_chicken",
    "japchae": W + "Japchae",
    "tteokbokki": W + "Tteokbokki",
    "bibimbap": W + "Bibimbap",
    "gyoza": W + "Jiaozi",
    "ramen": W + "Ramen",
    "nasi_goreng": W + "Nasi_goreng",
    "gado_gado": W + "Gado-gado",
    "doubanjiang": W + "Doubanjiang",
    "biryani": W + "Biryani",
    "chana_masala": W + "Chana_masala",
    "shakshuka": W + "Shakshouka",
    "guacamole": W + "Guacamole",
    "ceviche": W + "Ceviche",
    "greek_salad": W + "Greek_salad",
    "tabbouleh": W + "Tabbouleh",
    "ratatouille": W + "Ratatouille",
    "risotto": W + "Risotto",
    "caprese_salad": W + "Caprese_salad",
    "cacio_e_pepe": W + "Cacio_e_pepe",
    "pancake": W + "Pancake",
    "french_toast": W + "French_toast",
    "brownie": W + "Chocolate_brownie",
    "beef_stroganoff": W + "Beef_Stroganoff",
    "paella": W + "Paella",
    "apple_pie": W + "Apple_pie",
    "tacos_al_pastor": W + "Al_pastor",
    "falafel": W + "Falafel",
    "samosa": W + "Samosa",
    "croissant": W + "Croissant",
    "quiche": W + "Quiche",
    "quiche_lorraine": W + "Quiche",
    "crepe": W + "Cr%C3%AApe",
    "cheesecake": W + "Cheesecake",
    "chocolate_chip_cookie": W + "Chocolate_chip_cookie",
    "naan": W + "Naan",
    "mapo_tofu": W + "Mapo_tofu",
    "california_roll": W + "California_roll",
    "goi_cuon": W + "G%E1%BB%8Fi_cu%E1%BB%91n",
    "pad_see_ew": W + "Pad_see_ew",
}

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
    ("worcestershire", "malt_vinegar"): "UK and Canadian Lea & Perrins use malt vinegar (from barley) where the US version uses distilled white vinegar",
    ("malt_vinegar", "barley"): "Malt vinegar is made from ale brewed from malted barley",
    ("roux", "wheat"): "A roux is flour cooked in fat",
    ("roux", "butter"): "Roux fat is often butter (traditionally lard in some cuisines)",
    ("bechamel", "roux"): "Bechamel is a white sauce made from a roux of butter and flour, heated in milk or cream",
    ("bechamel", "milk"): "Bechamel is a roux heated in milk or cream",
    ("mornay_sauce", "bechamel"): "Mornay sauce is bechamel with grated cheese",
    ("mornay_sauce", "gruyere_cheese"): "Gruyere is one of the usual Mornay cheeses",
    ("mornay_sauce", "parmesan"): "Parmesan is one of the usual Mornay cheeses",
    ("mornay_sauce", "egg"): "Mornay is often enriched with egg yolk",
    ("ladyfinger", "egg"): "Ladyfingers are egg-based sponge biscuits",
    ("ladyfinger", "wheat"): "Ladyfingers are folded with flour",
    ("tiramisu", "ladyfinger"): "Traditional tiramisu contains ladyfingers (savoiardi)",
    ("tiramisu", "mascarpone"): "Traditional tiramisu contains mascarpone",
    ("tiramisu", "egg"): "Traditional tiramisu contains egg yolks",
    ("baklava", "filo"): "Baklava is a layered pastry of filo",
    ("baklava", "walnut"): "Baklava is filled with chopped nuts (walnuts are common)",
    ("baklava", "pistachio"): "Baklava is filled with chopped nuts (pistachios are common)",
    ("kecap_manis", "soybean"): "Kecap manis is fermented black soybeans with roasted grain and palm sugar",
    ("kecap_manis", "wheat"): "Kecap manis is brewed with a roasted grain, often wheat; check the label",
    ("shaoxing_wine", "wheat"): "Shaoxing wine is fermented with a wheat-based starter",
    ("crab_stick", "white_fish"): "Crab sticks are surimi, pulverised white fish (usually Alaska pollock)",
    ("crab_stick", "wheat"): "Wheat is often mixed in as a filler",
    ("crab_stick", "egg"): "Egg white is sometimes added as a binder",
    ("crab_stick", "crab"): "Crab sticks usually contain no crab, but some add crab extract; check the label",
    ("eomuk", "white_fish"): "Eomuk is mainly Alaska pollock or golden threadfin bream",
    ("eomuk", "wheat"): "Eomuk needs flour, usually wheat flour",
    ("nam_phrik_phao", "shrimp_paste"): "Nam phrik phao contains fermented shrimp",
    ("nam_phrik_phao", "fish_sauce"): "Nam phrik phao contains fish sauce",
    ("tom_yum", "nam_phrik_phao"): "Most tom yum is seasoned with nam phrik phao",
    ("tom_yum", "fish_sauce"): "Tom yum is finished with fish sauce and lime",
    ("tom_yum", "shrimp"): "Tom yum kung, the prawn version, is the most popular",
    ("tom_yum", "milk"): "Creamy tom yum (nam khon) adds evaporated milk",
    ("massaman_curry_paste", "shrimp_paste"): "Massaman paste contains shrimp paste (vegetarian versions replace it)",
    ("massaman_curry", "peanut"): "Massaman curry is usually made with peanuts",
    ("massaman_curry", "massaman_curry_paste"): "Massaman curry is built on massaman paste fried in coconut cream",
    ("chicken_tikka_masala", "yogurt"): "The chicken is marinated in spices and yoghurt",
    ("chicken_tikka_masala", "cream"): "Many recipes add cream to the sauce",
    ("chicken_tikka_masala", "almond"): "Some recipes add ground almonds",
    ("tteokbokki", "eomuk"): "Tteokbokki is often paired with eomuk (fish cakes)",
    ("tteokbokki", "gochujang"): "Spicy tteokbokki is seasoned with gochujang",
    ("kung_pao_chicken", "peanut"): "Kung Pao chicken is made with peanuts",
    ("kung_pao_chicken", "shaoxing_wine"): "The marinade uses Shaoxing wine",
    ("japchae", "soy_sauce"): "Japchae is seasoned with soy sauce and sesame oil",
    ("japchae", "sesame_oil"): "Japchae is seasoned with soy sauce and sesame oil",
    ("banh_mi", "mayonnaise"): "Banh mi is dressed with mayonnaise",
    ("banh_mi", "banh_mi_bread"): "Banh mi is a baguette sandwich",
    ("banh_mi_bread", "wheat"): "The Vietnamese baguette is wheat flour, often mixed with rice flour",
    ("pho", "fish_sauce"): "Fish sauce is added to the pho broth toward the end",
    ("pho", "hoisin"): "Southern-style pho is served with hoisin",
    ("nutella", "hazelnut"): "Nutella is made from sugar, palm oil, hazelnuts, cocoa and skimmed milk powder",
    ("nutella", "milk"): "Nutella contains skimmed milk powder and whey",
    ("nutella", "soybean"): "Nutella contains soy lecithin",
    ("nougat", "egg"): "Traditional nougat is whipped egg white with sugar or honey (some regional versions skip egg)",
    ("praline", "almond"): "Pralines are usually made with almonds, pecans or hazelnuts",
    ("macaron", "almond"): "Macarons are made with almond meal and egg white",
    ("macaron", "egg"): "Macarons are made with almond meal and egg white",
    ("waldorf_salad", "walnut"): "Waldorf salad is celery, apples, walnuts and grapes",
    ("waldorf_salad", "mayonnaise"): "Waldorf salad is dressed in mayonnaise",
    ("carbonara", "egg"): "Carbonara is made with cured pork, hard cheese, eggs, salt and black pepper",
    ("carbonara", "pecorino"): "Carbonara cheese is usually pecorino romano",
    ("fettuccine_alfredo", "egg_pasta"): "Alfredo is made with ribbons of egg pasta",
    ("fettuccine_alfredo", "cream"): "Outside Italy, cream is often added",
    ("egg_pasta", "egg"): "Northern Italian fresh pasta dough is made with flour and eggs",
    ("lasagne", "bechamel"): "Lasagne alla bolognese is layered with ragu and bechamel",
    ("pizza_margherita", "mozzarella"): "Pizza Margherita is topped with mozzarella",
    ("pizza_margherita", "pizza_dough"): "Neapolitan dough is type 00 or 0 (wheat) flour, water, salt and yeast",
    ("mac_and_cheese", "mornay_sauce"): "The cheese is often added as a Mornay sauce",
    ("mac_and_cheese", "cheddar_cheese"): "The cheese sauce is most commonly cheddar",
    ("moussaka", "bechamel"): "Greek moussaka is topped with a bechamel sauce",
    ("croque_monsieur", "bechamel"): "Some brasseries add bechamel",
    ("croque_monsieur", "gruyere_cheese"): "Croque monsieur is usually made with Gruyere",
    ("eggs_benedict", "hollandaise"): "Eggs Benedict is topped with hollandaise",
    ("eggs_benedict", "english_muffin"): "Eggs Benedict is served on an English muffin",
    ("english_muffin", "wheat"): "English muffins are wheat flour and yeast",
    ("gumbo", "roux"): "Roux is the most popular gumbo thickener",
    ("gumbo", "shrimp"): "Seafood gumbo typically includes shrimp",
    ("gumbo", "crab"): "Seafood gumbo typically includes crab meat",
    ("gumbo", "oyster"): "Seafood gumbo sometimes includes oysters",
    ("clam_chowder", "clam"): "New England clam chowder is made with milk, butter, potatoes, salt pork, onion and clams",
    ("clam_chowder", "milk"): "New England clam chowder is milk- or cream-based",
    ("clam_chowder", "wheat"): "Flour can thicken it, and oyster crackers are common",
    ("fish_and_chips", "fish_batter"): "The fish is fried in a flour batter",
    ("fish_and_chips", "malt_vinegar"): "Malt vinegar is the common condiment",
    ("fish_and_chips", "beer"): "Some recipes use a beer batter",
    ("bloody_mary", "worcestershire"): "A Bloody Mary is vodka and tomato juice with Worcestershire sauce",
    ("dal_makhani", "butter"): "Dal makhani includes butter and cream",
    ("dal_makhani", "cream"): "Dal makhani includes butter and cream (some use yogurt)",
    ("bibimbap", "gochujang"): "Bibimbap is served with gochujang",
    ("bibimbap", "sesame_oil"): "South Korean bibimbap adds sesame oil",
    ("gyoza", "gyoza_wrapper"): "Jiaozi and gyoza are a filling wrapped in rolled dough",
    ("gyoza", "soy_sauce"): "They are served with a soy sauce and vinegar dip",
    ("gyoza_wrapper", "wheat"): "Dumpling wrappers are a flour-and-water dough",
    ("ramen", "ramen_noodles"): "Ramen uses chukamen noodles",
    ("ramen_noodles", "wheat"): "Ramen noodles are wheat flour, salt, water and kansui",
    ("ramen", "soy_sauce"): "Shoyu tare adds soy sauce",
    ("ramen", "miso"): "Miso ramen uses a large amount of miso",
    ("nasi_goreng", "kecap_manis"): "Most Indonesian nasi goreng uses ample kecap manis",
    ("nasi_goreng", "shrimp_paste"): "Shrimp paste (terasi) is ground into the seasoning",
    ("gado_gado", "gado_gado_sauce"): "Gado-gado is dressed with peanut sauce",
    ("gado_gado_sauce", "shrimp_paste"): "Terasi (shrimp paste) is a main ingredient of the peanut sauce",
    ("gado_gado_sauce", "peanut"): "Gado-gado sauce is a peanut sauce",
    ("pad_kra_pao", "fish_sauce"): "Main seasonings: soy sauce, fish sauce, oyster sauce (optional), sugar and chili",
    ("pad_kra_pao", "soy_sauce"): "Main seasonings: soy sauce, fish sauce, oyster sauce (optional), sugar and chili",
    ("pad_kra_pao", "oyster_sauce"): "Oyster sauce is an optional seasoning",
    ("larb", "fish_sauce"): "Larb is flavoured with fish sauce, lime juice and roasted ground rice",
    ("pecan_pie", "pecan"): "Pecan pie is pecans in a filling of eggs, butter and sugar",
    ("cannoli", "ricotta"): "Cannoli are filled with sweetened ricotta",
    ("cannoli", "pistachio"): "In Catania, chopped pistachios go into the filling",
    ("cannoli", "cannoli_shell"): "Cannoli are tubes of fried pastry dough",
    ("shortcrust_pastry", "wheat"): "Shortcrust pastry is flour and fat",
    ("filo", "wheat"): "Filo is a thin unleavened wheat-flour dough",
    ("doubanjiang", "wheat"): "Doubanjiang is made from fermented broad beans, chili, soybeans, salt and wheat flour",
    ("mapo_tofu", "doubanjiang"): "Mapo tofu is set in a sauce of doubanjiang (chili bean paste)",
    ("mapo_tofu", "douchi"): "Douchi (fermented black soybeans) is a standard seasoning of mapo tofu",
    ("biryani", "yogurt"): "Most biryanis marinate the meat in yoghurt; check with the cook",
    ("biryani", "ghee"): "Biryani is commonly layered with ghee; check with the cook",
    ("ceviche", "shrimp"): "Ceviche is made from raw fish or shellfish cured in citrus",
    ("shakshuka", "feta"): "Some versions add sheep or feta cheese",
    ("guacamole", "sour_cream"): "Sour cream is a non-traditional addition in some recipes",
    ("risotto", "butter"): "Risotto is finished (mantecatura) with butter and Parmesan",
    ("risotto", "parmesan"): "Risotto is finished (mantecatura) with butter and Parmesan",
    ("beef_stroganoff", "sour_cream"): "Stroganoff is beef in a sauce with smetana (sour cream)",
    ("beef_stroganoff", "roux"): "The original recipe thickens the sauce with a flour roux",
    ("beef_stroganoff", "dijon_mustard"): "The original recipe seasons the sauce with mustard",
    ("paella", "shrimp"): "Seafood paella (paella de marisco) uses shellfish; Valencian paella uses chicken and rabbit",
    ("paella", "mussel"): "Seafood paella (paella de marisco) uses shellfish; Valencian paella uses chicken and rabbit",
    ("paella", "squid"): "Seafood paella (paella de marisco) uses shellfish; Valencian paella uses chicken and rabbit",
    ("apple_pie", "shortcrust_pastry"): "Apple pie is baked in a shortcrust pastry case",
    ("falafel", "tahini"): "Falafel is usually served with tahini sauce",
    ("falafel", "wheat"): "Some recipes bind the mixture with flour",
    ("samosa", "wheat"): "The pastry is made from maida (refined wheat flour)",
    ("croissant", "butter"): "Croissant dough is laminated with butter",
    ("quiche", "shortcrust_pastry"): "A quiche has a pastry case",
    ("quiche", "milk"): "The filling is eggs with milk, cream, or both",
    ("quiche", "cream"): "The filling is eggs with milk, cream, or both",
    ("quiche_lorraine", "quiche"): "Quiche Lorraine is a quiche with bacon or lardons",
    ("cheesecake", "wheat"): "The base is usually crushed biscuits, graham crackers or pastry (wheat)",
    ("chocolate_chip_cookie", "walnut"): "Some recipes add chopped walnuts to the dough",
    ("brownie", "walnut"): "Brownies often include nuts",
    ("naan", "yogurt"): "Naan dough is made with yoghurt and ghee",
    ("naan", "ghee"): "Naan dough is made with yoghurt and ghee",
    ("california_roll", "crab_stick"): "California rolls use imitation crab (surimi sticks)",
    ("california_roll", "sesame"): "Often topped with sesame seeds or roe",
    ("goi_cuon", "hoisin"): "Served with a hoisin-style dipping sauce topped with ground peanuts",
    ("goi_cuon", "peanut"): "The dipping sauce is topped with ground peanuts, or a peanut sauce is used",
    ("goi_cuon", "nuoc_cham"): "Nuoc cham (a fish-sauce dip) is another standard dipping sauce",
    ("goi_cuon", "shrimp"): "Goi cuon traditionally contain pork, prawns, vegetables and rice vermicelli",
    ("pad_see_ew", "soy_sauce"): "Pad see ew is seasoned with dark and light soy sauce",
    ("crepe", "milk"): "Crepe batter is wheat flour, eggs, milk and butter",
    ("pancake", "milk"): "A pancake batter is flour, eggs and milk",
    ("cacio_e_pepe", "pecorino"): "Cacio e pepe is pasta with Pecorino Romano and black pepper",
    ("greek_salad", "feta"): "Greek salad is topped with feta",
    ("tabbouleh", "bulgur"): "Tabbouleh is parsley with bulgur wheat",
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
    "malt_vinegar", "roux", "bechamel", "mornay_sauce", "shortcrust_pastry", "filo", "egg_pasta", "ramen_noodles", "pizza_dough", "english_muffin", "banh_mi_bread", "ladyfinger", "cannoli_shell", "fish_batter", "glass_noodles", "garae_tteok", "gyoza_wrapper", "kecap_manis", "shaoxing_wine", "crab_stick", "eomuk", "nam_phrik_phao", "massaman_curry_paste", "gado_gado_sauce", "nutella", "nougat", "praline", "macaron", "tiramisu", "baklava", "pecan_pie", "cannoli", "waldorf_salad", "carbonara", "fettuccine_alfredo", "lasagne", "pizza_margherita", "mac_and_cheese", "moussaka", "croque_monsieur", "eggs_benedict", "gumbo", "clam_chowder", "fish_and_chips", "bloody_mary", "chicken_tikka_masala", "dal_makhani", "massaman_curry", "tom_yum", "pad_kra_pao", "larb", "pho", "banh_mi", "kung_pao_chicken", "japchae", "tteokbokki", "bibimbap", "gyoza", "ramen", "nasi_goreng", "gado_gado",
    "doubanjiang", "biryani", "chana_masala", "shakshuka", "guacamole", "ceviche", "greek_salad", "tabbouleh", "ratatouille", "risotto", "caprese_salad", "cacio_e_pepe", "pancake", "french_toast", "brownie", "beef_stroganoff", "paella", "apple_pie", "tacos_al_pastor", "falafel", "samosa", "croissant", "quiche", "quiche_lorraine", "crepe", "cheesecake", "chocolate_chip_cookie", "naan", "mapo_tofu", "california_roll", "goi_cuon", "pad_see_ew", "rice_paper", "douchi",
}

# wave 3: the dev half of the Wiki-150 benchmark (see app/composites_wave3.py)
from . import composites_wave3 as _w3  # noqa: E402

BASE_INGREDIENTS += _w3.BASE
COMPOSITE_INGREDIENTS += _w3.COMPOSITES
SOURCES.update(_w3.SOURCES)
NOT_FOR_INVENTION |= {r.split("|")[0] for r in _w3.COMPOSITES.strip().splitlines()} | {"cassava", "grape_leaf"}

NON_VEG_CATEGORIES = {"meat", "poultry", "seafood"}
CERTAINTY_RANK = {"always": 2, "often": 1}


def parse_composition() -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for line in (COMPOSITION + "\n" + _w3.COMPOSITION + "\n" + _w3.EXTEND + "\n" + _w3.POST_BENCHMARK).strip().splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        parent, _, rest = line.partition(":")
        kids = out.setdefault(parent.strip(), [])  # a later line for the same parent adds parts
        for c in rest.split():
            if c.rstrip("?") not in {k for k, _ in kids}:
                kids.append((c.rstrip("?"), "often" if c.endswith("?") else "always"))
    return out


def composition_notes(parent: str, child: str, certainty: str, names: dict[str, str]) -> str:
    note = EDGE_NOTES.get((parent, child))
    if note:
        return note
    p, c = names.get(parent, parent), names.get(child, child)
    return (f"{c} is a standard ingredient of {p}" if certainty == "always"
            else f"Many recipes or brands of {p} include {c}; check the label")
