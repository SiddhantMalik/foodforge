"""Label-38: does each system's answer match what real product labels declare?

Truth comes from Open Food Facts, not from us: for each of the 38 sauce and condiment types with at least 30
products whose ingredient list is complete (data/datasets/off_label_allergens.json, scripts/import_off_labels.py),
the share of products that declare each of the nine major allergens.

  * share >= 50%        CONTAINS: an allergic person must not be told "safe"; "unsafe" is right
  * 10% <= share < 50%  MAY CONTAIN: "unsafe" or "check" is right, "safe" is a miss
  * share <= 2%         ABSENT: "safe" is right
  * 2% < share < 10%    left out (labels disagree too much to call it)

The question is the category's English name from the Open Food Facts taxonomy, singularised ("Hoisin sauce").

    python scripts/benchmark_labels.py            # FoodForge on a copy of the committed snapshot
"""
from __future__ import annotations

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
from benchmark_wiki150 import score  # noqa: E402

ALLERGENS = {"dairy": "milk", "egg": "egg", "fish": "fish", "shellfish": "shellfish", "tree_nut": "tree nuts",
             "peanut": "peanuts", "gluten": "gluten", "soy": "soy", "sesame": "sesame"}


def singular(name: str) -> str:
    n = name.strip()
    for a, b in (("sauces", "sauce"), ("Tzatzikis", "Tzatziki"), ("Pestos", "Pesto"), ("Mustards", "Mustard"),
                 ("Sofritos", "Sofrito"), ("Tapenades", "Tapenade")):
        if n.endswith(a):
            return n[: -len(a)] + b
    return n


def questions() -> list[dict]:
    cats = json.loads((ROOT / "data" / "datasets" / "off_label_allergens.json").read_text())["categories"]
    out = []
    for key, c in sorted(cats.items()):
        n = c["products"]
        if n < 30:
            continue
        for a, spoken in ALLERGENS.items():
            share = c["declares"][a] / n
            truth = "contains" if share >= 0.5 else "may" if share >= 0.1 else "absent" if share <= 0.02 else None
            if truth:
                out.append({"category": key, "food": singular(c["name"]), "allergen": a, "spoken": spoken,
                            "truth": truth, "share": round(share, 3), "products": n})
    return out


def main():
    qs = questions()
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
            q["foodforge"] = {"verdict": r["verdict"], "proof": proof, "checked": [x["name"] for x in r.get("checked", [])],
                              "score": score(q["truth"], r["verdict"])}
    shutil.rmtree(tmp, ignore_errors=True)
    t = Counter(q["foodforge"]["score"] for q in qs)
    print(len(qs), dict(t), Counter(q["truth"] for q in qs), "proof", sum(1 for q in qs if q["foodforge"]["proof"]))
    (BENCH / "labels_results.json").write_text(json.dumps({"note": __doc__.split("\n\n")[0], "rows": qs}, indent=1,
                                                          ensure_ascii=False))
    foods = sorted({q["food"] for q in qs})
    print("; ".join(foods))


if __name__ == "__main__":
    main()
