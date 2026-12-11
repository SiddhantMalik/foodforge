"""The longest routes from a dish to an allergen in the FoodForge graph.

    python scripts/longest_paths.py                       # the committed snapshot
    python scripts/longest_paths.py --db data/foodforge --limit 20

Each route is a chain of MADE_WITH edges ending in a CONTAINS_ALLERGEN edge, starting from a food that nothing
else is made from (a dish, not an ingredient of one). "often" marks an edge where recipes or brands vary.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import relate

ROOT = Path(__file__).resolve().parents[1]
QUERY = """
MATCH p = (d:Ingredient)-[:MADE_WITH*1..8]->(:Ingredient)-[:CONTAINS_ALLERGEN]->(a:Allergen)
WHERE NOT ()-[:MADE_WITH]->(d)
RETURN [n IN nodes(p) | n.name] AS names,
       [r IN relationships(p) | coalesce(r.certainty, '')] AS certainty,
       [r IN relationships(p) | r.source_url] AS sources,
       length(p) AS hops
ORDER BY hops DESC, names[0]
LIMIT $limit
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "snapshot" / "foodforge"))
    ap.add_argument("--limit", type=int, default=10)
    args = ap.parse_args()
    db = relate.connect(args.db, read_only=True)
    for r in db.execute(QUERY, {"limit": args.limit}):
        parts = [r["names"][0]]
        for name, cert in zip(r["names"][1:], r["certainty"]):
            rel = "CONTAINS_ALLERGEN" if not cert else "MADE_WITH" + (" (often)" if cert == "often" else "")
            parts.append(f"-{rel}-> {name}")
        print(f"{r['hops']} hops: " + " ".join(parts))
    db.close()


if __name__ == "__main__":
    main()
