"""Relate-backed graph service.

Relate connections are thread-affine (``relate.threadsafety == 1``), so one worker
thread owns the connection and every query is submitted to it. This is the pattern
recommended in the Relate Python docs. FastAPI's sync endpoints run in a threadpool,
which is why the indirection is needed.
"""
from __future__ import annotations

import atexit
import logging
import os
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import relate

from .ontology import EDGE_PROPS

log = logging.getLogger("foodforge.graph")

# Relate's Directory mode: a WAL plus Parquet shards under one directory. One process (the API server) owns
# writes for every household; other processes (a stdio MCP server, scripts/query.py, analytics) can open
# the same directory read-only at the same time. A path ending in .rl still opens a single-file store.
DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "foodforge"


class GraphService:
    def __init__(self, path: str | os.PathLike | None = None, read_only: bool | None = None):
        self.path = str(path or os.getenv("FOODFORGE_DB", DEFAULT_DB))
        if read_only is None:
            read_only = os.getenv("FOODFORGE_READ_ONLY", "").lower() in ("1", "true", "yes")
        self.read_only = read_only
        if not read_only:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate")
        self._conn = self._pool.submit(relate.connect, self.path, read_only=read_only).result()
        self.query_log: list[dict] = []  # recent queries (shown in the UI's "graph trace")
        self._closed = False
        # Relate's native handle must be closed before interpreter shutdown
        atexit.register(self.close)

    @property
    def mode(self) -> str:
        kind = "single file" if self.path.endswith(".rl") else "directory" if self.path != ":memory:" else "in-memory"
        return f"{kind}{', read-only snapshot' if self.read_only else ''}"

    @classmethod
    def open_shared(cls, path=None) -> "GraphService":
        """Open as the writer if the store is free, otherwise read-only beside the process that owns it
        (e.g. the stdio MCP server while the web API is running)."""
        try:
            return cls(path)
        except relate.OperationalError as e:
            if "locked" not in str(e):
                raise
            log.info("Store is owned by another process; opening a read-only snapshot: %s", e)
            return cls(path, read_only=True)

    # ------------------------------------------------------------------ core
    def _run(self, cypher: str, params: dict | None) -> list[dict]:
        cur = self._conn.execute(cypher, params or {})
        return [_drop_vectors(dict(r)) for r in cur]

    def query(self, cypher: str, params: dict | None = None, tag: str | None = None) -> list[dict]:
        t0 = time.perf_counter()
        rows = self._pool.submit(self._run, cypher, params).result()
        ms = (time.perf_counter() - t0) * 1000
        if tag:
            self.query_log.append({"tag": tag, "ms": round(ms, 2), "rows": len(rows),
                                   "cypher": " ".join(cypher.split())})
            self.query_log = self.query_log[-200:]
        return rows

    def read_only_query(self, cypher: str, params: dict | None = None, limit: int = 200,
                        timeout_s: float = 5.0) -> dict:
        """Run untrusted Cypher (from an agent or a judge) without any chance of writing.

        Two guards, both enforced by Relate itself: EXPLAIN must report a read-only plan
        (query_type ``r``), and the statement runs inside a transaction that is always rolled back.
        """
        def run():
            plan = self._conn.execute("EXPLAIN " + cypher, params or {}).consume()
            if plan.query_type != "r":
                raise PermissionError(f"Only read-only Cypher is allowed (query type {plan.query_type!r}).")
            self._conn.statement_timeout = timeout_s
            self._conn.autocommit = False
            try:
                cur = self._conn.execute(cypher, params or {})
                rows = [r.to_dict() for r in cur.fetch(limit + 1)]
            finally:
                self._conn.rollback()
                self._conn.autocommit = True
                self._conn.statement_timeout = None
            return {"rows": rows[:limit], "truncated": len(rows) > limit}

        t0 = time.perf_counter()
        out = self._pool.submit(run).result()
        ms = (time.perf_counter() - t0) * 1000
        self.query_log.append({"tag": "agent:cypher", "ms": round(ms, 2), "rows": len(out["rows"]),
                               "cypher": " ".join(cypher.split())})
        self.query_log = self.query_log[-200:]
        return out

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._pool.submit(self._conn.close).result()
        self._pool.shutdown()

    # ------------------------------------------------------------------ seeding
    def count_nodes(self) -> int:
        return self.query("MATCH (n) RETURN count(n) AS c")[0]["c"]

    def stats(self) -> dict:
        labels = self.query("MATCH (n:Entity) UNWIND labels(n) AS l WITH l WHERE l <> 'Entity' "
                            "RETURN l AS label, count(*) AS c")
        rels = self.query("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c")
        return {"path": self.path,
                "nodes": {r["label"]: r["c"] for r in labels},
                "relationships": {r["t"]: r["c"] for r in rels},
                "total_nodes": sum(r["c"] for r in labels),
                "total_relationships": sum(r["c"] for r in rels)}

    def reset(self):
        self.query("MATCH (n) DETACH DELETE n")

    def seed(self, graph: dict, batch: int = 2000) -> dict:
        """Write nodes then edges with UNWIND batches (one statement per label/type)."""
        t0 = time.perf_counter()
        try:
            self.query("CREATE INDEX entity_id IF NOT EXISTS FOR (n:Entity) ON (n.id)")
        except relate.RelateError as e:  # index DDL is an optimisation only
            log.warning("index creation skipped: %s", e)
        by_label = defaultdict(list)
        for n in graph["nodes"]:
            props = {k: v for k, v in n.items() if k != "label" and v is not None}
            by_label[n["label"]].append(props)
        for label, rows in by_label.items():
            for i in range(0, len(rows), batch):
                self.query(f"UNWIND $rows AS r CREATE (n:Entity:{label}) SET n += r", {"rows": rows[i:i + batch]})
        by_type = defaultdict(list)
        for e in graph["edges"]:
            props = {k: v for k, v in e.items() if k not in ("s", "t", "type")}
            by_type[e["type"]].append({"s": e["s"], "t": e["t"], "props": props})
        for rtype, rows in by_type.items():
            for i in range(0, len(rows), batch):
                self.query(f"UNWIND $rows AS r MATCH (a:Entity {{id: r.s}}) MATCH (b:Entity {{id: r.t}}) "
                           f"CREATE (a)-[e:{rtype}]->(b) SET e += r.props", {"rows": rows[i:i + batch]})
        self.build_profiles()
        return {"nodes": len(graph["nodes"]), "edges": len(graph["edges"]),
                "seconds": round(time.perf_counter() - t0, 2),
                "by_label": Counter(n["label"] for n in graph["nodes"])}

    # ------------------------------------------------------------------ vectors (hybrid retrieval)
    PROFILE_BLOCKS = (  # relationship -> (target label, weight of that block in the vector)
        ("HAS_FLAVOR", "Flavor", 1.0), ("HAS_AROMA", "Flavor", 0.8), ("HAS_TEXTURE", "Texture", 0.5),
        ("CONTAINS_COMPOUND", "Compound", 0.6), ("HAS_CULINARY_ROLE", "Role", 0.4),
        ("CONTAINS_MOLECULE", "Molecule", 0.35),
    )

    def build_profiles(self) -> dict:
        """Give every Ingredient a `profile` vector derived from its own graph edges (flavors, aromas,
        textures, compounds, roles, weighted by edge strength), and a Relate vector index over it.

        The vectors are computed from the graph, written back into it, and searched by Relate's
        vector index, so similarity search and path traversal run on the same store."""
        dims = []
        for rel, label, _ in self.PROFILE_BLOCKS:
            ids = [r["id"] for r in self.query(f"MATCH (n:{label}) RETURN n.id AS id ORDER BY id")]
            dims += [(rel, i) for i in ids]
        pos = {d: k for k, d in enumerate(dims)}
        weight = {rel: w for rel, _, w in self.PROFILE_BLOCKS}
        rows = self.query(
            "MATCH (i:Ingredient)-[r]->(t) WHERE type(r) IN $rels "
            "RETURN i.id AS i, type(r) AS rel, t.id AS t, coalesce(r.strength, 0.5) AS s",
            {"rels": list(weight)})
        vecs: dict[str, list[float]] = defaultdict(lambda: [0.0] * len(dims))
        for r in rows:
            k = pos.get((r["rel"], r["t"]))
            if k is not None:
                vecs[r["i"]][k] = max(vecs[r["i"]][k], float(r["s"]) * weight[r["rel"]])
        out = []
        for iid, v in vecs.items():
            norm = sum(x * x for x in v) ** 0.5 or 1.0
            out.append({"id": iid, "v": [round(x / norm, 5) for x in v]})
        self.query(f"UNWIND $rows AS r MATCH (n:Ingredient {{id: r.id}}) "
                   f"SET n.profile = vector(r.v, {len(dims)}, FLOAT32)", {"rows": out})
        try:
            self.query("DROP INDEX ingredient_profile IF EXISTS")
        except relate.RelateError:
            pass
        self.query("CREATE VECTOR INDEX ingredient_profile IF NOT EXISTS FOR (n:Ingredient) ON (n.profile) "
                   f"OPTIONS {{indexConfig: {{`vector.dimensions`: {len(dims)}, "
                   "`vector.similarity_function`: 'cosine'}}")
        return {"ingredients": len(out), "dimensions": len(dims)}

    def has_profiles(self) -> bool:
        return self.query("MATCH (i:Ingredient) WHERE i.profile IS NOT NULL RETURN count(i) AS c")[0]["c"] > 0

    # ------------------------------------------------------------------ helpers
    def get_nodes(self, ids: list[str]) -> dict[str, dict]:
        rows = self.query("MATCH (n:Entity) WHERE n.id IN $ids RETURN properties(n) AS p, labels(n) AS l",
                          {"ids": list(ids)})
        return {r["p"]["id"]: node_out(r["p"], r["l"]) for r in rows}


def _drop_vectors(row: dict) -> dict:
    """properties(n) includes the ingredient `profile` vector; the app never needs it in Python."""
    for k, v in row.items():
        if isinstance(v, dict) and any(isinstance(x, relate.Vector) for x in v.values()):
            row[k] = {a: b for a, b in v.items() if not isinstance(b, relate.Vector)}
    return row


HIDDEN_PROPS = {"profile"}  # vectors are for the index, not for JSON responses


def node_out(props: dict, labels: list[str]) -> dict:
    kind = next((l for l in labels if l != "Entity"), "Entity")
    return {**{k: v for k, v in props.items() if k not in HIDDEN_PROPS}, "kind": kind}


def edge_out(src: str, rtype: str, dst: str, props: dict) -> dict:
    out = {"source": src, "target": dst, "type": rtype}
    for k in EDGE_PROPS + ["count", "lift", "shared_compounds"]:
        if k in props:
            # the stored "source" property is the evidence source, not the edge's start node
            out["evidence_source" if k == "source" else k] = props[k]
    return out
