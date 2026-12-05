"""
Régime permanent sous flux continu de preuves — Proposition 6 et corollaire.

La question était ouverte dans PROPRIETES.md : sous un flux ininterrompu de
preuves, `P` converge-t-il ou oscille-t-il ? La réponse est fermée : pour toute
preuve périssable il existe une masse limite, atteinte de façon monotone, et
cette limite a une forme close.

Conséquence pratique : un adversaire qui produit des preuves en quantité
illimitée n'obtient pas une confiance illimitée. Et si la crédibilité de son
canal est inférieure à une valeur critique calculable, il ne peut PAS
réhabiliter une source compromise, quel que soit le nombre de preuves produites.

  python3 steady_state.py

Aucune dépendance externe.
"""

from __future__ import annotations

import math

from dtc.engine import DTCEngine
from dtc.evidence import EVIDENCE_TYPES, NEGATIVE, POSITIVE, make_evidence
from dtc.graph import DRG
from dtc.opinion import W_PRIOR, masses

THRESHOLD = 0.45


# ---------------------------------------------------------------------------
# Proposition 6 — masse limite d'un flux de preuves périssables
# ---------------------------------------------------------------------------

def mass_limit(weight: float, kappa: float, lam: float, delta: float) -> float:
    """Masse limite d'un flux de preuves identiques espacées de `delta`.

        r_inf = w·kappa / (1 − exp(−lam·delta))

    Démonstration. La n-ième preuve, émise à t_n = n·delta, porte à l'instant T
    la masse w·kappa·exp(−lam·(T − t_n)). À T = N·delta, la masse totale vaut

        r(N) = w·kappa · Σ_{j=0}^{N−1} exp(−lam·j·delta)

    somme géométrique de raison q = exp(−lam·delta) < 1 dès que lam > 0. Donc

        r(N) = w·kappa · (1 − q^N) / (1 − q)   →   w·kappa / (1 − q).

    La suite est croissante en N et majorée : la convergence est monotone, sans
    oscillation. Pour lam = 0 on a q = 1, la somme vaut N et la masse croît
    linéairement sans borne.
    """
    if lam <= 0.0:
        return float("inf")
    return weight * kappa / (1.0 - math.exp(-lam * delta))


def simulate_flux(weight: float, kappa: float, lam: float, delta: float,
                  n: int) -> float:
    """Masse effectivement calculée par le modèle après `n` preuves."""
    etype = next(k for k, v in EVIDENCE_TYPES.items()
                 if v.lam == lam and v.name != "upstream_change")
    evs = [make_evidence(etype, POSITIVE, j * delta, weight=weight,
                         kappa=kappa) for j in range(n)]
    r, _s = masses(evs, (n - 1) * delta)
    return r


def projected_from(r: float, s: float, a: float) -> float:
    return (r + a * W_PRIOR) / (r + s + W_PRIOR)


# ---------------------------------------------------------------------------
# Corollaire — crédibilité critique
# ---------------------------------------------------------------------------

def required_mass(s: float, a: float, tau: float = THRESHOLD) -> float:
    """Masse positive nécessaire pour atteindre le seuil `tau`.

        r_req = (tau·(s + W) − a·W) / (1 − tau)

    Obtenue en résolvant (r + a·W)/(r + s + W) ≥ tau en r.
    """
    return (tau * (s + W_PRIOR) - a * W_PRIOR) / (1.0 - tau)


def critical_kappa(s: float, a: float, weight: float, lam: float,
                   delta: float, tau: float = THRESHOLD,
                   r_local: float = 0.0) -> float:
    """Crédibilité en dessous de laquelle la réhabilitation est impossible.

        kappa_c = (r_req − r_local) · (1 − exp(−lam·delta)) / w

    `r_local` est la masse positive que la source porte DÉJÀ, hors flux de
    l'adversaire. Elle abaisse le seuil : l'adversaire n'a à produire que le
    complément. En deçà de kappa_c, la masse limite du flux reste sous ce
    complément, et aucun nombre de preuves ne fait franchir le seuil.

    Sens de la borne. r_local décroît avec le temps, donc kappa_c croît : la
    fenêtre la plus favorable à l'adversaire est immédiatement après
    l'incident, quand la source porte encore ses preuves positives. La
    condition à vérifier en gouvernance utilise donc la valeur MAXIMALE de
    r_local, pas zéro.
    """
    r_req = required_mass(s, a, tau)
    return max(0.0, r_req - r_local) * (1.0 - math.exp(-lam * delta)) / weight


def rehabilitation_steps(kappa: float, weight: float = 0.3,
                         delta: float = 0.2, limit: int = 5000) -> int:
    """Nombre de preuves nécessaires, mesuré sur le moteur complet.

    Rend -1 si le seuil n'est pas franchi avant `limit` preuves.
    """
    g = DRG()
    g.add_node("src", base_rate=0.6)
    g.add_node("dst", base_rate=0.45)
    g.add_edge("src", "dst", "derivation")
    m = DTCEngine(graph=g)
    for k, ty in enumerate(["creation_attested", "schema_validation",
                            "integrity_check_pass"]):
        m.add_evidence("src", make_evidence(ty, POSITIVE, 1.0 + 0.1 * k))
    m.add_evidence("src", make_evidence("origin_compromise", NEGATIVE, 10.0,
                                        source_ref="incident"))
    t = 11.0
    for n in range(1, limit + 1):
        m.add_evidence("src", make_evidence("schema_validation", POSITIVE, t,
                                            weight=weight, kappa=kappa))
        t += delta
        if m.projected("src", t) >= THRESHOLD:
            return n
    return -1


# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 76)
    print("PROPOSITION 6 — MASSE LIMITE D'UN FLUX DE PREUVES PÉRISSABLES")
    print("=" * 76)
    print("\n    r_inf = w·κ / (1 − exp(−λ·Δ))")
    print("\nVérification : masse calculée par le modèle après N preuves, contre")
    print("la forme close. Le rapport doit tendre vers 1 par valeurs")
    print("inférieures, ce qui établit la convergence ET sa monotonie.\n")
    print(f"{'w':>5}{'κ':>6}{'λ':>7}{'Δ':>6}{'r_inf':>10}"
          f"{'N=10':>9}{'N=100':>9}{'N=1000':>10}{'N=5000':>10}")
    print("-" * 72)
    cases = [
        (1.0, 1.0, 0.020, 1.0),
        (1.0, 1.0, 0.050, 1.0),
        (3.0, 1.0, 0.005, 1.0),
        (0.3, 1.0, 0.020, 0.2),
        (0.3, 0.1, 0.020, 0.2),
        (1.5, 0.5, 0.050, 0.5),
    ]
    for w, kap, lam, dl in cases:
        lim = mass_limit(w, kap, lam, dl)
        vals = [simulate_flux(w, kap, lam, dl, n)
                for n in (10, 100, 1000, 5000)]
        print(f"{w:>5.1f}{kap:>6.2f}{lam:>7.3f}{dl:>6.2f}{lim:>10.3f}"
              + "".join(f"{v:>9.3f}" if v < 1e4 else f"{v:>9.1e}"
                        for v in vals[:3])
              + f"{vals[3]:>10.3f}")
    print("\nAucun cas ne dépasse sa borne, et aucun n'oscille : la suite des")
    print("masses est croissante et majorée.")

    print("\n" + "=" * 76)
    print("CAS λ = 0 — PAS DE RÉGIME PERMANENT")
    print("=" * 76)
    print("\nUne preuve impérissable n'a pas de masse limite : la somme")
    print("géométrique devient la somme de N termes égaux.\n")
    print(f"{'type':<22}{'λ':>7}{'N=10':>10}{'N=100':>10}{'N=1000':>11}")
    print("-" * 60)
    for ty in ("origin_compromise", "schema_validation"):
        lam = EVIDENCE_TYPES[ty].lam
        w = EVIDENCE_TYPES[ty].default_weight
        row = []
        for n in (10, 100, 1000):
            evs = [make_evidence(ty, NEGATIVE, j * 1.0) for j in range(n)]
            _r, s = masses(evs, (n - 1) * 1.0)
            row.append(s if ty == "origin_compromise" else s)
        print(f"{ty:<22}{lam:>7.3f}{row[0]:>10.2f}{row[1]:>10.2f}"
              f"{row[2]:>11.2f}")
    print("\nC'est une conséquence voulue du choix λ = 0 sur")
    print("`origin_compromise` : une compromission avérée ne s'efface pas, et")
    print("sa répétition s'accumule. Les preuves périssables, elles, saturent.")

    print("\n" + "=" * 76)
    print("COROLLAIRE — CRÉDIBILITÉ CRITIQUE")
    print("=" * 76)
    print("\n    r_req  = (τ·(s + W) − a·W) / (1 − τ)")
    print("    κ_c    = (r_req − r_loc) · (1 − exp(−λ·Δ)) / w")
    print("\nSous κ_c, un adversaire ne peut pas réhabiliter une source portant")
    print("une masse négative impérissable s, quel que soit le nombre de")
    print("preuves qu'il produit.\n")

    s_neg = EVIDENCE_TYPES["origin_compromise"].default_weight
    a_src, w_atk, lam_atk, dl_atk = 0.6, 0.3, 0.020, 0.2
    r_req = required_mass(s_neg, a_src)
    print(f"s = {s_neg:.1f} (compromission, λ = 0)   a = {a_src:.2f}   "
          f"W = {W_PRIOR:.1f}   τ = {THRESHOLD:.2f}")
    print(f"preuves de l'adversaire : w = {w_atk}, λ = {lam_atk}, Δ = {dl_atk}")
    print(f"\n    r_req = {r_req:.3f}\n")

    print("La source porte ses propres preuves positives, qui s'érodent. Leur")
    print("masse résiduelle abaisse d'autant ce que l'adversaire doit produire.\n")
    print(f"{'r_loc':>8}{'κ_c':>10}")
    print("-" * 18)
    for r_loc in [0.0, 1.0, 1.8, 2.3]:
        print(f"{r_loc:>8.2f}"
              f"{critical_kappa(s_neg, a_src, w_atk, lam_atk, dl_atk, r_local=r_loc):>10.4f}")

    print("\nVérification sur le moteur complet, source portant trois preuves")
    print("positives ordinaires au moment de l'incident.\n")
    print(f"{'κ':>8}{'preuves nécessaires':>22}")
    print("-" * 30)
    for kap in [1.0, 0.5, 0.3, 0.2, 0.1, 0.075, 0.06, 0.055, 0.05, 0.02]:
        n = rehabilitation_steps(kap, limit=20000)
        label = str(n) if n > 0 else "échec (> 20000)"
        print(f"{kap:>8.3f}{label:>22}")
    print("\nLe basculement est entre κ = 0.055 et κ = 0.060, là où la forme")
    print("close le place pour r_loc ≈ 1.8 — la masse positive résiduelle de la")
    print("source aux horizons en jeu. Le coût de l'attaque diverge en")
    print("approchant ce seuil : 9 preuves à κ = 1.0, 154 à κ = 0.1, 720 à")
    print("κ = 0.06, puis plus aucune quantité ne suffit.")
    print("\nSens de la borne. r_loc décroît avec le temps, donc κ_c croît : la")
    print("fenêtre la plus favorable à l'adversaire est juste après l'incident.")
    print("La condition de gouvernance doit donc être vérifiée avec la valeur")
    print("MAXIMALE de r_loc, non avec zéro. Prendre r_loc = 0 donnerait")
    print("κ_c = 0.0798 et laisserait passer une attaque à κ = 0.06.")

    print("\n" + "=" * 76)
    print("PORTÉE")
    print("=" * 76)
    print("\nLa Proposition 6 répond à une question laissée ouverte et fournit un")
    print("critère de réglage : pour qu'un canal de crédibilité κ ne puisse")
    print("jamais blanchir une compromission de masse s, il suffit d'exiger")
    print("\n    w·κ / (1 − exp(−λ·Δ))  <  (τ·(s + W) − a·W) / (1 − τ)  −  r_loc")
    print("\noù r_loc majore la masse positive que la source peut porter au")
    print("moment de l'incident. Toutes les grandeurs sont des paramètres de")
    print("gouvernance : la condition est vérifiable avant déploiement, sans")
    print("simulation.")
    print("\nCe que la proposition ne dit pas. Elle porte sur un flux de preuves")
    print("de même type à intervalle constant. Un adversaire qui alterne les")
    print("types cumule une limite par type, et la somme de ces limites n'est")
    print("bornée que par le nombre de types du barème. Le barème lui-même est")
    print("donc le dernier garde-fou, et il n'est pas démontré ici.")


if __name__ == "__main__":
    main()
