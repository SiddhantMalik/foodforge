"""Score Sonnet alone (data/benchmark/sonnet_labels_raw) against the Label-38 truth in labels_results.json."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark"
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark_wiki150 import score  # noqa: E402


def load_sonnet(folder: str = "sonnet_labels_raw") -> dict:
    out = {}
    for f in sorted((BENCH / folder).glob("*.txt")):
        for line in f.read_text().splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 3:
                out[(parts[0].lower(), parts[1].lower())] = (parts[2].upper(), parts[3] if len(parts) > 3 else "")
    return out


def main():
    data = json.loads((BENCH / "labels_results.json").read_text())
    missing = 0
    for key, folder in (("sonnet", "sonnet_labels_raw"), ("sonnet_foodforge", "sonnet_labels_ff_raw")):
        son = load_sonnet(folder)
        for q in data["rows"]:
            v = son.get((q["food"].lower(), q["spoken"]))
            if not v:
                missing += 1
                continue
            q[key] = {"verdict": v[0], "reason": v[1], "score": score(q["truth"], v[0])}
    (BENCH / "labels_results.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    summary = {}
    for sysname in ("sonnet", "foodforge", "sonnet_foodforge"):
        for subset in ("all", "contains", "may", "absent"):
            rows = [q for q in data["rows"] if sysname in q and (subset == "all" or q["truth"] == subset)]
            c = Counter(q[sysname]["score"] for q in rows)
            summary.setdefault(sysname, {})[subset] = {"n": len(rows), **{k: c.get(k, 0) for k in
                                                       ("right", "miss", "hedge", "false_alarm")}}
        summary[sysname]["proof"] = sum(1 for q in data["rows"] if q.get("foodforge", {}).get("proof")
                                        and sysname != "sonnet" and q[sysname]["verdict"].lower() == "unsafe")
    (BENCH / "labels_summary.json").write_text(json.dumps(summary, indent=1))
    print("missing", missing)
    print(json.dumps(summary, indent=1))
    for q in data["rows"]:
        for k in ("sonnet", "sonnet_foodforge"):
            if q.get(k, {}).get("score") in ("miss", "false_alarm"):
                print(k, q[k]["score"], q["food"], q["spoken"], q["truth"], q["share"], q[k]["reason"])


if __name__ == "__main__":
    main()
