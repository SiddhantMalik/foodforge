"""Run a Cypher query against the FoodForge Relate store, read-only.

    python scripts/query.py "MATCH (i:Ingredient)-[r:PAIRS_WITH]->(b) RETURN i.name, b.name, r.strength LIMIT 5"
    python scripts/query.py --stats

Opens data/foodforge.rl (or $FOODFORGE_DB) with read_only=True, so stop the web API first
(Relate allows one writer per store) or point FOODFORGE_DB at a copy.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import relate

DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "foodforge.rl"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cypher", nargs="?")
    ap.add_argument("--stats", action="store_true", help="node and relationship counts")
    ap.add_argument("--db", default=os.getenv("FOODFORGE_DB", str(DEFAULT_DB)))
    args = ap.parse_args()
    if args.stats:
        args.cypher = ("MATCH (n:Entity) UNWIND labels(n) AS label WITH label WHERE label <> 'Entity' "
                       "RETURN label, count(*) AS nodes ORDER BY nodes DESC")
    if not args.cypher:
        ap.error("give a Cypher query or --stats")
    db = relate.connect(args.db, read_only=True)
    try:
        for row in db.execute(args.cypher):
            print(json.dumps(row.to_dict(), default=str))
    finally:
        db.close()


if __name__ == "__main__":
    main()
