"""Hand-verified kitchen staples.

The Ahn et al. (2011) import gives breadth but only heuristic allergen data, so under an allergy filter
those ingredients are treated as unverified. Everyday recipes (carbonara, pesto, Caesar salad, mac and
cheese) need their staples checked by hand, so this table adds them as curated ingredients with
verified allergens. Where an id matches an imported ingredient (milk, macaroni, bacon ...), the curated
row replaces it and keeps that ingredient's molecule and recipe co-occurrence edges.

Allergens follow the US top 9 (milk/dairy, egg, fish, shellfish, tree nuts, peanuts, wheat/gluten, soy,
sesame) plus mustard. Where a product often contains an allergen (oyster sauce, oats, soba) it is listed,
because a false "safe" is worse than a false "check the label".
Format matches ``seed_data.INGREDIENTS``.
"""

STAPLE_INGREDIENTS = """
spaghetti|Spaghetti (wheat pasta)|grain|sweet:.1 malty:.2|chewy|italian|simmering|noodle_base starch_base|gluten|year-round|-|wheaty
macaroni|Macaroni|grain|sweet:.1 malty:.2|chewy|italian|simmering baking|noodle_base starch_base|gluten|year-round|-|wheaty
penne|Penne|grain|sweet:.1 malty:.2|chewy|italian|simmering baking|noodle_base starch_base|gluten|year-round|-|wheaty
gluten_free_pasta|Gluten-free pasta (rice or corn)|grain|sweet:.15|chewy|italian|simmering baking|noodle_base starch_base|-|year-round|-|neutral
couscous|Couscous|grain|nutty:.2 sweet:.15 malty:.2|fluffy|north_african levantine|steaming|grain_base starch_base|gluten|year-round|-|wheaty
udon|Udon noodles|grain|sweet:.15 malty:.2|chewy springy|japanese|simmering stir_frying|noodle_base|gluten|year-round|-|wheaty
soba|Soba noodles|grain|earthy:.4 nutty:.4|chewy|japanese|simmering|noodle_base|gluten|year-round|-|buckwheat
egg_noodle|Egg noodles|grain|sweet:.15 malty:.2 fatty:.2|chewy springy|chinese|simmering stir_frying|noodle_base|gluten egg|year-round|-|wheaty
breadcrumbs|Breadcrumbs|grain|toasty:.6 malty:.3|crunchy|italian french|toasting baking|crunch_element|gluten|year-round|-|toasty
crouton|Croutons|grain|toasty:.7 fatty:.3 malty:.3|crunchy|french italian|toasting baking|crunch_element|gluten|year-round|-|toasty
oats|Rolled oats|grain|nutty:.4 sweet:.2 malty:.3|chewy|nordic|simmering baking|grain_base|gluten|year-round|-|oaty
sugar|Sugar|sweetener|sweet:1|grainy|french italian|caramelizing baking|sweet_component|-|year-round|-|clean sweet
maple_syrup|Maple syrup|sweetener|sweet:1 caramelized:.6 woody:.3|sticky|french nordic|caramelizing|sweet_component|-|year-round|-|caramel, woody
milk|Milk|dairy|sweet:.3 lactic:.7 fatty:.4|silky|french indian italian|simmering|dairy_richness sauce_base|dairy|year-round|-|milky
oat_milk|Oat milk|plant_milk|sweet:.4 malty:.3 fatty:.2|silky|nordic|simmering blending|dairy_richness sauce_base|gluten|year-round|-|oaty
pecorino|Pecorino Romano|dairy|salty:.9 umami:.8 fermented:.5 fatty:.5 funky:.3|crumbly grainy|italian|raw|umami_booster salt_source|dairy|year-round|-|sharp, sheepy
ricotta|Ricotta|dairy|lactic:.7 sweet:.3 fatty:.4|creamy|italian|raw baking|dairy_protein dairy_richness|dairy|year-round|-|milky
cheddar_cheese|Cheddar cheese|dairy|umami:.6 salty:.6 fatty:.7 lactic:.4|firm gooey|french nordic|baking raw|dairy_protein dairy_richness|dairy|year-round|-|sharp, savory
cream_cheese|Cream cheese|dairy|lactic:.7 fatty:.8 sour:.2|creamy smooth|french|raw baking|dairy_richness dessert_base|dairy|year-round|-|milky, tangy
sour_cream|Sour cream|dairy|sour:.5 lactic:.8 fatty:.6|creamy|mexican nordic|raw|dairy_richness acid_component|dairy|year-round|-|tangy
nutritional_yeast|Nutritional yeast|condiment|umami:.9 nutty:.6 salty:.2|crumbly|italian mediterranean|raw|umami_booster salt_source|-|year-round|-|cheesy, nutty
guanciale|Guanciale (cured pork jowl)|meat|fatty:1 salty:.8 meaty:.7 peppery:.2|crispy tender|italian|frying curing|protein_main fat_component|-|year-round|-|porky, rich
pancetta|Pancetta|meat|fatty:.9 salty:.8 meaty:.7|crispy|italian|frying curing|protein_main fat_component|-|year-round|-|porky
bacon|Bacon|meat|smoky:.8 fatty:.9 salty:.8 meaty:.7|crispy|french nordic|frying smoking|protein_main fat_component smoky_accent|-|year-round|-|smoky
chicken_broth|Chicken stock|condiment|umami:.7 meaty:.6 salty:.3|smooth|french chinese|simmering|broth_base|-|year-round|-|savory
vegetable_stock|Vegetable stock|condiment|umami:.5 sweet:.2 herbal:.3|smooth|french italian|simmering|broth_base|-|year-round|-|savory, herbal
anchovy|Anchovies|seafood|umami:1 salty:1 briny:.8 funky:.4|soft|italian spanish mediterranean|curing frying|umami_booster seafood|fish|year-round|-|savory, briny
tuna|Tuna|seafood|umami:.6 meaty:.5 briny:.4|firm tender|japanese mediterranean spanish|searing raw grilling|seafood protein_main|fish|year-round|-|meaty, briny
cod|Cod|seafood|sweet:.3 briny:.4|flaky tender|nordic spanish|poaching baking frying|seafood protein_main|fish|year-round|-|clean, briny
prawn|Prawns|seafood|sweet:.5 briny:.6 umami:.6|snappy|thai spanish indian|grilling stir_frying poaching|seafood protein_main|shellfish|year-round|-|sweet briny
mussel|Mussels|seafood|briny:.9 sweet:.4 umami:.6|tender|french spanish|steaming|seafood protein_main|shellfish|year-round|-|oceanic
worcestershire|Worcestershire sauce|condiment|umami:.8 sour:.5 sweet:.4 fermented:.6 warm_spice:.3|smooth|french|marinating|fermented_seasoning umami_booster|fish|year-round|-|tangy, savory
oyster_sauce|Oyster sauce|condiment|umami:1 sweet:.5 salty:.8 briny:.4|sticky|chinese thai|stir_frying|umami_booster sauce_base|shellfish gluten|year-round|-|savory, briny
capers|Capers|condiment|sour:.6 salty:.8 briny:.5 green:.4|firm|italian mediterranean|raw pickling frying|acid_component salt_source|-|year-round|-|briny, green
mayonnaise|Mayonnaise|condiment|fatty:1 sour:.3|creamy|french spanish|emulsification|emulsion_base fat_component|egg|year-round|-|rich, tangy
dijon_mustard|Dijon mustard|condiment|pungent:.9 sour:.5 spicy:.3|smooth|french|emulsification|emulsion_base acid_component|mustard|year-round|-|sharp
white_wine_vinegar|White wine vinegar|condiment|sour:1 fruity:.3|smooth|french italian spanish|pickling raw|acid_component|-|year-round|-|sharp
romaine|Romaine lettuce|vegetable|green:.8 bitter:.2 sweet:.2|crunchy juicy|mediterranean french mexican|raw grilling|leafy_green|-|year-round|-|green
lettuce|Lettuce|vegetable|green:.7 sweet:.2|crunchy juicy|french vietnamese|raw|leafy_green|-|year-round|-|green
bean_sprouts|Bean sprouts|vegetable|green:.6 sweet:.2|crunchy juicy|chinese thai vietnamese korean|raw stir_frying|crunch_element vegetable_main|-|year-round|-|fresh, green
broccoli|Broccoli|vegetable|green:.7 sulfurous:.4 bitter:.3|crunchy tender|chinese italian|steaming roasting stir_frying|vegetable_main|-|winter|-|green, cabbagey
kale|Kale|vegetable|green:.7 bitter:.5 earthy:.3|chewy crunchy|italian nordic|raw roasting|leafy_green|-|winter|-|green, earthy
celery|Celery|vegetable|green:.8 herbal:.3 salty:.2|crunchy juicy|french italian|raw braising|aromatic_base|-|year-round|-|green, herbal
green_beans|Green beans|vegetable|green:.7 sweet:.3|snappy|french chinese|steaming stir_frying|vegetable_main|-|summer|-|green
pine_nut|Pine nuts|nut|nutty:.8 fatty:.7 resinous:.3 sweet:.2|crunchy|italian levantine|toasting|nut_crunch|tree_nut|year-round|-|resinous, buttery
pecan|Pecans|nut|nutty:.8 sweet:.4 fatty:.8|crunchy|mexican|toasting baking|nut_crunch|tree_nut|autumn|-|buttery
sunflower_seed|Sunflower seeds|seed|nutty:.7 toasty:.4|crunchy|nordic|toasting|nut_crunch|-|year-round|-|toasty
"""

STAPLE_NON_VEGETARIAN = {"worcestershire", "oyster_sauce", "chicken_broth"}

STAPLE_REPLACES = """
pumpkin_seed pine_nut nut_free Toasted pumpkin seeds replace pine nuts in pesto
sunflower_seed pine_nut nut_free Toasted sunflower seeds replace pine nuts
capers anchovy vegan Capers bring the salty, briny hit of anchovy
miso anchovy vegan Miso replaces anchovy's savory depth in dressings
mushroom guanciale vegetarian Seared mushrooms replace guanciale's savory, chewy bites
smoked_paprika guanciale vegetarian Smoked paprika carries the smoky, porky depth of guanciale
mushroom pancetta vegetarian Seared mushrooms replace pancetta
mushroom bacon vegetarian Seared mushrooms replace bacon
tempeh bacon vegan Thin-sliced seared tempeh replaces bacon
nutritional_yeast pecorino vegan Nutritional yeast replaces pecorino's cheesy, salty umami
nutritional_yeast parmesan vegan Nutritional yeast replaces parmesan
nutritional_yeast cheddar_cheese vegan Nutritional yeast gives a cheese sauce its cheesy flavor
gluten_free_pasta spaghetti gluten_free Gluten-free pasta replaces wheat spaghetti
gluten_free_pasta macaroni gluten_free Gluten-free pasta replaces macaroni
gluten_free_pasta penne gluten_free Gluten-free pasta replaces penne
rice_noodles spaghetti gluten_free Rice noodles replace wheat pasta
rice_noodles egg_noodle gluten_free Rice noodles replace egg noodles
rice_noodles udon gluten_free Rice noodles replace udon
quinoa couscous gluten_free Quinoa replaces couscous
oat_milk milk vegan Oat milk replaces milk in sauces and baking
coconut_milk milk vegan Coconut milk replaces milk in sauces and curries
olive_oil cream_cheese vegan Olive oil carries the richness of cream cheese in savory sauces
yogurt sour_cream - Yogurt replaces sour cream
avocado sour_cream vegan Mashed avocado replaces sour cream as a cool, rich topping
avocado mayonnaise egg_free Mashed avocado replaces mayonnaise
vegetable_stock chicken_broth vegetarian Vegetable stock replaces chicken stock
tamarind worcestershire vegan Tamarind carries Worcestershire's tangy-sweet depth
soy_sauce oyster_sauce vegan Soy sauce replaces oyster sauce's salty umami
pumpkin_seed crouton gluten_free Toasted pumpkin seeds replace croutons for crunch
pumpkin_seed breadcrumbs gluten_free Toasted pumpkin seeds replace a breadcrumb topping
walnut pecan - Walnuts replace pecans
pecan walnut - Pecans replace walnuts
prawn shrimp - Prawns and shrimp are interchangeable
shrimp prawn - Prawns and shrimp are interchangeable
romaine lettuce - Romaine replaces other lettuce
lettuce romaine - Other lettuce replaces romaine
nori fish_sauce vegan Nori (or a seaweed broth) carries fish sauce's briny umami, as in vegan fish sauce
"""

STAPLE_DISHES = """
carbonara|Spaghetti carbonara|italian|spaghetti guanciale egg pecorino black_pepper|-
cacio_e_pepe|Cacio e pepe|italian|spaghetti pecorino black_pepper butter|-
pesto|Pesto alla genovese|italian|basil pine_nut parmesan garlic olive_oil|spaghetti
caesar_salad|Caesar salad|italian|romaine anchovy parmesan egg garlic lemon olive_oil dijon_mustard crouton|-
mac_and_cheese|Mac and cheese|french|macaroni cheddar_cheese milk butter|-
"""

# Words that are clearly a food with an allergen (or a meat) but that the graph may not know as an
# ingredient. A recipe mentioning one is checked against it even when nothing in the graph matches.
ALLERGEN_HINTS = {
    "anchov": (["fish"], "fish"), "worcestershire": (["fish"], "fish"), "fish sauce": (["fish"], "fish"),
    "bonito": (["fish"], "fish"), "dashi": (["fish"], "fish"), "sardine": (["fish"], "fish"),
    "mackerel": (["fish"], "fish"), "tuna": (["fish"], "fish"), "salmon": (["fish"], "fish"),
    "prawn": (["shellfish"], "seafood"), "shrimp": (["shellfish"], "seafood"), "crab": (["shellfish"], "seafood"),
    "lobster": (["shellfish"], "seafood"), "scallop": (["shellfish"], "seafood"), "clam": (["shellfish"], "seafood"),
    "mussel": (["shellfish"], "seafood"), "oyster": (["shellfish"], "seafood"), "squid": (["shellfish"], "seafood"),
    "pine nut": (["tree_nut"], None), "pignoli": (["tree_nut"], None), "pecan": (["tree_nut"], None),
    "macadamia": (["tree_nut"], None), "brazil nut": (["tree_nut"], None), "praline": (["tree_nut"], None),
    "marzipan": (["tree_nut"], None), "frangipane": (["tree_nut"], None), "nutella": (["tree_nut", "dairy"], None),
    "pecorino": (["dairy"], None), "parmigiano": (["dairy"], None), "ricotta": (["dairy"], None),
    "mascarpone": (["dairy"], None), "cheese": (["dairy"], None), "ghee": (["dairy"], None),
    "custard": (["dairy", "egg"], None), "aioli": (["egg"], None), "mayo": (["egg"], None),
    "meringue": (["egg"], None), "pasta": (["gluten"], None), "spaghetti": (["gluten"], None),
    "linguine": (["gluten"], None), "fettuccine": (["gluten"], None), "breadcrumb": (["gluten"], None),
    "crouton": (["gluten"], None), "seitan": (["gluten"], None), "tempura": (["gluten"], None),
    "edamame": (["soy"], None), "tofu": (["soy"], None), "halloumi": (["dairy"], None),
    "guanciale": ([], "meat"), "pancetta": ([], "meat"), "prosciutto": ([], "meat"), "chorizo": ([], "meat"),
    "salami": ([], "meat"), "gelatin": ([], "meat"), "lard": ([], "meat"), "bacon": ([], "meat"),
}
