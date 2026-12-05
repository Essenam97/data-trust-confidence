"""
Crédibilité des preuves : effet du facteur kappa.

`kappa` pondère la masse d'une preuve : `masse = poids × kappa × exp(-lam·Δt)`.
Il représente la crédibilité du canal qui a produit l'observation — un contrôle
exécuté par un service attesté ne vaut pas une affirmation déclarée par un
compte quelconque. Toutes les expériences précédentes le laissaient à 1.0, ce
qui revient à accorder la même force à toute preuve, quelle qu'en soit
l'origine. Deux attaques exploitent ce réglage :

  réhabilitation à bas coût   l'adversaire verse un grand nombre de preuves
                              positives peu coûteuses sur une source
                              compromise jusqu'à annuler la masse négative
  dégradation non appariée    l'adversaire déclare des échecs de contrôle et
                              les compense par des preuves d'un autre type, à
                              décroissance plus lente, abaissant durablement le
                              niveau de la source

Ce script mesure ce que kappa change, et ce qu'il coûte lorsque la gouvernance
ne sait pas distinguer les canaux et l'abaisse uniformément.

  python3 credibility.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc.engine import DTCEngine
from dtc.evidence import NEGATIVE, POSITIVE, make_evidence
from dtc.graph import DRG
from dtc.importers import from_bundle, from_dbt_manifest, from_openlineage
from validate import (EVAL_SEEDS, auc, fp_rate, set_gamma_scale,
                      varied_scenario, T_EVAL)

THRESHOLD = 0.45

ARTIFACTS = [
    ("dbt jaffle shop (classique)",
     "lineage/dbt-jaffle-shop-classic.manifest.json", from_dbt_manifest),
    ("dbt jaffle shop (3.0)",
     "lineage/dbt-jaffle-shop-3.0.bundle.json", from_bundle),
    ("OpenLineage food delivery",
     "lineage/openlineage-marquez-food-delivery.json", from_openlineage),
]


# ---------------------------------------------------------------------------
# A — réhabilitation à bas coût
# ---------------------------------------------------------------------------

def steps_to_rehabilitate(kappa: float, step_w: float = 0.3,
                          limit: int = 2000) -> tuple[int, float]:
    """Nombre de preuves positives nécessaires pour ramener une source
    compromise au-dessus du seuil, et P de l'aval à ce moment-là.

    Rend (-1, P) si le seuil n'est pas franchi avant `limit` preuves.
    """
    g = DRG()
    g.add_node("src", base_rate=0.6)
    g.add_node("dst", base_rate=0.45)
    g.add_edge("src", "dst", "derivation")

    m = DTCEngine(graph=g)
    for k, ty in enumerate(["creation_attested", "schema_validation",
                            "integrity_check_pass"]):
        m.add_evidence("src", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))
        m.add_evidence("dst", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))
    m.add_evidence("src", make_evidence("origin_compromise", NEGATIVE, 10.0,
                                        source_ref="incident"))

    t = 11.0
    for n in range(1, limit + 1):
        m.add_evidence("src", make_evidence("schema_validation", POSITIVE, t,
                                            weight=step_w, kappa=kappa))
        t += 0.2
        if m.projected("src", t) >= THRESHOLD:
            return n, m.projected("dst", t)
    return -1, m.projected("dst", t)


# ---------------------------------------------------------------------------
# B — dégradation non appariée sur lignage réel
# ---------------------------------------------------------------------------

def unmatched_degradation(path, loader, kappa: float, n_pulses: int = 8):
    """Même protocole que l'expérience D de real_lineage.py, mais les preuves
    déclarées par l'adversaire portent une crédibilité `kappa`.

    Les preuves issues de la plateforme (import) gardent kappa = 1.0 : elles
    proviennent du manifest ou du flux d'événements, pas de l'adversaire.
    """
    lin = loader(path)
    g = lin.graph
    root = max(lin.roots, key=lambda r: len(g.successors(r)))
    m = DTCEngine(graph=g)
    for t, dio, ev in lin.timeline:
        m.add_evidence(dio, ev)
    p_before = m.projected(root, 50.0)

    t = 50.0
    for _ in range(n_pulses):
        m.add_evidence(root, make_evidence("integrity_check_fail", NEGATIVE, t,
                                           weight=3.0, kappa=kappa))
        m.add_evidence(root, make_evidence("human_validation", POSITIVE,
                                           t + 1.0, weight=3.0, kappa=kappa))
        t += 2.0

    victims = [d for d in g.nodes if d != root]
    below = sum(1 for d in victims if m.projected(d, t) < THRESHOLD)
    return p_before, m.projected(root, t), below / len(victims)


# ---------------------------------------------------------------------------
# C — coût d'un abaissement uniforme
# ---------------------------------------------------------------------------

def detection_at_kappa(kappa: float):
    """Détection lorsque TOUTES les preuves voient leur crédibilité abaissée.

    C'est le cas d'une gouvernance qui ne sait pas distinguer les canaux et
    applique la même décote partout.
    """
    aucs, fps = [], []
    for s in EVAL_SEEDS:
        scn = varied_scenario(s)
        m = DTCEngine(graph=scn.graph)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, make_evidence(
                ev.etype, ev.polarity, ev.timestamp, weight=ev.weight,
                kappa=kappa, source_ref=ev.source_ref))
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        aucs.append(auc(pairs))
        fps.append(fp_rate(pairs, 0.45))
    return st.mean(aucs), st.mean(fps)


# ---------------------------------------------------------------------------

def main() -> None:
    set_gamma_scale(48)

    print("=" * 76)
    print("A — COÛT DE LA RÉHABILITATION D'UNE SOURCE COMPROMISE")
    print("=" * 76)
    print("\nUne compromission avérée pèse 8.0 et ne se périme jamais. L'adversaire")
    print("verse des preuves positives de poids 0.3. Combien lui en faut-il pour")
    print("ramener la source au-dessus du seuil 0.45 ?\n")
    print(f"{'kappa':>8}{'preuves nécessaires':>22}{'P aval atteint':>16}")
    print("-" * 46)
    for kap in [1.0, 0.7, 0.5, 0.3, 0.1, 0.05]:
        n, p_dst = steps_to_rehabilitate(kap)
        label = str(n) if n > 0 else "> 2000"
        print(f"{kap:>8.2f}{label:>22}{p_dst:>16.3f}")
    print("\nLe coût croît plus vite que 1/kappa, et devient infini sous un")
    print("seuil : à kappa = 0.05 aucune quantité de preuves ne suffit. La")
    print("raison est la décroissance temporelle — la masse apportée par un")
    print("flux de preuves périssables est bornée, et la borne est")
    print("proportionnelle à kappa. Valeur critique et démonstration dans")
    print("steady_state.py, Proposition 6.")

    print("\n" + "=" * 76)
    print("B — DÉGRADATION NON APPARIÉE SUR LIGNAGE RÉEL")
    print("=" * 76)
    print("\nL'adversaire déclare huit échecs de contrôle, chacun compensé par une")
    print("validation humaine à décroissance plus lente. Les preuves issues de la")
    print("plateforme gardent kappa = 1.0.\n")
    print(f"{'lignage':<28}{'kappa':>7}{'P entrée':>10}{'→ après':>9}"
          f"{'aval bloqué':>13}")
    print("-" * 67)
    for label, path, loader in ARTIFACTS:
        for kap in [1.0, 0.5, 0.3, 0.1]:
            p0, p1, frac = unmatched_degradation(path, loader, kap)
            name = label if kap == 1.0 else ""
            print(f"{name:<28}{kap:>7.2f}{p0:>10.3f}{p1:>9.3f}{frac:>12.1%}")
        print()
    print("Lecture : aucune donnée aval n'est bloquée, à aucun kappa. Le blocage")
    print("de 5.6 % à 33.3 % mesuré auparavant venait de l'hystérésis du mode")
    print("`standing`, corrigée depuis (hysteresis.py). Ce que kappa change ici,")
    print("c'est l'ampleur de la dérive de l'entrée elle-même : 0.613 à")
    print("kappa = 1.0 contre 0.694 à kappa = 0.1, sur un niveau initial de")
    print("0.795. L'adversaire déplace la source d'autant moins que son canal")
    print("est peu crédible, mais il la déplace toujours : kappa renchérit")
    print("l'attaque, il ne l'interdit pas.")

    print("\n" + "=" * 76)
    print("C — COÛT D'UN ABAISSEMENT UNIFORME DE LA CRÉDIBILITÉ")
    print("=" * 76)
    print("\nToutes les preuves décotées du même facteur, sur les 20 graphes")
    print("d'évaluation. C'est le cas d'une gouvernance incapable de distinguer")
    print("les canaux.\n")
    print(f"{'kappa':>8}{'AUC':>9}{'faux pos.':>12}")
    print("-" * 29)
    for kap in [1.0, 0.9, 0.7, 0.5, 0.3, 0.1]:
        a, f = detection_at_kappa(kap)
        print(f"{kap:>8.2f}{a:>9.3f}{f:>11.1%}")
    print("\nLa décote uniforme n'est pas une défense. Elle réduit la masse des")
    print("deux polarités dans le même rapport, mais le poids d'ignorance a")
    print("priori W = 2 ne se décote pas : toutes les opinions glissent donc")
    print("vers leur taux de base, et les faux positifs montent de 13.1 % à")
    print("20.1 %. L'AUC bouge peu et sans direction nette (0.957 à 0.970),")
    print("parce que les taux de base diffèrent entre sources et données")
    print("dérivées : le classement n'est pas invariant par décote, il est")
    print("seulement peu sensible. kappa n'a d'utilité que DIFFÉRENCIÉ par")
    print("canal, comme en A et en B.")


if __name__ == "__main__":
    main()
