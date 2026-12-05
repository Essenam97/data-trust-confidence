"""
EigenTrust fidèle (Kamvar, Schlosser, Garcia-Molina, 2003).

`baselines.EigenTrustLike` porte le nom d'EigenTrust mais s'en écarte sur trois
points, documentés dans sa docstring : il propage la défiance, il ne pondère
pas par le score local de la cible, et il n'a pas de pairs pré-approuvés. Les
AUC de la version fidèle étaient citées dans cette docstring et dans l'article
sans qu'aucun script ne les produise. Ce module corrige cela.

L'algorithme original porte sur un réseau de pairs qui s'évaluent après
transaction. Son transport sur un graphe de lignage demande trois décisions,
énoncées ici parce qu'elles déterminent le résultat :

  1. QUI ÉVALUE QUI. Une donnée `x` dérivée de `y` a « transigé » avec `y` :
     c'est donc `x` qui évalue `y`. Les évaluations remontent le lignage, et la
     confiance calculée circule de l'aval vers l'amont.

  2. VALEUR DE L'ÉVALUATION. `s_xy = r_y − s_y`, satisfaction nette moins
     insatisfaction, calculée sur les preuves LOCALES de `y`. C'est la forme
     de Kamvar et al., section 4.1.

  3. NORMALISATION. `c_xy = max(s_xy, 0) / Σ_z max(s_xz, 0)`. Le `max` est le
     point central : il écrase toute information négative. Une donnée dont
     tous les prédécesseurs sont mal notés obtient une ligne nulle, remplacée
     par le vecteur de pairs pré-approuvés `p`, comme dans l'article.

Itération : `t ← (1 − a)·Cᵀt + a·p`, avec `a = 0` sans pairs pré-approuvés.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .evidence import Evidence
from .graph import DRG
from .opinion import masses


@dataclass
class EigenTrustFaithful:
    """EigenTrust tel que publié, transporté sur un graphe de lignage."""

    graph: DRG
    iterations: int = 100
    tol: float = 1e-12
    # Poids des pairs pré-approuvés. 0.0 = aucun, comme l'algorithme de base.
    a: float = 0.0
    # DIO pré-approuvés. Vide => vecteur uniforme sur tout le graphe.
    pretrusted: tuple[str, ...] = ()

    evidence: dict[str, list[Evidence]] = field(default_factory=dict)
    _cache: dict[float, dict[str, float]] = field(default_factory=dict,
                                                  repr=False)

    name = "eigentrust_fidele"

    def add_evidence(self, dio: str, ev: Evidence) -> None:
        self.evidence.setdefault(dio, []).append(ev)
        self._cache.clear()

    def _local_net(self, dio: str, t: float) -> float:
        r, s = masses(self.evidence.get(dio, []), t)
        return r - s

    def _p_vector(self) -> dict[str, float]:
        nodes = list(self.graph.nodes)
        base = [d for d in self.pretrusted if d in self.graph.nodes] or nodes
        w = 1.0 / len(base)
        return {d: (w if d in set(base) else 0.0) for d in nodes}

    def _all(self, t: float) -> dict[str, float]:
        nodes = list(self.graph.nodes)
        p = self._p_vector()

        # Matrice C : ligne x, colonnes = prédécesseurs de x.
        c: dict[str, dict[str, float]] = {}
        for x in nodes:
            preds = [e.src for e in self.graph.predecessors(x)]
            pos = {y: max(self._local_net(y, t), 0.0) for y in preds}
            total = sum(pos.values())
            if total > 0.0:
                c[x] = {y: v / total for y, v in pos.items() if v > 0.0}
            else:
                # Ligne nulle : remplacée par p, comme dans l'article.
                c[x] = dict(p)

        trust = dict(p)
        for _ in range(self.iterations):
            nxt = {d: 0.0 for d in nodes}
            for x, row in c.items():
                tx = trust[x]
                if tx == 0.0:
                    continue
                for y, w in row.items():
                    nxt[y] += w * tx
            if self.a > 0.0:
                nxt = {d: (1.0 - self.a) * nxt[d] + self.a * p[d]
                       for d in nodes}
            total = sum(nxt.values())
            if total > 0.0:
                nxt = {d: v / total for d, v in nxt.items()}
            delta = sum(abs(nxt[d] - trust[d]) for d in nodes)
            trust = nxt
            if delta < self.tol:
                break
        return trust

    def projected(self, dio: str, t: float) -> float:
        if t not in self._cache:
            self._cache[t] = self._all(t)
        return self._cache[t][dio]
