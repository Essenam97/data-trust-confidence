"""
Mesure de l'EigenTrust FIDÈLE, et comparaison avec la baseline du dépôt.

La docstring de `baselines.EigenTrustLike` et le tableau de résultats citaient
une AUC de 0.507 pour l'EigenTrust fidèle, sans qu'aucun script ne la produise.
Ce script la produit, ou la corrige.

Trois modèles sont comparés sur les mêmes graphes :

  eigentrust fidèle          Kamvar et al. 2003, sans pairs pré-approuvés
  eigentrust + pré-approuvés les entrées du lignage servent de pairs de
                             confiance initiaux (a = 0.30)
  transitif (dépôt)          la baseline renforcée utilisée dans l'article

  python3 eigentrust_check.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc.baselines import EigenTrustLike, StaticTrust
from dtc.eigentrust import EigenTrustFaithful
from dtc.engine import DTCEngine
from dtc.scenarios import injection_resistance, lineage_compromise
from validate import (EVAL_SEEDS, auc, set_gamma_scale, varied_scenario,
                      T_EVAL)


def roots_of(graph):
    return tuple(d for d in graph.nodes if not graph.predecessors(d))


def models(graph):
    return {
        "static": StaticTrust(graph=graph),
        "eigentrust fidèle": EigenTrustFaithful(graph=graph),
        "eigentrust + pré-app.": EigenTrustFaithful(
            graph=graph, a=0.30, pretrusted=roots_of(graph)),
        "transitif (dépôt)": EigenTrustLike(graph=graph),
        "dtc": DTCEngine(graph=graph),
    }


def auc_on(scn) -> dict[str, float]:
    out = {}
    for name, m in models(scn.graph).items():
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        out[name] = auc(pairs)
    return out


def uplift_on() -> dict[str, float]:
    scn = injection_resistance()
    out = {}
    for name, m in models(scn.graph).items():
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        out[name] = (m.projected("fabricated", 10.0)
                     - m.projected("orphan", 10.0))
    return out


def main() -> None:
    set_gamma_scale(48)

    print("=" * 76)
    print("EIGENTRUST FIDÈLE — SCÉNARIO DE RÉFÉRENCE (seed 42)")
    print("=" * 76)
    print("\nMême graphe que celui cité dans la docstring de baselines.py.\n")
    a42 = auc_on(lineage_compromise(seed=42))
    up = uplift_on()
    print(f"{'modèle':<24}{'AUC':>9}{'uplift':>10}")
    print("-" * 43)
    for name in a42:
        print(f"{name:<24}{a42[name]:>9.3f}{up[name]:>10.3f}")

    print("\n" + "=" * 76)
    print(f"SUR LES {len(EVAL_SEEDS)} GRAPHES D'ÉVALUATION")
    print("=" * 76 + "\n")
    agg: dict[str, list[float]] = {}
    for s in EVAL_SEEDS:
        for name, v in auc_on(varied_scenario(s)).items():
            agg.setdefault(name, []).append(v)
    print(f"{'modèle':<24}{'AUC moy.':>10}{'écart-type':>12}{'min':>8}{'max':>8}")
    print("-" * 62)
    for name, v in agg.items():
        print(f"{name:<24}{st.mean(v):>10.3f}{st.pstdev(v):>12.3f}"
              f"{min(v):>8.3f}{max(v):>8.3f}")

    print("\n" + "=" * 76)
    print("LECTURE")
    print("=" * 76)
    print("\nL'EigenTrust fidèle ne peut pas propager la défiance : la")
    print("normalisation `max(s,0)` écrase toute information négative. Sa")
    print("confiance est une centralité de vecteur propre sur le graphe de")
    print("lignage, qui mesure la position d'une donnée, pas son état. Une")
    print("source compromise garde donc son rang.")
    print("\nIl ne s'agit pas d'un défaut de l'algorithme : EigenTrust a été")
    print("conçu pour un réseau de pairs où la défiance se manifeste par")
    print("l'absence de notes positives, pas pour un graphe de lignage où elle")
    print("doit circuler. La baseline du dépôt lève cette limitation, ce qui en")
    print("fait un modèle transitif RENFORCÉ — et donc une comparaison plus")
    print("difficile pour le DTC, pas plus facile.")
    print("\nC'est la raison de ne pas appeler cette baseline EigenTrust dans")
    print("une publication, et de citer les deux chiffres séparément.")


if __name__ == "__main__":
    main()
