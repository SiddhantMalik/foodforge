"""Recipe writing, grounded in graph context.

The LLM never chooses ingredients. It receives an already-selected, scored ingredient
set *plus the retrieved graph paths* and must:
  * use only those ingredients (and a whitelist of pantry staples),
  * cite path ids (P1, P2, ...) for every claim in "why_it_works".
The output is validated: unknown ingredients are stripped, and claims citing
non-existent paths are dropped. If no LLM is configured, or the call fails, a
deterministic template writer composes the recipe from the same graph data.

Providers (env):
  LLM_PROVIDER = gemini | openai | none        (default: gemini when GEMINI_API_KEY is set)
  GEMINI_API_KEY, GEMINI_MODEL (default gemini-2.5-flash)
  OPENAI_API_KEY, OPENAI_BASE_URL (default https://api.openai.com/v1), OPENAI_MODEL (default gpt-4o-mini)
"""
from __future__ import annotations

import json
import logging
import time
import os
import re

import httpx

log = logging.getLogger("foodforge.llm")

PANTRY = {"salt", "water", "neutral oil", "oil", "sugar", "black pepper", "ice", "vegetable oil", "flour", "cornstarch"}

SYSTEM = """You are FoodForge's recipe writer: a precise, inventive chef working inside a graph-guided invention engine.
The ingredient set, techniques, components, cuisine and scores were already chosen by graph reasoning.
Rules:
- Use ONLY the provided ingredients, plus pantry staples: salt, water, neutral oil, sugar, flour, cornstarch.
- Respect every stated technique and dietary constraint. Never add an allergen not already present.
- Ground explanations ONLY in the provided graph paths. Every why_it_works item MUST cite >=1 path id (e.g. "P2").
  Do not invent chemistry; if a path's evidence is 'hypothesis' or 'derived', phrase it as a hypothesis.
- Quantities in metric with a common-measure hint. Serves 2. Be concrete and cookable.
Return JSON only, matching the schema."""

SCHEMA_HINT = {
    "name": "string (evocative, <= 6 words)",
    "description": "string (1-2 sentences)",
    "cuisine_inspiration": "string",
    "ingredients": [{"ingredient_id": "ing:... or 'pantry'", "name": "string", "quantity": "string", "prep": "string"}],
    "components": [{"component": "base|sauce|protein|vegetable|garnish|crunch|acid|aromatic|fat|dessert",
                    "name": "string", "ingredient_ids": ["ing:..."], "technique": "string"}],
    "instructions": ["string (one step each)"],
    "plating": "string",
    "flavor_profile": "string",
    "texture_profile": "string",
    "why_it_works": [{"text": "string", "path_ids": ["P1"]}],
    "estimated_minutes": "int",
}


def provider() -> str:
    p = os.getenv("LLM_PROVIDER", "").lower()
    if p:
        return p
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return "none"


def provider_label() -> str:
    p = provider()
    if p == "gemini":
        return f"gemini:{os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')}"
    if p == "openai":
        return f"openai:{os.getenv('OPENAI_MODEL', 'gpt-4o-mini')}"
    return "template (no LLM configured)"


def _call_gemini(prompt: str) -> str:
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
    }
    # The graph already did the reasoning; the model only writes. Skipping "thinking" cuts latency ~3-4x.
    budget = os.getenv("GEMINI_THINKING_BUDGET", "0")
    if budget != "" and "2.5" in model:
        body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": int(budget)}
    for attempt in range(3):  # Gemini returns 429/503 under load; back off briefly before giving up
        r = httpx.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=45)
        if r.status_code not in (429, 500, 503) or attempt == 2:
            break
        time.sleep(1.5 * (attempt + 1))
    r.raise_for_status()
    data = r.json()
    return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])


def _call_openai(prompt: str) -> str:
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    body = {"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "temperature": 0.7,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    r = httpx.post(f"{base}/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY', '')}"}, timeout=90)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def build_prompt(dish: dict) -> str:
    """The generation context: chosen ingredients, scores and the retrieved graph paths."""
    ctx = {
        "request": {k: dish["request"].get(k) for k in ("meal_type", "diets", "allergens", "cuisines",
                                                        "creativity", "max_minutes", "difficulty",
                                                        "restaurant_quality", "flavors", "textures")},
        "cuisine_targets": dish["cuisine_names"],
        "creativity_level": dish["creativity_name"],
        "ingredients": [{"id": i["id"], "name": i["name"], "component": i["component"],
                         "technique": i["technique_name"], "user_supplied": i["anchor"]}
                        for i in dish["ingredients"]],
        "scores": {"compatibility": dish["scores"]["compatibility"], "novelty": dish["scores"]["novelty"],
                   "novelty_label": dish["novelty"]["label"]},
        "flavor_balance_rules_hit": dish["compatibility"]["flavor_rules_hit"],
        "texture_contrasts": dish["compatibility"]["texture_contrasts"],
        "graph_paths": [{"id": p["id"], "pattern": p["label"], "path": p["text"],
                         "evidence": p["evidence"], "notes": [e.get("notes") for e in p["edges"] if e.get("notes")]}
                        for p in dish["paths"]],
        "novelty_explanation": dish["novelty"]["explanation"],
        "difficulty": dish["difficulty"], "estimated_minutes_from_graph": dish["minutes"],
    }
    return ("Write the recipe for this graph-invented dish.\n\nGRAPH CONTEXT:\n" + json.dumps(ctx, indent=1) +
            "\n\nJSON SCHEMA:\n" + json.dumps(SCHEMA_HINT, indent=1))


def _extract_json(txt: str) -> dict:
    txt = txt.strip()
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0) if m else txt)


def _validate(out: dict, dish: dict) -> dict:
    allowed = {i["id"] for i in dish["ingredients"]}
    path_ids = {p["id"] for p in dish["paths"]}
    ings = []
    for i in out.get("ingredients", []):
        iid = i.get("ingredient_id", "pantry")
        if iid in allowed or (iid == "pantry" and i.get("name", "").lower() in PANTRY):
            ings.append(i)
    present = {i.get("ingredient_id") for i in ings}
    by_id = {i["id"]: i for i in dish["ingredients"]}
    for iid in allowed - present:  # make sure nothing the graph chose is silently dropped
        ings.append({"ingredient_id": iid, "name": by_id[iid]["name"], "quantity": by_id[iid]["quantity"],
                     "prep": by_id[iid].get("prep", "")})
    out["ingredients"] = ings
    claims = []
    for c in out.get("why_it_works", []):
        cited = [p for p in c.get("path_ids", []) if p in path_ids]
        if cited:
            claims.append({"text": c.get("text", ""), "path_ids": cited})
    out["why_it_works"] = claims
    if not claims:
        raise ValueError("LLM output had no grounded claims")
    if not out.get("instructions"):
        raise ValueError("LLM output missing instructions")
    return out


def write_recipe(dish: dict) -> dict:
    if not dish.get("paths"):
        raise ValueError("Refusing to generate a recipe without graph context")
    p = provider()
    if p in ("gemini", "openai"):
        try:
            raw = _call_gemini(build_prompt(dish)) if p == "gemini" else _call_openai(build_prompt(dish))
            out = _validate(_extract_json(raw), dish)
            out["generator"] = provider_label()
            return out
        except Exception as e:  # never fail the request because the LLM misbehaved
            log.warning("LLM recipe generation failed (%s); falling back to template", e)
            out = template_recipe(dish)
            out["generator"] = f"template (LLM error: {type(e).__name__})"
            return out
    out = template_recipe(dish)
    out["generator"] = provider_label()
    return out


# ---------------------------------------------------------------------- template writer
FORMAT_BY_BASE = {"ing:puff_pastry": "Tart", "ing:basmati": "Pilaf", "ing:jasmine_rice": "Rice Bowl",
                  "ing:arborio": "Risotto", "ing:quinoa": "Grain Bowl", "ing:bulgur": "Grain Salad",
                  "ing:flatbread": "Flatbread", "ing:corn_tortilla": "Tacos", "ing:rice_noodles": "Noodles",
                  "ing:sourdough": "Tartine", "ing:potato": "Hash", "ing:sweet_potato": "Plate",
                  "ing:pumpkin": "Plate", "ing:chickpeas": "Bowl"}
TECH_ADJ = {"roasting": "Roasted", "grilling": "Grilled", "charring": "Charred", "smoking": "Smoked",
            "frying": "Seared", "searing": "Seared", "deep_frying": "Crisp", "braising": "Braised",
            "caramelizing": "Caramelized", "confit": "Confit", "pickling": "Pickled", "curing": "Cured",
            "dehydration": "Dried", "sous_vide": "Slow-Poached", "poaching": "Poached", "steaming": "Steamed",
            "fermentation": "Fermented", "toasting": "Toasted", "puffing": "Puffed", "tempering": "Tempered",
            "stir_frying": "Wok-Tossed", "baking": "Baked", "whipping": "Whipped", "gelling": "Jellied",
            "candying": "Candied", "marinating": "Marinated", "simmering": "Simmered", "reduction": "Glazed",
            "blending": "Whipped", "emulsification": "Emulsified", "raw": "Raw"}
STEP = {
    "roasting": "Roast {x} at 220°C for 20–30 min until browned at the edges.",
    "grilling": "Grill {x} over high heat, 3–4 min per side, until charred lines form.",
    "charring": "Char {x} directly over a flame or in a dry, smoking-hot pan until blistered in spots.",
    "smoking": "Cold- or hot-smoke {x} for 20–30 min over wood chips (or a lidded wok with tea leaves and rice).",
    "frying": "Pan-fry {x} in a little oil over medium-high heat until golden.",
    "searing": "Sear {x} in a very hot pan without moving it for 2–3 min to build a crust.",
    "deep_frying": "Deep-fry {x} at 175°C in small batches until crisp; drain on paper.",
    "stir_frying": "Stir-fry {x} in a smoking wok for 2–3 min, tossing constantly.",
    "braising": "Braise {x} covered in a little seasoned liquid on low heat for 45–90 min until tender.",
    "simmering": "Simmer {x} gently until tender and flavorful.",
    "steaming": "Steam {x} until just tender.",
    "poaching": "Poach {x} in barely trembling liquid until just cooked.",
    "sous_vide": "Cook {x} sous vide (e.g. 62°C for 45 min for proteins, 85°C for vegetables).",
    "baking": "Bake {x} at 200°C until puffed and golden.",
    "toasting": "Dry-toast {x} in a pan over medium heat until fragrant, 2–3 min.",
    "tempering": "Heat a little fat until shimmering; add {x} and let them crackle for 20–40 seconds (tadka).",
    "caramelizing": "Cook {x} slowly over medium-low heat until deeply caramelized.",
    "reduction": "Reduce {x} over medium heat to a glossy glaze.",
    "pickling": "Quick-pickle {x} in 3:2:1 vinegar:water:sugar with a pinch of salt for 30 min.",
    "curing": "Cure {x} with salt, a little sugar and acid for 30–60 min, then rinse.",
    "dehydration": "Dry {x} in a 70°C oven or dehydrator until crisp (2–4 h).",
    "fermentation": "Use {x} as fermented (store-bought, or ferment ahead for several days).",
    "puffing": "Puff {x} in very hot oil or a dry pan until they expand and crisp.",
    "whipping": "Whip {x} to soft peaks.",
    "blending": "Blend {x} until completely smooth; season to taste.",
    "emulsification": "Whisk {x} into an emulsion, streaming fat in slowly.",
    "gelling": "Set {x} with agar (1 g per 100 ml), chill until firm, then cube.",
    "candying": "Candy {x} in a hot sugar syrup until glassy; cool on parchment.",
    "confit": "Confit {x} submerged in oil at a bare simmer until meltingly soft.",
    "marinating": "Marinate {x} for at least 30 min.",
    "raw": "Prepare {x} raw: slice, shave or tear just before serving.",
}
QTY = {"base": "160 g", "protein": "250 g", "vegetable": "300 g", "sauce": "3 tbsp", "acid": "1–2 tbsp",
       "aromatic": "1 tsp", "fat": "2 tbsp", "crunch": "30 g", "garnish": "a small handful", "dessert": "150 g"}
QTY_BY_CATEGORY = {"spice": "1 tsp", "herb": "a small handful (10 g)", "allium": "2 cloves / 1 small",
                   "oil": "2 tbsp", "condiment": "1 tbsp", "fermented": "1–2 tbsp", "sweetener": "1 tbsp",
                   "seaweed": "1 sheet / 5 g", "nut": "30 g", "seed": "2 tbsp"}


def _and_list(xs: list[str]) -> str:
    xs = [re.sub(r"\s*\(.*?\)", "", x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else "its ingredients"


def _article(word: str) -> str:
    return "An" if word[:1].lower() in "aeiou" else "A"


def name_dish(dish: dict) -> str:
    ings = dish["ingredients"]
    by_comp = {}
    for i in ings:
        by_comp.setdefault(i["component"], []).append(i)
    hero = next((i for c in ("protein", "vegetable", "dessert") for i in by_comp.get(c, []) if i["anchor"]), None) \
        or next((i for c in ("protein", "vegetable", "dessert", "base") for i in by_comp.get(c, [])), ings[0])
    accents = [i for i in ings if i is not hero and i["component"] in ("sauce", "acid", "dessert", "aromatic")
               and (i["anchor"] or i["component"] in ("sauce", "acid"))]
    accents.sort(key=lambda i: (not i["anchor"], i["component"] != "acid"))
    base = next((i for i in by_comp.get("base", [])), None)
    fmt = FORMAT_BY_BASE.get(base["id"], "Plate") if base else ("Tart" if hero["component"] == "dessert" else "Plate")
    if (dish.get("request") or {}).get("meal_type") == "dessert":
        cats = {i.get("category") for i in ings}
        fmt = ("Tart" if base and base["id"] == "ing:puff_pastry" else "Crémeux" if "chocolate" in cats
               else "Parfait" if cats & {"dairy", "plant_milk"} else "Plated Dessert")
    def short(i):
        n = re.sub(r"\s*\(.*?\)", "", i["name"]).replace("Fresh ", "").split(" / ")[0]
        return " ".join(w[:1].upper() + w[1:] for w in n.split())  # title case: "Red Lentils"
    accent = "–".join(short(a) for a in accents[:2])
    adj = TECH_ADJ.get(hero["technique"], "")
    parts = [p for p in [accent, adj, short(hero), fmt] if p]
    return " ".join(parts).replace("  ", " ")


def _clean(name: str) -> str:
    """'Mushroom (cremini)' -> 'mushroom', 'Pumpkin / squash' -> 'pumpkin', 'Fresh chili' stays."""
    return re.sub(r"\s*\(.*?\)", "", name).split(" / ")[0].strip().lower()


RAW_STEP = {  # raw prep depends on the ingredient's job in the dish
    "sauce": "Purée or finely dice {x} for the sauce.",
    "acid": "Juice, zest or finely slice {x}; keep it for finishing.",
    "garnish": "Pick, slice or tear {x} for garnish just before serving.",
    "crunch": "Slice {x} thinly so it stays crisp.",
    "vegetable": "Slice {x} into bite-size pieces.",
    "protein": "Slice {x} thinly against the grain and keep it cold.",
}
SIMMER_TOGETHER = {"simmering", "braising", "poaching", "reduction"}
SEASONING_CATS = {"spice", "salt", "sweetener", "condiment"}


def _template_steps(ings: list[dict]) -> list[str]:
    """A cook's order: start the slowest thing, build aromatics, cook mains, finish sauce, crunch, garnish.
    Raw seasonings get no prep line, and things simmered together share one step."""
    steps = []
    by = lambda pred: [i for i in ings if pred(i)]
    names = lambda items: _and_list([_clean(i["name"]) for i in items])

    base = by(lambda i: i["component"] == "base")
    for i in base:
        if i["technique"] in ("simmering", "steaming", "poaching"):
            steps.append(f"Start the {_clean(i['name'])} first: rinse, then cook in salted water until just tender; keep warm.")
        else:
            steps.append(STEP.get(i["technique"], "Prepare {x}.").format(x=_clean(i["name"])))

    slow = by(lambda i: i["component"] not in ("base",) and i["technique"] in
              ("braising", "roasting", "confit", "smoking", "sous_vide", "baking", "marinating", "curing", "pickling"))
    for i in slow:
        steps.append(STEP[i["technique"]].format(x=_clean(i["name"])))

    arom = by(lambda i: i["component"] == "aromatic" and i["technique"] != "raw")
    raw_arom = by(lambda i: i["component"] == "aromatic" and i["technique"] == "raw")
    if arom or raw_arom:
        steps.append(f"Warm a little oil in a wide pan and cook {names(arom + raw_arom)} until fragrant, 1–2 min.")

    quick_mains = by(lambda i: i["component"] in ("protein", "vegetable", "dessert") and i not in slow
                     and i["technique"] not in SIMMER_TOGETHER and i["technique"] != "raw")
    for tech in dict.fromkeys(i["technique"] for i in quick_mains):
        steps.append(STEP.get(tech, "Cook {x}.").format(x=names([i for i in quick_mains if i["technique"] == tech])))

    simmered = by(lambda i: i["component"] != "base" and i not in slow and i["technique"] in SIMMER_TOGETHER)
    if simmered:
        liquids = [i for i in simmered if i["component"] in ("sauce", "acid", "fat")]
        solids = [i for i in simmered if i not in liquids]
        if liquids and solids:
            steps.append(f"Add {names(liquids)} to the pan with a splash of water, then {names(solids)}; "
                         f"simmer gently for 8–12 min until it thickens and everything is tender.")
        else:
            steps.append(f"Add {names(simmered)} with a splash of water and simmer gently until saucy, 8–12 min.")

    for i in by(lambda i: i["technique"] == "raw" and i["component"] in RAW_STEP
                and i["category"] not in SEASONING_CATS and i not in raw_arom):
        steps.append(RAW_STEP[i["component"]].format(x=_clean(i["name"])))

    other = by(lambda i: i not in base + slow + arom + raw_arom + quick_mains + simmered and i["technique"] != "raw"
               and i["technique"] not in SIMMER_TOGETHER)
    for tech in dict.fromkeys(i["technique"] for i in other):
        steps.append(STEP.get(tech, "Prepare {x}.").format(x=names([i for i in other if i["technique"] == tech])))

    raw_sauce = by(lambda i: i["technique"] == "raw" and i["component"] in ("sauce", "acid", "fat"))
    if raw_sauce:
        together = " together" if len(raw_sauce) > 1 else ""
        steps.append(f"Stir {names(raw_sauce)}{together} with a pinch of salt; taste and balance sweet, sour and salty.")
    seasonings = by(lambda i: i["technique"] == "raw" and i["category"] in SEASONING_CATS)
    steps.append(f"Season with salt{' and ' + names(seasonings) if seasonings else ''}; taste once more before plating.")
    return steps


def template_recipe(dish: dict) -> dict:
    ings = [{**i, "category": i.get("category", "")} for i in dish["ingredients"]]
    order = ["aromatic", "acid", "sauce", "base", "protein", "vegetable", "fat", "crunch", "dessert", "garnish"]
    comps = []
    for comp in order:
        group = [i for i in ings if i["component"] == comp]
        by_tech = {}
        for i in group:
            by_tech.setdefault(i["technique"], []).append(i)
        for tech, items in by_tech.items():
            nm = _and_list([_clean(i["name"]) for i in items])
            comps.append({"component": comp, "name": f"{TECH_ADJ.get(tech, '').strip()} {nm}".strip(),
                          "ingredient_ids": [i["id"] for i in items], "technique": items[0]["technique_name"]})
    steps = _template_steps(ings)
    base = [_clean(i["name"]) for i in ings if i["component"] == "base"]
    mains = [_clean(i["name"]) for i in ings if i["component"] in ("protein", "vegetable", "dessert")]
    crunch = [_clean(i["name"]) for i in ings if i["component"] in ("crunch", "garnish")]
    plating = (f"Spread {_and_list(base) if base else 'the sauce'} on a warm plate, arrange "
               f"{_and_list(mains) if mains else 'the main elements'} on top, spoon the sauce around rather than over, "
               f"and finish with {_and_list(crunch) if crunch else 'fresh herbs'} for height and contrast.")
    why = [{"text": f"{p['label']}: {p['text']}." + (" (hypothesis)" if set(p['evidence']) & {'hypothesis', 'derived'}
                                                      else ""), "path_ids": [p["id"]]}
           for p in dish["paths"][:5]]
    vec = dish["compatibility"]["flavor_vector"]
    flavor_profile = ", ".join(f"{k} ({v:.1f})" for k, v in list(vec.items())[:6])
    return {
        "name": name_dish(dish),
        "description": (f"{_article(dish['novelty']['label'])} {dish['novelty']['label'].lower()} {', '.join(dish['cuisine_names']) or 'fusion'}-inspired "
                        f"dish built from graph connections between {_and_list([i['name'] for i in ings if i['anchor']])}."),
        "cuisine_inspiration": ", ".join(dish["cuisine_names"]) or "Fusion",
        "ingredients": [{"ingredient_id": i["id"], "name": i["name"], "quantity": i["quantity"], "prep": ""}
                        for i in ings] + [{"ingredient_id": "pantry", "name": "salt", "quantity": "to taste", "prep": ""}],
        "components": comps,
        "instructions": steps,
        "plating": plating,
        "flavor_profile": flavor_profile,
        "texture_profile": ", ".join(dish["compatibility"]["textures"][:6]),
        "why_it_works": why,
        "estimated_minutes": dish["minutes"],
    }


def default_quantity(component: str, category: str) -> str:
    return QTY_BY_CATEGORY.get(category) or QTY.get(component, "to taste")
