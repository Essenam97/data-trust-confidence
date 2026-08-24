"""
Scénarios expérimentaux reproductibles.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .evidence import POSITIVE, NEGATIVE, make_evidence, Evidence
from .graph import DRG


@dataclass
class Scenario:
    graph: DRG
    timeline: list[tuple[float, str, Evidence]]   # (t, dio, preuve)
    compromise_time: float
    description: str


# ---------------------------------------------------------------------------
# Scénario 1 — chaîne de lignage avec compromission d'origine
# ---------------------------------------------------------------------------

def lineage_compromise(seed: int = 0,
                       n_clean_roots: int = 6,
                       fanout: int = 3,
                       depth: int = 3) -> Scenario:
    """Écosystème de données avec un ERP compromis parmi plusieurs sources.

    Structure : plusieurs racines (systèmes sources), chacune se ramifiant en
    copies / transformations / agrégats. Une seule racine est compromise à
    t = T ; toute sa descendance est marquée `truly_affected` (vérité terrain).
    """
    rng = random.Random(seed)
    g = DRG()
    timeline: list[tuple[float, str, Evidence]] = []

    rels = ["copy", "derivation", "transformation", "aggregation", "reference"]

    # --- racines -----------------------------------------------------------
    roots = []
    for i in range(n_clean_roots + 1):
        compromised = (i == 0)
        dio = f"root_{i}"
        g.add_node(dio, base_rate=0.60, label="source system",
                   truly_affected=compromised)
        roots.append((dio, compromised))
        # preuves de création normales, identiques pour toutes les racines :
        # rien ne distingue a priori la racine compromise.
        timeline.append((1.0, dio, make_evidence("creation_attested", POSITIVE, 1.0)))
        timeline.append((2.0, dio, make_evidence("schema_validation", POSITIVE, 2.0)))
        timeline.append((3.0, dio, make_evidence("integrity_check_pass", POSITIVE, 3.0)))

    # --- descendance -------------------------------------------------------
    frontier = [(d, c) for d, c in roots]
    counter = 0
    t = 5.0
    for level in range(depth):
        new_frontier = []
        for parent, parent_comp in frontier:
            for _ in range(fanout):
                counter += 1
                dio = f"data_{level}_{counter}"
                g.add_node(dio, base_rate=0.45, label=f"level{level}",
                           truly_affected=parent_comp)
                rel = rng.choice(rels)
                g.add_edge(parent, dio, rel)

                # preuves locales ordinaires
                timeline.append((t, dio, make_evidence(
                    "transformation_traced", POSITIVE, t)))
                if rng.random() < 0.35:
                    timeline.append((t + 0.3, dio, make_evidence(
                        "schema_validation", POSITIVE, t + 0.3)))
                if rng.random() < 0.15:
                    timeline.append((t + 0.5, dio, make_evidence(
                        "transformation_opaque", NEGATIVE, t + 0.5)))
                t += 0.2
                new_frontier.append((dio, parent_comp))
        frontier = new_frontier

    # --- compromission révélée --------------------------------------------
    T = 50.0
    timeline.append((T, "root_0", make_evidence(
        "origin_compromise", NEGATIVE, T, source_ref="incident-001")))

    timeline.sort(key=lambda x: x[0])
    return Scenario(graph=g, timeline=timeline, compromise_time=T,
                    description="compromission d'une source parmi plusieurs")


# ---------------------------------------------------------------------------
# Scénario 2 — résistance à l'injection
# ---------------------------------------------------------------------------

def injection_resistance() -> Scenario:
    """Une donnée fabriquée depuis une source hautement fiable.

    `fabricated` est déclarée comme dérivée d'une source Co-Attestée et
    massivement validée, mais ne possède AUCUNE preuve propre.

    Question : le modèle lui accorde-t-il une confiance élevée du seul fait de
    son ascendance ? C'est exactement le vecteur d'attaque que la Décision 12
    de l'architecture cherche à fermer.
    """
    g = DRG()
    timeline: list[tuple[float, str, Evidence]] = []

    g.add_node("trusted_source", base_rate=0.80, label="source Co-Attestée")
    for k, (ty, pol, tt) in enumerate([
        ("co_attestation", POSITIVE, 1.0),
        ("creation_attested", POSITIVE, 1.5),
        ("human_validation", POSITIVE, 2.0),
        ("integrity_check_pass", POSITIVE, 2.5),
        ("schema_validation", POSITIVE, 3.0),
        ("integrity_check_pass", POSITIVE, 3.5),
        ("human_validation", POSITIVE, 4.0),
    ]):
        timeline.append((tt, "trusted_source", make_evidence(ty, pol, tt)))

    # La donnée fabriquée : aucune preuve locale, aucune validation.
    g.add_node("fabricated", base_rate=0.15, label="donnée fabriquée")
    g.add_edge("trusted_source", "fabricated", "derivation")

    # Témoin : même absence de preuve, mais sans parent fiable.
    g.add_node("orphan", base_rate=0.15, label="témoin sans ascendance")

    timeline.sort(key=lambda x: x[0])
    return Scenario(graph=g, timeline=timeline, compromise_time=float("inf"),
                    description="donnée fabriquée depuis une source fiable")


# ---------------------------------------------------------------------------
# Scénario 3 — compromission PARTIELLE
# ---------------------------------------------------------------------------

def partial_compromise(seed: int = 0, affected_fraction: float = 0.4) -> Scenario:
    """Seule une fraction des données issues de la source est réellement touchée.

    Scénario délibérément défavorable à toute forme de propagation : le graphe
    de lignage ne suffit plus à distinguer les données affectées des saines,
    puisque des voisines immédiates partagent la même ascendance sans être
    touchées. Mesure la robustesse aux faux positifs.
    """
    rng = random.Random(seed)
    g = DRG()
    timeline: list[tuple[float, str, Evidence]] = []
    rels = ["copy", "derivation", "transformation", "aggregation"]

    g.add_node("erp", base_rate=0.60, label="ERP partiellement compromis",
               truly_affected=True)
    for tt, ty in [(1.0, "creation_attested"), (2.0, "schema_validation")]:
        timeline.append((tt, "erp", make_evidence(ty, POSITIVE, tt)))

    t = 5.0
    for i in range(40):
        dio = f"rec_{i}"
        hit = rng.random() < affected_fraction
        g.add_node(dio, base_rate=0.45, truly_affected=hit)
        g.add_edge("erp", dio, rng.choice(rels))
        timeline.append((t, dio, make_evidence("transformation_traced", POSITIVE, t)))
        # Les données réellement touchées portent un signal local faible.
        if hit and rng.random() < 0.5:
            timeline.append((t + 0.1, dio, make_evidence(
                "integrity_check_fail", NEGATIVE, t + 0.1)))
        t += 0.2

    T = 50.0
    timeline.append((T, "erp", make_evidence(
        "origin_compromise", NEGATIVE, T, source_ref="incident-partial")))
    timeline.sort(key=lambda x: x[0])
    return Scenario(graph=g, timeline=timeline, compromise_time=T,
                    description="compromission partielle d'une source")


# ---------------------------------------------------------------------------
# Scénario 4 — compromission révélée TARDIVEMENT
# ---------------------------------------------------------------------------

def late_revelation(delay: float = 400.0) -> Scenario:
    """Une compromission ancienne, révélée très longtemps après les faits.

    Teste la décision de conception lam = 0 pour `origin_compromise` :
    une preuve de compromission ne doit PAS s'affaiblir avec le temps, sans
    quoi il suffirait d'attendre l'expiration de la mauvaise réputation.
    """
    g = DRG()
    timeline: list[tuple[float, str, Evidence]] = []

    g.add_node("src", base_rate=0.60, truly_affected=True)
    g.add_node("child", base_rate=0.45, truly_affected=True)
    g.add_edge("src", "child", "copy")

    for tt, ty in [(1.0, "creation_attested"), (2.0, "schema_validation"),
                   (3.0, "integrity_check_pass")]:
        timeline.append((tt, "src", make_evidence(ty, POSITIVE, tt)))
    timeline.append((5.0, "child", make_evidence("transformation_traced", POSITIVE, 5.0)))

    timeline.append((delay, "src", make_evidence(
        "origin_compromise", NEGATIVE, delay, source_ref="incident-late")))
    timeline.sort(key=lambda x: x[0])
    return Scenario(graph=g, timeline=timeline, compromise_time=delay,
                    description=f"compromission révélée à t={delay}")


# ---------------------------------------------------------------------------
# Scénario 5 — DIFFAMATION (slander)
# ---------------------------------------------------------------------------

def slander(n_victims: int = 30, n_pulses: int = 6,
            pulse_magnitude: float = 1.0) -> Scenario:
    """Un adversaire dégrade répétitivement une source dont d'autres dérivent.

    Modèle d'adversaire. L'attaquant contrôle une source `adversary` — par
    exemple un système faiblement attesté qu'il a compromis, ou simplement un
    compte légitime dont il peut déclencher des échecs de contrôle. Il ne
    contrôle AUCUNE des données victimes.

    Objectif de l'attaquant : faire chuter la confiance des données victimes
    sous le seuil de gouvernance, provoquant leur blocage — un déni de service
    sur la gouvernance.

    C'est la surface d'attaque créée par l'amplification de gamma_m : plus la
    propagation négative est forte, plus l'attaque est efficace. Elle n'existe
    ni dans Biba (pas d'amplification) ni dans EBSL (amplification interdite).
    """
    g = DRG()
    timeline: list[tuple[float, str, Evidence]] = []

    # Source contrôlée par l'adversaire.
    g.add_node("adversary", base_rate=0.50, label="source contrôlée",
               truly_affected=False)
    timeline.append((1.0, "adversary", make_evidence(
        "creation_attested", POSITIVE, 1.0)))

    # Victimes : données légitimes, bien attestées, dérivant de la source.
    # AUCUNE n'est réellement compromise.
    for i in range(n_victims):
        dio = f"victim_{i}"
        g.add_node(dio, base_rate=0.50, label="donnée légitime",
                   truly_affected=False)
        g.add_edge("adversary", dio, "derivation")
        for k, ty in enumerate(["creation_attested", "schema_validation",
                                "human_validation", "integrity_check_pass"]):
            timeline.append((2.0 + 0.1 * k, dio, make_evidence(ty, POSITIVE,
                                                               2.0 + 0.1 * k)))

    # Impulsions de dégradation déclenchées par l'adversaire.
    t = 10.0
    for p in range(n_pulses):
        timeline.append((t, "adversary", make_evidence(
            "integrity_check_fail", NEGATIVE, t,
            weight=3.0 * pulse_magnitude, source_ref=f"pulse-{p}")))
        # remédiation apparente : l'attaquant fait remonter la confiance
        # pour pouvoir la refaire chuter au coup suivant
        timeline.append((t + 1.0, "adversary", make_evidence(
            "integrity_check_pass", POSITIVE, t + 1.0,
            weight=3.0 * pulse_magnitude, source_ref=f"recover-{p}")))
        t += 5.0

    timeline.sort(key=lambda x: x[0])
    return Scenario(graph=g, timeline=timeline, compromise_time=10.0,
                    description=f"diffamation, {n_pulses} impulsions")


# ---------------------------------------------------------------------------
# Scénario 6 — BLANCHIMENT (laundering)
# ---------------------------------------------------------------------------

def laundering(n_pulses: int = 20, n_parents: int = 1) -> Scenario:
    """Un adversaire tente de légitimer une donnée fabriquée par répétition.

    Modèle d'adversaire. L'attaquant introduit une donnée `forged` sans aucune
    preuve propre, rattachée à une ou plusieurs sources légitimes qu'il ne
    contrôle pas mais dont il peut observer — et provoquer — les validations
    répétées (par exemple en déclenchant des contrôles d'intégrité planifiés).

    Objectif : accumuler assez de preuves `upstream_change` positives pour
    faire passer `forged` au-dessus du seuil de gouvernance, sans jamais la
    soumettre à une validation propre.

    C'est le pendant exact du scénario `slander`, côté positif. La
    Proposition 1 borne la confiance PAR ÉVÉNEMENT ; ce scénario teste la
    borne sur un HISTORIQUE adverse arbitrairement long.
    """
    g = DRG()
    timeline: list[tuple[float, str, Evidence]] = []

    for k in range(n_parents):
        src = f"legit_{k}"
        g.add_node(src, base_rate=0.60, label="source légitime")
        timeline.append((1.0 + k, src, make_evidence(
            "creation_attested", POSITIVE, 1.0 + k)))

    # Donnée fabriquée : aucune preuve propre, jamais validée.
    g.add_node("forged", base_rate=0.15, label="donnée fabriquée")
    for k in range(n_parents):
        g.add_edge(f"legit_{k}", "forged", "derivation")

    # Témoin : identique, mais sans ascendance.
    g.add_node("control", base_rate=0.15, label="témoin isolé")

    # L'adversaire provoque des validations répétées en amont.
    t = 10.0
    for p in range(n_pulses):
        for k in range(n_parents):
            timeline.append((t, f"legit_{k}", make_evidence(
                "integrity_check_pass", POSITIVE, t,
                source_ref=f"val-{k}-{p}")))
        t += 3.0

    timeline.sort(key=lambda x: x[0])
    return Scenario(graph=g, timeline=timeline, compromise_time=float("inf"),
                    description=f"blanchiment, {n_pulses} validations amont")
