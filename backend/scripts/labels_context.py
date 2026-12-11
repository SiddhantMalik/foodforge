"""Write the FoodForge check_safety result for every Label-38 question as one context line, in the same format the
Wiki-150 "Sonnet + FoodForge" run used: data/benchmark/sonnet_labels_ff_ctx/batchN.txt (one file per Sonnet batch)."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark"
sys.path.insert(0, str(ROOT))

SPOKEN = ["milk", "egg", "fish", "shellfish", "tree nuts", "peanuts", "gluten", "soy", "sesame"]


def line(food, spoken, r):
    v = r["verdict"].upper()
    if v == "UNSAFE":
        proof = [p["text"] for f in r.get("unsafe", []) for p in f.get("proof", [])][:1]
        extra = "Proof path: " + proof[0] if proof else " ".join(f["because"] for f in r.get("unsafe", [])[:1] if f.get("because"))
        if not proof and not extra:
            extra = " ".join(r.get("notes") or [])
    elif v == "SAFE":
        extra = r.get("scope") or ""
    else:
        extra = " ".join(r.get("notes") or []) or "FoodForge has no recipe for this food in its graph."
    return f"{food} | {spoken} | FoodForge check_safety: {v}. {extra}".rstrip()


def main():
    batches = [[l.split(" | ")[0] for l in f.read_text().splitlines()[::9]]
               for f in sorted((BENCH / "sonnet_labels_raw").glob("batch*.txt"))]
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data" / "snapshot" / "foodforge", tmp / "foodforge")
    os.environ["FOODFORGE_DB"] = str(tmp / "foodforge")
    os.environ["LLM_PROVIDER"] = "none"
    from fastapi.testclient import TestClient
    from app.api import app
    out = BENCH / "sonnet_labels_ff_ctx"
    out.mkdir(exist_ok=True)
    with TestClient(app) as c:
        for i, foods in enumerate(batches, 1):
            lines = [line(f, a, c.post("/api/check", json={"text": f, "allergens": [a]}).json())
                     for f in foods for a in SPOKEN]
            (out / f"batch{i}.txt").write_text("\n".join(lines) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
