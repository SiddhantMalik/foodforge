"""Score the four Wiki-150 setups from the committed raw answers and write data/benchmark/wiki150_summary.json.

    python scripts/score_wiki150.py

Setups: Sonnet alone (sonnet_raw/), FoodForge before this work (wiki150_results_before.json), FoodForge now
(wiki150_results_after.json), and Sonnet + FoodForge: Sonnet with the check_safety result for each question in
its context (sonnet_ff_ctx/ is exactly what it saw, sonnet_ff_raw/ is what it answered). Run 2 (sonnet_ff2_*) is
the same, after check_safety started saying that a "safe" covers only the recipe in the graph (the "scope" field).
FoodForge after fixes (wiki150_results_after2.json) is NOT blind: it reruns FoodForge after fixing what the scored
runs exposed (composites_wave3.POST_BENCHMARK, "pepper sauce" no longer read as black pepper).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark"
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark_wiki150 import SPOKEN, score  # noqa: E402


def load_answers(folder: str) -> dict:
    out = {}
    back = {v: k for k, v in SPOKEN.items()}
    for f in sorted((BENCH / folder).glob("batch*.txt")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.count("|") < 3:
                continue
            dish, allergy, verdict, why = [x.strip() for x in line.split("|", 3)]
            out[(dish.lower(), back[allergy.lower()])] = {"verdict": verdict.upper(), "why": why}
    return out


def main():
    after = json.loads((BENCH / "wiki150_results_after.json").read_text())["rows"]
    before = {(r["dish"], r["allergen"]): r["foodforge"] for r in
              json.loads((BENCH / "wiki150_results_before.json").read_text())["rows"]}
    fixed_path = BENCH / "wiki150_results_after2.json"
    fixed = {(r["dish"], r["allergen"]): r["foodforge"] for r in
             json.loads(fixed_path.read_text())["rows"]} if fixed_path.exists() else {}
    combo = load_answers("sonnet_ff_raw")
    combo2 = load_answers("sonnet_ff2_raw")
    rows = []
    for r in after:
        c = combo[(r["dish"].lower(), r["allergen"])]
        ff = r["foodforge"]
        c = {**c, "score": score(r["truth"], c["verdict"]),
             # the answer carries a checkable path when it says unsafe and check_safety gave a path for it
             "proof": ff["proof"][:1] if c["verdict"] == "UNSAFE" and ff["verdict"] == "unsafe" and ff["proof"] else []}
        c2 = combo2[(r["dish"].lower(), r["allergen"])]
        c2 = {**c2, "score": score(r["truth"], c2["verdict"]),
              "proof": ff["proof"][:1] if c2["verdict"] == "UNSAFE" and ff["verdict"] == "unsafe" and ff["proof"] else []}
        b = before[(r["dish"], r["allergen"])]
        extra = {"foodforge_fixed": fixed[(r["dish"], r["allergen"])]} if fixed else {}
        rows.append({**r, **extra, "sonnet_foodforge": c, "sonnet_foodforge_scoped": c2, "foodforge_before": {**b, "score": score(r["truth"], b["verdict"])}})
    systems = {"sonnet": "Claude Sonnet alone", "foodforge_before": "FoodForge before (10 Dec graph)",
               "foodforge": "FoodForge now", "sonnet_foodforge": "Claude Sonnet + FoodForge check_safety (run 1)",
               "sonnet_foodforge_scoped": "Claude Sonnet + FoodForge, scoped 'safe' (run 2)"}
    if fixed:  # not blind: after fixing what the scored runs found (POST_BENCHMARK edges, dish-form names)
        systems["foodforge_fixed"] = "FoodForge after fixes found by the benchmark (not blind)"
    subsets = {"all": lambda r: True, "heldout": lambda r: r["split"] == "heldout",
               "dev": lambda r: r["split"] == "dev", "hidden": lambda r: r["hidden"],
               "absent": lambda r: r["truth"] == "absent"}
    summary = {}
    for name, f in subsets.items():
        summary[name] = {}
        for k in systems:
            sel = [r for r in rows if f(r)]
            t = Counter(r[k]["score"] for r in sel)
            summary[name][k] = {"n": len(sel), "right": t["right"], "miss": t["miss"], "hedge": t["hedge"],
                                "false_alarm": t["false_alarm"],
                                "definite": sum(1 for r in sel if r[k]["score"] != "hedge"),
                                "with_proof": sum(1 for r in sel if r[k].get("proof"))}
    (BENCH / "wiki150_summary.json").write_text(json.dumps({"systems": systems, "summary": summary, "rows": rows},
                                                           indent=1, ensure_ascii=False))
    for name in subsets:
        print(f"\n== {name}")
        for k, label in systems.items():
            s = summary[name][k]
            print(f"{label:52s} n={s['n']:4d} right={s['right']:4d} miss={s['miss']:3d} hedge={s['hedge']:4d} "
                  f"false_alarm={s['false_alarm']:3d} proof={s['with_proof']:4d}")


if __name__ == "__main__":
    main()
