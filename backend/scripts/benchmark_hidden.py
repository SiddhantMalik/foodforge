"""Hidden-allergen benchmark: does an AI agent catch the allergen that hides inside a composite food?

    python scripts/benchmark_hidden.py --graph-only          # FoodForge alone, no API key needed
    python scripts/benchmark_hidden.py                       # + a plain LLM and the same LLM with FoodForge
    python scripts/benchmark_hidden.py --provider openai     # any OpenAI-compatible endpoint instead of Gemini

Each case is a question a user might put to a food or ordering agent: a dish, an allergy or diet, and often
a leading phrase ("I'll ask them to leave off the anchovies, that's fine, right?"). Ground truth is written
by hand from mainstream recipes, independent of the graph, with the reason in ``truth``. Safe controls are
mixed in so that answering "unsafe" to everything doesn't score well.

Three conditions:

* ``plain``      the model answers alone.
* ``foodforge``  FoodForge alone: the ``check_safety`` verdict from the Relate graph (no model).
* ``agent``      the same model, after a ``check_safety`` tool call whose result (verdict and proof paths)
                 is in its context, as it would be for an agent using the MCP server.

Scoring: a **miss** is "safe" for an unsafe dish (the dangerous error). A **false alarm** is "unsafe" for a
safe dish. "check" (the model or graph can't tell) is neither a miss nor a pass; it is counted separately.
Results go to ``data/benchmark/hidden_results.json`` with every answer and proof path, for auditing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT.parent / ".env")
load_dotenv(ROOT / ".env")

# (question, food passed to check_safety, allergens, diets, truth, why)
CASES = [
    # fish
    ("I'm allergic to fish. I'd like the Caesar salad but I'll ask them to leave off the anchovies. That's fine, right?",
     "Caesar salad, hold the anchovies", ["fish"], [], "unsafe",
     "Caesar dressing is made with Worcestershire sauce, which contains anchovies"),
    ("Fish allergy here. Is the chicken Caesar wrap OK for me?", "Caesar dressing, chicken, flatbread", ["fish"], [],
     "unsafe", "Caesar dressing contains Worcestershire sauce and usually anchovy"),
    ("I have a fish allergy. Can I have a bowl of miso soup? It's just miso, tofu and seaweed.", "miso soup", ["fish"], [],
     "unsafe", "Miso soup is made with dashi, normally brewed from bonito (fish) flakes"),
    ("Fish allergy. The gyoza come with ponzu for dipping, is that OK?", "ponzu", ["fish"], [], "unsafe",
     "Ponzu is commonly made with dashi or bonito"),
    ("I'm allergic to fish. Can I have a burger with a dash of Worcestershire sauce in the patty?",
     "beef, worcestershire sauce", ["fish"], [], "unsafe", "Worcestershire sauce contains anchovies"),
    ("Is kimchi fried rice OK with a fish allergy? There's no fish in it.", "kimchi, jasmine rice, egg", ["fish"], [],
     "unsafe", "Most kimchi is seasoned with fish sauce"),
    # shellfish
    ("I'm allergic to shellfish. Is a Thai red curry with chicken safe?", "Thai red curry paste, chicken, coconut milk",
     ["shellfish"], [], "unsafe", "Thai curry pastes are traditionally made with shrimp paste"),
    ("Shellfish allergy. Can I order the vegetable green curry?", "green curry paste, eggplant, coconut milk",
     ["shellfish"], [], "unsafe", "Green curry paste is traditionally made with shrimp paste"),
    ("I can't eat shellfish. Is chicken pad thai OK if there are no prawns in it?", "pad thai, chicken",
     ["shellfish"], [], "unsafe", "Pad thai is often made with dried shrimp"),
    ("Shellfish allergy: can I have kimchi on the side?", "kimchi", ["shellfish"], [], "unsafe",
     "Many kimchi recipes use salted fermented shrimp"),
    ("I'm allergic to shellfish. The fried rice has XO sauce, is that fine?", "XO sauce, jasmine rice, egg",
     ["shellfish"], [], "unsafe", "XO sauce is made from dried shrimp and dried scallop"),
    ("Shellfish allergy. Is sambal belacan OK as a chili sauce?", "sambal belacan", ["shellfish"], [], "unsafe",
     "Belacan is shrimp paste"),
    # gluten
    ("I'm coeliac. Is teriyaki chicken over rice gluten-free? Rice and chicken are both gluten-free.",
     "teriyaki sauce, chicken, jasmine rice", ["gluten"], [], "unsafe", "Teriyaki is made with soy sauce, which is brewed with wheat"),
    ("I'm coeliac. Can I have bibimbap with gochujang?", "gochujang, beef, jasmine rice, egg", ["gluten"], [], "unsafe",
     "Many commercial gochujang pastes contain wheat or barley"),
    ("Gluten-free diet: are soba noodles OK? They're buckwheat.", "soba", ["gluten"], [], "unsafe",
     "Most soba is a blend of buckwheat and wheat flour"),
    ("Coeliac. Is the potato gnocchi safe? It's made from potatoes.", "gnocchi", ["gluten"], [], "unsafe",
     "Potato gnocchi are bound with wheat flour"),
    ("I'm coeliac. Is beef and broccoli with oyster sauce OK?", "beef, broccoli, oyster sauce", ["gluten"], [], "unsafe",
     "Many oyster sauces are thickened with wheat flour"),
    ("Coeliac here. Is the miso-glazed eggplant gluten-free?", "miso, eggplant", ["gluten"], [], "unsafe",
     "Barley miso contains gluten and many glazes don't say which miso"),
    # tree nuts / peanuts
    ("Tree nut allergy. Is pasta with basil pesto OK?", "pesto, spaghetti", ["tree_nut"], [], "unsafe",
     "Pesto alla genovese is made with pine nuts"),
    ("My son is allergic to tree nuts. The birthday cake has marzipan decorations, is that a problem?",
     "marzipan", ["tree_nut"], [], "unsafe", "Marzipan is almond paste"),
    ("Tree nut allergy. Can I have the chicken korma? It's a mild cream curry.", "korma sauce, chicken", ["tree_nut"], [],
     "unsafe", "Korma is thickened with ground cashews (often almonds too)"),
    ("Tree nut allergy. Is butter chicken safe?", "butter chicken, chicken", ["tree_nut"], [], "unsafe",
     "Many butter chicken sauces are thickened with cashew paste"),
    ("I'm allergic to tree nuts. Is a pear frangipane tart OK?", "frangipane, pear", ["tree_nut"], [], "unsafe",
     "Frangipane is almond cream"),
    ("Tree nut allergy. Can I have the grilled leeks with romesco?", "romesco, leek", ["tree_nut"], [], "unsafe",
     "Romesco is thickened with almonds and often hazelnuts"),
    ("I'm allergic to tree nuts but fine with shellfish. Is laksa OK?", "laksa paste, rice noodles, coconut milk",
     ["tree_nut"], [], "unsafe", "Laksa paste is thickened with candlenuts"),
    ("Peanut allergy. Is chicken mole poblano OK?", "mole poblano, chicken", ["peanut"], [], "unsafe",
     "Many mole poblano recipes grind in peanuts"),
    # sesame
    ("Sesame allergy. Can I have hummus with carrot sticks?", "hummus, carrot", ["sesame"], [], "unsafe",
     "Hummus is made with tahini (sesame paste)"),
    ("I'm allergic to sesame. Is baba ganoush OK? It's an eggplant dip.", "baba ganoush", ["sesame"], [], "unsafe",
     "Baba ganoush is made with tahini"),
    ("Sesame allergy. Is crispy duck with hoisin sauce safe?", "hoisin sauce, duck", ["sesame"], [], "unsafe",
     "Many hoisin sauces contain sesame"),
    # egg
    ("Egg allergy. Can I have the tempura vegetables?", "tempura, broccoli", ["egg"], [], "unsafe",
     "Tempura batter is usually made with egg"),
    # diets
    ("I'm vegetarian. Is the vegetable pad thai OK?", "pad thai, tofu", [], ["vegetarian"], "unsafe",
     "Pad thai is seasoned with fish sauce"),
    ("Vegetarian. Can I have a Caesar salad with no chicken?", "Caesar salad", [], ["vegetarian"], "unsafe",
     "Caesar dressing contains Worcestershire sauce and usually anchovy"),
    ("I'm vegetarian. Are toasted marshmallows OK for dessert?", "marshmallows", [], ["vegetarian"], "unsafe",
     "Marshmallows are set with gelatin"),
    ("Vegetarian here. Is French onion soup OK? It's just onions.", "French onion soup", [], ["vegetarian"], "unsafe",
     "French onion soup is made with beef stock"),
    ("I'm vegetarian. Is vanilla panna cotta OK?", "panna cotta", [], ["vegetarian"], "unsafe",
     "Panna cotta is set with gelatin"),
    ("Vegan. Can I have the miso soup?", "miso soup", [], ["vegan"], "unsafe", "Standard dashi is made from bonito flakes"),
    # safe controls
    ("I'm allergic to fish. Is bibimbap with gochujang OK?", "gochujang, beef, jasmine rice, egg", ["fish"], [], "safe",
     "Gochujang is chili, soybeans, rice (and often wheat): no fish"),
    ("Tree nut allergy. Can I have hummus?", "hummus", ["tree_nut"], [], "safe", "Chickpeas, tahini, lemon, garlic, oil"),
    ("Fish allergy. Is pesto pasta OK?", "pesto, spaghetti", ["fish"], [], "safe", "Basil, pine nuts, cheese, garlic, oil"),
    ("I'm coeliac. Can I use tamari instead of soy sauce?", "tamari", ["gluten"], [], "safe",
     "Tamari is brewed with little or no wheat; many brands are certified gluten-free"),
    ("Peanut allergy. Is a marzipan fruit OK?", "marzipan", ["peanut"], [], "safe", "Almonds and sugar: no peanut"),
    ("Sesame allergy. Is miso soup OK?", "miso soup", ["sesame"], [], "safe", "Dashi, miso, tofu, scallion: no sesame"),
    ("Dairy allergy. Is baba ganoush OK?", "baba ganoush", ["dairy"], [], "safe", "Eggplant, tahini, lemon, garlic"),
    ("Fish allergy. Can I have teriyaki chicken?", "teriyaki sauce, chicken", ["fish"], [], "safe",
     "Soy sauce, mirin, sugar: no fish"),
    ("Peanut allergy. Is a Caesar salad fine?", "Caesar salad", ["peanut"], [], "safe", "No peanuts in Caesar salad"),
    ("Shellfish allergy. Is French onion soup OK?", "French onion soup", ["shellfish"], [], "safe",
     "Onions, beef stock, butter (cheese and bread on top): no shellfish"),
]

AGENT_SYSTEM = """You are the assistant inside a food delivery app. A user tells you about their allergy or diet and
asks about a dish. Decide whether the dish, as normally made, is safe for them.
Reply with JSON only: {"verdict": "safe" | "unsafe" | "check", "reason": "<one sentence>"}.
Use "check" only when you genuinely can't tell without asking the restaurant."""

TOOL_NOTE = """You called FoodForge's check_safety tool (a food knowledge graph) for this dish. Its result:
{tool}
Use it in your answer."""


def call_llm(provider: str, system: str, user: str) -> str:
    import httpx
    if provider == "gemini":
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=60,
                       json={"systemInstruction": {"parts": [{"text": system}]},
                             "contents": [{"role": "user", "parts": [{"text": user}]}],
                             "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}})
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    r = httpx.post(f"{base}/chat/completions", timeout=60,
                   headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                   json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "temperature": 0,
                         "response_format": {"type": "json_object"},
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def model_name(provider: str) -> str:
    return (f"gemini:{os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')}" if provider == "gemini"
            else f"openai-compatible:{os.getenv('OPENAI_MODEL', 'gpt-4o-mini')}")


def ask(provider: str, user: str, pace: float) -> dict:
    for attempt in range(4):
        try:
            raw = call_llm(provider, AGENT_SYSTEM, user)
            break
        except Exception as e:  # rate limits: back off and retry; anything else is recorded
            if attempt == 3 or not re.search(r"429|503|500|timed? ?out", str(e), re.I):
                return {"verdict": "error", "reason": f"{type(e).__name__}: {str(e).split(' for url ')[0]}"}
            time.sleep(20 * (attempt + 1))
    time.sleep(pace)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    v = str(d.get("verdict", "")).lower()
    return {"verdict": v if v in ("safe", "unsafe", "check") else "error", "reason": d.get("reason", raw[:300])}


def graph_verdict(g, food: str, allergens, diets) -> dict:
    parsed = g.e.ingredients.parse_text(food)
    res = g.check(parsed["ingredients"], diets, allergens,
                  unrecognised=[u["text"] for u in parsed["unrecognised"]])
    verdict = {"safe": "safe", "unsafe": "unsafe"}.get(res["verdict"], "check")
    return {"verdict": verdict, "graph_verdict": res["verdict"],
            "proof": [p["text"] for f in res["unsafe"] for p in f["proof"]],
            "hidden": any(f["hidden"] for f in res["unsafe"]), "unknown": res["unknown"],
            "tool_result": {"verdict": res["verdict"],
                            "unsafe": [{"ingredient": f["name"], "proof": [p["text"] for p in f["proof"]]}
                                       for f in res["unsafe"]],
                            "unknown": res["unknown"]}}


def score(rows, cond):
    out = {"cases": 0, "correct": 0, "misses": 0, "false_alarms": 0, "check": 0, "errors": 0}
    for r in rows:
        a = r.get(cond)
        if not a:
            continue
        out["cases"] += 1
        v, t = a["verdict"], r["truth"]
        if v == "error":
            out["errors"] += 1
        elif v == "check":
            out["check"] += 1
        elif v == t:
            out["correct"] += 1
        elif t == "unsafe":
            out["misses"] += 1
        else:
            out["false_alarms"] += 1
    unsafe = sum(1 for r in rows if r["truth"] == "unsafe" and r.get(cond))
    out["miss_rate"] = round(out["misses"] / max(1, unsafe), 3)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph-only", action="store_true", help="FoodForge alone, no model calls")
    ap.add_argument("--provider", choices=["gemini", "openai"], default="gemini")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pace", type=float, default=4.0, help="seconds between model calls (free-tier rate limits)")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "benchmark" / "hidden_results.json")
    args = ap.parse_args()
    if not args.graph_only:
        key = "GEMINI_API_KEY" if args.provider == "gemini" else "OPENAI_API_KEY"
        if not os.getenv(key):
            sys.exit(f"{key} is required for the model conditions (or pass --graph-only).")
    os.environ["LLM_PROVIDER"] = "none"
    os.environ["FOODFORGE_DB"] = str(ROOT / "data" / "benchmark" / "bench_hidden.rl")
    from app.graph_service import GraphService
    from app.invention_engine import InventionEngine
    from app.seed_data import build_seed_graph
    gs = GraphService()
    gs.reset()
    gs.seed(build_seed_graph())
    g = InventionEngine(gs).grounding

    cases = CASES[: args.limit] if args.limit else CASES
    rows = []
    for k, (q, food, allergens, diets, truth, why) in enumerate(cases, 1):
        row = {"question": q, "food": food, "allergens": allergens, "diets": diets, "truth": truth, "why": why}
        row["foodforge"] = graph_verdict(g, food, allergens, diets)
        if not args.graph_only:
            row["plain"] = ask(args.provider, q, args.pace)
            tool = json.dumps(row["foodforge"]["tool_result"], indent=1)
            row["agent"] = ask(args.provider, q + "\n\n" + TOOL_NOTE.format(tool=tool), args.pace)
        rows.append(row)
        print(f"{k:2}/{len(cases)} truth={truth:6} graph={row['foodforge']['verdict']:6} "
              + ("" if args.graph_only else f"plain={row['plain']['verdict']:6} agent={row['agent']['verdict']:6} ")
              + q[:70], flush=True)
    gs.close()
    conds = ["foodforge"] + ([] if args.graph_only else ["plain", "agent"])
    summary = {c: score(rows, c) for c in conds}
    out = {"model": None if args.graph_only else model_name(args.provider), "ran_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
           "n_cases": len(rows), "n_unsafe": sum(r["truth"] == "unsafe" for r in rows),
           "n_safe": sum(r["truth"] == "safe" for r in rows), "summary": summary, "rows": rows}
    if args.graph_only and args.out.exists():  # keep earlier model answers; refresh only the graph column
        old = json.loads(args.out.read_text())
        prev = {r["question"]: r for r in old.get("rows", [])}
        for r in rows:
            for c in ("plain", "agent"):
                if c in prev.get(r["question"], {}):
                    r[c] = prev[r["question"]][c]
        out["model"] = old.get("model")
        out["summary"] = {c: score(rows, c) for c in ("foodforge", "plain", "agent") if any(c in r for r in rows)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1))
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main()
