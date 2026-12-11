"""Write FoodForge's check_safety result for every Label-150 food and allergy, one line each, in the format the
Sonnet + FoodForge runs read: data/benchmark/off150_ff_ctx/batchNN.txt (10 foods per batch, Sonnet's batches)."""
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
sys.path.insert(0, str(ROOT / "scripts"))
from labels_context import SPOKEN, line  # noqa: E402


def main():
    qs = json.loads((BENCH / "off150_questions.json").read_text())
    foods = []
    for q in qs:
        if q["food"] not in foods:
            foods.append(q["food"])
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data" / "snapshot" / "foodforge", tmp / "foodforge")
    os.environ["FOODFORGE_DB"] = str(tmp / "foodforge")
    os.environ["LLM_PROVIDER"] = "none"
    from fastapi.testclient import TestClient
    from app.api import app
    out = BENCH / "off150_ff_ctx"
    out.mkdir(exist_ok=True)
    with TestClient(app) as c:
        for i in range(0, len(foods), 10):
            lines = [line(f, a, c.post("/api/check", json={"text": f, "allergens": [a]}).json())
                     for f in foods[i:i + 10] for a in SPOKEN]
            (out / f"batch{i // 10 + 1:02d}.txt").write_text("\n".join(lines) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
