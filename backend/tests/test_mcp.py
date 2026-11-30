"""The agent-facing tools, called the way an MCP client would."""
import json

import pytest


@pytest.fixture(scope="module")
def tools(client):
    from app.api import MCP
    return MCP


async def call(mcp, name, args):
    res = await mcp.call_tool(name, args)
    blocks = res[0] if isinstance(res, tuple) else res
    blocks = getattr(blocks, "content", blocks)
    return json.loads(blocks[0].text)


@pytest.mark.anyio
async def test_cypher_reads(tools):
    out = await call(tools, "cypher", {"query": "MATCH (i:Ingredient {id: 'ing:mango'})-[:HAS_FLAVOR]->(f) RETURN f.name AS f"})
    assert {"Sweet", "Sour"} <= {r["f"] for r in out["rows"]}


@pytest.mark.anyio
@pytest.mark.parametrize("q", ["CREATE (x:Bad)", "MATCH (n:Ingredient) SET n.x = 1", "MATCH (n) DETACH DELETE n"])
async def test_cypher_refuses_writes(tools, client, q):
    before = client.get("/api/health").json()["nodes"]
    with pytest.raises(Exception, match="read-only"):
        await tools.call_tool("cypher", {"query": q})
    assert client.get("/api/health").json()["nodes"] == before


@pytest.mark.anyio
async def test_invent_dishes_tool(tools):
    out = await call(tools, "invent_dishes", {"request": "mango and mushroom, Japanese", "count": 1})
    d = out["dishes"][0]
    assert d["ingredients"] and d["evidence_paths"] and d["why_it_works"]


@pytest.mark.anyio
async def test_schema_tool(tools):
    out = await call(tools, "schema", {})
    assert out["labels"]["Ingredient"] >= 100
    assert any("HAS_FLAVOR" in r for r in out["relationships"])
    assert any(i["name"] == "ingredient_profile" for i in out["indexes"])


@pytest.mark.anyio
async def test_path_between_unusual_pair(tools):
    out = await call(tools, "path_between", {"a": "dark_chocolate", "b": "kimchi"})
    assert out["connected"] and out["paths"]
