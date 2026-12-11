"""Out-of-sample check: 30 everyday dishes chosen *after* the graph was built and enlarged.

None of these dishes was added to the graph as a composite food for this test. The point is to see what a
judge or an agent gets for foods FoodForge wasn't tuned on: how often it finds the path, how often it says
"unverified", and whether it ever says "safe" when it shouldn't (the only error that hurts someone).

Ground truth is written by hand from mainstream recipes, with the reason next to each case.

    python scripts/fresh_test.py            # runs on a copy of the committed snapshot, writes data/benchmark/fresh_results.json
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# (dish as a user would type it, allergen as they would say it, truth, why)
CASES = [
    ("chicken biryani", "milk", "unsafe", "biryani is layered with yogurt and ghee"),
    ("palak paneer", "dairy", "unsafe", "paneer is cheese"),
    ("chana masala", "tree nuts", "safe", "chickpeas, tomato, onion and spices"),
    ("shakshuka", "eggs", "unsafe", "eggs poached in tomato sauce"),
    ("guacamole", "milk", "safe", "avocado, lime, onion, chili, cilantro"),
    ("ceviche", "fish", "unsafe", "raw fish cured in lime"),
    ("greek salad", "dairy", "unsafe", "topped with feta"),
    ("tabbouleh", "wheat", "unsafe", "made with bulgur"),
    ("ratatouille", "milk", "safe", "vegetables stewed in olive oil"),
    ("mushroom risotto", "milk", "unsafe", "finished with butter and parmesan"),
    ("caprese salad", "milk", "unsafe", "mozzarella"),
    ("cacio e pepe", "gluten", "unsafe", "pasta"),
    ("mango sticky rice", "milk", "safe", "sticky rice with coconut milk"),
    ("kimchi fried rice", "fish", "unsafe", "kimchi is seasoned with fish sauce"),
    ("salmon teriyaki", "wheat", "unsafe", "teriyaki is made with soy sauce, brewed with wheat"),
    ("fresh spring rolls with peanut sauce", "peanuts", "unsafe", "peanut dipping sauce"),
    ("pancakes", "eggs", "unsafe", "batter has egg"),
    ("french toast", "eggs", "unsafe", "bread soaked in egg"),
    ("chocolate brownies", "gluten", "unsafe", "made with wheat flour"),
    ("hummus with pita", "sesame", "unsafe", "hummus is made with tahini"),
    ("beef stroganoff", "dairy", "unsafe", "sour cream sauce"),
    ("chicken caesar wrap", "fish", "unsafe", "Caesar dressing has Worcestershire and anchovy"),
    ("egg fried rice", "eggs", "unsafe", "egg"),
    ("miso glazed eggplant", "soy", "unsafe", "miso is fermented soybeans"),
    ("seafood paella", "shellfish", "unsafe", "prawns, mussels"),
    ("lentil soup", "gluten", "safe", "lentils, vegetables, stock"),
    ("apple pie", "wheat", "unsafe", "pastry crust"),
    ("salmon nigiri with soy sauce", "gluten", "unsafe", "soy sauce is brewed with wheat"),
    ("peanut butter cookies", "peanuts", "unsafe", "peanut butter"),
    ("tacos al pastor with corn tortillas", "gluten", "safe", "corn tortillas, pork, pineapple"),
]


def main():
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data" / "snapshot" / "foodforge", tmp / "foodforge")
    os.environ["FOODFORGE_DB"] = str(tmp / "foodforge")
    os.environ["LLM_PROVIDER"] = "none"
    from fastapi.testclient import TestClient
    from app.api import app
    rows, tally = [], {"cases": len(CASES), "correct_unsafe": 0, "correct_safe": 0, "unverified": 0,
                       "wrong_safe": 0, "false_alarm": 0}
    with TestClient(app) as c:
        for text, allergen, truth, why in CASES:
            r = c.post("/api/check", json={"text": text, "allergens": [allergen]}).json()
            v = r["verdict"]
            if v == "unsafe" and truth == "unsafe":
                tally["correct_unsafe"] += 1
            elif v == "safe" and truth == "safe":
                tally["correct_safe"] += 1
            elif v == "safe":
                tally["wrong_safe"] += 1
            elif v == "unsafe":
                tally["false_alarm"] += 1
            else:
                tally["unverified"] += 1
            proof = [p["text"] for f in r["unsafe"] for p in f["proof"]][:2]
            rows.append({"text": text, "allergen": allergen, "truth": truth, "why": truth_why(why), "verdict": v,
                         "unknown": r["unknown"], "proof": proof})
            print(f"{v:10s} (truth {truth:6s}) {text} / {allergen}" + (f"  unknown={r['unknown']}" if r["unknown"] else "")
                  + (f"\n           {proof[0]}" if proof else ""))
    out = {"note": "30 dishes chosen after the graph was built; none was added as a composite for this test. "
                   "Truth is hand-written from mainstream recipes.", "summary": tally, "rows": rows}
    (ROOT / "data" / "benchmark" / "fresh_results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(tally))
    shutil.rmtree(tmp, ignore_errors=True)


def truth_why(why: str) -> str:
    return why


if __name__ == "__main__":
    main()
