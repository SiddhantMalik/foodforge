"""Equipment selection: a user who ticks only the stovetop (or stovetop + oven) still gets dishes, and
every technique in them is one their equipment allows. Regression for 'needs equipment you don't have'
rejecting every invention."""
import pytest

from app.seed_data import EQUIPMENT_ALIASES, TECHNIQUES, _rows

REQUIRES = {}
for row in _rows(TECHNIQUES):
    parts = row.split("|")
    REQUIRES[parts[0]] = set() if parts[5] == "-" else {EQUIPMENT_ALIASES.get(e, e) for e in parts[5].split()}

RAW_UNSAFE = {"meat", "poultry", "egg"}


@pytest.mark.parametrize("equipment", [["stovetop"], ["stovetop", "oven"], ["oven"], ["wok"]])
@pytest.mark.parametrize("text", ["mango, tomato, yogurt dinner", "chicken, garlic, lemon", "tofu, ginger, cabbage, Korean"])
def test_equipment_respected(client, equipment, text):
    r = client.post("/api/generate", json={"text": text, "equipment": equipment, "seed": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dishes"], [x["reasons"] for x in body["rejected"]][:3]
    assert not any("equipment" in " ".join(x["reasons"]) for x in body["rejected"])
    have = set(equipment) | {"refrigerator"}
    for d in body["dishes"]:
        for ing in d["ingredients"]:
            t = ing.get("technique", "raw").split(":")[-1]
            if t in ("raw", "fermentation") or not REQUIRES.get(t):
                continue
            assert REQUIRES[t] & have, (d["name"], ing["name"], t, equipment)
