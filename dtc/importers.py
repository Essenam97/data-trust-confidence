"""
Import de lignage réel vers le Data Relationship Graph.

Deux formats de production sont lus :

  * `manifest.json` de dbt (artefact produit par `dbt parse` / `dbt run`) ;
  * flux d'événements OpenLineage (spécification RunEvent).

Le point de ce module est de supprimer l'intermédiaire humain entre le lignage
tel qu'il existe dans une plateforme de données et le graphe sur lequel le DTC
calcule. Aucune arête n'est saisie à la main, aucun type de relation n'est
choisi par jugement : le type est dérivé du SQL que la plateforme a elle-même
enregistré.

TYPAGE DES RELATIONS
--------------------
Les cinq types du barème (copy, derivation, transformation, aggregation,
reference) ne figurent dans aucun des deux formats. Ils sont inférés par
`classify_sql`, selon des règles ordonnées et vérifiables :

  1. agrégation détectée (GROUP BY, ou fonction d'agrégation en projection)
     -> aggregation
  2. projection `SELECT *` sur un parent unique, sans jointure ni filtre
     -> copy
  3. jointure explicite, ou plus d'un parent
     -> derivation
  4. parent unique avec projection ou filtrage
     -> transformation
  5. SQL absent : repli sur l'arité seule (1 parent -> transformation,
     plusieurs -> derivation)

Ces règles sont une heuristique, pas une analyse sémantique du SQL. Leur effet
sur les résultats est mesuré : `import_lineage.py` rejoue les scénarios avec
le typage inféré, puis avec un typage uniforme `derivation`, et publie l'écart.

PREUVES LOCALES
---------------
Les preuves ne sont pas tirées au hasard non plus. Dans un projet dbt, les
nœuds `test` attachés à un modèle sont des contrôles qui ont réellement été
écrits par l'équipe : ils fournissent la densité de preuve locale, modèle par
modèle. Un modèle couvert par six tests reçoit six preuves positives, un
modèle sans test n'en reçoit aucune.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .evidence import Evidence, POSITIVE, make_evidence
from .graph import DRG

# ---------------------------------------------------------------------------
# Typage des relations à partir du SQL
# ---------------------------------------------------------------------------

_AGG_FN = re.compile(
    r"\b(sum|count|avg|min|max|array_agg|string_agg|listagg|"
    r"stddev|variance|median|percentile_cont|percentile_disc)\s*\(",
    re.IGNORECASE,
)
_GROUP_BY = re.compile(r"\bgroup\s+by\b", re.IGNORECASE)
_JOIN = re.compile(r"\bjoin\b", re.IGNORECASE)
_WHERE = re.compile(r"\bwhere\b", re.IGNORECASE)
_SELECT_STAR = re.compile(r"\bselect\s+\*", re.IGNORECASE)
_SELECT = re.compile(r"\bselect\b", re.IGNORECASE)
# commentaires SQL et blocs Jinja : retirés avant analyse pour éviter qu'un
# mot-clé cité dans un commentaire ne change le type de la relation.
_SQL_COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_JINJA = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.DOTALL)


def strip_sql(sql: str) -> str:
    """Retire commentaires et expressions Jinja."""
    return _JINJA.sub(" ", _SQL_COMMENT.sub(" ", sql or ""))


def classify_sql(sql: str | None, n_parents: int) -> str:
    """Rend le type de relation DTC d'une transformation.

    `n_parents` est le nombre de dépendances amont déclarées par la plateforme,
    qui est une information plus fiable que le comptage des tables citées dans
    le texte du SQL.
    """
    if n_parents <= 0:
        raise ValueError("classify_sql appelé sans parent")

    if not sql or not sql.strip():
        return "transformation" if n_parents == 1 else "derivation"

    body = strip_sql(sql)

    if _GROUP_BY.search(body) or _AGG_FN.search(body):
        return "aggregation"

    # `copy` exige que la requête ENTIÈRE soit une projection totale : un seul
    # SELECT, en `select *`, sans jointure ni filtre. Un `select *` placé dans
    # une CTE suivie d'un renommage de colonnes n'est pas une copie — c'est le
    # motif dominant des modèles de préparation (staging) dans dbt, et il est
    # classé `transformation` par la règle suivante.
    if n_parents == 1 and len(_SELECT.findall(body)) == 1 \
            and _SELECT_STAR.search(body) \
            and not _JOIN.search(body) and not _WHERE.search(body):
        return "copy"

    if n_parents > 1 or _JOIN.search(body):
        return "derivation"

    return "transformation"


# ---------------------------------------------------------------------------
# Résultat d'import
# ---------------------------------------------------------------------------

@dataclass
class ImportedLineage:
    """Graphe importé, accompagné de ses preuves locales et de sa provenance."""

    graph: DRG
    timeline: list[tuple[float, str, Evidence]] = field(default_factory=list)
    source: str = ""
    roots: list[str] = field(default_factory=list)
    # correspondance identifiant de plateforme -> identifiant DIO
    mapping: dict[str, str] = field(default_factory=dict)

    def stats(self) -> dict:
        """Mesures descriptives de la topologie importée."""
        g = self.graph
        n = len(g.nodes)
        indeg = {d: len(g.predecessors(d)) for d in g.nodes}
        outdeg = {d: len(g.successors(d)) for d in g.nodes}
        rel_mix: dict[str, int] = {}
        for e in g.edges:
            rel_mix[e.rel] = rel_mix.get(e.rel, 0) + 1

        # profondeur : plus long chemin depuis une racine, par tri topologique
        depth = {d: 0 for d in g.nodes}
        for d in _topo_order(g):
            for e in g.predecessors(d):
                depth[d] = max(depth[d], depth[e.src] + 1)

        ev_count: dict[str, int] = {}
        for _, dio, _ev in self.timeline:
            ev_count[dio] = ev_count.get(dio, 0) + 1

        return {
            "source": self.source,
            "n_nodes": n,
            "n_edges": len(g.edges),
            "n_roots": sum(1 for d in g.nodes if indeg[d] == 0),
            "n_leaves": sum(1 for d in g.nodes if outdeg[d] == 0),
            "max_indegree": max(indeg.values()) if n else 0,
            "max_outdegree": max(outdeg.values()) if n else 0,
            "mean_indegree": (sum(indeg.values()) / n) if n else 0.0,
            "max_depth": max(depth.values()) if n else 0,
            "mean_depth": (sum(depth.values()) / n) if n else 0.0,
            "relation_mix": rel_mix,
            "n_evidence": len(self.timeline),
            "mean_evidence_per_node": (len(self.timeline) / n) if n else 0.0,
            "nodes_without_evidence": sum(1 for d in g.nodes if d not in ev_count),
        }


def _topo_order(g: DRG) -> list[str]:
    """Tri topologique (Kahn). Les cycles éventuels sont rejetés en fin de liste."""
    indeg = {d: len(g.predecessors(d)) for d in g.nodes}
    queue = [d for d, k in indeg.items() if k == 0]
    order: list[str] = []
    while queue:
        d = queue.pop()
        order.append(d)
        for e in g.successors(d):
            indeg[e.dst] -= 1
            if indeg[e.dst] == 0:
                queue.append(e.dst)
    if len(order) < len(g.nodes):
        order.extend(d for d in g.nodes if d not in set(order))
    return order


# ---------------------------------------------------------------------------
# dbt : manifest.json
# ---------------------------------------------------------------------------

# Types de nœuds dbt qui matérialisent une donnée. Les nœuds `test` ne sont
# PAS des données : ils sont lus plus bas comme preuves sur le modèle testé.
_DBT_DATA_TYPES = {"model", "seed", "snapshot", "source"}

# Correspondance test dbt -> type de preuve DTC.
_DBT_TEST_EVIDENCE = {
    "not_null": "schema_validation",
    "unique": "schema_validation",
    "accepted_values": "schema_validation",
    "relationships": "integrity_check_pass",
    "unique_combination_of_columns": "schema_validation",
    "expect_column_values_to_not_be_null": "schema_validation",
}
_DBT_TEST_DEFAULT = "integrity_check_pass"


def from_dbt_manifest(path: str | Path,
                      base_rate_source: float = 0.60,
                      base_rate_model: float = 0.45) -> ImportedLineage:
    """Construit un DRG depuis un `manifest.json` de dbt.

    `base_rate_source` s'applique aux `source` et `seed` (les points d'entrée
    de la plateforme), `base_rate_model` aux modèles et snapshots. Ce sont les
    mêmes valeurs que dans les scénarios synthétiques, de sorte que les
    résultats restent comparables.
    """
    path = Path(path)
    manifest = json.loads(path.read_text())

    nodes = manifest.get("nodes", {}) or {}
    sources = manifest.get("sources", {}) or {}
    exposures = manifest.get("exposures", {}) or {}
    parent_map = manifest.get("parent_map", {}) or {}

    assets: dict[str, dict] = {}
    for uid, node in list(sources.items()) + list(nodes.items()):
        rtype = node.get("resource_type")
        if rtype in _DBT_DATA_TYPES:
            assets[uid] = node

    g = DRG()
    mapping: dict[str, str] = {}
    for uid, node in assets.items():
        dio = node.get("name") or uid
        # un même nom peut apparaître comme source et comme modèle
        if dio in g.nodes:
            dio = uid
        rtype = node.get("resource_type")
        is_entry = rtype in ("source", "seed")
        g.add_node(dio,
                   base_rate=base_rate_source if is_entry else base_rate_model,
                   label=rtype or "")
        mapping[uid] = dio

    # --- arêtes ------------------------------------------------------------
    for uid, node in assets.items():
        dst = mapping[uid]
        parents = [p for p in parent_map.get(uid, []) if p in mapping]
        if not parents:
            continue
        sql = node.get("raw_code") or node.get("compiled_code") or ""
        rel = classify_sql(sql, len(parents))
        for p in parents:
            g.add_edge(mapping[p], dst, rel)

    # --- consommateurs déclarés (tableaux de bord, rapports) ---------------
    # Une exposure consomme une donnée sans la transformer : `reference`.
    for uid, exp in exposures.items():
        dio = f"exposure::{exp.get('name', uid)}"
        if dio in g.nodes:
            continue
        g.add_node(dio, base_rate=base_rate_model, label="exposure")
        mapping[uid] = dio
        for p in parent_map.get(uid, []):
            if p in mapping and mapping[p] != dio:
                g.add_edge(mapping[p], dio, "reference")

    # --- preuves locales issues des tests réellement écrits ---------------
    timeline: list[tuple[float, str, Evidence]] = []
    t = 1.0
    for uid, node in assets.items():
        dio = mapping[uid]
        if node.get("resource_type") in ("source", "seed"):
            timeline.append((t, dio, make_evidence("creation_attested", POSITIVE, t)))
            t += 0.1

    for uid, node in nodes.items():
        if node.get("resource_type") != "test":
            continue
        tested = [p for p in parent_map.get(uid, []) if p in mapping]
        if not tested:
            continue
        test_name = (node.get("test_metadata") or {}).get("name") \
            or node.get("name", "")
        etype = _DBT_TEST_EVIDENCE.get(test_name, _DBT_TEST_DEFAULT)
        for p in tested:
            timeline.append((t, mapping[p], make_evidence(etype, POSITIVE, t)))
            t += 0.1

    # Une transformation tracée par la plateforme est en soi une preuve :
    # le manifest atteste que le code de production du modèle est enregistré.
    for uid, node in assets.items():
        if node.get("resource_type") in ("model", "snapshot"):
            dio = mapping[uid]
            timeline.append((t, dio, make_evidence("transformation_traced",
                                                   POSITIVE, t)))
            t += 0.1

    timeline.sort(key=lambda x: x[0])
    roots = [d for d in g.nodes if not g.predecessors(d)]
    project = (manifest.get("metadata") or {}).get("project_name", path.name)
    return ImportedLineage(graph=g, timeline=timeline,
                           source=f"dbt:{project}", roots=roots,
                           mapping=mapping)


# ---------------------------------------------------------------------------
# OpenLineage : flux d'événements
# ---------------------------------------------------------------------------

def _ol_dataset_id(ds: dict) -> str:
    ns = (ds.get("namespace") or "").rstrip("/")
    name = ds.get("name") or ""
    short = ns.split("/")[-1].split(":")[-1] if ns else ""
    return f"{short}.{name}" if short else name


def from_openlineage(path: str | Path,
                     base_rate_source: float = 0.60,
                     base_rate_derived: float = 0.45) -> ImportedLineage:
    """Construit un DRG depuis des événements OpenLineage.

    Accepte un tableau JSON d'événements, ou un fichier JSON Lines (un
    événement par ligne), les deux formes étant produites en pratique.

    Un dataset qui n'est la sortie d'aucun exécutable est un point d'entrée et
    reçoit `base_rate_source`.
    """
    path = Path(path)
    text = path.read_text()
    try:
        events = json.loads(text)
        if isinstance(events, dict):
            events = [events]
    except json.JSONDecodeError:
        events = [json.loads(line) for line in text.splitlines() if line.strip()]

    produced: set[str] = set()
    seen: set[str] = set()
    pairs: list[tuple[str, str, str]] = []   # (src, dst, rel)

    for ev in events:
        ins = [_ol_dataset_id(d) for d in (ev.get("inputs") or [])]
        outs = [_ol_dataset_id(d) for d in (ev.get("outputs") or [])]
        seen.update(ins)
        seen.update(outs)
        produced.update(outs)
        if not ins or not outs:
            continue
        job = ev.get("job") or {}
        facets = job.get("facets") or {}
        sql = (facets.get("sql") or {}).get("query")
        rel = classify_sql(sql, len(ins))
        for src in ins:
            for dst in outs:
                if src != dst:
                    pairs.append((src, dst, rel))

    g = DRG()
    for d in sorted(seen):
        if not d:
            continue
        is_entry = d not in produced
        g.add_node(d,
                   base_rate=base_rate_source if is_entry else base_rate_derived,
                   label="input" if is_entry else "output")

    # Un même couple (src, dst) peut apparaître dans plusieurs exécutions du
    # même job. Une seule arête est conservée, avec le type le plus spécifique
    # rencontré, pour que la topologie ne dépende pas du nombre d'exécutions.
    specificity = {"reference": 0, "transformation": 1, "copy": 2,
                   "derivation": 3, "aggregation": 4}
    best: dict[tuple[str, str], str] = {}
    for src, dst, rel in pairs:
        key = (src, dst)
        if key not in best or specificity[rel] > specificity[best[key]]:
            best[key] = rel
    for (src, dst), rel in best.items():
        if src in g.nodes and dst in g.nodes:
            g.add_edge(src, dst, rel)

    # --- preuves locales ---------------------------------------------------
    timeline: list[tuple[float, str, Evidence]] = []
    t = 1.0
    for d in g.nodes:
        if d not in produced:
            timeline.append((t, d, make_evidence("creation_attested", POSITIVE, t)))
            t += 0.1

    for ev in events:
        for ds in (ev.get("outputs") or []) + (ev.get("inputs") or []):
            dio = _ol_dataset_id(ds)
            if dio not in g.nodes:
                continue
            facets = ds.get("facets") or ds.get("inputFacets") \
                or ds.get("outputFacets") or {}
            if "schema" in facets:
                timeline.append((t, dio, make_evidence("schema_validation",
                                                       POSITIVE, t)))
                t += 0.1
            if "dataQualityAssertions" in facets:
                timeline.append((t, dio, make_evidence("integrity_check_pass",
                                                       POSITIVE, t)))
                t += 0.1

    for dio in g.nodes:
        if dio in produced:
            timeline.append((t, dio, make_evidence("transformation_traced",
                                                   POSITIVE, t)))
            t += 0.1

    timeline.sort(key=lambda x: x[0])
    roots = [d for d in g.nodes if not g.predecessors(d)]
    return ImportedLineage(graph=g, timeline=timeline,
                           source=f"openlineage:{path.name}", roots=roots,
                           mapping={d: d for d in g.nodes})


# ---------------------------------------------------------------------------
# Marquage de la vérité terrain sur un graphe importé
# ---------------------------------------------------------------------------

def mark_descendants(lin: ImportedLineage, origin: str) -> set[str]:
    """Marque `origin` et toute sa descendance comme `truly_affected`.

    Cette information n'est lue que par l'évaluation, jamais par les moteurs.
    Rend l'ensemble des DIO marqués.
    """
    g = lin.graph
    if origin not in g.nodes:
        raise KeyError(origin)
    affected = {origin}
    stack = [origin]
    while stack:
        d = stack.pop()
        for e in g.successors(d):
            if e.dst not in affected:
                affected.add(e.dst)
                stack.append(e.dst)
    for d in g.nodes:
        g.nodes[d].truly_affected = d in affected
    return affected


def export_bundle(lin: ImportedLineage, provenance: dict | None = None) -> dict:
    """Sérialise un lignage importé sous forme de graphe nu.

    Le bundle ne contient que des noms, des arêtes typées et des preuves : ni
    SQL, ni code, ni description de colonnes. Il sert à publier un lignage dont
    l'artefact d'origine n'est pas redistribuable, tout en gardant les
    résultats reproductibles.
    """
    return {
        "format": "dtc-lineage-bundle/1",
        "source": lin.source,
        "provenance": provenance or {},
        "nodes": [{"dio": d, "base_rate": n.base_rate, "label": n.label}
                  for d, n in lin.graph.nodes.items()],
        "edges": [{"src": e.src, "dst": e.dst, "rel": e.rel}
                  for e in lin.graph.edges],
        "evidence": [{"t": round(t, 3), "dio": dio, "etype": ev.etype,
                      "polarity": ev.polarity, "weight": ev.weight}
                     for t, dio, ev in lin.timeline],
    }


def from_bundle(path: str | Path) -> ImportedLineage:
    """Relit un graphe nu produit par `export_bundle`."""
    data = json.loads(Path(path).read_text())
    if data.get("format") != "dtc-lineage-bundle/1":
        raise ValueError("format de bundle inattendu")

    g = DRG()
    for n in data["nodes"]:
        g.add_node(n["dio"], base_rate=n["base_rate"], label=n.get("label", ""))
    for e in data["edges"]:
        g.add_edge(e["src"], e["dst"], e["rel"])

    timeline = [(e["t"], e["dio"],
                 make_evidence(e["etype"], e["polarity"], e["t"],
                               weight=e["weight"]))
                for e in data["evidence"]]
    timeline.sort(key=lambda x: x[0])
    roots = [d for d in g.nodes if not g.predecessors(d)]
    return ImportedLineage(graph=g, timeline=timeline,
                           source=data.get("source", str(path)), roots=roots,
                           mapping={d: d for d in g.nodes})


def retype_uniform(lin: ImportedLineage, rel: str = "derivation") -> ImportedLineage:
    """Rend une copie du lignage où toutes les arêtes portent le même type.

    Sert de témoin : mesure la part des résultats imputable au typage inféré
    depuis le SQL plutôt qu'à la seule topologie.
    """
    g = DRG()
    for d, node in lin.graph.nodes.items():
        g.add_node(d, base_rate=node.base_rate, label=node.label,
                   truly_affected=node.truly_affected)
    for e in lin.graph.edges:
        g.add_edge(e.src, e.dst, rel)
    return ImportedLineage(graph=g, timeline=list(lin.timeline),
                           source=lin.source + f"|uniform:{rel}",
                           roots=list(lin.roots), mapping=dict(lin.mapping))
