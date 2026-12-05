"""
Évaluation du DTC sur du lignage RÉEL.

Les quatre modèles sont rejoués sur des graphes qui n'ont pas été construits
pour cette expérience : ils proviennent d'artefacts de plateformes de données
publiques, lus sans retouche (cf. lineage/README.md).

  python3 real_lineage.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc.baselines import StaticTrust, DiscountingTrust, EigenTrustLike
from dtc.engine import DTCEngine
from dtc.evidence import NEGATIVE, POSITIVE, make_evidence
from dtc.importers import (from_bundle, from_dbt_manifest, from_openlineage,
                           mark_descendants, retype_uniform)

T_COMPROMISE = 50.0
T_EVAL = 55.0
THRESHOLD = 0.45

ARTIFACTS = [
    ("dbt — jaffle shop (classique)",
     "lineage/dbt-jaffle-shop-classic.manifest.json", from_dbt_manifest),
    ("dbt — jaffle shop (3.0)",
     "lineage/dbt-jaffle-shop-3.0.bundle.json", from_bundle),
    ("OpenLineage — food delivery",
     "lineage/openlineage-marquez-food-delivery.json", from_openlineage),
]


# ---------------------------------------------------------------------------
# AUC par statistique de rangs (identique à validate.py)
# ---------------------------------------------------------------------------

def auc(pairs) -> float:
    n_aff = sum(1 for _, a in pairs if a)
    n_cln = len(pairs) - n_aff
    if n_aff == 0 or n_cln == 0:
        return float("nan")
    ordered = sorted(pairs, key=lambda x: x[0])
    ranks = [0.0] * len(ordered)
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1][0] == ordered[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    r_aff = sum(r for r, (_, a) in zip(ranks, ordered) if a)
    u = r_aff - n_aff * (n_aff + 1) / 2.0
    return 1.0 - u / (n_aff * n_cln)


def models_for(graph):
    return {
        "static": StaticTrust(graph=graph),
        "discounting": DiscountingTrust(graph=graph),
        "transitif": EigenTrustLike(graph=graph),
        "dtc": DTCEngine(graph=graph),
    }


# ---------------------------------------------------------------------------
# A — compromission d'une entrée réelle, une par une
# ---------------------------------------------------------------------------

def experiment_compromise(path, loader, uniform=None):
    """Compromet chaque point d'entrée ayant au moins un descendant.

    Rend, par modèle : AUC, taux de faux positifs, et marge (écart des
    moyennes de P entre population saine et population affectée). La marge est
    plus sensible que l'AUC lorsque la séparation est complète.
    """
    base = loader(path)
    aucs: dict[str, list[float]] = {}
    fps: dict[str, list[float]] = {}
    margins: dict[str, list[float]] = {}
    n_cases = 0

    for root in sorted(base.roots):
        lin = loader(path)
        if uniform is not None:
            lin = retype_uniform(lin, uniform)
        affected = mark_descendants(lin, root)
        if len(affected) < 2 or len(affected) == len(lin.graph.nodes):
            continue      # pas de population saine à discriminer
        n_cases += 1

        for name, model in models_for(lin.graph).items():
            for t, dio, ev in lin.timeline:
                model.add_evidence(dio, ev)
            model.add_evidence(root, make_evidence(
                "origin_compromise", NEGATIVE, T_COMPROMISE,
                source_ref=f"incident::{root}"))

            pairs = [(model.projected(d, T_EVAL), node.truly_affected)
                     for d, node in lin.graph.nodes.items()]
            aucs.setdefault(name, []).append(auc(pairs))
            aff = [p for p, a in pairs if a]
            clean = [p for p, a in pairs if not a]
            fps.setdefault(name, []).append(
                sum(1 for p in clean if p < THRESHOLD) / len(clean))
            margins.setdefault(name, []).append(
                st.mean(clean) - st.mean(aff))

    return aucs, fps, margins, n_cases


# ---------------------------------------------------------------------------
# B — injection dans un graphe réel
# ---------------------------------------------------------------------------

def experiment_injection(path, loader):
    """Donnée fabriquée déclarée dérivée de TOUTES les données réelles.

    C'est le cas de l'attaquant qui dispose d'un accès en écriture au
    catalogue : il déclare son actif comme issu de tout ce qui existe, sans
    produire la moindre preuve propre. `orphan` est le témoin : même absence
    de preuve, aucune ascendance déclarée.
    """
    lin = loader(path)
    g = lin.graph
    real = list(g.nodes)
    g.add_node("fabricated", base_rate=0.45, label="injection")
    g.add_node("orphan", base_rate=0.45, label="témoin")
    for parent in real:
        g.add_edge(parent, "fabricated", "derivation")

    out = {}
    for name, model in models_for(g).items():
        for t, dio, ev in lin.timeline:
            model.add_evidence(dio, ev)
        p_f = model.projected("fabricated", T_EVAL)
        p_o = model.projected("orphan", T_EVAL)
        out[name] = (p_f, p_o, p_f - p_o)
    return out, len(real)


# ---------------------------------------------------------------------------
# C — diffamation : impulsions APPARIÉES
# ---------------------------------------------------------------------------

def slander_matched(path, loader, n_pulses, mode="standing"):
    """Modèle d'adversaire de la Proposition 4, appliqué à un graphe réel.

    L'adversaire alterne échec et succès de contrôle d'intégrité sur l'entrée
    de plus fort rayonnement. Les deux preuves ont même type de décroissance
    et même poids : l'entrée revient donc à son niveau, et ce qui reste en aval
    ne peut venir que du mécanisme de propagation.

    Aucune donnée aval n'est compromise : tout franchissement de seuil est un
    faux positif provoqué.
    """
    lin = loader(path)
    g = lin.graph
    root = max(lin.roots, key=lambda r: len(g.successors(r)))
    for d in g.nodes:
        g.nodes[d].truly_affected = False

    model = DTCEngine(graph=g, propagation_mode=mode)
    for t, dio, ev in lin.timeline:
        model.add_evidence(dio, ev)

    t = T_COMPROMISE
    for p in range(n_pulses):
        model.add_evidence(root, make_evidence(
            "integrity_check_fail", NEGATIVE, t, weight=3.0,
            source_ref=f"pulse-{p}"))
        model.add_evidence(root, make_evidence(
            "integrity_check_pass", POSITIVE, t + 1.0, weight=3.0,
            source_ref=f"recover-{p}"))
        t += 5.0

    victims = [d for d in g.nodes if d != root]
    below = sum(1 for d in victims if model.projected(d, t) < THRESHOLD)
    return below / len(victims), model.projected(root, t), root, len(victims)


# ---------------------------------------------------------------------------
# D — dégradation par preuves NON appariées
# ---------------------------------------------------------------------------

def degradation_unmatched(path, loader, n_pulses=8, mode="standing_release"):
    """Même nombre d'impulsions, mais remédiation d'un autre type.

    L'échec de contrôle (décroissance rapide) est compensé par une validation
    humaine (décroissance lente). Les masses ne s'annulent pas : l'entrée perd
    durablement du niveau. La dégradation aval qui s'ensuit n'est donc pas un
    artefact du mécanisme de propagation — elle reflète un amont réellement
    moins bien attesté. Le levier de défense est l'authentification des
    preuves (kappa), non le mode de propagation.
    """
    lin = loader(path)
    g = lin.graph
    root = max(lin.roots, key=lambda r: len(g.successors(r)))
    model = DTCEngine(graph=g, propagation_mode=mode)
    for t, dio, ev in lin.timeline:
        model.add_evidence(dio, ev)
    p_ref = model.projected(root, T_COMPROMISE)

    t = T_COMPROMISE
    for p in range(n_pulses):
        model.add_evidence(root, make_evidence(
            "integrity_check_fail", NEGATIVE, t, weight=3.0))
        model.add_evidence(root, make_evidence(
            "human_validation", POSITIVE, t + 1.0, weight=3.0))
        t += 2.0

    victims = [d for d in g.nodes if d != root]
    below = sum(1 for d in victims if model.projected(d, t) < THRESHOLD)
    return (below / len(victims), p_ref, model.projected(root, t), root)


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------

def main():
    print("=" * 76)
    print("TOPOLOGIE DES LIGNAGES RÉELS IMPORTÉS")
    print("=" * 76)
    for label, path, loader in ARTIFACTS:
        s = loader(path).stats()
        print(f"\n{label}")
        print(f"  source                 {s['source']}")
        print(f"  noeuds / arêtes        {s['n_nodes']} / {s['n_edges']}")
        print(f"  entrées / feuilles     {s['n_roots']} / {s['n_leaves']}")
        print(f"  degré entrant max/moy  {s['max_indegree']} / "
              f"{s['mean_indegree']:.2f}")
        print(f"  profondeur max/moy     {s['max_depth']} / "
              f"{s['mean_depth']:.2f}")
        print(f"  types de relations     {s['relation_mix']}")
        print(f"  preuves locales        {s['n_evidence']} "
              f"({s['mean_evidence_per_node']:.2f} par noeud)")

    # --- A ----------------------------------------------------------------
    print("\n" + "=" * 76)
    print("A — COMPROMISSION D'UNE ENTRÉE RÉELLE")
    print("=" * 76)
    print(f"\nSeuil de décision {THRESHOLD}. Chaque point d'entrée est compromis")
    print("à son tour ; sa descendance constitue la vérité terrain.\n")

    all_auc: dict[str, list[float]] = {}
    all_fp: dict[str, list[float]] = {}
    all_mg: dict[str, list[float]] = {}
    total_cases = 0
    for label, path, loader in ARTIFACTS:
        aucs, fps, mgs, n = experiment_compromise(path, loader)
        total_cases += n
        print(f"{label}  ({n} cas)")
        print(f"  {'modèle':<14}{'AUC':>8}{'faux pos.':>12}{'marge':>10}")
        for name in aucs:
            print(f"  {name:<14}{st.mean(aucs[name]):>8.3f}"
                  f"{st.mean(fps[name]):>11.1%}{st.mean(mgs[name]):>10.3f}")
            all_auc.setdefault(name, []).extend(aucs[name])
            all_fp.setdefault(name, []).extend(fps[name])
            all_mg.setdefault(name, []).extend(mgs[name])
        print()

    print(f"AGRÉGAT — {total_cases} compromissions sur 3 lignages réels")
    print(f"{'modèle':<14}{'AUC moy.':>10}{'écart-type':>12}{'min':>8}"
          f"{'max':>8}{'faux pos.':>12}{'marge':>10}")
    print("-" * 74)
    for name in all_auc:
        v = all_auc[name]
        print(f"{name:<14}{st.mean(v):>10.3f}{st.pstdev(v):>12.3f}"
              f"{min(v):>8.3f}{max(v):>8.3f}{st.mean(all_fp[name]):>11.1%}"
              f"{st.mean(all_mg[name]):>10.3f}")

    # --- A' témoin de typage ----------------------------------------------
    print("\n" + "=" * 76)
    print("A' — TÉMOIN : TYPAGE UNIFORME DES RELATIONS")
    print("=" * 76)
    print("\nMêmes graphes, toutes les arêtes forcées à `derivation`. Mesure la")
    print("part du résultat imputable au typage inféré depuis le SQL.\n")
    uni_auc: dict[str, list[float]] = {}
    uni_mg: dict[str, list[float]] = {}
    for label, path, loader in ARTIFACTS:
        aucs, _fps, mgs, _n = experiment_compromise(path, loader,
                                                    uniform="derivation")
        for name in aucs:
            uni_auc.setdefault(name, []).extend(aucs[name])
            uni_mg.setdefault(name, []).extend(mgs[name])
    print(f"{'modèle':<14}{'AUC typé':>10}{'AUC unif.':>11}"
          f"{'marge typée':>13}{'marge unif.':>13}{'écart marge':>13}")
    print("-" * 74)
    for name in all_auc:
        a, b = st.mean(all_auc[name]), st.mean(uni_auc[name])
        c, d = st.mean(all_mg[name]), st.mean(uni_mg[name])
        print(f"{name:<14}{a:>10.3f}{b:>11.3f}{c:>13.3f}{d:>13.3f}"
              f"{d - c:>+13.3f}")

    # --- B ----------------------------------------------------------------
    print("\n" + "=" * 76)
    print("B — INJECTION DANS UN LIGNAGE RÉEL")
    print("=" * 76)
    for label, path, loader in ARTIFACTS:
        out, n_real = experiment_injection(path, loader)
        print(f"\n{label} — fabriquée déclarée issue de {n_real} parents réels")
        print(f"  {'modèle':<14}{'fabriquée':>12}{'témoin':>10}{'uplift':>10}")
        for name, (pf, po, up) in out.items():
            print(f"  {name:<14}{pf:>12.3f}{po:>10.3f}{up:>+10.3f}")

    # --- C ----------------------------------------------------------------
    print("\n" + "=" * 76)
    print("C — DIFFAMATION (IMPULSIONS APPARIÉES)")
    print("=" * 76)
    print("\nPart des données aval poussées sous le seuil alors qu'aucune n'est")
    print("compromise et que l'entrée attaquée est revenue à son niveau.\n")
    print(f"{'lignage':<32}{'impulsions':>11}{'standing':>11}"
          f"{'standing_state':>16}")
    print("-" * 70)
    for label, path, loader in ARTIFACTS:
        for n_pulses in (6, 20, 50):
            a, _p, _r, _n = slander_matched(path, loader, n_pulses, "standing")
            b, _p, _r, _n = slander_matched(path, loader, n_pulses,
                                            "standing_state")
            print(f"{label:<32}{n_pulses:>11}{a:>10.1%}{b:>15.1%}")

    print("\nLecture : le taux du mode `standing` ne croît pas avec le nombre")
    print("d'impulsions — c'est la Proposition 4, vérifiée ici sur du lignage")
    print("réel. Le mode `standing_state`, qui indexe la preuve négative sur")
    print("l'écart au plus haut niveau atteint, est nettement moins bon : une")
    print("baisse durable de l'amont y devient un blocage permanent de l'aval.")

    # --- D ----------------------------------------------------------------
    print("\n" + "=" * 76)
    print("D — DÉGRADATION PAR PREUVES NON APPARIÉES")
    print("=" * 76)
    print("\nL'adversaire compense chaque échec par une preuve d'un autre type,")
    print("à décroissance plus lente. L'entrée perd durablement du niveau.\n")
    print(f"{'lignage':<30}{'P entrée avant':>15}{'après':>8}"
          f"{'standing':>11}{'release':>10}")
    print("-" * 74)
    for label, path, loader in ARTIFACTS:
        f_old, p0, p1, root = degradation_unmatched(path, loader,
                                                    mode="standing")
        f_new, _p0, _p1, _r = degradation_unmatched(path, loader,
                                                    mode="standing_release")
        print(f"{label:<30}{p0:>15.3f}{p1:>8.3f}{f_old:>10.1%}{f_new:>10.1%}")
    print("\nL'entrée perd durablement du niveau dans les deux modes : l'amont")
    print("est réellement moins bien attesté qu'avant, et ce n'est pas un")
    print("artefact. En revanche le blocage aval disparaît en mode")
    print("`standing_release` : il venait de l'hystérésis, pas de la")
    print("dégradation. Voir hysteresis.py et credibility.py.")


if __name__ == "__main__":
    main()
