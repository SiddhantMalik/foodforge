"""Seed (or re-seed) the FoodForge knowledge graph into Relate.

    python scripts/seed_graph.py           # seed only if the store is empty
    python scripts/seed_graph.py --reset   # wipe and rebuild (keeps nothing, incl. saved creations)

    python scripts/seed_graph.py --export  # also rewrite the committed data/seed_graph.json

``data/seed_graph.json`` is the exact node and edge list loaded into Relate, committed so judges can
inspect the ontology without running anything. It is only rewritten with --export, so a normal
seed (run.sh, Docker) never modifies tracked files.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.graph_service import GraphService  # noqa: E402
from app.seed_data import build_seed_graph  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--export", action="store_true", help="rewrite data/seed_graph.json")
    args = ap.parse_args()
    graph = build_seed_graph()
    if args.export:
        (ROOT / "data" / "seed_graph.json").write_text(json.dumps(graph, indent=0))
    gs = GraphService()
    try:
        if args.reset:
            gs.reset()
        elif gs.count_nodes() > 0:
            print("Graph already seeded; use --reset to rebuild.")
            print(json.dumps(gs.stats(), indent=1))
            return
        res = gs.seed(graph)
        print(f"Seeded {res['nodes']} nodes / {res['edges']} relationships in {res['seconds']}s -> {gs.path}")
        print(json.dumps(gs.stats(), indent=1))
    finally:
        gs.close()


if __name__ == "__main__":
    main()
