"""
Corrélation partielle entre sources — généralisation de la déduplication.

La déduplication sur `source_ref` traite la duplication EXACTE : une même
observation primaire rapportée par plusieurs systèmes ne compte qu'une fois.
Elle ne voit pas la corrélation partielle, où les observations sont bien
distinctes mais produites par des sources qui partagent quelque chose : le
même éditeur de scanner, le même centre de données, la même bibliothèque de
contrôle. C'était la limite 4 du README.

Mécanisme ajouté. Chaque preuve peut porter un `cluster`. Au sein d'un même
cluster et d'une même polarité, les preuves sont classées par masse
décroissante et la k-ième est pondérée par `rho_corr^(k−1)`.

    rho_corr = 1.0   indépendance complète, somme ordinaire — comportement de
                     toutes les expériences publiées, inchangé par défaut
    rho_corr = 0.0   redondance totale, seule la plus forte compte : c'est la
                     déduplication exacte étendue au groupe

La masse apportée par un groupe est donc majorée par

    m_max / (1 − rho_corr)

quel que soit le nombre de sources du groupe. L'attaque par multiplication de
sources corrélées est bornée par une constante.

  python3 correlation.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc.engine import DTCEngine
from dtc.evidence import Evidence, POSITIVE, make_evidence
from dtc.graph import DRG
from dtc.opinion import W_PRIOR, masses
from validate import (EVAL_SEEDS, auc, fp_rate, set_gamma_scale,
                      varied_scenario, T_EVAL)

THRESHOLD = 0.45


def attested_by(n_sources: int, cluster: str | None, weight: float = 3.0,
                rho_corr: float = 1.0) -> float:
    """P d'une donnée attestée par `n_sources` sources distinctes.

    Si `cluster` est fourni, toutes les sources appartiennent au même groupe
    corrélé. Sinon elles sont déclarées indépendantes.
    """
    evs = [Evidence(etype="co_attestation", polarity=POSITIVE, weight=weight,
                    timestamp=1.0, source_ref=f"obs-{k}", cluster=cluster)
           for k in range(n_sources)]
    r, s = masses(evs, 2.0, dedup=True, rho_corr=rho_corr)
    return (r + 0.45 * W_PRIOR) / (r + s + W_PRIOR), r


def detection_at_rho(rho_corr: float):
    """Détection lorsque toutes les preuves d'une donnée sont déclarées
    corrélées entre elles. C'est le réglage le plus défavorable : il escompte
    aussi les preuves légitimes."""
    aucs, fps = [], []
    for s in EVAL_SEEDS:
        scn = varied_scenario(s)
        m = DTCEngine(graph=scn.graph, rho_corr=rho_corr)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, Evidence(
                etype=ev.etype, polarity=ev.polarity, weight=ev.weight,
                timestamp=ev.timestamp, kappa=ev.kappa,
                source_ref=ev.source_ref, cluster="plateforme"))
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        aucs.append(auc(pairs))
        fps.append(fp_rate(pairs, 0.45))
    return st.mean(aucs), st.mean(fps)


def main() -> None:
    set_gamma_scale(48)

    print("=" * 76)
    print("A — ATTESTATION PAR UN GROUPE DE SOURCES CORRÉLÉES")
    print("=" * 76)
    print("\nUne donnée est co-attestée par un nombre croissant de sources, toutes")
    print("du même groupe. Observations distinctes, donc la déduplication exacte")
    print("ne s'applique pas. Poids 3.0 chacune.\n")
    print(f"{'sources':>9}{'indép.':>11}{'ρ=0.7':>10}{'ρ=0.5':>10}"
          f"{'ρ=0.3':>10}{'ρ=0':>9}")
    print("-" * 59)
    for n in [1, 2, 3, 5, 10, 50, 500]:
        vals = [attested_by(n, None if r is None else "grp", rho_corr=1.0
                            if r is None else r)[0]
                for r in (None, 0.7, 0.5, 0.3, 0.0)]
        print(f"{n:>9}" + "".join(f"{v:>10.3f}" for v in vals[:1])
              + "".join(f"{v:>10.3f}" for v in vals[1:4])
              + f"{vals[4]:>9.3f}")

    print("\nMasses correspondantes, et borne géométrique m_max/(1 − ρ) :\n")
    print(f"{'ρ':>6}{'borne':>10}{'r à 10 sources':>17}"
          f"{'r à 500':>11}")
    print("-" * 44)
    for rho in [0.7, 0.5, 0.3, 0.0]:
        bound = 3.0 / (1.0 - rho) if rho < 1.0 else float("inf")
        _p10, r10 = attested_by(10, "grp", rho_corr=rho)
        _p500, r500 = attested_by(500, "grp", rho_corr=rho)
        print(f"{rho:>6.1f}{bound:>10.3f}{r10:>17.3f}{r500:>11.3f}")
    print("\nLa masse sature à la borne dès une dizaine de sources et n'en bouge")
    print("plus à cinq cents. Sans escompte, elle croît linéairement : 1500 à")
    print("500 sources, soit P = 0.999.")

    print("\n" + "=" * 76)
    print("B — COÛT SUR LA DÉTECTION")
    print("=" * 76)
    print("\nRéglage le plus défavorable : toutes les preuves de la plateforme")
    print("sont déclarées corrélées entre elles, donc les preuves légitimes")
    print("sont escomptées comme les autres. 20 graphes d'évaluation.\n")
    print(f"{'ρ_corr':>8}{'AUC':>9}{'faux pos.':>12}")
    print("-" * 29)
    for rho in [1.0, 0.9, 0.7, 0.5, 0.3, 0.0]:
        a, f = detection_at_rho(rho)
        print(f"{rho:>8.1f}{a:>9.3f}{f:>11.1%}")

    print("\n" + "=" * 76)
    print("PORTÉE")
    print("=" * 76)
    print("\nL'escompte est un paramètre de gouvernance, pas une mesure de")
    print("corrélation : le modèle ne l'estime pas à partir des données. Il")
    print("suppose que la cartographie des groupes de sources est fournie, ce")
    print("qui est le cas dans un registre de services mais pas en général.")
    print("\nCe qui est acquis : la limite 4 du README passe d'« impossible à")
    print("borner » à « bornée par m_max/(1 − ρ_corr), sous réserve que les")
    print("groupes soient déclarés ». Ce qui reste ouvert : estimer ρ_corr à")
    print("partir de l'historique des preuves plutôt que le déclarer.")


if __name__ == "__main__":
    main()
