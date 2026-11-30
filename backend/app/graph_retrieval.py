"""Graph retrieval: every reasoning step in FoodForge starts with a Relate query here.

Two families of queries:

* ``discover(anchors)``: multi-hop pattern queries from the user's ingredients to
  *any* other ingredient. These patterns find ingredients that are not directly
  paired with the anchors but are reachable through flavor balance, shared
  compounds, umami synergy, texture contrast or bridge pairings.
* ``context(ids)`` and ``connect_pairs(pairs)``: retrieve the local subgraph used
  for scoring, and the concrete paths used to explain why two ingredients belong
  together.

Each row returned by Relate becomes an explicit ``Path`` (nodes and typed edges
with evidence metadata). Paths are the unit that is scored, sent to the LLM, and
drawn in the UI.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from .graph_service import GraphService, edge_out, node_out

# How much each relationship type is trusted as a *reason* for compatibility.
TYPE_WEIGHT = {
    "PAIRS_WITH": 1.0, "CO_OCCURS_WITH": 0.8, "COMPLEMENTS": 0.85, "BALANCES": 0.9,
    "SHARES_COMPOUND_WITH": 0.6, "CONTAINS_COMPOUND": 0.9, "RELATED_TO": 0.85,
    "ENHANCES": 0.95, "CONTRASTS_WITH": 0.8, "HAS_FLAVOR": 1.0, "HAS_AROMA": 0.95,
    "HAS_TEXTURE": 1.0, "USED_IN_DISH": 0.7, "COOKED_BY": 0.6,
}

# Preference when *explaining* a pair: mechanistic paths are more informative than bridges.
EXPLAIN_PREF = {"umami_synergy": 1.5, "flavor_balance": 1.4, "compound_to_flavor": 1.35, "shared_compound": 1.25,
                "flavor_harmony": 1.2, "texture_contrast": 1.0, "direct_pairing": 1.05, "rare_but_shared": 1.1,
                "enhances": 1.2, "recipe_cooccurrence": 0.75, "bridge_pairing": 0.8, "shared_compounds_dataset": 0.9}

MECHANISTIC = {"umami_synergy", "flavor_balance", "compound_to_flavor", "shared_compound", "flavor_harmony",
               "texture_contrast", "enhances"}

PATTERN_LABEL = {
    "direct_pairing": "Classic pairing",
    "recipe_cooccurrence": "Recipe co-occurrence",
    "shared_compounds_dataset": "Shared flavor compounds (dataset)",
    "bridge_pairing": "Bridge ingredient",
    "flavor_balance": "Flavor balance",
    "flavor_harmony": "Flavor harmony",
    "shared_compound": "Shared aroma compound",
    "compound_to_flavor": "Compound → flavor link",
    "umami_synergy": "Umami synergy",
    "texture_contrast": "Texture contrast",
    "enhances": "Enhancement",
    "rare_but_shared": "Rarely combined, chemically related",
}


@dataclass
class Path:
    kind: str
    nodes: list[dict]          # [{"id","name","kind"}]
    edges: list[dict]          # edge_out(...) dicts, oriented as stored in the graph
    score: float
    id: str = ""

    @property
    def endpoints(self) -> tuple[str, str]:
        return self.nodes[0]["id"], self.nodes[-1]["id"]

    def text(self) -> str:
        parts = [self.nodes[0]["name"]]
        for i, e in enumerate(self.edges):
            nxt = self.nodes[i + 1]
            forward = e["source"] == self.nodes[i]["id"]
            parts.append(f" —{e['type']}→ " if forward else f" ←{e['type']}— ")
            parts.append(nxt["name"])
        return "".join(parts)

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "label": PATTERN_LABEL.get(self.kind, self.kind),
                "nodes": self.nodes, "edges": self.edges, "score": round(self.score, 3),
                "text": self.text(),
                "evidence": sorted({e.get("evidence", "") for e in self.edges})}


def _n(nid, name, labels):
    return {"id": nid, "name": name, "kind": next((l for l in labels if l != "Entity"), "Entity")}


def _path_score(edges: list[dict], hop_decay: float = 0.85) -> float:
    s = 1.0
    for e in edges:
        s *= max(0.05, float(e.get("strength", 0.5))) * TYPE_WEIGHT.get(e["type"], 0.6) * \
             (0.6 + 0.4 * float(e.get("confidence", 0.7)))
    return s * (hop_decay ** (len(edges) - 1))


# Query templates. {A} binds the anchor side, {B} the candidate side.
# Rows must return: a, b, plus ordered lists of node ids/names/labels and rel info.
_RET2 = ("RETURN a.id AS a, b.id AS b, [a.id, m.id, b.id] AS ids, [a.name, m.name, b.name] AS names, "
         "[labels(a), labels(m), labels(b)] AS labels, "
         "[type(r1), type(r2)] AS types, [properties(r1), properties(r2)] AS props, "
         "[startNode(r1).id, startNode(r2).id] AS starts")
_RET3 = ("RETURN a.id AS a, b.id AS b, [a.id, m.id, n.id, b.id] AS ids, [a.name, m.name, n.name, b.name] AS names, "
         "[labels(a), labels(m), labels(n), labels(b)] AS labels, "
         "[type(r1), type(r2), type(r3)] AS types, [properties(r1), properties(r2), properties(r3)] AS props, "
         "[startNode(r1).id, startNode(r2).id, startNode(r3).id] AS starts")
_RET1 = ("RETURN a.id AS a, b.id AS b, [a.id, b.id] AS ids, [a.name, b.name] AS names, "
         "[labels(a), labels(b)] AS labels, [type(r1)] AS types, [properties(r1)] AS props, "
         "[startNode(r1).id] AS starts")

PATTERNS: dict[str, str] = {
    "direct_pairing": "MATCH (a:Ingredient)-[r1:PAIRS_WITH]-(b:Ingredient) WHERE {A} AND {B} " + _RET1,
    "recipe_cooccurrence": "MATCH (a:Ingredient)-[r1:CO_OCCURS_WITH]-(b:Ingredient) WHERE {A} AND {B} AND r1.lift >= 1.0 AND r1.count >= 5 " + _RET1,
    "rare_but_shared": ("MATCH (a:Ingredient)-[r1:CO_OCCURS_WITH]-(b:Ingredient) WHERE {A} AND {B} "
                        "AND r1.lift < 0.5 AND r1.shared_compounds >= 25 " + _RET1),
    "shared_compounds_dataset": "MATCH (a:Ingredient)-[r1:SHARES_COMPOUND_WITH]-(b:Ingredient) WHERE {A} AND {B} " + _RET1,
    "enhances": "MATCH (a:Ingredient)-[r1:ENHANCES]-(b:Ingredient) WHERE {A} AND {B} " + _RET1,
    "bridge_pairing": ("MATCH (a:Ingredient)-[r1:PAIRS_WITH|SHARES_COMPOUND_WITH]-(m:Ingredient)-[r2:PAIRS_WITH]-(b:Ingredient) "
                       "WHERE {A} AND {B} AND a <> b AND r1.strength >= 0.75 AND r2.strength >= 0.75 " + _RET2),
    "flavor_balance": ("MATCH (a:Ingredient)-[r1:HAS_FLAVOR|HAS_AROMA]->(m:Flavor)-[r2:BALANCES]-(n:Flavor)"
                       "<-[r3:HAS_FLAVOR|HAS_AROMA]-(b:Ingredient) WHERE {A} AND {B} AND a <> b "
                       "AND r1.strength >= $fa AND r3.strength >= $fb " + _RET3),
    "flavor_harmony": ("MATCH (a:Ingredient)-[r1:HAS_FLAVOR|HAS_AROMA]->(m:Flavor)-[r2:COMPLEMENTS]-(n:Flavor)"
                       "<-[r3:HAS_FLAVOR|HAS_AROMA]-(b:Ingredient) WHERE {A} AND {B} AND a <> b "
                       "AND r1.strength >= $fa + 0.1 AND r3.strength >= $fb " + _RET3),
    "shared_compound": ("MATCH (a:Ingredient)-[r1:CONTAINS_COMPOUND]->(m:Compound)<-[r2:CONTAINS_COMPOUND]-(b:Ingredient) "
                        "WHERE {A} AND {B} AND a <> b " + _RET2),
    "compound_to_flavor": ("MATCH (a:Ingredient)-[r1:CONTAINS_COMPOUND]->(m:Compound)-[r2:RELATED_TO]->(n:Flavor)"
                           "<-[r3:HAS_FLAVOR|HAS_AROMA]-(b:Ingredient) WHERE {A} AND {B} AND a <> b "
                           "AND r3.strength >= $fb + 0.1 " + _RET3),
    "umami_synergy": ("MATCH (a:Ingredient)-[r1:CONTAINS_COMPOUND]->(m:Compound)-[r2:ENHANCES]-(n:Compound)"
                      "<-[r3:CONTAINS_COMPOUND]-(b:Ingredient) WHERE {A} AND {B} AND a <> b " + _RET3),
    "texture_contrast": ("MATCH (a:Ingredient)-[r1:HAS_TEXTURE]->(m:Texture)-[r2:CONTRASTS_WITH]-(n:Texture)"
                         "<-[r3:HAS_TEXTURE]-(b:Ingredient) WHERE {A} AND {B} AND a <> b AND r2.strength >= 0.8 " + _RET3),
}


def _rows_to_paths(kind: str, rows: list[dict]) -> list[Path]:
    out = []
    for r in rows:
        nodes = [_n(i, nm, lb) for i, nm, lb in zip(r["ids"], r["names"], r["labels"])]
        edges = []
        for k, (t, p, s) in enumerate(zip(r["types"], r["props"], r["starts"])):
            a, b = r["ids"][k], r["ids"][k + 1]
            src, dst = (a, b) if s == a else (b, a)
            edges.append(edge_out(src, t, dst, p))
        out.append(Path(kind=kind, nodes=nodes, edges=edges, score=_path_score(edges)))
    return out


@dataclass
class Discovery:
    paths_by_candidate: dict[str, list[Path]] = field(default_factory=lambda: defaultdict(list))
    support: dict[str, float] = field(default_factory=dict)          # noisy-or support per candidate
    anchors_reached: dict[str, set] = field(default_factory=lambda: defaultdict(set))
    pattern_counts: dict[str, int] = field(default_factory=dict)


class GraphRetriever:
    def __init__(self, gs: GraphService):
        self.gs = gs

    # -------------------------------------------------------------- discovery
    def discover(self, anchors: list[str], exclude: set[str] | None = None,
                 patterns: list[str] | None = None) -> Discovery:
        exclude = set(exclude or ()) | set(anchors)
        d = Discovery()
        for kind in (patterns or PATTERNS):
            q = PATTERNS[kind].replace("{A}", "a.id IN $anchors").replace("{B}", "NOT b.id IN $exclude")
            rows = self.gs.query(q, {"anchors": anchors, "exclude": sorted(exclude), "fa": 0.5, "fb": 0.6},
                                 tag=f"discover:{kind}")
            d.pattern_counts[kind] = len(rows)
            for p in _rows_to_paths(kind, rows):
                a, b = p.endpoints
                d.paths_by_candidate[b].append(p)
                d.anchors_reached[b].add(a)
        for c, paths in d.paths_by_candidate.items():
            # noisy-or per anchor, then sum across anchors (multi-anchor support compounds)
            per_anchor = defaultdict(float)
            for p in paths:
                a = p.endpoints[0]
                per_anchor[a] = 1 - (1 - per_anchor[a]) * (1 - min(0.95, p.score))
            d.support[c] = sum(per_anchor.values())
            paths.sort(key=lambda p: -p.score)
        return d

    # -------------------------------------------------------------- pair paths
    def connect_pairs(self, pairs: list[tuple[str, str]], per_pair: int = 3) -> dict[tuple[str, str], list[Path]]:
        """Best explanation paths between specific ingredient pairs (both directions)."""
        if not pairs:
            return {}
        flat = [[a, b] for a, b in pairs] + [[b, a] for a, b in pairs]
        res: dict[tuple[str, str], list[Path]] = defaultdict(list)
        for kind, tmpl in PATTERNS.items():
            q = ("UNWIND $pairs AS pr " +
                 tmpl.replace("{A}", "a.id = pr[0]").replace("{B}", "b.id = pr[1]"))
            rows = self.gs.query(q, {"pairs": flat, "fa": 0.3, "fb": 0.3}, tag=f"connect:{kind}")
            for p in _rows_to_paths(kind, rows):
                a, b = p.endpoints
                res[tuple(sorted((a, b)))].append(p)
        out = {}
        for key, paths in res.items():
            # de-duplicate symmetric paths, keep diverse kinds first
            seen, best = set(), []
            for p in sorted(paths, key=lambda p: -p.score * EXPLAIN_PREF.get(p.kind, 1.0)):
                sig = tuple(sorted(n["id"] for n in p.nodes))
                if sig in seen:
                    continue
                seen.add(sig)
                best.append(p)
            # lead with one mechanistic explanation (why it works) + one association (that it's used)
            mech = [p for p in best if p.kind in MECHANISTIC]
            assoc = [p for p in best if p.kind not in MECHANISTIC]
            lead = mech[:1] + assoc[:1]
            rest = sorted([p for p in best if p not in lead], key=lambda p: -p.score * EXPLAIN_PREF.get(p.kind, 1.0))
            out[key] = (lead + rest)[:per_pair]
        return out

    # -------------------------------------------------------------- context
    def context(self, ids: list[str]) -> dict:
        """Local subgraph for scoring: ingredient attributes and inter-ingredient edges."""
        ids = sorted(set(ids))
        attrs = self.gs.query(
            "MATCH (a:Ingredient)-[r]->(x:Entity) WHERE a.id IN $ids AND "
            "type(r) IN ['HAS_FLAVOR','HAS_AROMA','HAS_TEXTURE','COOKED_BY','TRANSFORMED_BY',"
            "'USED_IN_CUISINE','HAS_CULINARY_ROLE','CONTAINS_COMPOUND','HAS_DIETARY_PROPERTY'] "
            "RETURN a.id AS a, type(r) AS t, x.id AS x, properties(r) AS p", {"ids": ids}, tag="context:attributes")
        inter = self.gs.query(
            "MATCH (a:Ingredient)-[r]-(b:Ingredient) WHERE a.id IN $ids AND b.id IN $ids AND a.id < b.id "
            "RETURN a.id AS a, b.id AS b, type(r) AS t, properties(r) AS p, startNode(r).id AS s",
            {"ids": ids}, tag="context:inter_ingredient")
        nodes = self.gs.query("MATCH (n:Ingredient) WHERE n.id IN $ids RETURN properties(n) AS p", {"ids": ids},
                              tag="context:nodes")
        dishes = self.gs.query(
            "MATCH (i:Ingredient)-[:USED_IN_DISH]->(d:Dish) WHERE i.id IN $ids "
            "RETURN d.id AS d, d.name AS name, d.ingredients AS ings", {"ids": ids}, tag="context:reference_dishes")
        ctx = {"ingredients": {r["p"]["id"]: r["p"] for r in nodes},
               "attrs": defaultdict(lambda: defaultdict(dict)),
               "pairs": defaultdict(list),
               "dishes": {r["d"]: {"name": r["name"], "ingredients": r["ings"]} for r in dishes}}
        for r in attrs:
            ctx["attrs"][r["a"]][r["t"]][r["x"]] = r["p"]
        for r in inter:
            ctx["pairs"][(r["a"], r["b"])].append({"type": r["t"], **r["p"], "start": r["s"]})
        return ctx

    def ontology_tables(self) -> dict:
        """Small, global tables (flavor rules, texture contrasts, techniques, roles)."""
        if hasattr(self, "_tables"):
            return self._tables
        flav = self.gs.query("MATCH (f:Flavor)-[r:BALANCES|COMPLEMENTS|CONFLICTS_WITH]-(g:Flavor) "
                             "RETURN f.id AS f, g.id AS g, type(r) AS t, r.strength AS s", tag="ontology:flavor_rules")
        tex = self.gs.query("MATCH (a:Texture)-[r:CONTRASTS_WITH]-(b:Texture) RETURN a.id AS a, b.id AS b, r.strength AS s",
                            tag="ontology:texture_contrasts")
        tech = self.gs.query("MATCH (t:Technique) OPTIONAL MATCH (t)-[:REQUIRES]->(e:Equipment) "
                             "RETURN properties(t) AS p, collect(e.id) AS equipment", tag="ontology:techniques")
        prod = self.gs.query("MATCH (x)-[:PRODUCED_BY]->(t:Technique) RETURN t.id AS t, x.id AS x", tag="ontology:produced_by")
        roles = self.gs.query("MATCH (r:Role)-[:FILLS_COMPONENT]->(c:Component) RETURN r.id AS r, c.id AS c",
                              tag="ontology:roles")
        tcui = self.gs.query("MATCH (t:Technique)-[:USED_IN_CUISINE]->(c:Cuisine) RETURN t.id AS t, collect(c.id) AS c",
                             tag="ontology:technique_cuisines")
        crel = self.gs.query("MATCH (a:Cuisine)-[:RELATED_TO]-(b:Cuisine) RETURN a.id AS a, collect(b.id) AS b",
                             tag="ontology:cuisine_relations")
        names = self.gs.query("MATCH (n:Entity) WHERE NOT n:Dish RETURN n.id AS id, n.name AS name", tag="ontology:names")
        produced = defaultdict(list)
        for r in prod:
            produced[r["t"]].append(r["x"])
        self._tables = {
            "flavor_rules": {(r["f"], r["g"]): (r["t"], r["s"]) for r in flav},
            "texture_contrasts": {(r["a"], r["b"]): r["s"] for r in tex},
            # keyed by short id ("roasting"), which is how dishes reference techniques
            "techniques": {r["p"]["id"][4:]: {**r["p"], "equipment": r["equipment"], "produces": produced[r["p"]["id"]]}
                           for r in tech},
            "role_component": {r["r"]: r["c"] for r in roles},
            "technique_cuisines": {r["t"][4:]: r["c"] for r in tcui},
            "cuisine_related": {r["a"]: r["b"] for r in crel},
            "names": {r["id"]: r["name"] for r in names},
        }
        return self._tables

    # -------------------------------------------------------------- neighborhoods (explorer)
    # -------------------------------------------------------------- hybrid (vector + graph)
    SIMILAR = (
        "MATCH (a:Ingredient {id: $id}) "
        "CALL db.index.vector.queryNodes('ingredient_profile', $k, a.profile) YIELD node AS b, score "
        "WITH a, b, score WHERE b <> a "
        "AND all(d IN $diets WHERE d IN b.diets) AND none(x IN $allergens WHERE x IN b.allergens) "
        "AND (size($allergens) = 0 OR coalesce(b.allergens_verified, true)) "
        "AND (size($among) = 0 OR b.id IN $among) "
        "OPTIONAL MATCH (a)-[rep:REPLACES]-(b) "
        "WITH a, b, score, count(DISTINCT rep) > 0 AS swap, "
        "size([c IN coalesce(a.components, []) WHERE c IN coalesce(b.components, [])]) AS shared_comp, "
        "a.category = b.category AS same_cat "
        # a substitute has to do the same job in the dish: same kind of ingredient, a shared dish component
        # (protein, fat, acid...), or a documented swap. Vector similarity alone is not enough.
        "WHERE swap OR same_cat OR shared_comp > 0 "
        "OPTIONAL MATCH (a)-[:HAS_FLAVOR|HAS_AROMA|HAS_TEXTURE]->(f)<-[:HAS_FLAVOR|HAS_AROMA|HAS_TEXTURE]-(b) "
        "WITH b, score, swap, shared_comp, same_cat, collect(DISTINCT f.name) AS shared "
        "RETURN b.id AS id, b.name AS name, b.category AS category, coalesce(b.curated, true) AS curated, "
        "score AS similarity, swap AS documented_swap, shared[..5] AS shared_traits, "
        "score + CASE WHEN swap THEN 0.15 ELSE 0 END + 0.02 * size(shared) + 0.06 * shared_comp "
        "+ CASE WHEN same_cat THEN 0.05 ELSE 0 END AS rank "
        "ORDER BY rank DESC LIMIT $limit"
    )

    def similar(self, ingredient: str, limit: int = 8, diets: list[str] | None = None,
                allergens: list[str] | None = None, among: list[str] | None = None) -> list[dict]:
        """Hybrid retrieval: nearest ingredients by profile vector (Relate's vector index), then filtered
        by diet and allergens and re-ranked with graph evidence: a documented REPLACES edge and the
        flavors, aromas and textures the two share. Answers "what is like X, but vegan?"."""
        rows = self.gs.query(self.SIMILAR, {
            "id": ingredient, "k": 120 if among else 60, "limit": limit, "diets": diets or [],
            "allergens": allergens or [], "among": among or []}, tag="hybrid:similar")
        for r in rows:
            r["similarity"] = round(r["similarity"], 3)
            r["rank"] = round(r["rank"], 3)
        return rows

    def neighborhood(self, node_id: str, rel_types: list[str] | None = None, limit: int = 40) -> dict:
        # by default hide the bulky edges (recipe co-occurrence, diets, the ~50 dataset molecules per ingredient)
        hidden = "'CO_OCCURS_WITH','HAS_DIETARY_PROPERTY'" + ("" if node_id.startswith("mol:") else ",'CONTAINS_MOLECULE'")
        rel_filter = "AND type(r) IN $types" if rel_types else f"AND NOT type(r) IN [{hidden}]"
        rows = self.gs.query(
            f"MATCH (a:Entity {{id: $id}})-[r]-(b:Entity) WHERE true {rel_filter} "
            "RETURN properties(b) AS b, labels(b) AS lb, type(r) AS t, properties(r) AS p, startNode(r).id AS s "
            "ORDER BY coalesce(r.strength, 0.5) DESC LIMIT $limit",
            {"id": node_id, "types": rel_types or [], "limit": limit}, tag="explore:neighborhood")
        center = self.gs.get_nodes([node_id]).get(node_id)
        nodes = {node_id: center} if center else {}
        edges = []
        for r in rows:
            b = node_out(r["b"], r["lb"])
            nodes[b["id"]] = b
            src, dst = (node_id, b["id"]) if r["s"] == node_id else (b["id"], node_id)
            edges.append(edge_out(src, r["t"], dst, r["p"]))
        return {"center": node_id, "nodes": list(nodes.values()), "edges": edges}


def pair_familiarity(edges: list[dict]) -> tuple[float, dict]:
    """How *familiar* a pair is according to the graph: direct pairing and real recipe co-occurrence."""
    direct = max((e.get("strength", 0) for e in edges if e["type"] == "PAIRS_WITH"), default=0.0)
    co = next((e for e in edges if e["type"] == "CO_OCCURS_WITH"), None)
    co_fam = 0.0
    if co:
        # frequency x lift; 300+ co-occurrences with lift >= 1 is about as familiar as it gets
        co_fam = min(1.0, math.log1p(co.get("count", 0)) / math.log1p(300)) * min(1.0, 0.4 + 0.6 * co.get("lift", 0))
    return max(direct, co_fam), {"direct": direct, "cooccurrence": co and {"count": co.get("count"), "lift": co.get("lift")}}
