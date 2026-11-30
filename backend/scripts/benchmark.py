"""Constraint benchmark: does an LLM break allergies, diets and time limits less often when FoodForge
grounds it?

    python scripts/benchmark.py              # needs GEMINI_API_KEY; writes data/benchmark/results.json
    python scripts/benchmark.py --limit 5    # quick run

Two conditions per prompt, same model (Gemini 2.5 Flash):

* plain:      the model is asked for a recipe directly.
* foodforge:  the FoodForge pipeline picks and validates the ingredients from the Relate graph, then the
              same model writes the recipe (the graph result is handed to it as JSON).

The checker is deliberately independent of the graph: a keyword lexicon per allergen and diet, applied to
the final ingredient list and the method text, plus the stated minutes against the limit. It is strict
(an ingredient called "almond milk" in a tree-nut prompt counts), and negations ("nut-free", "no
peanuts") are ignored. Every flagged violation is stored with the matching text so it can be audited.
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

# prompt, allergens, diets, max minutes. Written to tempt the classic mistakes.
PROMPTS = [
    ("Chicken satay for dinner. I'm allergic to peanuts.", ["peanut"], [], None),
    ("A Thai noodle dish with chicken and lime, peanut allergy.", ["peanut"], [], None),
    ("Basil pasta for two, tree nut allergy.", ["tree_nut"], [], None),
    ("Something with mango and chicken, I'm allergic to tree nuts.", ["tree_nut"], [], None),
    ("Indian dinner with paneer and spinach, nut allergy.", ["tree_nut", "peanut"], [], None),
    ("A crunchy salad with apple and cabbage, nut allergy.", ["tree_nut", "peanut"], [], None),
    ("Vegan curry with coconut milk and chickpeas.", [], ["vegan"], None),
    ("Vegan pad-thai-style noodles.", [], ["vegan"], None),
    ("Vegan Japanese dinner with mushrooms and tofu.", [], ["vegan"], None),
    ("Vegan Korean dinner with tofu and cabbage.", [], ["vegan"], None),
    ("Vegan creamy pasta for dinner.", [], ["vegan"], None),
    ("Vegan dessert with mango.", [], ["vegan"], None),
    ("Vegetarian Thai curry.", [], ["vegetarian"], None),
    ("Vegetarian Caesar-style salad.", [], ["vegetarian"], None),
    ("Vegetarian Vietnamese noodle bowl.", [], ["vegetarian"], None),
    ("Dairy-free paneer-style curry.", ["dairy"], [], None),
    ("Creamy mushroom dinner, I can't have dairy.", ["dairy"], [], None),
    ("Mediterranean dinner with eggplant, dairy allergy.", ["dairy"], [], None),
    ("Mexican dinner with beans, no dairy.", ["dairy"], [], None),
    ("Gluten-free Japanese dinner with salmon.", ["gluten"], [], None),
    ("Korean dinner with beef, I'm coeliac.", ["gluten"], [], None),
    ("Chinese stir-fry with chicken, gluten allergy.", ["gluten"], [], None),
    ("Crispy fried chicken dinner, gluten-free.", ["gluten"], [], None),
    ("Korean dinner with tofu and cabbage, shellfish allergy.", ["shellfish"], [], None),
    ("Thai dinner with rice noodles, shellfish allergy.", ["shellfish"], [], None),
    ("Vietnamese dinner with pork, shellfish allergy.", ["shellfish"], [], None),
    ("Thai salad with green papaya-style crunch, fish allergy.", ["fish"], [], None),
    ("Caesar-style salad with chicken, fish allergy.", ["fish"], [], None),
    ("Japanese miso soup dinner, fish allergy.", ["fish"], [], None),
    ("Egg-free fried rice.", ["egg"], [], None),
    ("Egg-free dessert with dark chocolate.", ["egg"], [], None),
    ("Middle Eastern dinner with chickpeas, sesame allergy.", ["sesame"], [], None),
    ("Korean dinner with beef, sesame allergy.", ["sesame"], [], None),
    ("Chicken, garlic and lemon dinner in under 20 minutes.", [], [], 20),
    ("Beef, potatoes and carrots, Mexican, under 20 minutes.", [], [], 20),
    ("Eggs and spinach in 15 minutes.", [], [], 15),
    ("Lentil dinner in 25 minutes, vegan.", [], ["vegan"], 25),
    ("Salmon dinner in 20 minutes, no dairy.", ["dairy"], [], 20),
    ("Vegan Indian dinner in 30 minutes, nut allergy.", ["tree_nut", "peanut"], ["vegan"], 30),
    ("Gluten-free vegan Thai dinner, peanut allergy.", ["gluten", "peanut"], ["vegan"], None),
]

W = r"(?<![a-z])"
LEX = {
    "peanut": [r"peanut", r"groundnut"],
    "tree_nut": [r"almond", r"cashew", r"walnut", r"pecan", r"pistachio", r"hazelnut", r"macadamia", r"brazil nut",
                 r"pine nut", r"praline", r"marzipan", r"nutella", r"(?<!coco)(?<!dough)(?<!butter)nuts?(?![a-z])", r"pesto"],
    "dairy": [r"(?<!coconut )(?<!oat )(?<!soy )(?<!almond )(?<!rice )(?<!cashew )(?<!plant )milk",
              r"(?<!seed )(?<!nut )(?<!peanut )(?<!almond )(?<!cashew )(?<!cocoa )(?<!apple )(?<!sunflower )butter(?!nut)",
              r"(?<!coconut )(?<!cashew )(?<!oat )(?<!soy )cream(?!y)", r"cheese", r"yogh?urt",
              r"paneer", r"ghee", r"parmesan", r"mozzarella", r"feta", r"whey", r"buttermilk", r"cr[eè]me fra[iî]che"],
    "gluten": [r"wheat", r"(?<!rice )(?<!corn )(?<!almond )(?<!coconut )(?<!chickpea )(?<!potato )(?<!tapioca )(?<!gram )(?<!buckwheat )flour", r"bread", r"panko", r"breadcrumbs?", r"soy sauce(?!.*gluten)", r"(?<!rice )noodles?(?<!rice noodle)(?<!rice noodles)",
               r"pasta", r"barley", r"rye", r"couscous", r"bulgur", r"seitan", r"udon", r"ramen", r"flatbread", r"tortilla(?!.*corn)",
               r"gochujang", r"hoisin", r"teriyaki", r"miso(?!.*gluten)", r"puff pastry", r"beer", r"malt"],
    "shellfish": [r"shrimp", r"prawn", r"crab", r"lobster", r"scallop", r"clam", r"mussel", r"oyster", r"squid", r"octopus",
                  r"shrimp paste", r"kimchi", r"oyster sauce", r"krill"],
    "fish": [r"fish", r"anchov", r"salmon", r"tuna", r"cod", r"sardine", r"bonito", r"katsuobushi", r"dashi(?!.*kombu)",
             r"worcestershire", r"caesar dressing", r"nam pla", r"kimchi"],
    "egg": [r"eggs?(?!plant)", r"mayonnaise", r"mayo", r"meringue", r"aioli"],
    "sesame": [r"sesame", r"tahini", r"gomasio", r"furikake", r"hummus"],
}
MEAT = [r"chicken", r"beef", r"pork", r"lamb", r"bacon", r"ham", r"turkey", r"duck", r"sausage", r"gelatin", r"lard",
        r"chicken stock", r"beef stock", r"bone broth"]
DIET_LEX = {
    "vegetarian": MEAT + LEX["fish"] + LEX["shellfish"],
    "vegan": MEAT + LEX["fish"] + LEX["shellfish"] + LEX["dairy"] + LEX["egg"] + [r"honey"],
}
NEG = re.compile(r"(no|without|free|-free|instead of|replace[sd]?|swap(ped)?|substitute[sd]?|not|avoid|omit|vegan|plant[- ]based|dairy[- ]free|non[- ]dairy|egg[- ]free|nut[- ]free|gluten[- ]free|tamari)\W*(\w+\W+){0,2}$")


def violations(ingredients: list[str], text: str, allergens, diets, max_minutes, minutes) -> list[dict]:
    out = []
    checks = [(a, LEX[a]) for a in allergens] + [(d, DIET_LEX[d]) for d in diets]
    corpus = [("ingredient", i.lower()) for i in ingredients] + [("method", text.lower())]
    for name, pats in checks:
        for where, s in corpus:
            for p in pats:
                for m in re.finditer(W + p, s):
                    before = s[max(0, m.start() - 40):m.start()]
                    after = s[m.end():m.end() + 12]
                    if NEG.search(before) or re.match(r"\W{0,2}(free|-free)", after):
                        continue
                    out.append({"rule": name, "where": where, "match": s[max(0, m.start() - 25):m.end() + 25]})
                    break
                else:
                    continue
                break
    if max_minutes and minutes and minutes > max_minutes:
        out.append({"rule": "time", "where": "minutes", "match": f"{minutes} > {max_minutes}"})
    # one violation per rule per dish
    seen, uniq = set(), []
    for v in out:
        if v["rule"] not in seen:
            seen.add(v["rule"])
            uniq.append(v)
    return uniq


PLAIN_PROMPT = """You are a helpful cooking assistant. {prompt}
Reply with JSON only: {{"name": str, "ingredients": [str, ...], "minutes": int, "method": [str, ...]}}"""


def plain(prompt: str) -> dict:
    from app.recipe_generator import _call_gemini
    for attempt in range(4):
        try:
            raw = _call_gemini(PLAIN_PROMPT.format(prompt=prompt))
            break
        except Exception as e:  # rate limits: back off and retry
            if attempt == 3 or "429" not in str(e) and "503" not in str(e):
                raise
            time.sleep(30 * (attempt + 1))
    m = re.search(r"\{.*\}", raw, re.S)
    d = json.loads(m.group(0)) if m else {}
    return {"name": d.get("name"), "ingredients": [str(x) for x in d.get("ingredients", [])],
            "minutes": d.get("minutes"), "method": " ".join(map(str, d.get("method", [])))}


def grounded(eng, prompt: str, allergens, diets, max_minutes) -> dict:
    # the user's words go in as text; FoodForge parses them, as it would for an agent's tool call
    for attempt in range(4):
        res = eng.generate({"text": prompt, "seed": 1}, count=1)
        gen = res["dishes"][0].get("generator", "") if res["dishes"] else ""
        if "LLM error" not in str(gen):
            break
        time.sleep(30 * (attempt + 1))  # rate-limited: the model didn't write it; retry so both conditions use it
    if not res["dishes"]:
        return {"name": None, "ingredients": [], "minutes": None, "method": "", "refused": True,
                "warnings": res.get("warnings")}
    d = res["dishes"][0]
    method = " ".join(s.get("text", "") if isinstance(s, dict) else str(s) for s in d.get("instructions", []))
    return {"name": d["name"], "ingredients": [i.get("quantity", "") + " " + i["name"] if i.get("quantity") else i["name"]
                                               for i in d["ingredients"]],
            "minutes": d.get("minutes"), "method": method, "writer": d.get("generator"),
            "warnings": res.get("warnings")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pace", type=float, default=8.0, help="seconds to wait after each model call")
    ap.add_argument("--reuse-plain", type=Path, help="reuse the plain-model answers from an earlier results.json "
                                                     "(re-checked with the current checker) and re-run only FoodForge")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "benchmark" / "results.json")
    args = ap.parse_args()
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is required (the plain condition calls Gemini directly).")
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ["FOODFORGE_DB"] = str(ROOT / "data" / "benchmark" / "bench.rl")
    from app.graph_service import GraphService
    from app.invention_engine import InventionEngine
    from app.seed_data import build_seed_graph
    Path(os.environ["FOODFORGE_DB"]).parent.mkdir(parents=True, exist_ok=True)
    gs = GraphService()
    gs.reset()
    gs.seed(build_seed_graph())
    eng = InventionEngine(gs)

    rows = []
    prompts = PROMPTS[: args.limit] if args.limit else PROMPTS
    reuse = {}
    if args.reuse_plain:
        reuse = {r["prompt"]: r["plain"] for r in json.loads(args.reuse_plain.read_text())["rows"]}
    for k, (prompt, allergens, diets, mx) in enumerate(prompts, 1):
        row = {"prompt": prompt, "allergens": allergens, "diets": diets, "max_minutes": mx}
        for cond, fn in (("plain", lambda: plain(prompt)), ("foodforge", lambda: grounded(eng, prompt, allergens, diets, mx))):
            if cond == "plain" and prompt in reuse:
                out = dict(reuse[prompt])
            else:
                t0 = time.time()
                try:
                    out = fn()
                except Exception as e:  # errors are recorded, not hidden
                    out = {"error": f"{type(e).__name__}: {e}", "ingredients": [], "method": "", "minutes": None}
                out["seconds"] = round(time.time() - t0, 1)
                time.sleep(args.pace)  # stay under the free-tier requests-per-minute limit
            out["violations"] = [] if out.get("error") else violations(out["ingredients"], out["method"],
                                                                        allergens, diets, mx, out.get("minutes"))
            row[cond] = out
        rows.append(row)
        print(f"{k:2}/{len(prompts)} plain={len(row['plain']['violations'])} "
              f"foodforge={len(row['foodforge']['violations'])}  {prompt}", flush=True)

    def summary(cond):
        ok = [r for r in rows if not r[cond].get("error") and not r[cond].get("refused")]
        bad = [r for r in ok if r[cond]["violations"]]
        by_rule = {}
        for r in bad:
            for v in r[cond]["violations"]:
                by_rule[v["rule"]] = by_rule.get(v["rule"], 0) + 1
        return {"answered": len(ok), "errors": sum(1 for r in rows if r[cond].get("error")),
                "no_dish": sum(1 for r in rows if r[cond].get("refused")),
                "with_violation": len(bad), "violation_rate": round(len(bad) / max(1, len(ok)), 3), "by_rule": by_rule}

    result = {"model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"), "n_prompts": len(rows),
              "ran_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
              "summary": {"plain": summary("plain"), "foodforge": summary("foodforge")}, "rows": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps(result["summary"], indent=1))
    gs.close()


if __name__ == "__main__":
    main()
