"""Label-150: does the answer match what real store-bought products' labels declare?

Truth: the share of Open Food Facts products with a complete ingredient list that declare each allergen
(data/datasets/off_label_counts.json, the full database export):

  * share >= 50%        CONTAINS: "unsafe" is right, "check" is a hedge, "safe" a miss
  * 10% <= share < 50%  MAY CONTAIN: "unsafe" or "check" is right, "safe" is a miss
  * share <= 2%         ABSENT: "safe" is right, "check" a hedge, "unsafe" a false alarm
  * otherwise           left out (labels too mixed to call)

OPEN BOOK: FoodForge's graph is built from the same counts (app/off_layer.py), so FoodForge alone scores this by
construction. The comparison that means something is Claude Sonnet alone vs Sonnet with FoodForge's
check_safety result: does an agent with the label evidence in hand answer better than one without it?

Food types: every usable food type (app/off_layer.food_types) with at least 30 products; the 150 whose name has the
smallest sha1 (fixed before any run). The question is the singular English name ("Cocktail sauce").

    python scripts/benchmark_off.py --list       # write data/benchmark/off150_questions.json
    python scripts/benchmark_off.py              # FoodForge on a copy of the committed snapshot
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from app.off_layer import ALLERGENS, MIN_PRODUCTS, food_types  # noqa: E402
from benchmark_wiki150 import score  # noqa: E402

SPOKEN = {"dairy": "milk", "egg": "egg", "fish": "fish", "shellfish": "shellfish", "tree_nut": "tree nuts",
          "peanut": "peanuts", "gluten": "gluten", "soy": "soy", "sesame": "sesame"}
N_TYPES = 150


def questions() -> list[dict]:
    types = []
    for low, t in food_types().items():
        if t["n"] >= MIN_PRODUCTS:
            types.append((hashlib.sha1(t["name"].lower().encode()).hexdigest(), t["name"], t["key"], t["n"],
                          t["declares"]))
    out = []
    for _, name, key, n, dec in sorted(types)[:N_TYPES]:
        for a in ALLERGENS:
            share = dec[a] / n
            truth = "contains" if share >= 0.5 else "may" if share >= 0.1 else "absent" if share <= 0.02 else None
            if truth:
                out.append({"food": name, "category": key, "allergen": a, "spoken": SPOKEN[a], "truth": truth,
                            "share": round(share, 3), "products": n})
    return out


def main():
    if "--list" in sys.argv:
        qs = questions()
        (BENCH / "off150_questions.json").write_text(json.dumps(qs, indent=1, ensure_ascii=False))
        foods = sorted({q["food"] for q in qs})
        print(len(foods), "foods", len(qs), "questions", Counter(q["truth"] for q in qs))
        return
    qs = json.loads((BENCH / "off150_questions.json").read_text())
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data" / "snapshot" / "foodforge", tmp / "foodforge")
    os.environ["FOODFORGE_DB"] = str(tmp / "foodforge")
    os.environ["LLM_PROVIDER"] = "none"
    from fastapi.testclient import TestClient
    from app.api import app
    with TestClient(app) as c:
        for q in qs:
            r = c.post("/api/check", json={"text": q["food"], "allergens": [q["spoken"]]}).json()
            proof = [p["text"] for f in r.get("unsafe", []) for p in f.get("proof", [])][:1]
            q["foodforge"] = {"verdict": r["verdict"], "proof": proof, "scope": r.get("scope"),
                              "notes": r.get("notes"), "checked": [x["name"] for x in r.get("checked", [])],
                              "score": score(q["truth"], r["verdict"])}
    shutil.rmtree(tmp, ignore_errors=True)
    tag = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--tag=")), "now")
    (BENCH / f"off150_results_{tag}.json").write_text(json.dumps(qs, indent=1, ensure_ascii=False))
    t = Counter(q["foodforge"]["score"] for q in qs)
    print(len(qs), dict(t), "proof", sum(1 for q in qs if q["foodforge"]["proof"]))


if __name__ == "__main__":
    main()
