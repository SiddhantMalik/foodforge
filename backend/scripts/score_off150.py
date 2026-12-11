"""Score Label-150: Sonnet alone (off150_sonnet_raw), FoodForge alone (off150_results_now.json) and Sonnet with
FoodForge's check_safety result in context (off150_sonnet_ff_raw, context in off150_ff_ctx).
Writes data/benchmark/off150_summary.json."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark"
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark_wiki150 import score  # noqa: E402
from score_labels import load_sonnet  # noqa: E402


def main():
    rows = json.loads((BENCH / "off150_results_now.json").read_text())
    missing = Counter()
    for key, folder in (("sonnet", "off150_sonnet_raw"), ("sonnet_foodforge", "off150_sonnet_ff_raw")):
        ans = load_sonnet(folder)
        for q in rows:
            v = ans.get((q["food"].lower(), q["spoken"]))
            if not v:
                missing[key] += 1
                v = ("MISSING", "")
            q[key] = {"verdict": v[0], "reason": v[1], "score": score(q["truth"], v[0]) if v[0] != "MISSING" else "hedge",
                      "proof": q["foodforge"]["proof"][:1] if key != "sonnet" and v[0] == "UNSAFE" and q["foodforge"]["verdict"] == "unsafe" else []}
    summary = {}
    for k in ("sonnet", "foodforge", "sonnet_foodforge"):
        for sub in ("all", "contains", "may", "absent"):
            sel = [q for q in rows if sub == "all" or q["truth"] == sub]
            c = Counter(q[k]["score"] for q in sel)
            summary.setdefault(k, {})[sub] = {"n": len(sel), **{x: c.get(x, 0) for x in ("right", "miss", "hedge", "false_alarm")},
                                               "proof": sum(1 for q in sel if q[k].get("proof"))}
    (BENCH / "off150_summary.json").write_text(json.dumps({"summary": summary, "missing": missing, "rows": rows},
                                                          indent=1, ensure_ascii=False))
    print("missing answers", dict(missing))
    for k, v in summary.items():
        print(k, v["all"], "| contains", v["contains"], "| may", v["may"])


if __name__ == "__main__":
    main()
