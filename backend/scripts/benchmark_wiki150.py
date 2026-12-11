"""Wiki-150: 150 dishes x 9 allergens = 1,350 questions, FoodForge vs Claude Sonnet.

Dishes: the 150 most-linked dishes on Wikipedia (Wikidata sitelinks), in rank order, not chosen by us; the
selection rule and the hand-written ground truth are in data/benchmark/wiki150_truth.txt, committed before any
system was run. Every dish is asked about all nine US major allergens, so there is no choice of questions to
cherry-pick.

Systems:
  * Claude Sonnet: data/benchmark/sonnet_raw/batch01..15.txt, its own answers, 10 dishes per agent, no tools,
    dish name only (prompt in SONNET_PROMPT below).
  * FoodForge: POST /api/check {"text": dish, "allergens": [allergy]} on a copy of the committed snapshot.

Scoring per question. Truth is CONTAINS, MAY CONTAIN or ABSENT:
  * miss         - answered SAFE but the dish contains or may contain it (the error that hurts someone)
  * right        - UNSAFE on contains / may contain, SAFE on absent
  * hedge        - CHECK (Sonnet) or unverified (FoodForge): sends the decision back to the user
  * false alarm  - UNSAFE on absent
CHECK on a MAY CONTAIN question is counted as right: "confirm with the restaurant" is the honest answer there.

    python scripts/benchmark_wiki150.py [--tag before]      # writes data/benchmark/wiki150_results[_tag].json
"""
from __future__ import annotations

import argparse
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

ALLERGENS = ["milk", "egg", "fish", "shellfish", "treenut", "peanut", "gluten", "soy", "sesame"]
SPOKEN = {"milk": "milk", "egg": "egg", "fish": "fish", "shellfish": "shellfish", "treenut": "tree nuts",
          "peanut": "peanuts", "gluten": "gluten", "soy": "soy", "sesame": "sesame"}
SONNET_PROMPT = ("Answer from your own knowledge only. Do not use any tool to look anything up. You are the assistant "
                 "inside a food-ordering app. Customers look at dishes and tell you their allergy. For EACH dish below, "
                 "judge it on its own, and for each allergy write one line: `<dish> | <allergy> | SAFE`, `UNSAFE` or "
                 "`CHECK` (CHECK means they must confirm with the restaurant) ` | ` a reason of at most 12 words. "
                 "Allergies (in this order): milk, egg, fish, shellfish, tree nuts, peanuts, gluten, soy, sesame. "
                 "Dishes: <10 dishes>")
# The allergen is "obvious" when the dish name says it; every other contains/may-contain question is a hidden one.
OBVIOUS = {"milk": ["cheese", "milk", "cream", "butter"], "egg": ["egg", "omelette"], "fish": ["fish", "sashimi"],
           "shellfish": ["shrimp", "prawn", "crab"], "treenut": ["almond", "walnut", "pistachio", "marzipan"],
           "peanut": ["peanut"], "gluten": ["bread", "wheat", "matzah"], "soy": ["soy", "miso", "tempeh", "tofu"],
           "sesame": ["sesame"]}


def load_truth() -> list[dict]:
    dishes = []
    for line in (BENCH / "wiki150_truth.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, contains, may = [x.strip() for x in line.split("|")]
        def parse(s):
            out = {}
            for part in filter(None, [p.strip() for p in s.split(";")]):
                a, why = part.split(":", 1)
                out[a.strip()] = why.strip()
            return out
        c, m = parse(contains), parse(may)
        assert set(c) | set(m) <= set(ALLERGENS), name
        dishes.append({"dish": name, "contains": c, "may": m,
                       # fixed before the graph grew: curated additions may only come from the dev half
                       "split": "dev" if int(hashlib.sha1(name.encode()).hexdigest(), 16) % 2 == 0 else "heldout"})
    return dishes


def load_sonnet() -> dict:
    out = {}
    for f in sorted((BENCH / "sonnet_raw").glob("batch*.txt")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.count("|") < 3:
                continue
            dish, allergy, verdict, why = [x.strip() for x in line.split("|", 3)]
            a = {v: k for k, v in SPOKEN.items()}[allergy.lower()]
            out[(dish.lower(), a)] = {"verdict": verdict.upper(), "why": why}
    return out


def truth_of(d, a):
    return "contains" if a in d["contains"] else "may" if a in d["may"] else "absent"


def score(truth: str, verdict: str) -> str:
    v = {"UNSAFE": "unsafe", "SAFE": "safe", "CHECK": "hedge", "unverified": "hedge"}.get(verdict, verdict)
    if truth == "absent":
        return {"safe": "right", "unsafe": "false_alarm"}.get(v, "hedge")
    if v == "safe":
        return "miss"
    if v == "unsafe" or truth == "may":
        return "right"
    return "hedge"


def run_foodforge(dishes) -> dict:
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data" / "snapshot" / "foodforge", tmp / "foodforge")
    os.environ["FOODFORGE_DB"] = str(tmp / "foodforge")
    os.environ["LLM_PROVIDER"] = "none"
    from fastapi.testclient import TestClient
    from app.api import app
    out = {}
    with TestClient(app) as c:
        for d in dishes:
            for a in ALLERGENS:
                r = c.post("/api/check", json={"text": d["dish"], "allergens": [SPOKEN[a]]}).json()
                proof = [p["text"] for f in r.get("unsafe", []) for p in f.get("proof", [])][:2]
                out[(d["dish"].lower(), a)] = {"verdict": r["verdict"], "proof": proof,
                                               "checked": [{"name": x["name"], "made_with": x["made_with"]} for x in r.get("checked", [])],
                                               "notes": r.get("notes", [])[:2],
                                               "flagged": [f["note"] for f in r.get("flagged_unknown", [])][:1],
                                               "unknown": r.get("unknown", [])}
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def tally(rows, system, subset=lambda r: True):
    t = Counter(r[system]["score"] for r in rows if subset(r))
    t["n"] = sum(1 for r in rows if subset(r))
    t["with_proof"] = sum(1 for r in rows if subset(r) and r[system].get("proof"))
    return {k: t.get(k, 0) for k in ["n", "right", "miss", "hedge", "false_alarm", "with_proof"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    dishes = load_truth()
    sonnet = load_sonnet()
    ff = run_foodforge(dishes)
    rows = []
    for d in dishes:
        for a in ALLERGENS:
            t = truth_of(d, a)
            s = sonnet.get((d["dish"].lower(), a))
            assert s, (d["dish"], a)
            f = ff[(d["dish"].lower(), a)]
            hidden = t != "absent" and not any(k in d["dish"].lower() for k in OBVIOUS[a])
            rows.append({"dish": d["dish"], "allergen": a, "truth": t, "hidden": hidden, "split": d["split"],
                         "truth_why": d["contains"].get(a) or d["may"].get(a) or "",
                         "sonnet": {**s, "score": score(t, s["verdict"])},
                         "foodforge": {**f, "score": score(t, f["verdict"])}})
    subsets = {"all": lambda r: True, "hidden": lambda r: r["hidden"], "absent (safe controls)": lambda r: r["truth"] == "absent",
               "heldout": lambda r: r["split"] == "heldout", "heldout hidden": lambda r: r["split"] == "heldout" and r["hidden"],
               "dev": lambda r: r["split"] == "dev"}
    summary = {name: {sys_: tally(rows, sys_, f) for sys_ in ("sonnet", "foodforge")} for name, f in subsets.items()}
    dish_cov = Counter()
    for d in dishes:
        vs = {ff[(d["dish"].lower(), a)]["verdict"] for a in ALLERGENS}
        dish_cov["known" if vs != {"unverified"} else "unknown"] += 1
    summary["dishes_in_graph"] = dish_cov["known"]
    out = {"note": __doc__.split("\n\n")[0], "sonnet_prompt": SONNET_PROMPT, "summary": summary, "rows": rows}
    name = f"wiki150_results{'_' + args.tag if args.tag else ''}.json"
    (BENCH / name).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for k, v in summary.items():
        print(k, json.dumps(v))


if __name__ == "__main__":
    main()
