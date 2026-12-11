"""Fetch dish compositions from Wikidata (CC0) into data/datasets/wikidata_dishes.json.

Wikidata records what many dishes, sauces and condiments are made of: "has part(s)" (P527) and "made from
material" (P186). We take every item that is an instance (or subclass) of dish, sauce or condiment, or an
instance of food, with an English label, plus the English label of each part. The seed step
(app/wikidata_layer.py) turns them into MADE_WITH chains.

Wikidata lists are often incomplete (moussaka has no bechamel there), so these dishes are marked
``partial``: a path from one of them to an allergen proves "unsafe", but the guardrail never calls one
"safe", it says "unverified".

    python scripts/import_wikidata.py         # ~2 minutes, needs network
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "datasets" / "wikidata_dishes.json"
ENDPOINT = "https://query.wikidata.org/sparql"
PARTS = "?d ?p ?i . VALUES ?p {wdt:P527 wdt:P186} ?d rdfs:label ?dl FILTER(lang(?dl)='en') ?i rdfs:label ?il FILTER(lang(?il)='en')"
QUERIES = {
    "dish (instance, transitive)": f"SELECT ?d ?dl ?i ?il WHERE {{ ?d wdt:P31/wdt:P279* wd:Q746549 . {PARTS} }}",
    "dish (subclass)": f"SELECT ?d ?dl ?i ?il WHERE {{ ?d wdt:P279+ wd:Q746549 . {PARTS} }}",
    "sauce": f"SELECT ?d ?dl ?i ?il WHERE {{ {{ ?d wdt:P31/wdt:P279* wd:Q178359 }} UNION {{ ?d wdt:P279+ wd:Q178359 }} {PARTS} }}",
    "condiment": f"SELECT ?d ?dl ?i ?il WHERE {{ {{ ?d wdt:P31/wdt:P279* wd:Q2596997 }} UNION {{ ?d wdt:P279+ wd:Q2596997 }} {PARTS} }}",
    "food (instance)": f"SELECT ?d ?dl ?i ?il WHERE {{ ?d wdt:P31 wd:Q2095 . {PARTS} }}",
}


def run(q: str) -> list[dict]:
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": q})
    req = urllib.request.Request(url, headers={"Accept": "text/csv", "User-Agent": "foodforge-dataset-import/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                text = r.read().decode("utf-8", errors="ignore")
            rows = []
            for row in csv.DictReader(io.StringIO(text)):
                # a query that times out mid-stream ends in a Java stack trace: keep only well-formed rows
                if (row.get("d") or "").startswith("http://www.wikidata.org/entity/Q") and \
                        (row.get("i") or "").startswith("http://www.wikidata.org/entity/"):
                    rows.append(row)
            return rows
        except Exception as e:  # pragma: no cover - network
            print("retry:", e, file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    return []


def main():
    labels, parts, counts = {}, {}, {}
    for name, q in QUERIES.items():
        rows = run(q)
        counts[name] = len(rows)
        print(f"{name}: {len(rows)} rows")
        for r in rows:
            d, i = r["d"].rsplit("/", 1)[1], r["i"].rsplit("/", 1)[1]
            labels[d], labels[i] = r["dl"], r["il"]
            parts.setdefault(d, set()).add(i)
        time.sleep(3)
    out = {
        "source": "Wikidata (https://www.wikidata.org), properties P527 'has part(s)' and P186 'made from material'",
        "license": "CC0 1.0 (Wikidata structured data is in the public domain)",
        "retrieved": dt.date.today().isoformat(),
        "queries": QUERIES, "rows_per_query": counts,
        "foods": {d: {"label": labels[d], "parts": sorted(ps)} for d, ps in sorted(parts.items())},
        "labels": {k: labels[k] for k in sorted({i for ps in parts.values() for i in ps})},
    }
    OUT.write_text(json.dumps(out, indent=0, ensure_ascii=False))
    print(f"{len(parts)} foods, {sum(len(p) for p in parts.values())} part edges -> {OUT}")


if __name__ == "__main__":
    main()
