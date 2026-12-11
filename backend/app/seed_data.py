"""Curated FoodForge seed ontology.

The data is written as compact text tables so the whole culinary graph can be
reviewed at a glance. ``build_seed_graph()`` turns it into nodes and edges with
full metadata, and ``scripts/seed_graph.py`` writes those into Relate.

Evidence policy
---------------
* Ingredient -> compound links use only widely documented aroma or taste
  compounds and are tagged ``documented``. Where a compound is
  cultivar-dependent or a precursor, the notes say so.
* Ingredient pairings and dish memberships are ``culinary`` knowledge: classic,
  widely used combinations, not chemistry claims.
* Flavor balance and complement rules are ``principle`` edges (cooking
  heuristics).
* SHARES_COMPOUND_WITH edges are ``derived``. They implement the food-pairing
  hypothesis (shared compounds suggest compatibility). Ahn et al. (2011) found
  support for it in Western cuisines but not in East Asian ones, so FoodForge
  treats it as a hint, never as proof.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from .ontology import COMPONENTS, DIETS
from .composites import (ALLERGENS, BASE_INGREDIENTS, CERTAINTY_RANK, COMPOSITE_INGREDIENTS, NON_VEG_CATEGORIES,
                         NOT_FOR_INVENTION, COMPOSITE_REPLACES, SOURCES, composition_notes, parse_composition)
from .staples import STAPLE_DISHES, STAPLE_INGREDIENTS, STAPLE_NON_VEGETARIAN, STAPLE_REPLACES

SOURCE = "FoodForge curated ontology v1"

# ---------------------------------------------------------------- flavors
# id | name | kind (taste/sensation/aroma) | description
FLAVORS = """
sweet|Sweet|taste|Sugars; rounds acidity and bitterness
sour|Sour|taste|Acidity; brightens and cuts richness
salty|Salty|taste|Sodium; amplifies flavor and suppresses bitterness
bitter|Bitter|taste|Bitterness; adds depth and contrast
umami|Umami|taste|Savory taste of glutamate and nucleotides
spicy|Spicy (heat)|sensation|Chili heat (capsaicinoids)
pungent|Pungent|sensation|Sharp nasal heat of alliums, mustard, ginger
cooling|Cooling|sensation|Mint-like freshness
astringent|Astringent|sensation|Drying, puckering mouthfeel (tannins)
fatty|Fatty / rich|sensation|Richness that coats the palate
floral|Floral|aroma|Flower-like aromas
earthy|Earthy|aroma|Soil, forest-floor, root aromas
smoky|Smoky|aroma|Smoke and char aromas
fermented|Fermented|aroma|Funk and depth produced by microbes
aromatic|Aromatic|aroma|Intensely fragrant, perfumed
citrusy|Citrusy|aroma|Citrus-peel aromas
herbal|Herbal|aroma|Fresh or dried herb aromas
nutty|Nutty|aroma|Nut-like aromas
toasty|Toasty / roasted|aroma|Maillard roast aromas
caramelized|Caramelized|aroma|Cooked-sugar aromas
fruity|Fruity|aroma|Ripe fruit aromas
tropical|Tropical|aroma|Mango, pineapple, passionfruit-like aromas
buttery|Buttery|aroma|Dairy-fat aromas
warm_spice|Warm spice|aroma|Cinnamon, clove, cardamom warmth
peppery|Peppery|aroma|Black-pepper sharpness
resinous|Resinous / piney|aroma|Pine, resin, terpene aromas
green|Green / vegetal|aroma|Fresh-cut, grassy, vegetal aromas
briny|Briny / oceanic|aroma|Sea, seaweed, brine aromas
lactic|Lactic / milky|aroma|Fresh dairy and cultured-milk notes
malty|Malty|aroma|Grain and malt aromas
sulfurous|Sulfurous|aroma|Allium and brassica sulfur notes
anise|Anise / licorice|aroma|Anethole-type sweet aniseed aromas
woody|Woody|aroma|Bark, wood and dry-spice aromas
cocoa|Cocoa|aroma|Chocolate aromas
roasty|Roasty (coffee)|aroma|Dark roast aromas
vanilla|Vanilla|aroma|Vanillin-type sweet aromas
honeyed|Honeyed|aroma|Honey-like sweet floral aromas
meaty|Meaty|aroma|Savory cooked-meat aromas
funky|Funky|aroma|Pungent fermented / aged aromas
camphor|Camphor / cooling-resin|aroma|Eucalyptus-like aromas
"""

# Flavor relationships (culinary principles / heuristics)
FLAVOR_BALANCES = """
sour sweet 0.95 Acid cuts sweetness; sweetness softens acid
sour fatty 0.9 Acid cuts through richness
salty bitter 0.85 Salt suppresses bitterness
sweet bitter 0.85 Sweetness tempers bitterness
sweet spicy 0.8 Sugar tempers chili heat
fatty spicy 0.8 Fat carries and mellows capsaicin heat
lactic spicy 0.8 Dairy cools chili heat
sour umami 0.75 Acid lifts deep savory flavors
sweet salty 0.8 Salty-sweet contrast
sour salty 0.7 Acid and salt brighten each other
fatty astringent 0.7 Fat softens astringency
cooling spicy 0.65 Cooling aromatics offset heat
sweet sour 0.95 Sweet-and-sour balance
"""
FLAVOR_COMPLEMENTS = """
umami salty 0.9 Salt and umami reinforce savoriness
earthy umami 0.85 Earthy and savory deepen each other
smoky sweet 0.8 Smoke and sweetness (barbecue logic)
toasty nutty 0.85 Shared Maillard character
fermented umami 0.9 Fermentation generates glutamate
fruity floral 0.8 Fruit and flower aromas harmonize
citrusy herbal 0.8 Fresh-lift pairing
warm_spice sweet 0.85 Spice-and-sugar warmth
cocoa warm_spice 0.8 Chocolate with warm spices
tropical spicy 0.75 Tropical fruit with chili
earthy smoky 0.7 Campfire depth
caramelized toasty 0.8 Shared browning chemistry
anise sweet 0.75 Anise reads sweeter
buttery nutty 0.8 Brown-butter logic
honeyed floral 0.85 Honey and blossom
meaty umami 0.9 Savory depth
citrusy floral 0.75 Peel and blossom aromatics
lactic sour 0.7 Cultured tang
briny umami 0.85 Sea flavors and savoriness
green citrusy 0.7 Vegetal freshness lifted by citrus
cocoa roasty 0.85 Shared dark-roast chemistry
vanilla sweet 0.85 Vanilla reads sweet
fermented sour 0.75 Lacto-fermentation tang
"""
FLAVOR_CONFLICTS = """
bitter astringent 0.6 Stacked bitterness and astringency read harsh
funky floral 0.5 Strong funk can mask delicate florals
camphor fruity 0.45 Camphor notes can make delicate fruit taste medicinal
"""

# ---------------------------------------------------------------- textures
TEXTURES = """
crispy|Crispy|Thin, shattering crispness
crunchy|Crunchy|Firm, audible crunch
creamy|Creamy|Thick, rich, spoonable
silky|Silky|Smooth, fluid, luxurious
chewy|Chewy|Resistant, elastic chew
soft|Soft|Yielding, gentle bite
firm|Firm|Holds its shape
airy|Airy|Light, aerated
dense|Dense|Compact and heavy
juicy|Juicy|Releases liquid on biting
tender|Tender|Easily cut, yielding protein or vegetable
flaky|Flaky|Laminated layers that separate
smooth|Smooth|Even, lump-free
sticky|Sticky|Clings and binds
grainy|Grainy|Fine particles
fluffy|Fluffy|Light separated grains or crumb
crumbly|Crumbly|Breaks into small pieces
brittle|Brittle|Snaps cleanly (glass, praline)
spongy|Spongy|Absorbs liquid, springs back
snappy|Snappy|Clean snap (shrimp, fresh veg)
gooey|Gooey|Molten, stretchy
jelly|Jelly-like|Gelled, wobbly
fibrous|Fibrous|Stringy strands (jackfruit, lemongrass)
squeaky|Squeaky|Fresh-cheese squeak (paneer)
springy|Springy|Bouncy (noodles, mozzarella)
"""
TEXTURE_CONTRASTS = """
crispy creamy 0.95
crunchy soft 0.85
crunchy silky 0.9
crispy juicy 0.8
airy dense 0.8
crispy chewy 0.6
flaky creamy 0.85
brittle smooth 0.85
crumbly silky 0.75
snappy tender 0.7
crunchy creamy 0.9
crispy tender 0.8
crunchy jelly 0.75
crispy gooey 0.8
"""

# ---------------------------------------------------------------- equipment
EQUIPMENT = """
oven|Oven
stovetop|Stovetop
grill|Grill / grill pan
blender|Blender
smoker|Smoker (or stovetop smoking setup)
sous_vide_circulator|Sous-vide circulator
dehydrator|Dehydrator
steamer|Steamer
food_processor|Food processor
whisk|Whisk / mixer
mortar_pestle|Mortar and pestle
kitchen_torch|Kitchen torch
refrigerator|Refrigerator
wok|Wok
"""

# ---------------------------------------------------------------- techniques
# id|name|difficulty 1-5|typical minutes|commonness 0-1|requires any-of|produces flavors|produces textures|cuisines|description
TECHNIQUES = """
raw|Raw preparation|1|10|1.0|-|green|crunchy juicy|japanese peruvian levantine|Slicing, grating or dressing without heat
roasting|Roasting|2|40|0.95|oven|toasty caramelized|crispy tender|french italian levantine|Dry oven heat; browning and concentration
grilling|Grilling|2|20|0.9|grill stovetop|smoky toasty|tender|mexican korean levantine greek|Direct high heat with char marks
frying|Pan-frying / sautéing|2|15|1.0|stovetop|toasty|crispy|french chinese indian|Shallow fat over high heat
deep_frying|Deep-frying|3|20|0.8|stovetop|toasty|crispy|japanese indian south_indian|Submerged in hot oil
stir_frying|Stir-frying|2|10|0.85|wok stovetop|toasty smoky|crunchy tender|chinese thai sichuan|Fast high-heat tossing (wok hei)
fermentation|Fermentation|4|4320|0.5|refrigerator|fermented sour umami funky|crunchy|korean japanese indonesian|Microbial transformation over days
pickling|Quick pickling|1|30|0.75|refrigerator|sour|crunchy|japanese korean indian nordic|Brining or vinegar-curing for acidity
braising|Braising|3|120|0.8|stovetop oven|umami meaty|tender|french chinese indian|Low, slow wet heat
smoking|Smoking|4|90|0.4|smoker oven|smoky|firm|nordic latin_american|Flavoring with wood smoke
steaming|Steaming|1|20|0.85|steamer stovetop|green|soft fluffy|chinese thai|Gentle moist heat
emulsification|Emulsification|3|15|0.6|whisk blender|buttery|silky creamy|french levantine|Binding fat and water (aioli, beurre blanc)
baking|Baking|3|45|0.9|oven|toasty caramelized|flaky crispy|french italian|Enclosed dry heat for doughs and pastries
dehydration|Dehydration|3|360|0.35|dehydrator oven|caramelized|crispy chewy|nordic peruvian|Low heat drying to intensify and crisp
sous_vide|Sous vide|4|90|0.2|sous_vide_circulator|-|tender juicy silky|french|Precise temperature water-bath cooking
blending|Blending / puréeing|1|5|0.85|blender food_processor|-|smooth silky creamy|indian levantine mexican|Breaking down into purées and sauces
toasting|Dry toasting|1|5|0.9|stovetop oven|toasty nutty|crunchy|indian mexican levantine|Dry heat to wake up spices, nuts and seeds
searing|Searing|2|8|0.85|stovetop grill|toasty meaty|crispy|french japanese|Maillard crust over very high heat
caramelizing|Caramelizing|2|30|0.8|stovetop kitchen_torch|caramelized sweet|sticky|french indian|Slow browning of sugars
charring|Charring / blistering|2|10|0.6|grill stovetop kitchen_torch|smoky bitter|tender|mexican levantine japanese|Blackening for smoke and bitterness
poaching|Poaching|2|20|0.7|stovetop|-|silky tender|french chinese|Gentle simmer in flavored liquid
confit|Confit|3|90|0.35|stovetop oven|buttery|tender|french|Slow cooking submerged in fat
tempering|Tempering (tadka)|2|5|0.6|stovetop|aromatic toasty|crispy|indian south_indian|Blooming spices in hot fat to release fat-soluble aromas
whipping|Whipping|2|10|0.65|whisk|-|airy|french italian|Incorporating air into cream, eggs or aquafaba
curing|Curing|3|240|0.35|refrigerator|salty|firm|nordic peruvian japanese|Salt, sugar or acid transformation of raw protein
reduction|Reduction|2|25|0.75|stovetop|caramelized umami|sticky|french|Concentrating liquids into glazes
puffing|Puffing|4|20|0.15|stovetop deep_frying|toasty|airy crispy|indian peruvian|Rapid expansion of grains or skins into airy crisps
candying|Candying|3|40|0.4|stovetop|sweet caramelized|brittle|french persian|Sugar-coating or brittle making
gelling|Gelling|4|180|0.25|refrigerator|-|jelly|japanese french|Setting liquids with agar or gelatin
marinating|Marinating|1|60|0.85|refrigerator|-|tender|indian korean mexican levantine|Pre-seasoning in acid, salt, dairy or spice
simmering|Simmering|1|30|0.95|stovetop|umami|soft tender|indian thai italian|Gentle bubbling heat for sauces, curries, grains
"""
# 'deep_frying' appears as a requirement token above; resolve to stovetop
EQUIPMENT_ALIASES = {"deep_frying": "stovetop"}

# ---------------------------------------------------------------- cuisines
# id|name|region|related
CUISINES = """
indian|Indian|South Asia|south_indian persian
south_indian|South Indian|South Asia|indian indonesian
japanese|Japanese|East Asia|korean chinese
korean|Korean|East Asia|japanese chinese
chinese|Chinese (Cantonese & general)|East Asia|sichuan vietnamese
sichuan|Sichuan|East Asia|chinese
thai|Thai|Southeast Asia|vietnamese indonesian
vietnamese|Vietnamese|Southeast Asia|thai chinese french
indonesian|Indonesian & Malay|Southeast Asia|thai south_indian
mediterranean|Mediterranean|Mediterranean|italian greek spanish levantine
italian|Italian|Europe|mediterranean french
greek|Greek|Mediterranean|turkish levantine
spanish|Spanish|Europe|mediterranean latin_american
french|French|Europe|italian nordic
nordic|Nordic|Europe|french
mexican|Mexican|Latin America|latin_american peruvian
peruvian|Peruvian|Latin America|latin_american japanese
latin_american|Latin American|Latin America|mexican spanish
levantine|Levantine|Middle East|turkish persian greek
persian|Persian|Middle East|levantine indian
turkish|Turkish|Middle East|greek levantine
north_african|North African|Africa|levantine spanish
"""

# ---------------------------------------------------------------- roles
# id|name|component
ROLES = """
starch_base|Starch base|base
grain_base|Grain base|base
bread_base|Bread / flatbread base|base
noodle_base|Noodle base|base
pastry_base|Pastry base|base
protein_main|Main protein|protein
plant_protein|Plant protein|protein
dairy_protein|Dairy protein|protein
seafood|Seafood|protein
vegetable_main|Main vegetable|vegetable
leafy_green|Leafy green|vegetable
sauce_base|Sauce base|sauce
emulsion_base|Emulsion base|sauce
broth_base|Broth base|sauce
umami_booster|Umami booster|sauce
fermented_seasoning|Fermented seasoning|sauce
acid_component|Acid component|acid
fermented_acid|Fermented acid|acid
fat_component|Fat component|fat
dairy_richness|Dairy richness|fat
finishing_oil|Finishing oil|fat
aromatic_base|Aromatic base|aromatic
warm_spice|Warm spice|aromatic
heat_source|Heat source|aromatic
smoky_accent|Smoky accent|aromatic
herb_garnish|Herb garnish|garnish
fresh_lift|Fresh lift|garnish
bitter_accent|Bitter accent|garnish
salt_source|Salt source|garnish
crunch_element|Crunch element|crunch
nut_crunch|Nut crunch|crunch
sweet_component|Sweet component|dessert
dessert_base|Dessert base|dessert
"""

# ---------------------------------------------------------------- compounds
# id|name|class|related flavors|description
COMPOUNDS = """
glutamate|Glutamate|amino acid|umami|Free glutamic acid, the primary umami taste compound
guanylate|Guanylate (GMP)|nucleotide|umami|Umami nucleotide abundant in dried shiitake; synergistic with glutamate
inosinate|Inosinate (IMP)|nucleotide|umami meaty|Umami nucleotide in meat and fish; synergistic with glutamate
oct_1_en_3_ol|1-Octen-3-ol|alcohol|earthy|The characteristic 'mushroom alcohol' aroma
lenthionine|Lenthionine|cyclic organosulfur|sulfurous earthy|Key aroma compound of shiitake
capsaicin|Capsaicin|capsaicinoid|spicy|Chili heat (TRPV1 activation)
piperine|Piperine|alkaloid|peppery pungent|Pungency of black pepper
rotundone|Rotundone|sesquiterpene ketone|peppery woody|Peppery aroma of black pepper
sanshool|Hydroxy-alpha-sanshool|alkylamide|pungent|Tingling, numbing sensation of Sichuan pepper
gingerol|Gingerol|phenolic ketone|pungent spicy|Pungency of fresh ginger
zingerone|Zingerone|phenolic ketone|warm_spice sweet|Forms from gingerol when ginger is cooked
allicin|Allicin|organosulfur|pungent sulfurous|Forms when raw garlic is crushed
propanethial_s_oxide|syn-Propanethial-S-oxide|organosulfur|pungent sulfurous|Lachrymatory factor of cut onion
allyl_isothiocyanate|Allyl isothiocyanate|isothiocyanate|pungent|Sharp nasal heat of mustard and wasabi
glucosinolates|Glucosinolates|thioglucoside|bitter sulfurous|Brassica precursors of pungent isothiocyanates
limonene|Limonene|monoterpene|citrusy|Dominant terpene of citrus peel
citral|Citral|monoterpene aldehyde|citrusy|Lemon-like aroma of lemongrass and lemon peel
citronellal|Citronellal|monoterpene aldehyde|citrusy floral|Major aroma of makrut lime leaf
linalool|Linalool|monoterpene alcohol|floral citrusy|Floral note of coriander seed, basil, cardamom
geraniol|Geraniol|monoterpene alcohol|floral|Rose-like; present in rose and lemongrass
cineole|1,8-Cineole|monoterpene ether|camphor resinous|Eucalyptus-like note of cardamom, rosemary, galangal
camphor_c|Camphor|monoterpene ketone|camphor|Resinous cooling note of rosemary
thymol|Thymol|phenolic monoterpene|herbal|Thyme and ajwain
carvacrol|Carvacrol|phenolic monoterpene|herbal|Oregano
carvone|Carvone|monoterpene ketone|herbal|R-carvone in spearmint; S-carvone in dill and caraway
anethole|trans-Anethole|phenylpropene|anise sweet|Star anise and fennel seed
estragole|Estragole|phenylpropene|anise|Thai basil and sweet basil
eugenol|Eugenol|phenylpropene|warm_spice|Clove and basil
cinnamaldehyde|Cinnamaldehyde|phenylpropanoid aldehyde|warm_spice sweet|Cinnamon
myristicin|Myristicin|phenylpropene|warm_spice woody|Nutmeg
cuminaldehyde|Cuminaldehyde|aldehyde|earthy warm_spice|Cumin
curcumin|Curcumin|polyphenol|bitter earthy|Turmeric pigment; minor flavor contribution
turmerone|ar-Turmerone|sesquiterpene|earthy woody|Turmeric aroma
safranal|Safranal|monoterpene aldehyde|floral honeyed|Saffron aroma
vanillin|Vanillin|phenolic aldehyde|vanilla sweet|Vanilla
sotolon|Sotolon|lactone|caramelized|Maple and curry-like note of fenugreek
acetyl_pyrroline|2-Acetyl-1-pyrroline|pyrroline|nutty toasty|Popcorn-like aroma of basmati, jasmine rice and pandan
decenal|(E)-2-Decenal|aldehyde|herbal green|Characteristic aldehyde aroma of cilantro leaf
furaneol|Furaneol|furanone|caramelized fruity|Caramel-strawberry note of strawberry, pineapple and tomato
gamma_decalactone|gamma-Decalactone|lactone|fruity|Peach aroma
delta_lactones|delta-Lactones|lactone|nutty buttery|Coconut and dairy-fat aroma
raspberry_ketone|Raspberry ketone|phenolic ketone|fruity|Raspberry
isoamyl_acetate|Isoamyl acetate|ester|fruity|Banana
terpinolene|Terpinolene|monoterpene|resinous tropical|Prominent in some mango cultivars (cultivar-dependent)
diacetyl|Diacetyl|diketone|buttery|Butter aroma
lactic_acid|Lactic acid|organic acid|sour lactic|Fermented dairy, kimchi, sourdough
acetaldehyde|Acetaldehyde|aldehyde|fruity green|Green-apple note of yogurt
citric_acid|Citric acid|organic acid|sour|Citrus sourness
tartaric_acid|Tartaric acid|organic acid|sour|Tamarind sourness
malic_acid|Malic acid|organic acid|sour|Apple and sumac sourness
acetic_acid|Acetic acid|organic acid|sour pungent|Vinegar
tannins|Tannins|polyphenol|astringent bitter|Pomegranate and walnut skin
oleuropein|Oleuropein|secoiridoid|bitter|Bitterness of olives
oleocanthal|Oleocanthal|phenolic|peppery|Throat-catching pepperiness of fresh EVOO
hexanal|Hexanal|aldehyde|green|Green, grassy note
cis_3_hexenal|(Z)-3-Hexenal|aldehyde|green|Cut-grass aroma of fresh tomato
nonadienal|(E,Z)-2,6-Nonadienal|aldehyde|green|Cucumber aroma
methoxypyrazine|Methoxypyrazines|pyrazine|green|Green bell pepper and pea aroma
pyrazines|Alkylpyrazines|pyrazine|toasty nutty roasty|Maillard products in roasted nuts, coffee, cocoa, sesame
furfurylthiol|2-Furfurylthiol|thiol|roasty toasty|Roasted coffee and toasted sesame aroma
guaiacol|Guaiacol|phenol|smoky|Wood-smoke aroma
dimethyl_sulfide|Dimethyl sulfide|sulfide|sulfurous sweet|Cooked sweetcorn aroma
geosmin|Geosmin|terpenoid|earthy|Earthy aroma of beetroot
theobromine|Theobromine|alkaloid|bitter|Cocoa bitterness
caffeine|Caffeine|alkaloid|bitter|Coffee bitterness
catechins|Catechins|polyphenol|bitter astringent|Green tea bitterness and astringency
theanine|L-Theanine|amino acid|umami|Brothy savory note of shade-grown green tea
filbertone|Filbertone|ketone|nutty|Key hazelnut aroma
phenylethanol|2-Phenylethanol|alcohol|floral|Rose aroma
damascenone|beta-Damascenone|norisoprenoid|floral fruity|Rose aroma
"""
COMPOUND_ENHANCES = """
guanylate glutamate 0.95 Umami synergy: nucleotides multiply perceived umami of glutamate
inosinate glutamate 0.95 Umami synergy: nucleotides multiply perceived umami of glutamate
"""

# ---------------------------------------------------------------- ingredients
# id|name|category|flavors(id:weight)|textures|cuisines|techniques|roles|allergens|season|compounds|aroma
INGREDIENTS = """
mango|Mango|fruit|sweet:.9 sour:.35 tropical:.9 fruity:.8 floral:.4 resinous:.3|juicy soft|indian thai mexican|raw grilling pickling blending dehydration|sweet_component acid_component sauce_base|-|summer|terpinolene|tropical, resinous
amchur|Amchur (dried green mango)|spice|sour:.9 fruity:.4|grainy|indian|tempering raw|acid_component|-|year-round|-|tart, fruity
lemon|Lemon|fruit|sour:1 citrusy:1 bitter:.2 aromatic:.5|juicy|mediterranean levantine greek italian indian north_african|raw curing pickling|acid_component fresh_lift|-|winter|limonene citral citric_acid|bright citrus
lime|Lime|fruit|sour:1 citrusy:.9 bitter:.2|juicy|thai mexican vietnamese indian peruvian indonesian|raw curing|acid_component fresh_lift|-|year-round|limonene citric_acid|sharp citrus
yuzu|Yuzu|fruit|sour:.9 citrusy:1 floral:.6 bitter:.2|juicy|japanese korean|raw|acid_component fresh_lift|-|winter|limonene linalool|floral citrus
orange|Orange|fruit|sweet:.7 sour:.4 citrusy:.9 fruity:.6|juicy|mediterranean spanish chinese north_african mexican|raw caramelizing candying reduction|sweet_component acid_component|-|winter|limonene|sweet citrus
tamarind|Tamarind|fruit|sour:1 sweet:.5 fruity:.5 caramelized:.2|sticky|indian south_indian thai mexican indonesian|simmering reduction blending|acid_component sauce_base|-|year-round|tartaric_acid|tangy, date-like
pineapple|Pineapple|fruit|sweet:.8 sour:.6 tropical:.9 fruity:.8|juicy fibrous|thai mexican indonesian latin_american|raw grilling caramelizing charring|sweet_component acid_component|-|summer|furaneol|tropical caramel
coconut|Coconut (fresh / desiccated)|fruit|sweet:.5 fatty:.7 nutty:.5 tropical:.6|chewy crunchy|indian south_indian thai indonesian latin_american|toasting blending|fat_component sweet_component crunch_element|-|year-round|delta_lactones|milky, nutty
coconut_milk|Coconut milk|plant_milk|sweet:.4 fatty:.9 nutty:.3 tropical:.4|creamy silky|thai south_indian indonesian indian|simmering|dairy_richness sauce_base fat_component|-|year-round|delta_lactones|milky tropical
banana|Banana|fruit|sweet:.9 fruity:.7 tropical:.5|soft creamy|indian latin_american thai|caramelizing frying baking|sweet_component dessert_base|-|year-round|isoamyl_acetate|fruity, estery
apple|Apple|fruit|sweet:.6 sour:.5 fruity:.7 green:.3|crunchy juicy|french nordic|raw baking caramelizing pickling|sweet_component acid_component crunch_element|-|autumn|malic_acid|fresh, fruity
pomegranate|Pomegranate|fruit|sweet:.6 sour:.6 astringent:.4 fruity:.7|juicy crunchy|persian levantine indian turkish|raw reduction|acid_component fresh_lift crunch_element|-|autumn|tannins|tart berry
strawberry|Strawberry|fruit|sweet:.8 sour:.4 fruity:.9 caramelized:.2|juicy soft|french italian|raw marinating|sweet_component dessert_base|-|spring|furaneol|jammy
peach|Peach|fruit|sweet:.8 fruity:.9 floral:.4|juicy soft|french italian chinese|grilling poaching raw|sweet_component|-|summer|gamma_decalactone|creamy stone fruit
raspberry|Raspberry|fruit|sweet:.6 sour:.7 fruity:.9|juicy soft|french nordic|raw|acid_component sweet_component|-|summer|raspberry_ketone|bright berry
date|Medjool date|fruit|sweet:1 caramelized:.7 honeyed:.4|sticky chewy|levantine north_african persian|raw blending|sweet_component|-|autumn|-|caramel
avocado|Avocado|fruit|fatty:.9 green:.4 nutty:.3|creamy smooth|mexican latin_american peruvian|raw blending|fat_component dairy_richness|-|year-round|-|grassy, buttery
tomato|Tomato|vegetable|umami:.6 sweet:.5 sour:.5 green:.3 fruity:.4|juicy soft|italian mediterranean indian mexican spanish levantine|raw roasting simmering charring reduction|sauce_base acid_component vegetable_main|-|summer|glutamate furaneol cis_3_hexenal|green, fruity
olive|Olives|fruit|salty:.8 bitter:.5 fatty:.6 briny:.6 fermented:.4|firm|mediterranean greek italian spanish north_african|curing|salt_source bitter_accent|-|autumn|oleuropein|briny, fruity
sumac|Sumac|spice|sour:.9 fruity:.4 astringent:.3|grainy|levantine persian turkish|raw|acid_component|-|year-round|malic_acid tannins|tart, lemony
mushroom|Mushroom (cremini)|mushroom|umami:.8 earthy:.9 meaty:.4|tender spongy|french italian chinese japanese|roasting searing frying braising grilling|vegetable_main umami_booster|-|autumn|oct_1_en_3_ol glutamate|forest floor
shiitake|Shiitake|mushroom|umami:1 earthy:.8 woody:.4 meaty:.5 sulfurous:.3|chewy tender|japanese chinese korean|simmering dehydration stir_frying grilling|umami_booster vegetable_main broth_base|-|autumn|lenthionine guanylate glutamate|woody, savory
eggplant|Eggplant|vegetable|bitter:.3 earthy:.4 sweet:.2|silky spongy|indian japanese levantine italian turkish chinese|charring roasting frying grilling braising|vegetable_main|-|summer|-|neutral, absorbent
cauliflower|Cauliflower|vegetable|sweet:.3 nutty:.4 sulfurous:.3|firm|indian mediterranean levantine|roasting frying charring steaming blending|vegetable_main|-|winter|glucosinolates|nutty, sulfurous
potato|Potato|vegetable|earthy:.4 sweet:.1|soft fluffy|indian french spanish peruvian|roasting frying deep_frying simmering baking|starch_base vegetable_main|-|year-round|-|earthy
sweet_potato|Sweet potato|vegetable|sweet:.8 earthy:.3 caramelized:.4|soft creamy|latin_american peruvian japanese korean|roasting baking frying|starch_base vegetable_main sweet_component|-|autumn|-|caramel
beetroot|Beetroot|vegetable|sweet:.7 earthy:1|firm juicy|nordic persian levantine|roasting pickling raw|vegetable_main|-|autumn|geosmin|earthy
carrot|Carrot|vegetable|sweet:.7 earthy:.3 green:.2|crunchy|indian french levantine north_african|roasting raw pickling braising|vegetable_main crunch_element|-|year-round|-|sweet, earthy
corn|Sweetcorn|vegetable|sweet:.8 green:.2 lactic:.2|juicy snappy|mexican latin_american peruvian|grilling charring roasting|vegetable_main sweet_component|-|summer|dimethyl_sulfide|milky sweet
okra|Okra|vegetable|green:.6 earthy:.3|sticky crispy|indian south_indian|frying stir_frying|vegetable_main|-|summer|-|green
bell_pepper|Bell pepper|vegetable|sweet:.6 green:.6|crunchy juicy|mediterranean spanish mexican chinese|roasting charring raw stir_frying|vegetable_main|-|summer|methoxypyrazine|green, grassy
cucumber|Cucumber|vegetable|green:.9 cooling:.4|crunchy juicy|indian greek levantine japanese korean|raw pickling|fresh_lift crunch_element vegetable_main|-|summer|nonadienal|fresh, melon-like
spinach|Spinach|vegetable|green:.7 earthy:.4 bitter:.2 astringent:.2|soft|indian italian levantine korean|blending steaming simmering|leafy_green|-|spring|-|green
cabbage|Cabbage|vegetable|sweet:.4 sulfurous:.4 green:.4|crunchy|korean chinese nordic|fermentation stir_frying pickling raw|vegetable_main crunch_element|-|winter|glucosinolates|green, sulfurous
radish|Radish / daikon|vegetable|pungent:.6 peppery:.5 green:.3|crunchy|japanese korean mexican french|raw pickling|crunch_element fresh_lift|-|spring|glucosinolates|peppery
zucchini|Zucchini|vegetable|green:.5 sweet:.2|tender|italian mediterranean|grilling roasting raw|vegetable_main|-|summer|-|mild green
pumpkin|Pumpkin / squash|vegetable|sweet:.6 earthy:.4 nutty:.3|soft creamy|indian italian japanese latin_american|roasting blending simmering|vegetable_main starch_base|-|autumn|-|sweet, earthy
peas|Green peas|vegetable|sweet:.6 green:.6|soft|indian french|blending simmering|vegetable_main|-|spring|methoxypyrazine|sweet green
jackfruit|Young jackfruit|fruit|earthy:.2 sweet:.1|fibrous tender|indian south_indian indonesian|braising simmering|plant_protein vegetable_main|-|summer|-|neutral
onion|Onion|allium|pungent:.7 sweet:.5 sulfurous:.5|crunchy soft|indian french mexican italian levantine chinese|caramelizing frying pickling raw|aromatic_base|-|year-round|propanethial_s_oxide|sulfurous
shallot|Shallot|allium|pungent:.5 sweet:.6 sulfurous:.4|soft crispy|french thai indonesian|frying caramelizing pickling|aromatic_base crunch_element|-|year-round|propanethial_s_oxide|delicate allium
garlic|Garlic|allium|pungent:.9 sulfurous:.7 aromatic:.6|firm|indian italian chinese korean mexican levantine spanish|roasting frying confit|aromatic_base|-|summer|allicin|pungent
ginger|Ginger|spice|spicy:.5 pungent:.6 citrusy:.4 warm_spice:.5|fibrous|indian chinese japanese thai korean vietnamese|raw tempering stir_frying candying|aromatic_base heat_source|-|year-round|gingerol zingerone|zesty heat
galangal|Galangal|spice|pungent:.6 citrusy:.5 resinous:.5 camphor:.4|fibrous|thai indonesian|simmering blending|aromatic_base|-|year-round|cineole|piney citrus
lemongrass|Lemongrass|herb|citrusy:.9 floral:.4 herbal:.4|fibrous|thai vietnamese indonesian|simmering blending|aromatic_base|-|year-round|citral geraniol|lemony
lime_leaf|Makrut lime leaf|herb|citrusy:1 floral:.4 herbal:.3|firm|thai indonesian|simmering|aromatic_base fresh_lift|-|year-round|citronellal|intense citrus
curry_leaf|Curry leaves|herb|aromatic:.8 herbal:.6 citrusy:.3 bitter:.2|crispy|south_indian indian|tempering frying|aromatic_base herb_garnish crunch_element|-|year-round|-|nutty, citrus-herbal
cilantro|Cilantro (coriander leaf)|herb|herbal:.8 citrusy:.6 green:.7|soft|indian mexican thai vietnamese levantine|raw|herb_garnish fresh_lift|-|year-round|decenal|bright herbal
basil|Basil|herb|herbal:.9 anise:.4 floral:.4 peppery:.3|soft|italian mediterranean|raw blending|herb_garnish|-|summer|linalool eugenol estragole|sweet herbal
thai_basil|Thai basil|herb|anise:.8 herbal:.7 spicy:.2|soft|thai vietnamese|raw stir_frying|herb_garnish|-|summer|estragole|anise herbal
mint|Mint (spearmint)|herb|cooling:.8 herbal:.8 green:.4|soft|indian levantine vietnamese greek north_african|raw blending|herb_garnish fresh_lift|-|summer|carvone|cool herbal
rosemary|Rosemary|herb|resinous:.9 herbal:.7 camphor:.6 woody:.4|firm|italian french mediterranean|roasting confit|aromatic_base|-|year-round|cineole camphor_c|piney
thyme|Thyme|herb|herbal:.8 woody:.4 earthy:.3|firm|french italian mediterranean levantine|roasting braising|aromatic_base|-|year-round|thymol|herbal
oregano|Oregano|herb|herbal:.8 bitter:.3 peppery:.3 earthy:.3|soft|greek italian mexican|raw dehydration roasting|herb_garnish aromatic_base|-|summer|carvacrol|herbal
dill|Dill|herb|herbal:.8 anise:.4 green:.6 citrusy:.2|soft|nordic persian greek turkish|raw pickling|herb_garnish fresh_lift|-|summer|carvone|green anise
parsley|Flat-leaf parsley|herb|green:.8 herbal:.7 bitter:.2|soft|levantine italian french|raw|herb_garnish fresh_lift|-|year-round|-|green
cardamom|Green cardamom|spice|aromatic:.9 camphor:.6 floral:.5 citrusy:.4 warm_spice:.6|grainy|indian persian levantine nordic|tempering toasting simmering|warm_spice|-|year-round|cineole linalool|perfumed
cumin|Cumin|spice|earthy:.8 warm_spice:.7 bitter:.2 nutty:.3|grainy|indian mexican levantine north_african|tempering toasting|warm_spice|-|year-round|cuminaldehyde|earthy warm
coriander_seed|Coriander seed|spice|citrusy:.6 floral:.6 warm_spice:.5 nutty:.3|crunchy|indian levantine north_african|toasting tempering|warm_spice|-|year-round|linalool|floral citrus
turmeric|Turmeric|spice|earthy:.8 bitter:.4 peppery:.2 woody:.3|grainy|indian south_indian indonesian thai|tempering simmering|warm_spice|-|year-round|curcumin turmerone|earthy
black_pepper|Black pepper|spice|peppery:1 pungent:.6 woody:.4 spicy:.4|grainy|indian italian french vietnamese|toasting|heat_source warm_spice|-|year-round|piperine rotundone|sharp woody
chili|Fresh chili|spice|spicy:1 green:.3 fruity:.3|crunchy|indian thai mexican sichuan korean|raw charring tempering pickling|heat_source|-|summer|capsaicin|green heat
kashmiri_chili|Kashmiri chili|spice|spicy:.4 fruity:.5 smoky:.2|grainy|indian|tempering|heat_source|-|year-round|capsaicin|fruity, mild
chipotle|Chipotle (smoked jalapeño)|spice|spicy:.7 smoky:1 sweet:.2 fruity:.3|chewy|mexican|blending reduction|heat_source smoky_accent|-|year-round|capsaicin guaiacol|smoky heat
smoked_paprika|Smoked paprika|spice|smoky:.9 sweet:.4 spicy:.2|grainy|spanish|tempering roasting|smoky_accent|-|year-round|guaiacol|smoky sweet
sichuan_pepper|Sichuan pepper|spice|citrusy:.7 pungent:.5 floral:.4|grainy|sichuan chinese|toasting tempering|heat_source|-|year-round|sanshool linalool|citrus, numbing
star_anise|Star anise|spice|anise:1 sweet:.4 warm_spice:.6|firm|chinese vietnamese indian|simmering braising|warm_spice|-|year-round|anethole|licorice
fennel_seed|Fennel seed|spice|anise:.8 sweet:.4 warm_spice:.4|grainy|indian italian|toasting tempering|warm_spice|-|year-round|anethole|sweet anise
cinnamon|Cinnamon|spice|warm_spice:1 sweet:.5 woody:.5|grainy|indian mexican levantine persian north_african|simmering baking|warm_spice|-|year-round|cinnamaldehyde|warm, sweet
clove|Clove|spice|warm_spice:.9 pungent:.6 bitter:.3 woody:.4|firm|indian indonesian|simmering tempering|warm_spice|-|year-round|eugenol|medicinal warm
nutmeg|Nutmeg|spice|warm_spice:.8 woody:.4 sweet:.3|grainy|french italian indian indonesian|baking simmering|warm_spice|-|year-round|myristicin|warm, woody
saffron|Saffron|spice|floral:.7 honeyed:.5 bitter:.3 earthy:.3|soft|persian indian spanish|simmering|aromatic_base herb_garnish|-|autumn|safranal|honeyed hay
vanilla|Vanilla|spice|vanilla:1 sweet:.5 floral:.4 woody:.2|smooth|french latin_american mexican|simmering|dessert_base sweet_component|-|year-round|vanillin|sweet creamy
fenugreek|Fenugreek (methi)|spice|bitter:.6 caramelized:.5 earthy:.4|grainy|indian persian|tempering|warm_spice bitter_accent|-|year-round|sotolon|maple-like
mustard_seed|Black mustard seed|spice|pungent:.8 bitter:.3 nutty:.4|crunchy|indian south_indian french|tempering|warm_spice crunch_element|mustard|year-round|allyl_isothiocyanate glucosinolates|sharp nutty
ajwain|Ajwain (carom)|spice|herbal:.7 pungent:.5 bitter:.3|grainy|indian|tempering|warm_spice|-|year-round|thymol|thyme-like
asafoetida|Asafoetida (hing)|spice|sulfurous:.9 umami:.4 pungent:.6|grainy|indian south_indian|tempering|aromatic_base umami_booster|gluten|year-round|-|garlicky (commercial hing is often cut with wheat flour)
wasabi|Wasabi|spice|pungent:1 green:.4 sweet:.1|smooth|japanese|raw|heat_source|-|year-round|allyl_isothiocyanate|sharp green
rose|Rose water|flower|floral:1 sweet:.2 honeyed:.3|smooth|persian indian levantine turkish|raw|herb_garnish|-|year-round|geraniol phenylethanol damascenone|rose
pandan|Pandan leaf|herb|floral:.5 nutty:.5 vanilla:.4 green:.4|fibrous|thai indonesian|simmering|aromatic_base|-|year-round|acetyl_pyrroline|nutty vanilla
paneer|Paneer|dairy|lactic:.5 sweet:.2 fatty:.6|firm squeaky|indian|grilling frying searing simmering|dairy_protein protein_main|dairy|year-round|-|fresh milky
butter|Butter|dairy|buttery:1 fatty:1 sweet:.2|creamy|french indian nordic|emulsification caramelizing|fat_component dairy_richness|dairy|year-round|diacetyl delta_lactones|buttery
ghee|Ghee|dairy|buttery:.8 nutty:.6 fatty:1 caramelized:.3|smooth|indian|tempering frying|fat_component finishing_oil|dairy|year-round|-|nutty butter
yogurt|Yogurt|dairy|sour:.6 lactic:1 fatty:.4 cooling:.3|creamy|indian levantine greek turkish persian|marinating fermentation blending|acid_component dairy_richness sauce_base|dairy|year-round|lactic_acid acetaldehyde|tangy
cream|Heavy cream|dairy|fatty:1 sweet:.3 buttery:.4|silky|french indian italian|whipping emulsification reduction|dairy_richness fat_component|dairy|year-round|delta_lactones|milky
parmesan|Parmigiano-Reggiano|dairy|umami:1 salty:.8 nutty:.6 fermented:.5 fatty:.5|crumbly grainy|italian|raw baking|umami_booster salt_source|dairy|year-round|glutamate|nutty, savory
feta|Feta|dairy|salty:.9 sour:.5 lactic:.7 briny:.4|crumbly|greek levantine turkish|raw baking|salt_source dairy_protein|dairy|year-round|lactic_acid|tangy, briny
mozzarella|Mozzarella|dairy|lactic:.6 sweet:.3 fatty:.5|springy gooey|italian|baking raw|dairy_protein|dairy|year-round|-|milky
egg|Egg|egg|fatty:.5 umami:.3 sulfurous:.2|soft silky|french japanese korean chinese indian spanish|poaching frying emulsification whipping|protein_main emulsion_base|egg|year-round|-|eggy
chicken|Chicken|poultry|umami:.5 meaty:.6 fatty:.3|tender juicy|indian french thai korean mexican|grilling roasting braising frying sous_vide marinating|protein_main|-|year-round|-|savory
lamb|Lamb|meat|meaty:.9 fatty:.7 earthy:.3 funky:.2|tender|indian levantine persian north_african greek turkish|braising grilling roasting|protein_main|-|spring|-|gamey
pork|Pork belly|meat|fatty:.9 meaty:.7 sweet:.3|tender crispy|chinese korean mexican spanish|braising roasting smoking|protein_main fat_component|-|year-round|inosinate|rich
beef|Beef|meat|meaty:1 umami:.8 fatty:.6|tender chewy|french korean mexican vietnamese|searing grilling braising|protein_main|-|year-round|inosinate glutamate|beefy
salmon|Salmon|seafood|fatty:.8 umami:.6 briny:.3|silky tender|japanese nordic french|curing searing smoking raw sous_vide|protein_main seafood|fish|year-round|inosinate|rich oceanic
shrimp|Shrimp|seafood|sweet:.5 briny:.6 umami:.6|snappy|thai mexican spanish vietnamese indian|grilling stir_frying poaching|seafood protein_main|shellfish|year-round|-|sweet briny
white_fish|White fish (sea bass)|seafood|briny:.4 sweet:.3 umami:.4|flaky tender|peruvian mediterranean japanese thai|curing steaming searing|seafood protein_main|fish|year-round|inosinate|clean oceanic
tofu|Tofu|soy|sweet:.1 nutty:.2|silky soft firm|japanese chinese korean sichuan|frying deep_frying braising steaming|plant_protein|soy|year-round|-|mild beany
tempeh|Tempeh|soy|nutty:.7 earthy:.6 fermented:.5 umami:.4|firm dense|indonesian|frying steaming marinating|plant_protein|soy|year-round|-|nutty, mushroomy
chickpeas|Chickpeas|legume|nutty:.6 earthy:.5|creamy firm|indian levantine mediterranean north_african|blending deep_frying roasting simmering|plant_protein starch_base crunch_element|-|year-round|-|nutty
lentils|Red lentils|legume|earthy:.6 sweet:.2 nutty:.3|soft creamy|indian levantine turkish|simmering|plant_protein sauce_base|-|year-round|-|earthy
black_beans|Black beans|legume|earthy:.7 umami:.3|creamy soft|mexican latin_american|simmering|plant_protein|-|year-round|-|earthy
miso|White miso|fermented|umami:1 salty:.8 fermented:.9 sweet:.4|smooth|japanese|emulsification caramelizing marinating|fermented_seasoning umami_booster|soy gluten|year-round|glutamate lactic_acid|savory, malty
soy_sauce|Soy sauce|fermented|umami:1 salty:1 fermented:.7 malty:.4|smooth|japanese chinese korean|reduction marinating|fermented_seasoning salt_source umami_booster|soy gluten|year-round|glutamate|savory
fish_sauce|Fish sauce|fermented|umami:1 salty:1 funky:.8 briny:.6|smooth|thai vietnamese|raw marinating|fermented_seasoning salt_source|fish|year-round|glutamate|pungent, oceanic
gochujang|Gochujang|fermented|spicy:.7 sweet:.5 umami:.7 fermented:.8|sticky|korean|marinating caramelizing|fermented_seasoning heat_source|soy gluten|year-round|glutamate capsaicin|sweet heat
kimchi|Kimchi|fermented|sour:.8 spicy:.6 fermented:1 umami:.5 pungent:.4|crunchy|korean|fermentation stir_frying|fermented_acid crunch_element|fish shellfish|year-round|lactic_acid capsaicin|funky, sour (traditional kimchi often uses fish sauce or salted shrimp)
rice_vinegar|Rice vinegar|condiment|sour:1 sweet:.2|smooth|japanese chinese korean vietnamese|pickling raw|acid_component|-|year-round|acetic_acid|mild sour
balsamic|Balsamic vinegar|condiment|sour:.7 sweet:.7 caramelized:.5 woody:.3|sticky|italian|reduction|acid_component|-|year-round|acetic_acid|sweet-sour
kombu|Kombu|seaweed|umami:1 briny:.7 salty:.4|firm|japanese korean|simmering|broth_base umami_booster|-|year-round|glutamate|oceanic
nori|Nori|seaweed|umami:.7 briny:.8 toasty:.4|crispy brittle|japanese korean|toasting|umami_booster crunch_element herb_garnish|-|year-round|glutamate|toasted sea
basmati|Basmati rice|grain|nutty:.4 floral:.3|fluffy|indian persian|steaming simmering|grain_base starch_base|-|year-round|acetyl_pyrroline|popcorn-like
jasmine_rice|Jasmine / sticky rice|grain|floral:.3 sweet:.2|sticky soft|thai vietnamese|steaming|grain_base|-|year-round|acetyl_pyrroline|floral
arborio|Arborio rice|grain|sweet:.1|creamy chewy|italian|simmering|grain_base|-|year-round|-|starchy
quinoa|Quinoa|grain|nutty:.6 earthy:.4 bitter:.1|fluffy crunchy|peruvian latin_american|simmering toasting puffing|grain_base plant_protein crunch_element|-|year-round|-|nutty
bulgur|Bulgur|grain|nutty:.5|chewy|levantine turkish|raw simmering|grain_base|gluten|year-round|-|wheaty
corn_tortilla|Corn tortilla (masa)|grain|toasty:.5 sweet:.3 earthy:.3|chewy soft|mexican|toasting frying|bread_base|-|year-round|-|toasted corn
flatbread|Flatbread (naan / pita)|grain|toasty:.5 malty:.3|chewy soft|indian levantine|baking|bread_base|gluten|year-round|-|bready
puff_pastry|Puff pastry|grain|buttery:.8 toasty:.5|flaky crispy|french|baking|pastry_base|gluten dairy|year-round|diacetyl|buttery
rice_noodles|Rice noodles|grain|sweet:.1|chewy springy|thai vietnamese|simmering stir_frying|noodle_base|-|year-round|-|neutral
sourdough|Sourdough bread|grain|sour:.4 toasty:.6 malty:.4 fermented:.4|crispy chewy|french nordic|toasting|bread_base crunch_element|gluten|year-round|lactic_acid acetic_acid|tangy crust
panko|Panko breadcrumbs|grain|toasty:.6|crispy|japanese|frying toasting|crunch_element|gluten|year-round|-|toasty
cashew|Cashew|nut|sweet:.4 nutty:.8 fatty:.7|creamy crunchy|indian thai|toasting blending|nut_crunch dairy_richness|tree_nut|year-round|-|buttery nut
almond|Almond|nut|nutty:.8 sweet:.3|crunchy|indian mediterranean spanish persian|toasting blending|nut_crunch|tree_nut|year-round|-|mild nut
pistachio|Pistachio|nut|nutty:.8 sweet:.4 green:.3|crunchy|persian indian levantine turkish italian|toasting|nut_crunch herb_garnish|tree_nut|year-round|-|green nut
walnut|Walnut|nut|nutty:.7 bitter:.4 astringent:.3 fatty:.6|crunchy|persian french turkish|toasting candying|nut_crunch|tree_nut|autumn|tannins|tannic nut
hazelnut|Hazelnut|nut|nutty:1 toasty:.6 sweet:.3|crunchy|italian french turkish|toasting|nut_crunch|tree_nut|autumn|filbertone pyrazines|roasted nut
peanut|Peanut|nut|nutty:.9 toasty:.6 fatty:.6|crunchy|thai indonesian vietnamese|toasting|nut_crunch sauce_base|peanut|year-round|pyrazines|roasted
sesame|Sesame seeds|seed|nutty:.8 toasty:.6|crunchy|japanese korean chinese levantine|toasting|crunch_element herb_garnish|sesame|year-round|pyrazines furfurylthiol|toasty
tahini|Tahini|seed|nutty:.8 bitter:.4 fatty:.8 toasty:.4|creamy smooth|levantine turkish|blending emulsification|sauce_base emulsion_base dairy_richness|sesame|year-round|furfurylthiol|toasty sesame
sesame_oil|Toasted sesame oil|oil|nutty:.9 toasty:.9 fatty:.7|smooth|korean chinese japanese|raw|finishing_oil|sesame|year-round|furfurylthiol pyrazines|toasty
pumpkin_seed|Pumpkin seeds (pepitas)|seed|nutty:.7 green:.3 toasty:.4|crunchy|mexican|toasting|nut_crunch|-|autumn|pyrazines|toasty green
olive_oil|Extra-virgin olive oil|oil|fatty:.8 green:.6 bitter:.4 peppery:.5 fruity:.4|silky|mediterranean italian greek spanish levantine|emulsification confit raw|finishing_oil fat_component|-|year-round|oleocanthal hexanal|grassy peppery
honey|Honey|sweetener|sweet:1 floral:.6 honeyed:1|sticky|greek levantine french persian|caramelizing|sweet_component|-|year-round|-|floral sweet
jaggery|Jaggery / palm sugar|sweetener|sweet:1 caramelized:.8 earthy:.3|crumbly|indian south_indian indonesian thai|caramelizing|sweet_component|-|year-round|-|molasses
dark_chocolate|Dark chocolate (70%)|chocolate|bitter:.7 cocoa:1 sweet:.4 roasty:.4 fruity:.3 fatty:.5|smooth brittle|french mexican latin_american|emulsification baking|dessert_base bitter_accent|-|year-round|theobromine pyrazines|cocoa
coffee|Coffee|beverage|bitter:.8 roasty:1 cocoa:.3 fruity:.2|smooth|italian latin_american|reduction|bitter_accent|-|year-round|furfurylthiol caffeine pyrazines|dark roast
matcha|Matcha|beverage|bitter:.5 umami:.5 green:.8 astringent:.4|grainy|japanese|whipping|bitter_accent dessert_base|-|year-round|catechins theanine|grassy umami
flaky_salt|Flaky sea salt|condiment|salty:1|crunchy|french nordic|raw|salt_source crunch_element|-|year-round|-|clean salinity
"""
NON_VEGETARIAN = {"fish_sauce", "kimchi"} | STAPLE_NON_VEGETARIAN  # contain fish/shellfish/meat products
NOT_VEGAN_EXTRA = {"honey"}
# ingredients whose techniques are transformative -> TRANSFORMED_BY instead of COOKED_BY
TRANSFORMATIVE = {"fermentation", "pickling", "curing", "dehydration", "smoking", "candying", "confit", "puffing", "gelling"}

# Classic pairings (culinary knowledge). a b strength
PAIRINGS = """
mango chili .9|mango lime .9|mango coconut .85|mango cardamom .8|mango yogurt .85|mango jasmine_rice .85|mango cilantro .7|mango mint .7|mango ginger .7|mango saffron .7|mango pistachio .65|mango sumac .5|mango black_pepper .5|mango fish_sauce .55|mango shrimp .65
amchur chickpeas .75|amchur potato .75|amchur cumin .7|amchur okra .75
lemon garlic .9|lemon olive_oil .95|lemon parsley .85|lemon chicken .85|lemon white_fish .9|lemon tahini .9|lemon rosemary .75|lemon thyme .75|lemon feta .7|lemon dill .8|lemon honey .7|lemon sumac .7|lemon chickpeas .8|lemon black_pepper .7|lemon yogurt .7|lemon salmon .85|lemon mint .75|lemon parmesan .6
lime cilantro .95|lime chili .95|lime avocado .9|lime fish_sauce .9|lime coconut_milk .8|lime white_fish .9|lime shrimp .9|lime corn .8|lime mint .8|lime lemongrass .8|lime peanut .7|lime onion .75|lime black_beans .55|lime jaggery .65|lime mango .9
yuzu miso .8|yuzu salmon .8|yuzu soy_sauce .85|yuzu white_fish .8|yuzu honey .7|yuzu wasabi .6|yuzu sesame .5
orange fennel_seed .7|orange dark_chocolate .85|orange beetroot .75|orange chipotle .65|orange star_anise .7|orange cinnamon .75|orange olive .6|orange pork .7|orange carrot .75|orange almond .7
tamarind jaggery .95|tamarind chili .85|tamarind shrimp .75|tamarind peanut .75|tamarind cumin .8|tamarind lentils .85|tamarind curry_leaf .8|tamarind mustard_seed .75|tamarind coconut_milk .7|tamarind date .8|tamarind fish_sauce .75|tamarind rice_noodles .8|tamarind potato .75|tamarind yogurt .7
pineapple chili .85|pineapple pork .9|pineapple coconut .85|pineapple cilantro .7|pineapple lime .8|pineapple soy_sauce .6|pineapple fish_sauce .6
coconut lime .8|coconut cardamom .8|coconut jaggery .85|coconut curry_leaf .8|coconut chili .75|coconut pandan .85|coconut jasmine_rice .85|coconut banana .8|coconut dark_chocolate .7
coconut_milk lemongrass .9|coconut_milk turmeric .85|coconut_milk chili .85|coconut_milk shrimp .85|coconut_milk chicken .85|coconut_milk lime_leaf .85|coconut_milk galangal .85|coconut_milk curry_leaf .8|coconut_milk pumpkin .8|coconut_milk lentils .75|coconut_milk mustard_seed .7|coconut_milk ginger .8|coconut_milk jasmine_rice .8
banana cardamom .75|banana dark_chocolate .85|banana walnut .8|banana honey .75|banana cinnamon .8|banana peanut .75|banana jaggery .75
apple cinnamon .95|apple walnut .8|apple butter .85|apple honey .7|apple pork .8|apple dill .45|apple fennel_seed .55|apple cabbage .6
pomegranate walnut .85|pomegranate mint .8|pomegranate yogurt .75|pomegranate lamb .75|pomegranate pistachio .75|pomegranate eggplant .75|pomegranate feta .7|pomegranate sumac .7
strawberry balsamic .8|strawberry black_pepper .65|strawberry basil .7|strawberry cream .9|strawberry rose .7|strawberry dark_chocolate .8|strawberry mint .65
peach basil .7|peach honey .75|peach cream .8|peach ginger .7|peach almond .75|peach vanilla .8|peach burrata .0
raspberry dark_chocolate .85|raspberry rose .75|raspberry vanilla .8|raspberry pistachio .7|raspberry cream .8
date tahini .85|date walnut .8|date cardamom .8|date coffee .7|date pistachio .75|date lamb .65|date orange .65
avocado cilantro .9|avocado tomato .85|avocado chili .85|avocado onion .8|avocado corn .7|avocado black_beans .75|avocado wasabi .55|avocado sesame .55
tomato basil .95|tomato garlic .95|tomato olive_oil .95|tomato mozzarella .9|tomato onion .9|tomato cumin .75|tomato chili .8|tomato oregano .85|tomato feta .8|tomato egg .8|tomato cucumber .8|tomato ginger .7|tomato paneer .75|tomato parmesan .8|tomato smoked_paprika .7|tomato cream .75|tomato chickpeas .75|tomato eggplant .8
olive orange .6|olive feta .85|olive rosemary .75|olive tomato .8|olive lemon .8|olive oregano .75
sumac onion .8|sumac lamb .75|sumac chicken .75|sumac tomato .75|sumac yogurt .7|sumac parsley .75
mushroom garlic .9|mushroom thyme .9|mushroom butter .9|mushroom shallot .85|mushroom cream .85|mushroom parmesan .8|mushroom soy_sauce .8|mushroom rosemary .75|mushroom egg .75|mushroom arborio .85|mushroom miso .75|mushroom sourdough .7|mushroom black_pepper .7|mushroom beef .8|mushroom spinach .7|mushroom paneer .6|mushroom onion .8
shiitake soy_sauce .9|shiitake ginger .85|shiitake sesame_oil .85|shiitake kombu .9|shiitake miso .85|shiitake garlic .8|shiitake tofu .85|shiitake rice_noodles .75|shiitake star_anise .65|shiitake egg .7|shiitake pork .75
eggplant miso .9|eggplant tahini .9|eggplant garlic .9|eggplant tomato .85|eggplant yogurt .8|eggplant soy_sauce .8|eggplant chili .8|eggplant sesame .8|eggplant cumin .75|eggplant mint .7|eggplant ginger .7|eggplant smoked_paprika .65|eggplant onion .75
cauliflower cumin .85|cauliflower turmeric .85|cauliflower tahini .8|cauliflower potato .85|cauliflower ginger .7|cauliflower parmesan .7|cauliflower raisin .0|cauliflower pomegranate .6|cauliflower chili .7|cauliflower cilantro .7
potato cumin .85|potato rosemary .85|potato butter .9|potato garlic .85|potato turmeric .8|potato onion .85|potato smoked_paprika .75|potato dill .75|potato peas .8|potato cilantro .7|potato yogurt .7|potato egg .8|potato mustard_seed .75
sweet_potato chipotle .8|sweet_potato miso .75|sweet_potato lime .7|sweet_potato coconut_milk .75|sweet_potato maple .0|sweet_potato cinnamon .75|sweet_potato black_beans .75|sweet_potato tahini .65|sweet_potato sesame .6
beetroot feta .8|beetroot dill .8|beetroot yogurt .8|beetroot walnut .8|beetroot orange .75|beetroot horseradish .0|beetroot balsamic .7|beetroot cumin .6
carrot ginger .85|carrot cumin .8|carrot orange .8|carrot cardamom .75|carrot honey .75|carrot yogurt .7|carrot coriander_seed .7|carrot tahini .6
corn chili .85|corn lime .85|corn butter .85|corn cilantro .75|corn feta .7|corn smoked_paprika .65|corn black_beans .75|corn chipotle .75
okra tomato .8|okra cumin .75|okra amchur .75|okra onion .75|okra mustard_seed .7|okra turmeric .7
bell_pepper onion .85|bell_pepper tomato .85|bell_pepper smoked_paprika .8|bell_pepper garlic .8|bell_pepper feta .7|bell_pepper walnut .6|bell_pepper paneer .75
cucumber yogurt .9|cucumber mint .9|cucumber dill .9|cucumber rice_vinegar .85|cucumber feta .8|cucumber tomato .8|cucumber sesame .7|cucumber chili .7|cucumber lime .7|cucumber salmon .7
spinach paneer .9|spinach garlic .9|spinach nutmeg .75|spinach feta .85|spinach cream .8|spinach egg .75|spinach chickpeas .75|spinach sesame_oil .75|spinach lemon .7
cabbage gochujang .8|cabbage chili .75|cabbage ginger .75|cabbage pork .8|cabbage mustard_seed .7|cabbage caraway .0|cabbage rice_vinegar .75
radish rice_vinegar .8|radish butter .7|radish lime .7|radish salmon .65|radish miso .6
zucchini mint .75|zucchini lemon .75|zucchini feta .75|zucchini basil .75|zucchini parmesan .75|zucchini garlic .7
pumpkin sage .0|pumpkin coconut_milk .8|pumpkin cinnamon .8|pumpkin miso .7|pumpkin ginger .75|pumpkin pumpkin_seed .75|pumpkin parmesan .7|pumpkin chili .65|pumpkin nutmeg .75
peas mint .9|peas paneer .85|peas butter .75|peas cumin .7|peas potato .8
jackfruit chili .7|jackfruit coconut_milk .75|jackfruit smoked_paprika .65|jackfruit chipotle .7|jackfruit cumin .7|jackfruit corn_tortilla .7
onion garlic .9|onion cumin .75|onion chili .8|onion butter .8|onion thyme .75
shallot butter .85|shallot thyme .75|shallot lime .7|shallot fish_sauce .7|shallot chili .7
garlic chili .85|garlic ginger .9|garlic olive_oil .95|garlic butter .9|garlic parsley .85|garlic rosemary .85|garlic soy_sauce .85|garlic yogurt .8|garlic black_pepper .7|garlic lamb .8|garlic shrimp .85|garlic chicken .85
ginger soy_sauce .9|ginger scallion .0|ginger lemongrass .8|ginger honey .8|ginger sesame_oil .8|ginger chili .8|ginger turmeric .8|ginger salmon .8|ginger cardamom .75|ginger lime .75|ginger chicken .8|ginger rice_vinegar .75|ginger jaggery .7|ginger dark_chocolate .55|ginger pork .75
galangal lemongrass .9|galangal lime_leaf .9|galangal chili .8|galangal shrimp .75
lemongrass lime_leaf .9|lemongrass chili .85|lemongrass shrimp .85|lemongrass chicken .8|lemongrass fish_sauce .8|lemongrass ginger .8
lime_leaf chili .8|lime_leaf fish_sauce .75
curry_leaf mustard_seed .95|curry_leaf coconut .85|curry_leaf chili .8|curry_leaf asafoetida .85|curry_leaf lentils .8|curry_leaf shrimp .7|curry_leaf potato .75|curry_leaf turmeric .8|curry_leaf yogurt .7
cilantro chili .85|cilantro cumin .8|cilantro onion .8|cilantro mint .8|cilantro yogurt .75|cilantro coconut .7|cilantro peanut .65
basil mozzarella .9|basil olive_oil .9|basil garlic .85|basil parmesan .85|basil lemon .7|basil peach .7
thai_basil chili .85|thai_basil fish_sauce .8|thai_basil chicken .8|thai_basil coconut_milk .75|thai_basil lime .7
mint yogurt .9|mint lamb .85|mint pea .0|mint feta .75|mint chili .7|mint dark_chocolate .7|mint lime .8|mint cucumber .9
rosemary lamb .9|rosemary potato .85|rosemary olive_oil .8|rosemary garlic .85|rosemary honey .65
thyme chicken .8|thyme mushroom .9|thyme lemon .75|thyme butter .8|thyme beef .8
oregano feta .85|oregano lemon .8|oregano olive_oil .8|oregano chicken .75
dill salmon .9|dill yogurt .85|dill cucumber .9|dill potato .8|dill lemon .8|dill beetroot .8
parsley bulgur .85|parsley lemon .9|parsley mint .8|parsley garlic .85|parsley olive_oil .8
cardamom saffron .85|cardamom pistachio .85|cardamom rose .85|cardamom coffee .8|cardamom cream .8|cardamom dark_chocolate .7|cardamom basmati .8|cardamom yogurt .75|cardamom orange .7|cardamom jaggery .75|cardamom cinnamon .8
cumin coriander_seed .9|cumin chickpeas .85|cumin lamb .85|cumin yogurt .8|cumin lentils .85|cumin black_beans .8|cumin lime .7
coriander_seed fennel_seed .7|coriander_seed orange .65
turmeric black_pepper .8|turmeric lentils .85|turmeric coconut_milk .85
black_pepper parmesan .85|black_pepper beef .85|black_pepper strawberry .65|black_pepper egg .7
chili chocolate .0|chili dark_chocolate .75|chili lime .95|chili honey .7|chili garlic .85|chili peanut .75
kashmiri_chili paneer .8|kashmiri_chili yogurt .8|kashmiri_chili chicken .8|kashmiri_chili ghee .75
chipotle black_beans .8|chipotle lime .75|chipotle chicken .8|chipotle pork .8|chipotle dark_chocolate .7
smoked_paprika chickpeas .75|smoked_paprika shrimp .8|smoked_paprika egg .75|smoked_paprika garlic .8|smoked_paprika olive_oil .75
sichuan_pepper chili .95|sichuan_pepper tofu .85|sichuan_pepper garlic .8|sichuan_pepper pork .8|sichuan_pepper soy_sauce .75|sichuan_pepper star_anise .7
star_anise cinnamon .85|star_anise beef .85|star_anise pork .8|star_anise soy_sauce .8|star_anise rice_noodles .75
fennel_seed pork .8|fennel_seed tomato .65
cinnamon dark_chocolate .8|cinnamon lamb .75|cinnamon coffee .7|cinnamon clove .85|cinnamon honey .75
clove orange .7|clove basmati .7
nutmeg cream .8|nutmeg spinach .75|nutmeg butter .7
saffron basmati .9|saffron cream .8|saffron rose .8|saffron pistachio .8|saffron white_fish .7|saffron yogurt .7|saffron almond .75
vanilla cream .9|vanilla strawberry .8|vanilla coffee .75|vanilla peach .8|vanilla honey .7|vanilla dark_chocolate .8
fenugreek paneer .75|fenugreek potato .7|fenugreek cream .7|fenugreek chicken .75
mustard_seed asafoetida .85|mustard_seed lentils .75|mustard_seed coconut .75
ajwain chickpeas .7|ajwain potato .7|ajwain paneer .65
asafoetida lentils .9|asafoetida cumin .8
wasabi soy_sauce .9|wasabi salmon .85|wasabi avocado .55|wasabi white_fish .8
rose pistachio .9|rose cardamom .85|rose raspberry .75|rose honey .7|rose yogurt .7|rose dark_chocolate .65
pandan coconut .9|pandan jasmine_rice .85|pandan coconut_milk .85|pandan jaggery .75
paneer tomato .8|paneer butter .8|paneer cream .8|paneer kashmiri_chili .8|paneer yogurt .75|paneer ginger .7|paneer peas .85|paneer bell_pepper .75|paneer cumin .75|paneer mint .7
butter garlic .9|butter lemon .8|butter sage .0|butter honey .7|butter black_pepper .6
ghee cumin .9|ghee basmati .8|ghee lentils .85|ghee jaggery .75|ghee cardamom .75
yogurt chicken .85|yogurt garlic .8|yogurt honey .7|yogurt lamb .8
cream coffee .8|cream dark_chocolate .85|cream raspberry .8
parmesan egg .8|parmesan arborio .9|parmesan black_pepper .85
feta watermelon .0|feta honey .75|feta mint .75
egg soy_sauce .75|egg chili .7|egg butter .8|egg rice_noodles .7
chicken garlic .85|chicken ginger .8|chicken lemon .85
lamb yogurt .8|lamb cumin .85|lamb pomegranate .75|lamb mint .85|lamb date .65
pork soy_sauce .85|pork kimchi .85|pork ginger .75|pork gochujang .8|pork apple .8
beef soy_sauce .85|beef gochujang .75|beef star_anise .85|beef rice_noodles .8|beef chili .7
salmon miso .85|salmon soy_sauce .85|salmon ginger .8|salmon sesame .7|salmon cucumber .7|salmon yuzu .8
shrimp garlic .9|shrimp chili .85|shrimp lime .9|shrimp coconut_milk .85|shrimp rice_noodles .8|shrimp tamarind .75|shrimp fish_sauce .8
white_fish lime .9|white_fish chili .8|white_fish onion .7|white_fish ginger .8|white_fish soy_sauce .75|white_fish cilantro .75
tofu soy_sauce .9|tofu ginger .85|tofu garlic .8|tofu sesame_oil .85|tofu chili .8|tofu miso .85|tofu kimchi .75|tofu gochujang .75|tofu shiitake .85
tempeh soy_sauce .8|tempeh chili .8|tempeh peanut .75|tempeh garlic .75|tempeh jaggery .7
chickpeas tahini .95|chickpeas lemon .85|chickpeas garlic .85|chickpeas spinach .75|chickpeas tomato .75|chickpeas yogurt .7
lentils cumin .85|lentils garlic .8|lentils ginger .75|lentils ghee .85|lentils tomato .75
black_beans onion .75|black_beans corn_tortilla .85|black_beans avocado .75|black_beans pumpkin_seed .55
miso butter .8|miso sesame .8|miso honey .75|miso ginger .8|miso tofu .9|miso kombu .85|miso eggplant .9|miso rice_vinegar .7|miso dark_chocolate .55|miso corn .65
soy_sauce sesame_oil .9|soy_sauce rice_vinegar .85|soy_sauce honey .75|soy_sauce chili .75
fish_sauce jaggery .85|fish_sauce rice_noodles .85|fish_sauce chili .9|fish_sauce peanut .7
gochujang sesame_oil .85|gochujang honey .75|gochujang egg .75|gochujang rice_vinegar .7
kimchi egg .8|kimchi sesame_oil .8|kimchi jasmine_rice .8
rice_vinegar sesame_oil .85|rice_vinegar sesame .7
kombu shiitake .9|kombu soy_sauce .8|kombu white_fish .7
nori sesame .85|nori jasmine_rice .85|nori avocado .7|nori salmon .8
basmati cumin .8|basmati cardamom .8|basmati saffron .9|basmati lamb .8|basmati chicken .8|basmati yogurt .7
jasmine_rice coconut_milk .85|jasmine_rice mango .85
arborio mushroom .85|arborio butter .85|arborio parmesan .9|arborio saffron .75
quinoa lime .7|quinoa avocado .75|quinoa black_beans .75|quinoa cilantro .7
bulgur tomato .8|bulgur mint .85|bulgur lemon .8|bulgur pomegranate .7
corn_tortilla avocado .85|corn_tortilla chili .8|corn_tortilla pork .85|corn_tortilla black_beans .85|corn_tortilla chicken .8|corn_tortilla lime .75
flatbread yogurt .8|flatbread garlic .8|flatbread lamb .8|flatbread paneer .75|flatbread hummus .0|flatbread chickpeas .7|flatbread tahini .65
puff_pastry mushroom .75|puff_pastry apple .8|puff_pastry cheese .0|puff_pastry spinach .7|puff_pastry feta .7|puff_pastry butter .8
rice_noodles peanut .8|rice_noodles lime .8|rice_noodles cilantro .75
sourdough butter .85|sourdough olive_oil .85|sourdough tomato .75|sourdough avocado .75|sourdough egg .7
panko pork .8|panko chicken .8|panko shrimp .75|panko egg .7
cashew cardamom .75|cashew cream .7|cashew chili .65|cashew coconut .7|cashew jaggery .7|cashew chicken .7
almond honey .75|almond cardamom .75|almond orange .7|almond rose .65|almond saffron .75
pistachio rose .9|pistachio cardamom .85|pistachio honey .75|pistachio dark_chocolate .7|pistachio yogurt .7
walnut honey .8|walnut beetroot .8|walnut pomegranate .85|walnut dark_chocolate .75|walnut feta .65
hazelnut dark_chocolate .95|hazelnut coffee .85|hazelnut honey .7|hazelnut butter .7
peanut chili .8|peanut lime .75|peanut coconut_milk .75|peanut jaggery .75|peanut soy_sauce .7|peanut cilantro .65
sesame honey .7|sesame soy_sauce .8|sesame miso .8|sesame ginger .7
tahini honey .7|tahini garlic .8|tahini date .85|tahini dark_chocolate .6|tahini lemon .9
sesame_oil garlic .8|sesame_oil chili .8
pumpkin_seed chili .7|pumpkin_seed lime .65
olive_oil garlic .95|olive_oil feta .85|olive_oil chili .7|olive_oil rosemary .8
honey chili .7|honey soy_sauce .75|honey yogurt .8|honey thyme .7
jaggery coconut .85|jaggery cardamom .8|jaggery ghee .75|jaggery tamarind .95
dark_chocolate coffee .9|dark_chocolate flaky_salt .85|dark_chocolate orange .85|dark_chocolate chili .75|dark_chocolate hazelnut .95
coffee cream .8|coffee cardamom .8
matcha white_chocolate .0|matcha cream .75|matcha honey .6|matcha sesame .7|matcha yuzu .6|matcha strawberry .55
flaky_salt caramel .0|flaky_salt dark_chocolate .85|flaky_salt tomato .7|flaky_salt butter .75
"""

# Substitutions: a b diet-tag notes
REPLACES = """
tofu paneer vegan Firm tofu replaces paneer for vegan dishes (pressed, seared)
coconut_milk cream vegan Coconut milk replaces cream in sauces and curries
cashew cream vegan Blended soaked cashews replace cream
olive_oil butter vegan Olive oil replaces butter in savory cooking
jaggery honey vegan Jaggery replaces honey as an unrefined sweetener
tempeh chicken vegan Tempeh replaces chicken as a firm protein
jackfruit pork vegan Young jackfruit replaces pulled pork
mushroom beef vegetarian Mushroom replaces beef for umami depth
lentils beef vegetarian Lentils replace minced meat
miso parmesan vegan Miso replaces parmesan's salty umami
lime lemon - Lime replaces lemon
lemon lime - Lemon replaces lime
yuzu lemon - Yuzu replaces lemon with floral acidity
tamarind lime - Tamarind replaces lime as a fruity acid
amchur lemon - Amchur replaces lemon as a dry souring agent
sumac lemon - Sumac replaces lemon as a dry, tart finish
ghee butter - Ghee replaces butter for high-heat cooking
yogurt cream - Yogurt replaces cream for a lighter, tangy sauce
quinoa basmati - Quinoa replaces rice for a higher-protein base
chickpeas paneer vegan Chickpeas replace paneer as protein
soy_sauce fish_sauce vegetarian Soy sauce replaces fish sauce
corn_tortilla flatbread gluten_free Corn tortilla replaces wheat flatbread
quinoa bulgur gluten_free Quinoa replaces bulgur
rice_noodles bulgur gluten_free Rice noodles replace wheat-based grains
pumpkin_seed peanut nut_free Pumpkin seeds replace peanuts for crunch
sesame cashew nut_free Toasted sesame replaces cashew crunch
tahini cashew nut_free Tahini replaces cashew cream
coconut_milk yogurt vegan Coconut milk replaces yogurt in marinades and curries
avocado cream vegan Avocado replaces cream for richness in cold dishes
egg tofu - Egg replaces tofu (vegetarian, non-vegan)
white_fish chicken pescatarian White fish replaces chicken
shrimp pork pescatarian Shrimp replaces pork
smoked_paprika chipotle - Smoked paprika replaces chipotle for smoke with less heat
kimchi cabbage - Kimchi replaces cabbage for fermented sour crunch
panko sourdough - Panko replaces bread crumbs
tofu egg vegan Crumbled firm tofu replaces egg in scrambles and fried rice
tahini peanut nut_free Tahini replaces peanut butter in satay-style sauces
coconut almond nut_free Toasted coconut replaces almond for crunch and richness
pumpkin_seed pistachio nut_free Pumpkin seeds replace pistachios (similar green crunch)
sesame walnut nut_free Toasted sesame replaces walnut crunch
olive_oil ghee vegan Olive oil replaces ghee for sautéing
coconut_milk paneer vegan Coconut milk carries the richness of paneer-based curries
"""

# Documented or well-known conflicts
CONFLICTS = """
pineapple yogurt Raw pineapple's bromelain breaks down milk proteins and can turn dairy bitter (documented enzyme effect)
pineapple cream Raw pineapple's bromelain breaks down milk proteins and can turn dairy bitter (documented enzyme effect)
lemon cream Strong acid curdles hot cream unless stabilized
lime coconut_milk Prolonged boiling with acid can split coconut milk (add acid at the end)
fish_sauce dark_chocolate Funky fish sauce tends to clash with dessert chocolate (culinary heuristic)
wasabi dark_chocolate Sharp isothiocyanate heat clashes with chocolate (culinary heuristic)
"""

ENHANCES = """
flaky_salt fla:sweet 0.8 Salt suppresses bitterness, letting sweetness read clearer
flaky_salt fla:bitter 0.6 Salt reduces perceived bitterness
kombu shiitake 0.9 Glutamate (kombu) and guanylate (shiitake) give documented umami synergy
kombu white_fish 0.75 Glutamate (kombu) and inosinate (fish) give documented umami synergy
parmesan mushroom 0.8 Glutamate-rich cheese amplifies mushroom savoriness
tec:tempering fla:aromatic 0.85 Blooming spices in fat releases fat-soluble aroma compounds
tec:toasting fla:nutty 0.85 Dry heat drives Maillard / pyrazine formation
tec:charring fla:smoky 0.8 Charring produces smoke-like phenolic aromas
lime fla:sour 0.7 Fresh lime adds bright acidity at the finish
"""

# Reference dishes: id|name|cuisines|ingredients|served_with
DISHES = """
palak_paneer|Palak paneer|indian|spinach paneer garlic ginger cumin cream chili onion|flatbread
butter_chicken|Butter chicken|indian|chicken butter tomato cream kashmiri_chili ginger garlic fenugreek yogurt|basmati flatbread
chana_masala|Chana masala|indian|chickpeas tomato onion cumin coriander_seed amchur ginger chili|basmati
dal_tadka|Dal tadka|indian|lentils ghee cumin garlic turmeric chili asafoetida tomato|basmati
mango_lassi|Mango lassi|indian|mango yogurt cardamom|-
biryani|Biryani|indian persian|basmati lamb saffron yogurt onion cardamom cinnamon mint ghee|raita
raita|Raita|indian|yogurt cucumber mint cumin|biryani
aloo_gobi|Aloo gobi|indian|potato cauliflower turmeric cumin ginger cilantro|flatbread
sambar|Sambar|south_indian|lentils tamarind curry_leaf mustard_seed asafoetida okra turmeric chili|-
kheer|Kheer|indian|basmati cream cardamom saffron pistachio jaggery|-
paneer_tikka|Paneer tikka|indian|paneer yogurt kashmiri_chili bell_pepper onion lemon cumin|-
aloo_chaat|Aloo chaat|indian|potato tamarind chili yogurt cilantro cumin pomegranate|-
miso_soup|Miso soup|japanese|miso tofu kombu|-
nasu_dengaku|Nasu dengaku (miso eggplant)|japanese|eggplant miso sesame honey|-
salmon_teriyaki|Salmon teriyaki|japanese|salmon soy_sauce ginger honey sesame|-
mapo_tofu|Mapo tofu|sichuan|tofu sichuan_pepper chili garlic ginger soy_sauce pork|-
bibimbap|Bibimbap|korean|jasmine_rice gochujang egg sesame_oil spinach mushroom beef|-
kimchi_fried_rice|Kimchi fried rice|korean|kimchi jasmine_rice egg sesame_oil gochujang|-
pad_thai|Pad thai|thai|rice_noodles tamarind fish_sauce peanut lime egg shrimp jaggery|-
tom_yum|Tom yum|thai|lemongrass lime_leaf galangal chili shrimp fish_sauce lime mushroom|-
green_curry|Thai green curry|thai|coconut_milk chili lemongrass galangal lime_leaf chicken thai_basil fish_sauce|jasmine_rice
mango_sticky_rice|Mango sticky rice|thai|mango jasmine_rice coconut_milk pandan|-
pho|Pho|vietnamese|beef rice_noodles star_anise cinnamon ginger cilantro lime fish_sauce|-
tempeh_goreng|Tempeh goreng|indonesian|tempeh jaggery chili garlic shallot|-
guacamole|Guacamole|mexican|avocado lime cilantro onion chili tomato|-
mole|Mole negro|mexican|dark_chocolate chili cinnamon sesame onion garlic|-
al_pastor|Tacos al pastor|mexican|pork pineapple chili onion cilantro corn_tortilla|-
ceviche|Ceviche|peruvian|white_fish lime onion chili cilantro corn|-
hummus|Hummus|levantine|chickpeas tahini lemon garlic olive_oil|flatbread
falafel|Falafel|levantine|chickpeas parsley cilantro cumin garlic onion|hummus
shakshuka|Shakshuka|levantine north_african|tomato egg cumin smoked_paprika chili onion bell_pepper|sourdough
greek_salad|Greek salad|greek|tomato cucumber feta olive oregano olive_oil onion|-
tabbouleh|Tabbouleh|levantine|bulgur parsley mint tomato lemon olive_oil|-
baba_ganoush|Baba ganoush|levantine|eggplant tahini lemon garlic olive_oil|flatbread
ratatouille|Ratatouille|french|eggplant zucchini tomato bell_pepper onion garlic thyme olive_oil|-
mushroom_risotto|Mushroom risotto|italian|arborio mushroom parmesan butter onion thyme|-
caprese|Caprese salad|italian|tomato mozzarella basil olive_oil|-
duxelles_tart|Mushroom duxelles tart|french|mushroom shallot butter thyme puff_pastry|-
tiramisu|Tiramisu|italian|coffee cream egg dark_chocolate|-
mexican_hot_chocolate|Mexican hot chocolate|mexican|dark_chocolate cinnamon chili vanilla|-
gravlax|Gravlax|nordic|salmon dill flaky_salt|-
fesenjan|Fesenjan|persian|walnut pomegranate chicken onion cinnamon|basmati
"""


# =====================================================================
def _rows(block: str):
    for line in block.strip().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            yield line


def _edge(src, rel, dst, strength=0.7, confidence=0.8, evidence="culinary", notes="", provenance=None):
    return {
        "s": src, "t": dst, "type": rel,
        "strength": round(float(strength), 3), "confidence": round(float(confidence), 3),
        "evidence": evidence, "source": SOURCE, "notes": notes,
        "provenance": provenance or f"seed:{rel.lower()}",
    }


TASTE_SENSATION = {"sweet", "sour", "salty", "bitter", "umami", "spicy", "pungent", "cooling", "astringent", "fatty"}


def build_seed_graph() -> dict:
    """Return ``{"nodes": [...], "edges": [...]}`` with fully-qualified ids."""
    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    def node(nid, label, name, **props):
        nodes[nid] = {"id": nid, "label": label, "name": name, **props}

    # flavors
    for r in _rows(FLAVORS):
        fid, name, kind, desc = r.split("|")
        node(f"fla:{fid}", "Flavor", name, kind=kind, description=desc)
    for block, rel, ev in ((FLAVOR_BALANCES, "BALANCES", "principle"),
                           (FLAVOR_COMPLEMENTS, "COMPLEMENTS", "principle"),
                           (FLAVOR_CONFLICTS, "CONFLICTS_WITH", "hypothesis")):
        seen = set()
        for r in _rows(block):
            a, b, s, *note = r.split(" ")
            key = tuple(sorted((a, b)))
            if key in seen:
                continue
            seen.add(key)
            edges.append(_edge(f"fla:{a}", rel, f"fla:{b}", s, 0.75, ev, " ".join(note)))

    # textures
    for r in _rows(TEXTURES):
        tid, name, desc = r.split("|")
        node(f"tex:{tid}", "Texture", name, description=desc)
    for r in _rows(TEXTURE_CONTRASTS):
        a, b, s = r.split(" ")
        edges.append(_edge(f"tex:{a}", "CONTRASTS_WITH", f"tex:{b}", s, 0.8, "principle",
                           f"{a} against {b} creates textural contrast"))

    # equipment
    for r in _rows(EQUIPMENT):
        eid, name = r.split("|")
        node(f"equ:{eid}", "Equipment", name)

    # cuisines (before techniques so USED_IN_CUISINE targets exist)
    for r in _rows(CUISINES):
        cid, name, region, related = r.split("|")
        node(f"cui:{cid}", "Cuisine", name, region=region)
    seen = set()
    for r in _rows(CUISINES):
        cid, _, _, related = r.split("|")
        for o in related.split():
            key = tuple(sorted((cid, o)))
            if key not in seen:
                seen.add(key)
                edges.append(_edge(f"cui:{cid}", "RELATED_TO", f"cui:{o}", 0.6, 0.7, "culinary",
                                   "Overlapping culinary traditions (shared ingredients / history)"))

    # techniques
    for r in _rows(TECHNIQUES):
        tid, name, diff, mins, common, req, fl, tx, cuis, desc = r.split("|")
        node(f"tec:{tid}", "Technique", name, difficulty=int(diff), minutes=int(mins),
             commonness=float(common), description=desc)
        if req != "-":
            for e in req.split():
                e = EQUIPMENT_ALIASES.get(e, e)
                edges.append(_edge(f"tec:{tid}", "REQUIRES", f"equ:{e}", 1.0, 0.9, "culinary",
                                   "any_of: one listed piece of equipment is sufficient"))
        if fl != "-":
            for f in fl.split():
                edges.append(_edge(f"fla:{f}", "PRODUCED_BY", f"tec:{tid}", 0.8, 0.8, "culinary",
                                   f"{name} develops {f} character"))
        if tx != "-":
            for t in tx.split():
                edges.append(_edge(f"tex:{t}", "PRODUCED_BY", f"tec:{tid}", 0.8, 0.8, "culinary",
                                   f"{name} produces {t} texture"))
        for c in cuis.split():
            edges.append(_edge(f"tec:{tid}", "USED_IN_CUISINE", f"cui:{c}", 0.7, 0.75, "culinary",
                               "Technique characteristic of this tradition"))

    # components & roles
    for cid, name, desc in COMPONENTS:
        node(f"cmp:{cid}", "Component", name, description=desc)
    role_component = {}
    for r in _rows(ROLES):
        rid, name, comp = r.split("|")
        role_component[rid] = comp
        node(f"rol:{rid}", "Role", name, component=comp)
        edges.append(_edge(f"rol:{rid}", "FILLS_COMPONENT", f"cmp:{comp}", 1.0, 0.95, "culinary"))

    # diets
    for did, name in DIETS.items():
        node(f"die:{did}", "Diet", name)

    # compounds
    for r in _rows(COMPOUNDS):
        cid, name, klass, flv, desc = r.split("|")
        node(f"cpd:{cid}", "Compound", name, compound_class=klass, description=desc,
             evidence="documented")
        for f in flv.split():
            edges.append(_edge(f"cpd:{cid}", "RELATED_TO", f"fla:{f}", 0.85, 0.85, "documented",
                               f"{name} contributes {f} character"))
    for r in _rows(COMPOUND_ENHANCES):
        a, b, s, *note = r.split(" ")
        edges.append(_edge(f"cpd:{a}", "ENHANCES", f"cpd:{b}", s, 0.9, "documented", " ".join(note)))

    # ingredients
    compound_members = defaultdict(list)
    seen_ing = set()
    for r in _rows(INGREDIENTS + STAPLE_INGREDIENTS + BASE_INGREDIENTS + COMPOSITE_INGREDIENTS):
        (iid, name, cat, flv, tex, cuis, techs, roles, allergens, season, cpds, aroma) = r.split("|")
        if iid in seen_ing:
            raise ValueError(f"duplicate ingredient row {iid}")
        seen_ing.add(iid)
        allergen_list = [] if allergens == "-" else allergens.split()
        flavor_w = {k: float(v) for k, v in (p.split(":") for p in flv.split())}
        roles_l = roles.split()
        components = sorted({role_component[x] for x in roles_l})
        nonveg = cat in {"meat", "poultry", "seafood"} or iid in NON_VEGETARIAN
        vegetarian = not nonveg
        vegan = vegetarian and not ({"dairy", "egg"} & set(allergen_list)) and iid not in NOT_VEGAN_EXTRA
        diets = _diets(allergen_list, vegetarian, vegetarian or cat == "seafood" or iid in NON_VEGETARIAN, vegan)
        node(f"ing:{iid}", "Ingredient", name, category=cat,
             flavor_profile=[f"{k}:{v}" for k, v in flavor_w.items()],
             textures=tex.split(), cuisines=cuis.split(), techniques=techs.split(),
             roles=roles_l, components=components, culinary_role=roles_l[0],
             allergens=allergen_list, diets=diets, season=season, aroma=aroma,
             compounds=[] if cpds == "-" else cpds.split())
        for f, w in flavor_w.items():
            rel = "HAS_FLAVOR" if f in TASTE_SENSATION else "HAS_AROMA"
            edges.append(_edge(f"ing:{iid}", rel, f"fla:{f}", w, 0.8, "culinary"))
        for t in tex.split():
            edges.append(_edge(f"ing:{iid}", "HAS_TEXTURE", f"tex:{t}", 0.8, 0.8, "culinary"))
        for c in cuis.split():
            edges.append(_edge(f"ing:{iid}", "USED_IN_CUISINE", f"cui:{c}", 0.8, 0.8, "culinary"))
        for t in techs.split():
            rel = "TRANSFORMED_BY" if t in TRANSFORMATIVE else "COOKED_BY"
            edges.append(_edge(f"ing:{iid}", rel, f"tec:{t}", 0.8, 0.8, "culinary"))
        for ro in roles_l:
            edges.append(_edge(f"ing:{iid}", "HAS_CULINARY_ROLE", f"rol:{ro}", 0.9, 0.85, "culinary"))
        for d in diets:
            edges.append(_edge(f"ing:{iid}", "HAS_DIETARY_PROPERTY", f"die:{d}", 1.0, 0.9, "culinary",
                               "Derived from category and allergen data; always check labels"))
        if cpds != "-":
            for c in cpds.split():
                edges.append(_edge(f"ing:{iid}", "CONTAINS_COMPOUND", f"cpd:{c}", 0.8, 0.85, "documented",
                                   nodes[f"cpd:{c}"]["description"]))
                compound_members[c].append(iid)

    ing_ids = {k[4:] for k, v in nodes.items() if v["label"] == "Ingredient"}

    # derived shared-compound edges (food-pairing hypothesis)
    shared = defaultdict(list)
    for c, members in compound_members.items():
        for a, b in combinations(sorted(members), 2):
            shared[(a, b)].append(c)
    for (a, b), cs in shared.items():
        names = ", ".join(nodes[f"cpd:{c}"]["name"] for c in cs)
        edges.append(_edge(f"ing:{a}", "SHARES_COMPOUND_WITH", f"ing:{b}", min(1.0, 0.45 + 0.15 * len(cs)),
                           0.55, "derived", f"Shared: {names}. Food-pairing hypothesis, not proof.",
                           provenance="derived:shared CONTAINS_COMPOUND"))

    # pairings (ignore placeholder rows with strength 0 or unknown ingredients)
    seen = set()
    for chunk in _rows(PAIRINGS):
        for item in chunk.split("|"):
            a, b, s = item.split()
            if float(s) <= 0 or a not in ing_ids or b not in ing_ids or a == b:
                continue
            key = tuple(sorted((a, b)))
            if key in seen:
                continue
            seen.add(key)
            edges.append(_edge(f"ing:{key[0]}", "PAIRS_WITH", f"ing:{key[1]}", s, 0.85, "culinary",
                               "Classic pairing"))

    for r in _rows(REPLACES + STAPLE_REPLACES + COMPOSITE_REPLACES):
        a, b, tag, *note = r.split(" ")
        edges.append(_edge(f"ing:{a}", "REPLACES", f"ing:{b}", 0.75, 0.8, "culinary", " ".join(note),
                           provenance=f"seed:replaces:{tag}"))
    for r in _rows(CONFLICTS):
        a, b, *note = r.split(" ")
        n = " ".join(note)
        edges.append(_edge(f"ing:{a}", "CONFLICTS_WITH", f"ing:{b}", 0.7, 0.75,
                           "documented" if "documented" in n else "hypothesis", n))
    for r in _rows(ENHANCES):
        a, b, s, *note = r.split(" ")
        src = a if ":" in a else f"ing:{a}"
        dst = b if ":" in b else f"ing:{b}"
        n = " ".join(note)
        edges.append(_edge(src, "ENHANCES", dst, s, 0.8, "documented" if "documented" in n else "culinary", n))

    # reference dishes
    dish_ids = set()
    for r in _rows(DISHES + STAPLE_DISHES):
        did, name, cuis, ings, served = r.split("|")
        dish_ids.add(did)
        node(f"dish:{did}", "Dish", name, ingredients=ings.split(), cuisines=cuis.split(), reference=True)
        for c in cuis.split():
            edges.append(_edge(f"dish:{did}", "USED_IN_CUISINE", f"cui:{c}", 1.0, 0.9, "culinary"))
        for i in ings.split():
            edges.append(_edge(f"ing:{i}", "USED_IN_DISH", f"dish:{did}", 0.9, 0.9, "culinary",
                               "Traditional component of a reference dish"))
    for r in _rows(DISHES + STAPLE_DISHES):
        did, _, _, _, served = r.split("|")
        if served != "-":
            for s in served.split():
                target = f"dish:{s}" if s in dish_ids else f"ing:{s}"
                edges.append(_edge(f"dish:{did}", "SERVED_WITH", target, 0.8, 0.85, "culinary"))

    _add_dataset_layer(nodes, edges)
    from .extended_layer import add_extended_layer
    add_extended_layer(nodes, edges)
    _add_composite_layer(nodes, edges)
    from .wikidata_layer import add_wikidata_layer
    add_wikidata_layer(nodes, edges, _edge)
    from .off_layer import add_off_layer
    add_off_layer(nodes, edges, _edge)

    # sanity: drop edges pointing at unknown nodes, loudly
    missing = [(e["s"], e["t"]) for e in edges if e["s"] not in nodes or e["t"] not in nodes]
    if missing:
        raise ValueError(f"Seed edges reference unknown nodes: {missing[:10]}")
    return {"nodes": list(nodes.values()), "edges": edges}


def _diets(allergen_list, vegetarian: bool, pescatarian: bool, vegan: bool) -> list[str]:
    diets = []
    if vegan: diets.append("vegan")
    if vegetarian: diets.append("vegetarian")
    if pescatarian: diets.append("pescatarian")
    if "gluten" not in allergen_list: diets.append("gluten_free")
    if "dairy" not in allergen_list: diets.append("dairy_free")
    if not ({"tree_nut", "peanut"} & set(allergen_list)): diets.append("nut_free")
    if "egg" not in allergen_list: diets.append("egg_free")
    return diets


def _add_composite_layer(nodes: dict, edges: list) -> None:
    """Allergen nodes, CONTAINS_ALLERGEN edges on base foods and MADE_WITH chains for composite foods.

    A composite's allergens and diets are derived from its chains (see app/composites.py), so a
    composite is unsafe exactly when the graph holds a path from it to an Allergen node."""
    comp = parse_composition()
    names = {k[4:]: v["name"] for k, v in nodes.items() if v["label"] == "Ingredient"}
    for parent, kids in comp.items():
        missing = [x for x in [parent] + [c for c, _ in kids] if x not in names]
        if missing:
            raise ValueError(f"composition of {parent} references unknown ingredients: {missing}")
    memo: dict[str, tuple[frozenset, bool, bool, bool]] = {}

    def derive(iid, stack=()):
        """(allergens, has meat, has fish/seafood, has honey) reachable from iid."""
        if iid in memo:
            return memo[iid]
        if iid in stack:
            raise ValueError(f"MADE_WITH cycle: {' -> '.join(stack + (iid,))}")
        n = nodes[f"ing:{iid}"]
        if iid not in comp:
            alls = frozenset(n.get("allergens") or [])
            cat = n.get("category")
            meat = cat in {"meat", "poultry"} or iid == "chicken_broth"
            sea = cat == "seafood" or bool({"fish", "shellfish"} & alls)
            out = (alls, meat, sea, iid in NOT_VEGAN_EXTRA)
        else:
            parts = [derive(c, stack + (iid,)) for c, _ in comp[iid]]
            out = (frozenset().union(*(p[0] for p in parts)), any(p[1] for p in parts),
                   any(p[2] for p in parts), any(p[3] for p in parts))
        memo[iid] = out
        return out

    for parent in comp:
        alls, meat, sea, honey = derive(parent)
        n = nodes[f"ing:{parent}"]
        declared = set(n.get("allergens") or [])
        if declared - alls:  # a composite must never lose an allergen it was hand-tagged with
            raise ValueError(f"{parent}: chains reach {sorted(alls)} but it was tagged {sorted(declared)}")
        vegetarian = not (meat or sea)
        vegan = vegetarian and not ({"dairy", "egg"} & alls) and not honey
        n["allergens"] = sorted(alls)
        n["diets"] = _diets(n["allergens"], vegetarian, not meat, vegan)
        n["composite"] = True
        n["made_with"] = [f"ing:{c}" for c, _ in comp[parent]]
        n["source_url"] = SOURCES[parent]
        n.pop("allergens_verified", None)
    for iid in NOT_FOR_INVENTION:
        nodes[f"ing:{iid}"]["invent_ok"] = False
    # diet edges of composites follow the derived diets
    edges[:] = [e for e in edges if not (e["type"] == "HAS_DIETARY_PROPERTY" and e["s"][4:] in comp)]
    for parent in comp:
        for d in nodes[f"ing:{parent}"]["diets"]:
            edges.append(_edge(f"ing:{parent}", "HAS_DIETARY_PROPERTY", f"die:{d}", 1.0, 0.9, "derived",
                               "Derived from the MADE_WITH chains of this composite food",
                               provenance="derived:made_with"))
    for key, name in ALLERGENS.items():
        nodes[f"alg:{key}"] = {"id": f"alg:{key}", "label": "Allergen", "name": name, "key": key}
    for nid, n in list(nodes.items()):
        if n["label"] != "Ingredient" or nid[4:] in comp:
            continue
        verified = n.get("allergens_verified") is not False
        for a in n.get("allergens") or []:
            if f"alg:{a}" not in nodes:
                continue
            edges.append(_edge(nid, "CONTAINS_ALLERGEN", f"alg:{a}", 1.0, 0.95 if verified else 0.5,
                               "culinary" if verified else "dataset",
                               f"{n['name']} contains {ALLERGENS[a].lower()}" if verified else
                               f"Heuristic from the ingredient name; {n['name']} is not hand-verified",
                               provenance="seed:allergen" if verified else "dataset:allergen_heuristic"))
    for parent, kids in comp.items():
        for child, certainty in kids:
            e = _edge(f"ing:{parent}", "MADE_WITH", f"ing:{child}", 1.0 if certainty == "always" else 0.6,
                      0.9 if certainty == "always" else 0.7, "culinary",
                      composition_notes(parent, child, certainty, names), provenance="seed:made_with")
            e["certainty"] = certainty
            e["source_url"] = SOURCES[parent]
            e["certainty_rank"] = CERTAINTY_RANK[certainty]
            edges.append(e)


DATASET_PATH = Path(__file__).resolve().parents[1] / "data" / "datasets" / "ahn2011_derived.json"
COMPOUND_NEIGHBORS_PER_INGREDIENT = 10


def _add_dataset_layer(nodes: dict, edges: list) -> None:
    """Merge the Ahn et al. (2011) recipe and compound statistics, when present.

    The layer adds recipe frequency properties to Ingredient nodes, plus two kinds of edges:
    CO_OCCURS_WITH (real recipe co-occurrence, which the novelty engine uses) and
    dataset-backed SHARES_COMPOUND_WITH (the top compound neighbours per ingredient).
    """
    if not DATASET_PATH.exists():
        return
    data = json.loads(DATASET_PATH.read_text())
    src = data["source"]
    n = data["n_recipes"]
    for iid, info in data["ingredients"].items():
        nd = nodes.get(f"ing:{iid}")
        if nd:
            nd.update(recipe_count=info["recipe_count"], recipe_prevalence=info["recipe_prevalence"],
                      dataset_compound_count=info["compound_count"],
                      dataset_approximate=info["approximate"], dataset_names=info["dataset_names"],
                      dataset_regions=info["top_regions"])
    for p in data["cooccurrence"]:
        a, b = f"ing:{p['a']}", f"ing:{p['b']}"
        if a in nodes and b in nodes:
            strength = min(1.0, math.log1p(p["count"]) / math.log1p(2000))
            e = _edge(a, "CO_OCCURS_WITH", b, strength, 0.9, "dataset",
                      f"Co-occurs in {p['count']} of {n:,} recipes (lift {p['lift']}); "
                      f"{p['shared_compounds']} shared flavor compounds",
                      provenance="dataset:ahn2011:recipes")
            e.update(count=p["count"], lift=p["lift"], shared_compounds=p["shared_compounds"], source=src)
            edges.append(e)
    per = defaultdict(list)
    comp_count = {k: v["compound_count"] or 1 for k, v in data["ingredients"].items()}
    for p in data["shared_compounds"]:
        jac = p["shared"] / (comp_count[p["a"]] + comp_count[p["b"]] - p["shared"])
        per[p["a"]].append((jac, p))
        per[p["b"]].append((jac, p))
    keep = {}
    for iid, lst in per.items():
        for jac, p in sorted(lst, key=lambda x: -x[0])[:COMPOUND_NEIGHBORS_PER_INGREDIENT]:
            keep[(p["a"], p["b"])] = (jac, p)
    for (a, b), (jac, p) in keep.items():
        if f"ing:{a}" in nodes and f"ing:{b}" in nodes:
            e = _edge(f"ing:{a}", "SHARES_COMPOUND_WITH", f"ing:{b}", min(1.0, 0.3 + jac * 2), 0.65, "dataset",
                      f"Share {p['shared']} flavor compounds (e.g. {', '.join(p['examples'][:4])}). "
                      "Food-pairing hypothesis: supportive in Western cuisines, not universal.",
                      provenance="dataset:ahn2011:ingr_comp")
            e.update(count=p["shared"], source=src)
            edges.append(e)


if __name__ == "__main__":  # pragma: no cover
    g = build_seed_graph()
    from collections import Counter
    print(Counter(n["label"] for n in g["nodes"]))
    print(len(g["edges"]), Counter(e["type"] for e in g["edges"]))
