"""Deep-45: hand-picked hard cases (data/benchmark/deep45_truth.txt), Sonnet alone vs FoodForge.

NOT an unbiased sample: the pairs were picked from FoodForge's own deepest chains, so FoodForge's score here shows
that the chains work end to end, not how it generalises. What it measures is whether a strong model finds
allergens hidden two or more steps down. Sonnet's answers: data/benchmark/deep45_sonnet_raw/.

    python scripts/benchmark_deep45.py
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


def main():
    rows = []
    for line in (BENCH / "deep45_truth.txt").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        dish, allergy, truth, chain = [x.strip() for x in line.split("|")]
        rows.append({"dish": dish, "allergy": allergy, "truth": truth, "chain": chain})
    son = {}
    for f in sorted((BENCH / "deep45_sonnet_raw").glob("*.txt")):
        for line in f.read_text().splitlines():
            p = [x.strip() for x in line.split("|")]
            if len(p) >= 3:
                son[(p[0].lower(), p[1].lower())] = (p[2].upper(), p[3] if len(p) > 3 else "")
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data" / "snapshot" / "foodforge", tmp / "foodforge")
    os.environ["FOODFORGE_DB"] = str(tmp / "foodforge")
    os.environ["LLM_PROVIDER"] = "none"
    from fastapi.testclient import TestClient
    from app.api import app
    with TestClient(app) as c:
        for r in rows:
            v, why = son[(r["dish"].lower(), r["allergy"])]
            r["sonnet"] = {"verdict": v, "why": why, "score": score(r["truth"], v)}
            res = c.post("/api/check", json={"text": r["dish"], "allergens": [r["allergy"]]}).json()
            proof = [p["text"] for f in res.get("unsafe", []) for p in f.get("proof", [])][:1]
            r["foodforge"] = {"verdict": res["verdict"], "proof": proof, "score": score(r["truth"], res["verdict"])}
    shutil.rmtree(tmp, ignore_errors=True)
    summary = {k: dict(Counter(r[k]["score"] for r in rows)) for k in ("sonnet", "foodforge")}
    (BENCH / "deep45_results.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1,
                                                          ensure_ascii=False))
    print(json.dumps(summary))
    for r in rows:
        if r["sonnet"]["score"] != "right" or r["foodforge"]["score"] != "right":
            print(f"{r['dish']} | {r['allergy']} | truth {r['truth']} | Sonnet {r['sonnet']['verdict']}: "
                  f"{r['sonnet']['why']} | FF {r['foodforge']['verdict']} {r['foodforge']['proof'][:1]}")


if __name__ == "__main__":
    main()
