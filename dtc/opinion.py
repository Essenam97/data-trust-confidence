"""
Représentation de l'état de confiance.

Formalisme repris de la logique subjective (Jøsang). Ce module ne contient
aucune contribution originale : il est là pour être cité, pas revendiqué.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .evidence import Evidence, POSITIVE, NEGATIVE

# Poids d'ignorance a priori (distribution Beta non informative)
W_PRIOR = 2.0


@dataclass(frozen=True)
class Opinion:
    """Opinion (b, d, u, a) avec b + d + u = 1."""

    b: float
    d: float
    u: float
    a: float

    def __post_init__(self) -> None:
        s = self.b + self.d + self.u
        if abs(s - 1.0) > 1e-9:
            raise ValueError(f"additivité violée : b+d+u = {s}")

    @property
    def projected(self) -> float:
        """Probabilité projetée P = b + a·u, exploitable par le PIE."""
        return self.b + self.a * self.u

    def __repr__(self) -> str:
        return (f"Opinion(b={self.b:.3f}, d={self.d:.3f}, "
                f"u={self.u:.3f}, a={self.a:.2f}, P={self.projected:.3f})")


def masses(evidences: Iterable[Evidence], t: float,
           dedup: bool = True, rho_corr: float = 1.0) -> tuple[float, float]:
    """Masses cumulées (r, s) de preuve positive et négative à l'instant t.

    Si dedup=True, les preuves partageant le même source_ref sont fusionnées
    en prenant le max plutôt que la somme, afin d'éviter le double comptage
    d'une même observation primaire rapportée par plusieurs systèmes.

    `rho_corr` traite la corrélation PARTIELLE, que la déduplication exacte ne
    voit pas : des preuves distinctes mais produites par des sources qui
    partagent une infrastructure. Au sein d'un même `cluster` et d'une même
    polarité, les preuves sont classées par masse décroissante et la k-ième
    est pondérée par rho_corr^(k−1).

      rho_corr = 1.0  indépendance complète, somme ordinaire (défaut, et
                      comportement de toutes les expériences publiées)
      rho_corr = 0.0  redondance totale : seule la plus forte compte, ce qui
                      est exactement la déduplication exacte étendue au groupe

    La masse apportée par un groupe est alors majorée par m_max/(1 − rho_corr)
    quel que soit le nombre de sources du groupe. C'est la même borne
    géométrique que celle du régime permanent, portée sur les sources au lieu
    du temps.
    """
    evidences = list(evidences)

    if dedup:
        by_ref: dict[str, Evidence] = {}
        standalone: list[Evidence] = []
        for e in evidences:
            if e.source_ref is None:
                standalone.append(e)
            else:
                key = f"{e.source_ref}|{e.polarity}"
                prev = by_ref.get(key)
                if prev is None or e.mass_at(t) > prev.mass_at(t):
                    by_ref[key] = e
        evidences = standalone + list(by_ref.values())

    if rho_corr >= 1.0:
        r = sum(e.mass_at(t) for e in evidences if e.polarity == POSITIVE)
        s = sum(e.mass_at(t) for e in evidences if e.polarity == NEGATIVE)
        return r, s

    # Escompte de corrélation : par groupe et par polarité, rendements
    # géométriquement décroissants, les preuves les plus fortes d'abord.
    totals = {POSITIVE: 0.0, NEGATIVE: 0.0}
    groups: dict[tuple, list[float]] = {}
    for e in evidences:
        m = e.mass_at(t)
        if e.cluster is None:
            totals[e.polarity] += m
        else:
            groups.setdefault((e.cluster, e.polarity), []).append(m)
    for (_cl, pol), ms in groups.items():
        ms.sort(reverse=True)
        totals[pol] += sum(m * (rho_corr ** k) for k, m in enumerate(ms))
    return totals[POSITIVE], totals[NEGATIVE]


def opinion_from_evidence(evidences: Iterable[Evidence], t: float,
                          base_rate: float, dedup: bool = True,
                          rho_corr: float = 1.0) -> Opinion:
    """Convertit un ensemble de preuves en opinion (mapping Beta standard)."""
    r, s = masses(evidences, t, dedup=dedup, rho_corr=rho_corr)
    denom = r + s + W_PRIOR
    return Opinion(b=r / denom, d=s / denom, u=W_PRIOR / denom, a=base_rate)


def discount(trust: Opinion, target: Opinion) -> Opinion:
    """Opérateur de discounting de la logique subjective.

    ω_A:B ⊗ ω_B:x — c'est le mécanisme d'HÉRITAGE de confiance utilisé comme
    baseline de comparaison. Il n'est PAS utilisé par le DTC.
    """
    p = trust.projected
    b = p * target.b
    d = p * target.d
    u = 1.0 - b - d
    return Opinion(b=b, d=d, u=u, a=target.a)
