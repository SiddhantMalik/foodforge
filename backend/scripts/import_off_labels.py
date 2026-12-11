"""Allergen shares on real product labels, per sauce and condiment type, from Open Food Facts (ODbL).

For every specific sauce or condiment category in the Open Food Facts taxonomy (direct children of en:sauces and
en:condiments, minus generic buckets like "cooking sauces"), fetch up to 200 products that have an ingredient
list and count how many declare each major allergen (``allergens``: what the label declares or what Open Food
Facts detects in the ingredient list; only products whose ingredient list is marked complete). Only the counts are stored.

    python scripts/import_off_labels.py      # a few minutes

Data: Open Food Facts, https://world.openfoodfacts.org, Open Database License (ODbL) 1.0.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "datasets" / "off_label_allergens.json"
TAXONOMY = "https://static.openfoodfacts.org/data/taxonomies/categories.json"
SEARCH = "https://search.openfoodfacts.org/search"  # Open Food Facts search-a-licious (Elasticsearch)
UA = {"User-Agent": "foodforge-benchmark/1.0 (hackathon research)"}
GENERIC = {"en:sauces", "en:cooking-sauces", "en:dips", "en:meal-sauces", "en:frozen-sauces", "en:dehydrated-sauces",
           "en:warm-sauces", "en:refrigerated-other-sauces", "en:shelf-stable-other-sauces", "en:condiment-variety-packs",
           "en:culinary-plants", "en:herbs-and-spices", "en:salts", "en:vinegars", "en:mixtures-of-herbs-and-spices",
           "en:ground-dried-vegetables", "en:condiment-pastes", "en:emulsified-sauces", "en:vegetarian-sauces",
           "en:capers", "en:pickled-capers", "en:tenderisers", "en:meat-extracts", "en:american-style-sauces",
           "en:egg-free-mayonnaises", "en:fried-potato-sauces", "en:sauces-for-fishes", "en:white-sauces",
           "en:sauces-with-mustard", "en:glazes-with-vinegar", "en:dessert-sauces", "en:marinades", "en:hot-sauces",
           "en:pasta-sauces", "en:salad-dressings"}
KEYS = {"en:milk": "dairy", "en:eggs": "egg", "en:fish": "fish", "en:crustaceans": "shellfish", "en:molluscs": "shellfish",
        "en:nuts": "tree_nut", "en:peanuts": "peanut", "en:gluten": "gluten", "en:soybeans": "soy", "en:sesame-seeds": "sesame"}


def get(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return json.loads(r.read().decode())
        except Exception as e:  # pragma: no cover - network
            print("retry", e, file=sys.stderr)
            time.sleep(15 * (attempt + 1))
    return None


def main():
    tax = get(TAXONOMY)
    cats = sorted(k for k, v in tax.items() if k.startswith("en:") and k not in GENERIC and
                  ({"en:sauces", "en:condiments"} & set(v.get("parents", []))))
    out = {}
    for c in cats:
        names = tax[c].get("name", {})
        products = []
        failed = False
        for page in (1, 2):
            q = urllib.parse.urlencode({"q": f'categories:"{c}"', "page": page, "page_size": 100,
                                        "fields": "code,allergens,states"})
            d = get(f"{SEARCH}?{q}")
            time.sleep(2)
            if d is None or "hits" not in d:
                failed = True
                break
            ps = d["hits"]
            # only products whose ingredient list is complete, so a missing allergen means it isn't declared
            products += [p for p in ps if "en:ingredients-completed" in (p.get("states") or [])]
            if len(ps) < 100:
                break
        if failed:
            print(c, "FAILED", file=sys.stderr)
            continue
        counts = {a: 0 for a in sorted(set(KEYS.values()))}
        for p in products:
            for a in {KEYS[t] for t in p.get("allergens") or [] if t in KEYS}:
                counts[a] += 1
        out[c] = {"name": names.get("en") or c[3:].replace("-", " "), "products": len(products), "declares": counts}
        print(c, len(products), {k: v for k, v in counts.items() if v})
    OUT.write_text(json.dumps({"source": "Open Food Facts (https://world.openfoodfacts.org)",
                               "license": "Open Database License (ODbL) 1.0; only aggregate counts are stored",
                               "retrieved": dt.date.today().isoformat(),
                               "method": "up to 200 products per category whose ingredient list is marked complete; allergens = declared on the label or detected by Open Food Facts in the ingredients",
                               "categories": out}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
