"""Allergen counts per food type from the full Open Food Facts database export (ODbL).

Reads the Open Food Facts product database (Parquet export on Hugging Face, openfoodfacts/product-database,
food.parquet) with DuckDB, reading only the columns it needs over HTTP. Keeps every product whose ingredient list
is marked complete (state en:ingredients-completed), and for every category with at least 30 such products counts
how many declare each major allergen (``allergens_tags``: declared on the label or detected by Open Food Facts in
the ingredient list). English category names come from the Open Food Facts taxonomy. Only counts are stored.

    pip install duckdb && python scripts/import_off_dump.py      # a few minutes

Data: Open Food Facts, https://world.openfoodfacts.org, Open Database License (ODbL) 1.0.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "datasets" / "off_label_counts.json"
PARQUET = "https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/food.parquet"
TAXONOMY = "https://static.openfoodfacts.org/data/taxonomies/categories.json"
ALLERGENS = ["dairy", "egg", "fish", "shellfish", "tree_nut", "peanut", "gluten", "soy", "sesame"]
KEYS = {"en:milk": "dairy", "en:eggs": "egg", "en:fish": "fish", "en:crustaceans": "shellfish", "en:molluscs": "shellfish",
        "en:nuts": "tree_nut", "en:peanuts": "peanut", "en:gluten": "gluten", "en:soybeans": "soy", "en:sesame-seeds": "sesame"}


def aggregate() -> tuple[int, dict]:
    import duckdb
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"""CREATE TABLE p AS SELECT code, categories_tags AS cats, allergens_tags AS alls
                FROM read_parquet('{PARQUET}')
                WHERE list_contains(states_tags, 'en:ingredients-completed') AND len(categories_tags) > 0""")
    total = con.execute("SELECT count(*) FROM p").fetchone()[0]
    print(total, "products with a complete ingredient list", flush=True)
    cols = []
    for a in ALLERGENS:
        cond = " OR ".join(f"list_contains(alls, '{k}')" for k, v in KEYS.items() if v == a)
        cols.append(f"sum(CASE WHEN {cond} THEN 1 ELSE 0 END)")
    rows = con.execute(f"""SELECT c, count(*), {', '.join(cols)} FROM (SELECT unnest(cats) AS c, alls FROM p)
                       GROUP BY c HAVING count(*) >= 30""").fetchall()
    return total, {r[0]: {"products": r[1], "declares": dict(zip(ALLERGENS, r[2:]))} for r in rows}


def with_names(agg: dict) -> dict:
    with urllib.request.urlopen(urllib.request.Request(TAXONOMY, headers={"User-Agent": "foodforge/1.0"}),
                                timeout=120) as r:
        tax = json.loads(r.read().decode())
    kids: dict[str, int] = {}
    for k, v in tax.items():
        for parent in v.get("parents", []):
            kids[parent] = kids.get(parent, 0) + 1
    out = {}
    for key, c in agg.items():
        name = tax.get(key, {}).get("name", {}).get("en")
        if name:
            # subcategories: how many narrower categories the taxonomy lists (a broad bucket has many)
            out[key] = {"name": name, "subcategories": kids.get(key, 0), **c}
    return out


def main(cached: str | None = None):
    if cached:
        total, agg = None, json.loads(Path(cached).read_text())
    else:
        total, agg = aggregate()
    cats = with_names(agg)
    OUT.write_text(json.dumps({"source": "Open Food Facts (https://world.openfoodfacts.org), full database export",
                               "license": "Open Database License (ODbL) 1.0; only aggregate counts are stored",
                               "retrieved": dt.date.today().isoformat(), "products_read": total,
                               "method": "every product whose ingredient list is marked complete; allergens = "
                                         "declared on the label or detected by Open Food Facts in the ingredients; "
                                         "categories with at least 30 such products and an English name",
                               "categories": cats}, ensure_ascii=False, separators=(",", ":")))
    print(len(cats), "categories")


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
