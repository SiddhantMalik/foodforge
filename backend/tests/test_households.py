"""Many households, one Relate store in Directory mode: per-household profiles, concurrent writers, and
read-only openers beside the writing server."""
import os
from concurrent.futures import ThreadPoolExecutor

import relate


def test_households_are_separate(client):
    client.put("/api/profile", json={"household": "garcia", "allergens": ["fish"]})
    client.put("/api/profile", json={"allergens": ["peanut"]}, headers={"X-Household": "okafor"})
    g = client.get("/api/profile", params={"household": "garcia"}).json()
    o = client.get("/api/profile", headers={"X-Household": "okafor"}).json()
    assert g["allergens"] == ["fish"] and g["id"] == "person:garcia"
    assert o["allergens"] == ["peanut"] and o["id"] == "person:okafor"
    names = {h["household"] for h in client.get("/api/households").json()["households"]}
    assert {"garcia", "okafor"} <= names


def test_check_uses_the_right_household(client):
    client.put("/api/profile", json={"household": "lee", "allergens": ["fish"]})
    client.put("/api/profile", json={"household": "shah", "allergens": ["tree_nut"]})
    lee = client.post("/api/check", json={"text": "Caesar salad", "use_profile": True, "household": "lee"}).json()
    shah = client.post("/api/check", json={"text": "Caesar salad", "use_profile": True},
                       headers={"X-Household": "shah"}).json()
    assert lee["verdict"] == "unsafe" and shah["verdict"] == "safe"


def test_concurrent_writers_lose_nothing(client):
    """A meal planner and a grocery agent write to the same household while other households write too."""
    pantry = ["lemon", "garlic", "basil", "tofu", "romaine", "capers", "tamarind", "chickpeas"]
    likes = ["mango", "mushroom", "lime", "cilantro", "ginger", "eggplant", "tomato", "avocado"]
    jobs = [("busy-family", {"add_pantry": [p]}) for p in pantry] + \
           [("busy-family", {"add_likes": [l]}) for l in likes] + \
           [(f"house-{k}", {"allergens": ["sesame"], "add_likes": ["mango"]}) for k in range(12)]

    def put(job):
        hh, body = job
        r = client.put("/api/profile", json={**body, "household": hh})
        assert r.status_code == 200, r.text

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(put, jobs))
    p = client.get("/api/profile", params={"household": "busy-family"}).json()
    assert {x["id"] for x in p["pantry"]} == {f"ing:{x}" for x in pantry}
    assert {x["id"] for x in p["likes"]} == {f"ing:{x}" for x in likes}
    for k in range(12):
        assert client.get("/api/profile", params={"household": f"house-{k}"}).json()["allergens"] == ["sesame"]


def test_store_is_a_directory_and_readable_beside_the_writer(client):
    path = os.environ["FOODFORGE_DB"]
    assert os.path.isdir(path)
    assert client.get("/api/health").json()["relate_mode"] == "directory"
    # a second process (a stdio MCP server, scripts/query.py) can open it read-only while the API writes
    ro = relate.connect(path, read_only=True)
    try:
        n = [dict(r) for r in ro.execute("MATCH (a:Allergen) RETURN count(a) AS n")][0]["n"]
        assert n == 10
    finally:
        ro.close()


def test_open_shared_falls_back_to_read_only(client):
    from app.graph_service import GraphService
    g = GraphService.open_shared(os.environ["FOODFORGE_DB"])
    try:
        assert g.read_only and g.count_nodes() > 1000
    finally:
        g.close()
