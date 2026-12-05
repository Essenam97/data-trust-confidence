"""
Faux positifs en compromission partielle — diagnostic et remède.

C'était la limite la plus lourde du modèle : lorsque seules 40 % des données
issues d'une source compromise sont réellement touchées, 100 % d'entre elles
passent sous le seuil 0.45, alors que leur CLASSEMENT reste correct (AUC 0.82).
La conclusion tirée jusqu'ici était « le classement est bon, le seuil ne l'est
pas », sans aller plus loin.

Ce script va plus loin. Il établit que le problème n'est pas dans le mécanisme
de propagation mais dans la transposition d'un seuil absolu calibré sur un
autre régime d'incident, et il mesure une règle de décision qui fonctionne dans
les deux régimes.

  python3 partial_fp.py

Aucune dépendance externe.
"""

from __future__ import annotations

import statistics as st

from dtc.engine import DTCEngine
from dtc.scenarios import partial_compromise
from validate import (EVAL_SEEDS, auc, set_gamma_scale, varied_scenario,
                      T_EVAL)

PARTIAL_SEEDS = [101, 202, 303, 404, 505]


# ---------------------------------------------------------------------------
# Règles de décision
# ---------------------------------------------------------------------------

def fixed(tau: float):
    """Seuil absolu, règle publiée."""
    return lambda scores: tau


def largest_gap(scores):
    """Seuil au milieu du plus grand écart du nuage de scores."""
    s = sorted(scores)
    if len(s) < 2:
        return s[0] if s else 0.0
    return max((s[i + 1] - s[i], (s[i + 1] + s[i]) / 2.0)
               for i in range(len(s) - 1))[1]


def gap_below_median(scores):
    """Plus grand écart, cherché uniquement sous la médiane.

    En compromission totale, le plus grand écart du nuage sépare les sources
    saines du reste et place le seuil très haut, ce qui condamne presque tout
    le graphe. Restreindre la recherche à la moitié basse des scores force la
    règle à chercher la frontière là où elle peut se trouver : entre les
    données dégradées et les autres.
    """
    s = sorted(scores)
    if len(s) < 2:
        return s[0] if s else 0.0
    med = st.median(s)
    low = [x for x in s if x <= med]
    if len(low) < 2:
        return min(s)
    return max((low[i + 1] - low[i], (low[i + 1] + low[i]) / 2.0)
               for i in range(len(low) - 1))[1]


RULES = [
    ("seuil 0.45", fixed(0.45)),
    ("seuil 0.30", fixed(0.30)),
    ("plus grand écart", largest_gap),
    ("écart sous médiane", gap_below_median),
]


# ---------------------------------------------------------------------------

def score_sets(regime: str, cap_ratio: float | None = 1.0):
    """Rend la liste des nuages (score, affecté) pour un régime d'incident."""
    out = []
    if regime == "partielle":
        gen = [(s, lambda s=s: partial_compromise(seed=s))
               for s in PARTIAL_SEEDS]
    else:
        gen = [(s, lambda s=s: varied_scenario(s)) for s in EVAL_SEEDS]
    for _s, build in gen:
        scn = build()
        m = DTCEngine(graph=scn.graph, cap_ratio=cap_ratio)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        out.append([(m.projected(d, T_EVAL), n.truly_affected)
                    for d, n in scn.graph.nodes.items()])
    return out


def measure(pairs, tau):
    aff = [p for p, a in pairs if a]
    cln = [p for p, a in pairs if not a]
    tp = sum(1 for p in aff if p < tau)
    fp = sum(1 for p in cln if p < tau)
    recall = tp / len(aff) if aff else float("nan")
    fpr = fp / len(cln) if cln else 0.0
    prec = tp / (tp + fp) if (tp + fp) else float("nan")
    return recall, fpr, prec


def calibration_table():
    """Reproduit la table de calibration du plafond citée dans PROPRIETES.md.

    Jeu de CALIBRATION pour la compromission totale, scénario partiel sur les
    seeds 0–7. Ce sont les chiffres qui ont servi à choisir `cap_ratio`, donc
    ils ne doivent pas être lus comme des résultats d'évaluation.
    """
    from validate import CALIB_SEEDS
    rows = []
    for cap in [None, 2.0, 1.0, 0.4, 0.15]:
        a, f = [], []
        for s in CALIB_SEEDS:
            scn = varied_scenario(s)
            m = DTCEngine(graph=scn.graph, cap_ratio=cap)
            for t, dio, ev in scn.timeline:
                m.add_evidence(dio, ev)
            pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                     for d, n in scn.graph.nodes.items()]
            a.append(auc(pairs))
            f.append(measure(pairs, 0.45)[1])
        pa = []
        for s in range(8):
            scn = partial_compromise(seed=s)
            m = DTCEngine(graph=scn.graph, cap_ratio=cap)
            for t, dio, ev in scn.timeline:
                m.add_evidence(dio, ev)
            pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                     for d, n in scn.graph.nodes.items()]
            pa.append(auc(pairs))
        rows.append((cap, st.mean(a), st.mean(f), st.mean(pa)))
    return rows


def static_partial_calib() -> float:
    from dtc.baselines import StaticTrust
    a = []
    for s in range(8):
        scn = partial_compromise(seed=s)
        m = StaticTrust(graph=scn.graph)
        for t, dio, ev in scn.timeline:
            m.add_evidence(dio, ev)
        pairs = [(m.projected(d, T_EVAL), n.truly_affected)
                 for d, n in scn.graph.nodes.items()]
        a.append(auc(pairs))
    return st.mean(a)


def main() -> None:
    set_gamma_scale(48)

    print("=" * 76)
    print("A0 — CALIBRATION DU PLAFOND (RAPPEL, JEU DE CALIBRATION)")
    print("=" * 76)
    print("\nChiffres ayant servi à CHOISIR `cap_ratio`, cités dans")
    print("PROPRIETES.md. Compromission totale sur le jeu de calibration,")
    print("compromission partielle sur les seeds 0–7. Ce ne sont pas des")
    print("résultats d'évaluation.\n")
    print(f"{'cap':>7}{'AUC total':>11}{'FP total':>10}{'AUC partiel':>13}")
    print("-" * 41)
    for cap, a, f, pa in calibration_table():
        print(f"{('aucun' if cap is None else cap):>7}{a:>11.3f}"
              f"{f * 100:>9.1f}%{pa:>13.3f}")
    print(f"\n`static` en compromission partielle, mêmes seeds : "
          f"{static_partial_calib():.3f}")
    print("\n`cap_ratio = 1.0` est retenu : sans plafond le DTC tombe sous")
    print("`static`, que la propagation dessert alors au lieu de l'aider.")

    print("\n" + "=" * 76)
    print("A — AUCUN PLAFOND RELATIF NE SATISFAIT LES DEUX RÉGIMES")
    print("=" * 76)
    print("\nLe plafond `cap_ratio` borne la masse propagée à cap × (r + s + W) de")
    print("la cible. Le faire baisser réduit les faux positifs en compromission")
    print("partielle, mais détruit la détection en compromission totale.\n")
    print(f"{'cap_ratio':>10}{'AUC totale':>12}{'FP totale':>11}"
          f"{'AUC partielle':>15}{'FP partielle':>14}")
    print("-" * 62)
    for cap in [0.1, 0.25, 0.5, 0.75, 1.0, 2.0, None]:
        ft = score_sets("totale", cap)
        pt = score_sets("partielle", cap)
        fa = st.mean([auc(p) for p in ft])
        ff = st.mean([measure(p, 0.45)[1] for p in ft])
        pa = st.mean([auc(p) for p in pt])
        pf = st.mean([measure(p, 0.45)[1] for p in pt])
        print(f"{str(cap):>10}{fa:>12.3f}{ff:>10.1%}{pa:>15.3f}{pf:>13.1%}")
    print("\nIl n'existe pas de valeur commune : à 0.25 les faux positifs")
    print("partiels tombent à 0 % mais l'AUC totale chute de 0.957 à 0.824. Le")
    print("plafond n'est donc pas le bon levier.")

    print("\n" + "=" * 76)
    print("B — OÙ SE TROUVE RÉELLEMENT LA FRONTIÈRE")
    print("=" * 76)
    print("\nDistribution des scores en compromission partielle, par graphe.\n")
    print(f"{'graphe':>8}{'affectées (min/méd/max)':>26}"
          f"{'saines (min/méd/max)':>24}")
    print("-" * 58)
    for s, pairs in zip(PARTIAL_SEEDS, score_sets("partielle")):
        aff = sorted(p for p, a in pairs if a)
        cln = sorted(p for p, a in pairs if not a)
        print(f"{s:>8}"
              f"{f'{min(aff):.3f} / {st.median(aff):.3f} / {max(aff):.3f}':>26}"
              f"{f'{min(cln):.3f} / {st.median(cln):.3f} / {max(cln):.3f}':>24}")
    print("\nLes deux populations sont séparées, mais autour de 0.30, pas de")
    print("0.45. Le seuil publié est au-dessus des DEUX distributions : il")
    print("déclenche sur tout le monde. Ce n'est pas un défaut de")
    print("discrimination, c'est un seuil transposé d'un autre régime.\n")
    print(f"{'seuil':>7}{'rappel':>9}{'faux pos.':>11}{'précision':>11}")
    print("-" * 38)
    pt = score_sets("partielle")
    for tau in [0.45, 0.35, 0.32, 0.30, 0.28, 0.25]:
        m = [measure(p, tau) for p in pt]
        prec = [x[2] for x in m if x[2] == x[2]]
        print(f"{tau:>7.2f}{st.mean(x[0] for x in m):>8.1%}"
              f"{st.mean(x[1] for x in m):>11.1%}"
              + (f"{st.mean(prec):>11.1%}" if prec else f"{'—':>11}"))
    print("\nÀ 0.30 : 58.9 % de rappel, 0 % de faux positifs, 100 % de")
    print("précision. À 0.45 la précision vaut 42 %, soit exactement la")
    print("proportion de données réellement touchées — l'alerte n'apporte")
    print("aucune information.")

    print("\n" + "=" * 76)
    print("C — UNE RÈGLE DE DÉCISION QUI TIENT DANS LES DEUX RÉGIMES")
    print("=" * 76)
    print("\nLe régime d'incident n'est pas connu au moment de décider. Une règle")
    print("utilisable doit donc fonctionner sans savoir dans lequel on est.\n")
    pt = score_sets("partielle")
    ft = score_sets("totale")
    print(f"{'règle':<22}{'partielle : rappel / FP / préc.':>32}"
          f"{'totale : rappel / FP':>24}")
    print("-" * 78)
    for name, rule in RULES:
        mp = [measure(p, rule([x for x, _ in p])) for p in pt]
        mf = [measure(p, rule([x for x, _ in p])) for p in ft]
        pp = [x[2] for x in mp if x[2] == x[2]]
        prec_s = f"{st.mean(pp):.0%}" if pp else "—"
        print(f"{name:<22}"
              f"{f'{st.mean(x[0] for x in mp):.1%} / {st.mean(x[1] for x in mp):.1%} / {prec_s}':>32}"
              f"{f'{st.mean(x[0] for x in mf):.1%} / {st.mean(x[1] for x in mf):.1%}':>24}")

    print("\nLecture. Le seuil fixe à 0.45 est bon en compromission totale et")
    print("inutilisable en partielle. Le seuil fixe à 0.30 fait l'inverse. La")
    print("règle du plus grand écart est parfaite en partielle et catastrophique")
    print("en totale, où le plus grand écart du nuage sépare les sources saines")
    print("du reste. Seule la règle de l'écart sous la médiane tient dans les")
    print("deux régimes, au prix d'une perte de rappel.")

    print("\n" + "=" * 76)
    print("CONCLUSION")
    print("=" * 76)
    print("\nLes 100 % de faux positifs en compromission partielle ne mesuraient")
    print("pas une faiblesse du mécanisme de propagation. Ils mesuraient l'usage")
    print("d'un seuil absolu calibré sur un régime d'incident, appliqué à un")
    print("autre où toute la distribution des scores est décalée vers le bas.")
    print("\nLe DTC produit un classement ; la règle de décision est un objet")
    print("séparé, et elle doit être relative au nuage de scores observé. Avec")
    print("la règle de l'écart sous la médiane, les faux positifs passent de")
    print("100 % à 0 % en compromission partielle et de 13.1 % à 4.1 % en")
    print("compromission totale, le rappel tombant de 90.4 % à 66.0 %.")
    print("\nCe qui reste ouvert : la règle est une heuristique, pas un")
    print("estimateur. Elle suppose que le nuage de scores contient à la fois")
    print("des données dégradées et des données saines, ce qui est faux si tout")
    print("le périmètre est touché.")


if __name__ == "__main__":
    main()
