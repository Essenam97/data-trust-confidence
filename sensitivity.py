"""
Sensibilité aux paramètres non balayés : theta, lambda, taux de base.

Le README reconnaissait comme limite que seuls `gamma_m`, `rho` et `cap_ratio`
avaient fait l'objet d'un balayage, les autres paramètres étant fixés sans
justification mesurée. Ce script lève cette réserve.

Protocole
---------
Le point de référence est la configuration publiée : `gamma_m` ×48, barème de
`theta` et de `lambda` de `dtc/graph.py` et `dtc/evidence.py`, taux de base
0.60 pour les sources et 0.45 pour les données dérivées.

Chaque paramètre est ensuite multiplié (theta, lambda) ou décalé (taux de base)
et quatre grandeurs sont mesurées à chaque réglage :

  AUC     pouvoir de détection, sur les 20 graphes d'évaluation de validate.py
  FP      faux positifs au seuil 0.45, sur les mêmes graphes
  uplift  confiance gagnée par une donnée fabriquée du seul fait de son
          ascendance (scénario d'injection, déterministe)
  diffam. part des données légitimes bloquées par un adversaire qui fait
          osciller une source dont elles dérivent

Les seeds d'évaluation sont ceux de `validate.py`, inchangés. Le balayage ne
sert pas à choisir un réglage : la configuration publiée reste celle calibrée
sur le jeu de calibration. Il sert à savoir si le résultat tient sur une plage
de réglages ou s'il repose sur un point singulier.

  python3 sensitivity.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc import evidence as E
from dtc import graph as G
from dtc.engine import DTCEngine
from dtc.evidence import EvidenceType
from dtc.graph import RelationPolicy
from dtc.scenarios import injection_resistance, slander
from validate import (EVAL_SEEDS, auc, fp_rate, set_gamma_scale,
                      varied_scenario, T_EVAL)

GAMMA_FROZEN = 48

# Barèmes de référence, capturés avant toute modification.
BASE_THETA = {k: p.theta for k, p in G.RELATION_POLICIES.items()}
BASE_LAM = {k: t.lam for k, t in E.EVIDENCE_TYPES.items()}
BASE_WEIGHT = {k: t.default_weight for k, t in E.EVIDENCE_TYPES.items()}


def set_theta_scale(scale: float) -> None:
    """Multiplie tous les seuils de déclenchement par `scale`."""
    for k, base in BASE_THETA.items():
        old = G.RELATION_POLICIES[k]
        G.RELATION_POLICIES[k] = RelationPolicy(
            k, min(0.95, base * scale), old.gamma_m, old.gamma_p)


def set_lambda_scale(scale: float) -> None:
    """Multiplie tous les taux de décroissance par `scale`.

    `origin_compromise` a lam = 0 : le produit reste nul, donc la décision de
    conception « une compromission avérée ne se périme pas » est préservée à
    tous les réglages. C'est voulu : ce n'est pas un paramètre libre.
    """
    for k, base in BASE_LAM.items():
        E.EVIDENCE_TYPES[k] = EvidenceType(k, base * scale, BASE_WEIGHT[k])


def reset() -> None:
    set_gamma_scale(GAMMA_FROZEN)
    set_theta_scale(1.0)
    set_lambda_scale(1.0)


# ---------------------------------------------------------------------------
# Mesures
# ---------------------------------------------------------------------------

def detection(seeds, base_shift: float = 0.0) -> tuple[float, float]:
    """AUC moyenne et taux de faux positifs du DTC sur les graphes donnés.

    `base_shift` décale le taux de base de toutes les données, avant que la
    moindre preuve ne soit versée — donc avant toute propagation.
    """
    aucs, fps = [], []
    for s in seeds:
        scn = varied_scenario(s)
        if base_shift:
            for node in scn.graph.nodes.values():
                node.base_rate = min(0.95, max(0.05,
                                               node.base_rate + base_shift))
        m = DTCEngine(graph=scn.graph)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        aucs.append(auc(pairs))
        fps.append(fp_rate(pairs, 0.45))
    return st.mean(aucs), st.mean(fps)


def uplift(base_shift: float = 0.0) -> float:
    """Confiance gagnée par la donnée fabriquée du seul fait de l'ascendance."""
    scn = injection_resistance()
    if base_shift:
        for node in scn.graph.nodes.values():
            node.base_rate = min(0.95, max(0.05, node.base_rate + base_shift))
    m = DTCEngine(graph=scn.graph)
    for t, dio, ev in scn.timeline:
        m.add_evidence(dio, ev)
    return m.projected("fabricated", 10.0) - m.projected("orphan", 10.0)


def slander_rate(n_pulses: int = 16, base_shift: float = 0.0) -> float:
    """Part des données légitimes bloquées par un adversaire oscillant."""
    scn = slander(n_pulses=n_pulses)
    if base_shift:
        for node in scn.graph.nodes.values():
            node.base_rate = min(0.95, max(0.05, node.base_rate + base_shift))
    m = DTCEngine(graph=scn.graph)
    for t, dio, ev in scn.timeline:
        m.add_evidence(dio, ev)
    te = 10.0 + 5.0 * n_pulses + 2.0
    v = [m.projected(f"victim_{i}", te) for i in range(30)]
    return sum(1 for p in v if p < 0.45) / len(v)


def row(label: str, base_shift: float = 0.0) -> tuple:
    a, f = detection(EVAL_SEEDS, base_shift)
    return (label, a, f, uplift(base_shift), slander_rate(base_shift=base_shift))


def print_table(rows, head: str) -> None:
    print(f"{head:>12}{'AUC':>9}{'FP':>9}{'uplift':>10}{'diffam.':>10}")
    print("-" * 50)
    for lab, a, f, u, s in rows:
        print(f"{lab:>12}{a:>9.3f}{f:>9.1%}{u:>10.3f}{s:>10.0%}")


# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 76)
    print("SENSIBILITÉ AUX PARAMÈTRES NON BALAYÉS")
    print("=" * 76)
    print(f"\nJeu d'évaluation : {len(EVAL_SEEDS)} graphes, seeds de validate.py.")
    print(f"γ⁻ gelé à ×{GAMMA_FROZEN}. Référence publiée marquée d'une étoile.\n")

    reset()
    ref = row("référence")
    print_table([ref], "réglage")

    # --- theta ------------------------------------------------------------
    print("\n" + "=" * 76)
    print("θ — seuil de déclenchement de la propagation")
    print("=" * 76)
    print("\nBarème de référence : 0.05 (copie, dérivation, transformation),")
    print("0.08 (agrégation), 0.10 (référence).\n")
    rows = []
    for sc in [0.25, 0.5, 1.0, 2.0, 4.0, 8.0]:
        reset()
        set_theta_scale(sc)
        lab = f"×{sc:g}" + (" *" if sc == 1.0 else "")
        rows.append(row(lab))
    print_table(rows, "θ")

    # --- lambda -----------------------------------------------------------
    print("\n" + "=" * 76)
    print("λ — taux de décroissance temporelle des preuves")
    print("=" * 76)
    print("\nBarème de référence : 0.001 à 0.05 selon le type de preuve ;")
    print("`origin_compromise` reste à 0 à tous les réglages.\n")
    rows = []
    for sc in [0.0, 0.25, 0.5, 1.0, 2.0, 4.0, 10.0]:
        reset()
        set_lambda_scale(sc)
        lab = f"×{sc:g}" + (" *" if sc == 1.0 else "")
        rows.append(row(lab))
    print_table(rows, "λ")

    # --- taux de base -----------------------------------------------------
    print("\n" + "=" * 76)
    print("a — taux de base (prior d'ignorance)")
    print("=" * 76)
    print("\nRéférence : 0.60 pour les sources, 0.45 pour les données dérivées.")
    print("Le décalage s'applique à toutes les données du graphe.\n")
    rows = []
    for sh in [-0.20, -0.10, -0.05, 0.0, 0.05, 0.10, 0.20]:
        reset()
        lab = f"{sh:+.2f}" + (" *" if sh == 0.0 else "")
        rows.append(row(lab, base_shift=sh))
    print_table(rows, "a")

    # --- grille jointe θ × λ ---------------------------------------------
    print("\n" + "=" * 76)
    print("GRILLE JOINTE θ × λ — AUC")
    print("=" * 76)
    print("\nVérifie qu'aucune interaction ne fait chuter le résultat là où")
    print("chaque paramètre pris seul le laisse intact.\n")
    theta_sc = [0.5, 1.0, 2.0, 4.0]
    lam_sc = [0.0, 0.5, 1.0, 2.0, 4.0]
    print(f"{'θ \\ λ':>8}" + "".join(f"{f'×{l:g}':>9}" for l in lam_sc))
    print("-" * (8 + 9 * len(lam_sc)))
    grid = []
    for ts in theta_sc:
        line = f"{f'×{ts:g}':>8}"
        for ls in lam_sc:
            reset()
            set_theta_scale(ts)
            set_lambda_scale(ls)
            a, _f = detection(EVAL_SEEDS)
            grid.append((ts, ls, a))
            line += f"{a:>9.3f}"
        print(line)

    reset()
    print(f"\nAUC minimale sur la grille : {min(g[2] for g in grid):.3f}")
    print(f"AUC maximale sur la grille : {max(g[2] for g in grid):.3f}")
    worst = min(grid, key=lambda g: g[2])
    print(f"Pire point : θ ×{worst[0]:g}, λ ×{worst[1]:g} → AUC {worst[2]:.3f}")


if __name__ == "__main__":
    main()
