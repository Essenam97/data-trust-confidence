"""
Hystérésis du mode `standing` : mise en évidence, correction, contrepartie.

Le mode `standing` évalue le seuil `theta` AVANT de retirer la preuve tenue sur
l'arête. Un rétablissement amont d'amplitude inférieure à `theta` ne déclenche
donc aucun remplacement : la preuve négative demeure alors que l'amont est
revenu à son niveau. Le défaut a été trouvé en portant le modèle sur du lignage
réel, pas sur les scénarios synthétiques qui l'avaient motivé.

Trois modes sont comparés :

  standing          le mécanisme de la Proposition 4, tel que publié
  standing_release  identique, mais un mouvement amont de signe opposé réduit
                    la preuve tenue même sous `theta` (défaut actuel)
  standing_state    le poids négatif est indexé sur l'écart au plus haut niveau
                    atteint par l'amont (variante réfutée)

  python3 hysteresis.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc.engine import DTCEngine
from dtc.evidence import NEGATIVE, POSITIVE, make_evidence
from dtc.graph import DRG
from dtc.scenarios import (injection_resistance, laundering,
                           partial_compromise, slander)
from validate import (EVAL_SEEDS, auc, fp_rate, set_gamma_scale,
                      varied_scenario, T_EVAL)

MODES = ["standing", "standing_release", "standing_state"]


# ---------------------------------------------------------------------------
# 1 — mise en évidence
# ---------------------------------------------------------------------------

def hysteresis_probe(mode: str, n_steps: int = 12, step_w: float = 0.5):
    """Dégradation franche de l'amont, puis rétablissement par petits pas.

    Chaque pas de rétablissement fait varier `P` de l'amont d'une quantité
    inférieure à `theta = 0.05`. La question est de savoir si l'aval suit.
    """
    g = DRG()
    g.add_node("amont", base_rate=0.5)
    g.add_node("aval", base_rate=0.5)
    g.add_edge("amont", "aval", "derivation")

    m = DTCEngine(graph=g, propagation_mode=mode)
    for k, ty in enumerate(["creation_attested", "schema_validation",
                            "human_validation"]):
        m.add_evidence("amont", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))
        m.add_evidence("aval", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))

    p_up0, p_dn0 = m.projected("amont", 10.0), m.projected("aval", 10.0)
    m.add_evidence("amont", make_evidence("integrity_check_fail", NEGATIVE,
                                          10.0, weight=6.0))
    p_up1, p_dn1 = m.projected("amont", 10.0), m.projected("aval", 10.0)

    t = 11.0
    for _ in range(n_steps):
        m.add_evidence("amont", make_evidence("integrity_check_pass", POSITIVE,
                                              t, weight=step_w))
        t += 0.2
    return (p_up0, p_dn0, p_up1, p_dn1,
            m.projected("amont", t), m.projected("aval", t))


# ---------------------------------------------------------------------------
# 2 — contrepartie : attaque miroir
# ---------------------------------------------------------------------------

def erase_probe(mode: str, n_steps: int, step_w: float = 0.3):
    """Tentative d'effacement de la défiance propagée par pas sous le seuil.

    L'amont subit une compromission avérée (`origin_compromise`, lam = 0, qui
    ne se périme jamais). L'adversaire verse ensuite des preuves positives
    bon marché, chacune trop petite pour franchir `theta`.
    """
    g = DRG()
    g.add_node("src", base_rate=0.6)
    g.add_node("dst", base_rate=0.45)
    g.add_edge("src", "dst", "derivation")

    m = DTCEngine(graph=g, propagation_mode=mode)
    for k, ty in enumerate(["creation_attested", "schema_validation",
                            "integrity_check_pass"]):
        m.add_evidence("src", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))
        m.add_evidence("dst", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))
    m.add_evidence("src", make_evidence("origin_compromise", NEGATIVE, 10.0,
                                        source_ref="incident"))
    p_dn_after = m.projected("dst", 10.0)

    t = 11.0
    for _ in range(n_steps):
        m.add_evidence("src", make_evidence("schema_validation", POSITIVE, t,
                                            weight=step_w))
        t += 0.2
    return p_dn_after, m.projected("src", t), m.projected("dst", t)


# ---------------------------------------------------------------------------
# 3 — équivalence sur les grandeurs publiées
# ---------------------------------------------------------------------------

def detection(mode: str):
    a, f = [], []
    for s in EVAL_SEEDS:
        scn = varied_scenario(s)
        m = DTCEngine(graph=scn.graph, propagation_mode=mode)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        a.append(auc(pairs))
        f.append(fp_rate(pairs, 0.45))
    return st.mean(a), st.mean(f)


def uplift(mode: str) -> float:
    scn = injection_resistance()
    m = DTCEngine(graph=scn.graph, propagation_mode=mode)
    for t, dio, ev in scn.timeline:
        m.add_evidence(dio, ev)
    return m.projected("fabricated", 10.0) - m.projected("orphan", 10.0)


def slander_rate(mode: str, n_pulses: int = 16) -> float:
    scn = slander(n_pulses=n_pulses)
    m = DTCEngine(graph=scn.graph, propagation_mode=mode)
    for t, dio, ev in scn.timeline:
        m.add_evidence(dio, ev)
    te = 10.0 + 5.0 * n_pulses + 2.0
    v = [m.projected(f"victim_{i}", te) for i in range(30)]
    return sum(1 for p in v if p < 0.45) / len(v)


def laundering_value(mode: str, k: int = 500) -> float:
    scn = laundering(n_parents=k)
    m = DTCEngine(graph=scn.graph, propagation_mode=mode)
    for t, dio, ev in scn.timeline:
        m.add_evidence(dio, ev)
    return m.projected("forged", 200.0)


def partial(mode: str):
    """Compromission partielle sur les seeds du protocole adverse (100–119),
    de sorte que les chiffres soient directement comparables à ceux de
    RESULTATS_ADVERSES.txt et de la table de coût de PROPRIETES.md."""
    a, f = [], []
    for s in range(100, 120):
        scn = partial_compromise(seed=s)
        m = DTCEngine(graph=scn.graph, propagation_mode=mode)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        a.append(auc(pairs))
        f.append(fp_rate(pairs, 0.45))
    return st.mean(a), st.mean(f)


# ---------------------------------------------------------------------------

def main() -> None:
    set_gamma_scale(48)

    print("=" * 76)
    print("1 — MISE EN ÉVIDENCE DE L'HYSTÉRÉSIS")
    print("=" * 76)
    print("\nL'amont est dégradé d'un coup, puis rétabli par douze pas dont")
    print("chacun fait varier son P de moins de θ = 0.05.\n")
    print(f"{'mode':<18}{'amont':>26}{'aval':>26}")
    print("-" * 70)
    for mode in MODES:
        a, b, c, d, e, f = hysteresis_probe(mode)
        print(f"{mode:<18}{f'{a:.3f} → {c:.3f} → {e:.3f}':>26}"
              f"{f'{b:.3f} → {d:.3f} → {f:.3f}':>26}")
    print("\nLecture : l'amont finit à 0.668 dans les trois cas. En `standing`")
    print("l'aval reste à 0.445, en `standing_state` à 0.453 ; seul")
    print("`standing_release` suit le rétablissement, à 0.657.")

    print("\n" + "=" * 76)
    print("2 — CONTREPARTIE : EFFACEMENT PAR PAS SOUS LE SEUIL")
    print("=" * 76)
    print("\nL'amont subit une compromission avérée, qui ne se périme pas.")
    print("L'adversaire verse ensuite des preuves positives bon marché.\n")
    print(f"{'mode':<18}{'pas':>5}{'aval après incident':>21}"
          f"{'amont final':>13}{'aval final':>12}")
    print("-" * 69)
    for mode in ["standing", "standing_release"]:
        for n in [0, 3, 10, 30, 100]:
            a, s, d = erase_probe(mode, n)
            print(f"{mode:<18}{n:>5}{a:>21.3f}{s:>13.3f}{d:>12.3f}")
    print("\nLecture : en `standing_release`, dix pas suffisent à ramener l'aval")
    print("au-dessus du seuil 0.45. Mais l'amont lui-même y remonte à 0.468, et")
    print("à 0.765 après cent pas : le même décompte de preuves réhabilite la")
    print("source, indépendamment du mode de propagation. La faille n'est donc")
    print("pas dans le relâchement, elle est dans le fait qu'une preuve bon")
    print("marché pèse autant qu'une preuve coûteuse. Le levier est le barème")
    print("de poids et le facteur de crédibilité kappa, mesurés dans")
    print("credibility.py, pas le mode de propagation.")
    print("\nEn `standing`, l'aval reste à 0.431 quand l'amont est à 0.765. Ce")
    print("n'est pas une défense : c'est le symptôme inverse, une donnée tenue")
    print("pour douteuse alors que sa source est tenue pour fiable.")

    print("\n" + "=" * 76)
    print("3 — ÉQUIVALENCE SUR LES GRANDEURS PUBLIÉES")
    print("=" * 76)
    print(f"\n{'mode':<18}{'AUC':>8}{'FP':>8}{'uplift':>9}{'diffam.':>9}"
          f"{'blanch.':>9}{'part. AUC':>11}{'part. FP':>10}")
    print("-" * 82)
    for mode in ["accumulate", "standing", "standing_release"]:
        a, f = detection(mode)
        pa, pf = partial(mode)
        print(f"{mode:<18}{a:>8.3f}{f:>8.1%}{uplift(mode):>9.3f}"
              f"{slander_rate(mode):>9.0%}{laundering_value(mode):>9.4f}"
              f"{pa:>11.3f}{pf:>10.0%}")
    print("\nLa ligne `accumulate` rappelle ce que le mode écarté par la")
    print("Proposition 4 donnait : meilleure détection, mais 100 % des données")
    print("légitimes bloquées sous diffamation.")
    print("\n`standing_release` est identique à `standing` sur les sept")
    print("grandeurs publiées. Il est donc le mode par défaut : même")
    print("comportement mesuré, hystérésis fermée.")
    print("\nLes bornes ne sont pas affectées : le relâchement ne crée jamais de")
    print("preuve, il n'en retire que. L'invariant d'unicité par arête, sur")
    print("lequel repose la Proposition 4, est préservé, et les masses bornées")
    print("par les Propositions 1 et 5 ne peuvent que diminuer.")


if __name__ == "__main__":
    main()
