"""Import the Ahn et al. (2011) flavor-network dataset into FoodForge's seed.

Dataset: "Flavor network and the principles of food pairing", Y.-Y. Ahn, S. E. Ahnert,
J. P. Bagrow, A.-L. Barabási. Sci. Rep. 1, 196 (2011), doi:10.1038/srep00196.
Data: Zenodo record 11449658 (flavor_network_data.zip, CC BY 4.0).

What we derive (written to data/datasets/ahn2011_derived.json, committed so seeding
is reproducible offline):
  * per-ingredient recipe frequency across 56,498 recipes (allrecipes, epicurious, menupan)
  * per-pair co-occurrence count and lift  -> CO_OCCURS_WITH edges (used by the novelty engine)
  * per-pair shared flavor-compound counts -> SHARES_COMPOUND_WITH edges (food-pairing hypothesis)
  * per-ingredient regional usage counts (the paper's 11 regions)

Usage:
    python scripts/import_datasets.py                 # downloads into data/raw/
    python scripts/import_datasets.py --from-dir PATH # use an already-extracted copy
    python scripts/import_datasets.py --extended      # + the extended layer (all common dataset ingredients)

The extended layer (data/datasets/ahn2011_extended.json) adds every dataset ingredient used in at least
EXT_MIN_RECIPES recipes that FoodForge has not curated, plus the 1,107 flavor compounds. It reads the
paper's supplementary files (srep00196-s3.csv: 56,498 recipes with region; ingr_info / comp_info /
ingr_comp .tsv), fetched from Zenodo or, if that is unreachable, a public GitHub mirror of the same files.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "ahn2011"
OUT = ROOT / "data" / "datasets" / "ahn2011_derived.json"
URL = "https://zenodo.org/api/records/11449658/files/flavor_network_data.zip/content"
EXPECTED_SIZE = 829650

# FoodForge ingredient id -> (dataset names, approximate?)  Names are unioned.
MAPPING: dict[str, tuple[list[str], bool]] = {
    "mango": (["mango"], False), "lemon": (["lemon", "lemon_juice", "lemon_peel"], False),
    "lime": (["lime", "lime_juice"], False), "orange": (["orange", "orange_juice", "orange_peel"], False),
    "tamarind": (["tamarind"], False), "pineapple": (["pineapple"], False),
    "coconut": (["coconut"], False), "coconut_milk": (["coconut"], True),
    "banana": (["banana"], False), "apple": (["apple"], False), "strawberry": (["strawberry"], False),
    "peach": (["peach"], False), "raspberry": (["raspberry"], False), "date": (["date"], False),
    "avocado": (["avocado"], False), "tomato": (["tomato", "tomato_juice"], False),
    "olive": (["olive"], False), "sumac": (["sumac"], False), "mushroom": (["mushroom"], False),
    "shiitake": (["shiitake"], False), "cauliflower": (["cauliflower"], False),
    "potato": (["potato"], False), "sweet_potato": (["sweet_potato"], False),
    "beetroot": (["beet"], False), "carrot": (["carrot"], False), "corn": (["corn"], False),
    "okra": (["okra"], False), "bell_pepper": (["bell_pepper", "green_bell_pepper"], False),
    "cucumber": (["cucumber"], False), "cabbage": (["cabbage", "chinese_cabbage"], False),
    "radish": (["radish"], False), "zucchini": (["zucchini"], False),
    "pumpkin": (["pumpkin", "squash"], False), "peas": (["pea"], False),
    "onion": (["onion"], False), "shallot": (["shallot"], False), "garlic": (["garlic"], False),
    "ginger": (["ginger"], False), "lemongrass": (["lemongrass"], False),
    "lime_leaf": (["kaffir_lime"], True), "cilantro": (["cilantro"], False),
    "basil": (["basil"], False), "mint": (["mint", "spearmint"], False),
    "rosemary": (["rosemary"], False), "thyme": (["thyme"], False), "oregano": (["oregano"], False),
    "dill": (["dill"], False), "parsley": (["parsley"], False), "cardamom": (["cardamom"], False),
    "cumin": (["cumin"], False), "coriander_seed": (["coriander"], True),
    "turmeric": (["turmeric"], False), "black_pepper": (["black_pepper"], False),
    "chili": (["cayenne", "thai_pepper", "tabasco_pepper"], True),
    "star_anise": (["star_anise"], False), "fennel_seed": (["fennel"], True),
    "cinnamon": (["cinnamon"], False), "clove": (["clove"], False), "nutmeg": (["nutmeg"], False),
    "saffron": (["saffron"], False), "vanilla": (["vanilla"], False),
    "fenugreek": (["fenugreek"], False), "mustard_seed": (["mustard"], True),
    "wasabi": (["wasabi"], False), "rose": (["rose"], False),
    "paneer": (["cottage_cheese"], True), "butter": (["butter"], False),
    "yogurt": (["yogurt"], False), "cream": (["cream"], False),
    "parmesan": (["parmesan_cheese"], False), "feta": (["feta_cheese"], False),
    "mozzarella": (["mozzarella_cheese"], False), "egg": (["egg"], False),
    "chicken": (["chicken"], False), "lamb": (["lamb"], False), "pork": (["pork"], True),
    "beef": (["beef"], False), "salmon": (["salmon", "smoked_salmon"], False),
    "shrimp": (["shrimp"], False), "white_fish": (["fish"], True), "tofu": (["soybean"], True),
    "chickpeas": (["chickpea"], False), "lentils": (["lentil"], False),
    "black_beans": (["black_bean"], False), "soy_sauce": (["soy_sauce"], False),
    "rice_vinegar": (["vinegar"], True), "kombu": (["kelp"], True), "nori": (["seaweed"], True),
    "basmati": (["rice"], True), "sourdough": (["bread"], True), "cashew": (["cashew"], False),
    "almond": (["almond"], False), "pistachio": (["pistachio"], False),
    "walnut": (["walnut"], False), "hazelnut": (["hazelnut"], False),
    "peanut": (["peanut", "roasted_peanut", "peanut_butter"], False),
    "sesame": (["sesame_seed", "roasted_sesame_seed"], False), "sesame_oil": (["sesame_oil"], False),
    "olive_oil": (["olive_oil"], False), "honey": (["honey"], False),
    "dark_chocolate": (["cocoa"], True), "coffee": (["coffee"], False),
    "matcha": (["green_tea"], True),
}


MIRROR = "https://raw.githubusercontent.com/lingcheng99/Flavor-Network/master/data/"
MIRROR_FILES = ["srep00196-s3.csv", "ingr_info.tsv", "comp_info.tsv", "ingr_comp.tsv"]
EXT_DIR = ROOT / "data" / "raw" / "ahn2011_supplementary"
EXT_OUT = ROOT / "data" / "datasets" / "ahn2011_extended.json"
EXT_MIN_RECIPES = 25

# Ahn region -> FoodForge cuisines it informs
REGION_CUISINES = {
    "SouthAsian": ["indian"], "EastAsian": ["chinese", "japanese", "korean"],
    "SoutheastAsian": ["thai", "vietnamese", "indonesian"], "LatinAmerican": ["mexican", "latin_american"],
    "MiddleEastern": ["levantine", "persian", "turkish"], "SouthernEuropean": ["italian", "mediterranean", "spanish", "greek"],
    "WesternEuropean": ["french"], "NorthernEuropean": ["nordic"], "African": ["north_african"],
    "EasternEuropean": [], "NorthAmerican": [],
}


def fetch_supplementary(dest: Path) -> Path:
    """The paper's supplementary files, from a GitHub mirror (Zenodo serves them zipped)."""
    dest.mkdir(parents=True, exist_ok=True)
    for f in MIRROR_FILES:
        if not (dest / f).exists():
            print(f"Downloading {MIRROR}{f} ...")
            with urllib.request.urlopen(MIRROR + f, timeout=60) as r:
                (dest / f).write_bytes(r.read())
    return dest


def derive_extended(src: Path) -> dict:
    curated_names = {n for names, _ in MAPPING.values() for n in names}
    ingr = {r[0]: (r[1], r[2]) for r in _tsv(src / "ingr_info.tsv") if len(r) >= 3}
    comp = {r[0]: (r[1], r[2] if len(r) > 2 else "") for r in _tsv(src / "comp_info.tsv") if len(r) >= 2}
    by_name = {name: (iid, cat) for iid, (name, cat) in ingr.items()}
    mols = defaultdict(set)
    for r in _tsv(src / "ingr_comp.tsv"):
        if len(r) >= 2 and r[0] in ingr and ingr[r[0]][0] != "farnesol":
            mols[ingr[r[0]][0]].add(r[1])

    recipes = []
    for line in (src / "srep00196-s3.csv").read_text(encoding="utf-8", errors="replace").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",") if p.strip()]
        if len(parts) >= 2:
            recipes.append((parts[0], sorted(set(parts[1:]))))
    n = len(recipes)
    freq, region_freq, region_total = Counter(), defaultdict(Counter), Counter()
    for reg, ings in recipes:
        region_total[reg] += 1
        for i in ings:
            freq[i] += 1
            region_freq[i][reg] += 1

    new = sorted(i for i, c in freq.items() if c >= EXT_MIN_RECIPES and i not in curated_names and i in by_name)
    # every dataset name FoodForge knows (curated mappings + new), for co-occurrence and compounds
    known = set(new) | (curated_names & set(freq))
    pair = Counter()
    for _, ings in recipes:
        ks = [i for i in ings if i in known]
        for a, b in combinations(ks, 2):
            if a in new or b in new:
                pair[(a, b)] += 1

    ingredients = {}
    for name in new:
        regions = {}
        for reg, c in region_freq[name].items():
            share, base = c / freq[name], region_total[reg] / n
            if c >= 8 and share >= 1.5 * base:
                regions[reg] = round(share / base, 2)
        ingredients[name] = {"dataset_id": by_name[name][0], "dataset_category": by_name[name][1],
                             "recipe_count": freq[name], "recipe_prevalence": round(freq[name] / n, 6),
                             "regions": regions, "molecules": sorted(mols.get(name, ()), key=int)}
    curated_molecules = {name: sorted(mols.get(name, ()), key=int) for name in sorted(curated_names) if mols.get(name)}

    cooc = []
    for (a, b), c in pair.items():
        if c < 5:
            continue
        lift = (c / n) / ((freq[a] / n) * (freq[b] / n))
        cooc.append({"a": a, "b": b, "count": c, "lift": round(lift, 3),
                     "shared_compounds": len(mols.get(a, set()) & mols.get(b, set()))})
    used = set().union(*(set(v["molecules"]) for v in ingredients.values()), *(set(v) for v in curated_molecules.values()))
    return {
        "source": "Ahn, Ahnert, Bagrow & Barabási (2011) Flavor network and the principles of food pairing. "
                  "Sci. Rep. 1:196, supplementary data (CC BY 4.0)",
        "license": "CC BY 4.0", "n_recipes": n, "min_recipes": EXT_MIN_RECIPES,
        "ingredients": ingredients, "curated_molecules": curated_molecules,
        "molecules": {m: {"name": comp[m][0], "cas": comp[m][1]} for m in sorted(used, key=int) if m in comp},
        "cooccurrence": sorted(cooc, key=lambda p: -p["count"]),
        "region_cuisines": REGION_CUISINES,
    }


def fetch(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    marker = dest / "ingr_comp" / "ingr_comp.tsv"
    if marker.exists():
        return dest
    print(f"Downloading {URL} ...")
    with urllib.request.urlopen(URL, timeout=60) as r:
        blob = r.read()
    if len(blob) != EXPECTED_SIZE:
        print(f"warning: unexpected archive size {len(blob)} (expected {EXPECTED_SIZE})")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for m in z.namelist():
            if m.startswith("__MACOSX") or m.endswith("/") or ".." in m:
                continue
            target = dest / m
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(m))
    return dest


def _tsv(path: Path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line and not line.startswith("#"):
            yield line.split("\t")


def derive(src: Path) -> dict:
    # --- recipes
    region_map = {a: b for a, b in (r[:2] for r in _tsv(src / "scirep-cuisines-detail" / "map.txt") if len(r) >= 2)}
    name_to_ff = defaultdict(set)
    for ff, (names, _) in MAPPING.items():
        for n in names:
            name_to_ff[n].add(ff)

    n_recipes = 0
    freq = Counter()
    pair = Counter()
    region = defaultdict(Counter)
    for fname in ("allr_recipes.txt", "epic_recipes.txt", "menu_recipes.txt"):
        for row in _tsv(src / "scirep-cuisines-detail" / fname):
            n_recipes += 1
            reg = region_map.get(row[0], row[0]) or "Unknown"
            ffs = set()
            for ing in row[1:]:
                ffs |= name_to_ff.get(ing.strip(), set())
            for f in ffs:
                freq[f] += 1
                region[f][reg] += 1
            for a, b in combinations(sorted(ffs), 2):
                if set(MAPPING[a][0]) & set(MAPPING[b][0]):
                    continue  # mapped to the same dataset term; co-occurrence is meaningless
                pair[(a, b)] += 1

    # --- compounds
    ingr_names = {r[0]: r[1] for r in _tsv(src / "ingr_comp" / "ingr_info.tsv") if len(r) >= 2}
    comp_names = {r[0]: r[1] for r in _tsv(src / "ingr_comp" / "comp_info.tsv") if len(r) >= 2}
    comps_by_name = defaultdict(set)
    for r in _tsv(src / "ingr_comp" / "ingr_comp.tsv"):
        if len(r) < 2:
            continue
        nm = ingr_names.get(r[0])
        if nm and nm != "farnesol":  # see dataset README: farnesol is both ingredient and compound
            comps_by_name[nm].add(r[1])
    comps = {ff: set().union(*(comps_by_name.get(n, set()) for n in names)) for ff, (names, _) in MAPPING.items()}

    ingredients = {}
    for ff, (names, approx) in MAPPING.items():
        ingredients[ff] = {
            "dataset_names": names, "approximate": approx,
            "recipe_count": freq.get(ff, 0),
            "recipe_prevalence": round(freq.get(ff, 0) / n_recipes, 6),
            "compound_count": len(comps[ff]),
            "top_regions": [k for k, _ in region[ff].most_common(3)],
        }

    pairs = []
    for (a, b), c in pair.items():
        if c < 2:
            continue
        lift = (c / n_recipes) / ((freq[a] / n_recipes) * (freq[b] / n_recipes))
        shared = len(comps[a] & comps[b])
        pairs.append({"a": a, "b": b, "count": c, "lift": round(lift, 3), "shared_compounds": shared})

    compound_pairs = []
    ids = sorted(MAPPING)
    for a, b in combinations(ids, 2):
        if set(MAPPING[a][0]) & set(MAPPING[b][0]):
            continue
        shared = comps[a] & comps[b]
        if len(shared) >= 5:
            examples = sorted(comp_names.get(x, x) for x in shared)[:6]
            compound_pairs.append({"a": a, "b": b, "shared": len(shared), "examples": examples})

    return {
        "source": "Ahn, Ahnert, Bagrow & Barabási (2011) Flavor network and the principles of food pairing. "
                  "Sci. Rep. 1:196. Data: zenodo.org/records/11449658 (CC BY 4.0)",
        "license": "CC BY 4.0",
        "n_recipes": n_recipes,
        "ingredients": ingredients,
        "cooccurrence": sorted(pairs, key=lambda p: -p["count"]),
        "shared_compounds": sorted(compound_pairs, key=lambda p: -p["shared"]),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-dir", type=Path, help="already-extracted dataset directory")
    ap.add_argument("--extended", action="store_true", help="also build the extended layer")
    ap.add_argument("--extended-only", action="store_true", help="only build the extended layer")
    ap.add_argument("--supplementary-dir", type=Path, help="directory with srep00196-s3.csv and the .tsv files")
    args = ap.parse_args()
    if args.extended or args.extended_only:
        ext = derive_extended(args.supplementary_dir or fetch_supplementary(EXT_DIR))
        EXT_OUT.parent.mkdir(parents=True, exist_ok=True)
        EXT_OUT.write_text(json.dumps(ext, separators=(",", ":")))
        print(f"extended: recipes={ext['n_recipes']} new_ingredients={len(ext['ingredients'])} "
              f"molecules={len(ext['molecules'])} cooccurrence_pairs={len(ext['cooccurrence'])}")
        if args.extended_only:
            return
    src = args.from_dir or fetch(RAW)
    data = derive(src)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1))
    print(f"recipes={data['n_recipes']} mapped_ingredients={len(data['ingredients'])} "
          f"cooccurrence_pairs={len(data['cooccurrence'])} compound_pairs={len(data['shared_compounds'])}")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
