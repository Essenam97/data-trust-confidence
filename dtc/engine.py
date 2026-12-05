"""
Moteur Data Trust Confidence.

CONTRIBUTION CENTRALE : la propagation non transitive (§5).

Un changement de confiance amont ne modifie jamais l'opinion aval.
Il injecte une PREUVE bornée dans le flux d'évidence aval, laquelle est
ensuite fusionnée avec les preuves locales par le processus normal.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .evidence import Evidence, POSITIVE, NEGATIVE, make_evidence
from .graph import DRG
from .opinion import Opinion, opinion_from_evidence


@dataclass
class PropagationRecord:
    """Trace d'audit d'un événement de propagation."""
    t: float
    src: str
    dst: str
    rel: str
    delta: float
    weight: float
    depth: int


@dataclass
class DTCEngine:
    """Moteur d'évaluation dynamique de la confiance."""

    graph: DRG
    max_depth: int = 4
    dedup: bool = True

    # Atténuation par distance au foyer.
    #
    # Sans elle, gamma_m s'applique identiquement à chaque saut : une donnée
    # à trois sauts d'une source compromise est dégradée aussi fortement
    # qu'une copie directe. C'est la cause principale des faux positifs.
    #
    # Le poids injecté est multiplié par rho^depth (rho < 1), de sorte que
    # l'onde de défiance perd en intensité à mesure qu'elle s'éloigne.
    # rho = 1.0 restaure le comportement sans modulation.
    rho: float = 1.0

    # Plafonnement de la masse propagée, relatif à la masse de preuve LOCALE
    # déjà présente sur la donnée cible.
    #
    # Sans plafond, une propagation amplifiée (gamma_m eleve) écrase le signal
    # local : la variation de gamma_m selon le type de relation devient alors
    # la source dominante du classement, c'est-à-dire du bruit. Le plafond
    # borne la masse injectée à cap_ratio × (r + s + W) de la cible.
    #
    # cap_ratio = None désactive le plafonnement.
    cap_ratio: float | None = 1.0

    # Mode de tenue des preuves de propagation.
    #
    #   "accumulate" : une preuve est AJOUTÉE à chaque événement amont.
    #                  Vulnérable à la diffamation : un adversaire qui oscille
    #                  (dégrader / rétablir / dégrader) accumule une masse
    #                  négative non bornée sur les données aval.
    #
    #   "standing"   : une SEULE preuve est maintenue par arête, remplacée en
    #                  place. La masse injectée est bornée indépendamment du
    #                  nombre d'événements.
    #
    #   "standing_state" : comme "standing", mais la preuve NÉGATIVE n'est plus
    #                  fonction du dernier écart observé : son poids vaut
    #                  gamma_m × (ref_src − P_src), où ref_src est le plus haut
    #                  niveau de confiance atteint par l'amont. Lorsque l'amont
    #                  revient à son niveau, l'écart s'annule et la preuve est
    #                  retirée.
    #
    #                  Motif : dans "standing", le seuil theta est évalué AVANT
    #                  le remplacement. Un retour à la normale d'amplitude
    #                  inférieure à theta ne remplace donc rien, et la preuve
    #                  négative précédente demeure alors que l'amont est
    #                  rétabli. Mesure sur lignage réel : un adversaire qui fait
    #                  osciller une entrée en amplitude décroissante laisse
    #                  28,6 % des données aval sous le seuil de décision.
    #
    #                  Le côté positif reste gouverné par l'écart, car les
    #                  Propositions 1 et 5 sont établies sur ce mécanisme.
    #
    #   "standing_release" : comme "standing", mais un mouvement amont de signe
    #                  opposé à la preuve tenue en réduit le poids même s'il
    #                  n'atteint pas `theta`, au lieu de la laisser intacte.
    #                  Ferme l'hystérésis sans toucher aux bornes : le
    #                  mécanisme ne crée jamais de preuve, il n'en retire que.
    #                  Mode par défaut. Identique à "standing" sur toutes les
    #                  grandeurs publiées (détection, injection, diffamation,
    #                  blanchiment, compromission partielle), mesure dans
    #                  RESULTATS_HYSTERESIS.txt.
    propagation_mode: str = "standing_release"

    # Relâchement du niveau de référence utilisé par "standing_state", par
    # unité de temps. 0.0 = référence strictement monotone (plus haut niveau
    # jamais atteint). Une valeur positive laisse la référence redescendre
    # lentement, ce qui absorbe l'érosion naturelle des preuves par
    # décroissance temporelle, au prix d'un effacement progressif des
    # compromissions anciennes.
    ref_leak: float = 0.0

    # Plafond ABSOLU sur la masse de propagation POSITIVE d'une donnée.
    #
    # La Proposition 1 borne la confiance en fonction de r_x, mais r_x croît
    # avec le degré ENTRANT — que l'attaquant contrôle, puisqu'il lui suffit
    # de déclarer un grand nombre de relations vers sa donnée fabriquée.
    # Mesure : avec 50 parents la donnée franchit le seuil 0.45, avec 200
    # elle atteint 0.81.
    #
    # Ce plafond rend la borne INCONDITIONNELLE : quel que soit le nombre de
    # parents, la masse positive héritée ne peut dépasser r_cap. Une donnée
    # sans preuve propre reste alors sous
    #     P ≤ (r_cap + a·W) / (r_cap + W)
    # quel que soit le graphe déclaré autour d'elle.
    #
    # Aucune contrainte symétrique côté négatif : une donnée dont beaucoup de
    # sources sont compromises DOIT pouvoir être fortement dégradée.
    r_cap: float | None = 0.5

    evidence: dict[str, list[Evidence]] = field(default_factory=lambda: defaultdict(list))
    audit: list[PropagationRecord] = field(default_factory=list)

    # Escompte de corrélation partielle entre sources d'un même groupe.
    # 1.0 = indépendance complète (valeur de toutes les expériences publiées).
    rho_corr: float = 1.0

    # Niveau de référence par donnée, pour "standing_state".
    _ref: dict[str, float] = field(default_factory=dict, repr=False)
    _ref_t: dict[str, float] = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------

    def opinion(self, dio: str, t: float) -> Opinion:
        node = self.graph.nodes[dio]
        evs = self._capped_evidence(dio, t)
        return opinion_from_evidence(evs, t, base_rate=node.base_rate,
                                     dedup=self.dedup,
                                     rho_corr=self.rho_corr)

    def _capped_evidence(self, dio: str, t: float) -> list[Evidence]:
        """Applique le plafond absolu sur la masse de propagation positive.

        Les preuves locales ne sont jamais plafonnées : seule la masse héritée
        par propagation l'est, et uniquement du côté positif.
        """
        evs = self.evidence[dio]
        if self.r_cap is None:
            return evs

        prop_pos = [e for e in evs
                    if e.etype == "upstream_change" and e.polarity == POSITIVE]
        if not prop_pos:
            return evs

        total = sum(e.mass_at(t) for e in prop_pos)
        if total <= self.r_cap:
            return evs

        # Rééchelonnement uniforme pour ramener la somme à r_cap.
        scale = self.r_cap / total
        others = [e for e in evs
                  if not (e.etype == "upstream_change" and e.polarity == POSITIVE)]
        scaled = [Evidence(etype=e.etype, polarity=e.polarity,
                           weight=e.weight * scale, timestamp=e.timestamp,
                           kappa=e.kappa, source_ref=e.source_ref,
                           origin=e.origin, depth=e.depth)
                  for e in prop_pos]
        return others + scaled

    def projected(self, dio: str, t: float) -> float:
        return self.opinion(dio, t).projected

    # ------------------------------------------------------------------
    # Écriture
    # ------------------------------------------------------------------

    def add_evidence(self, dio: str, ev: Evidence, propagate: bool = True) -> None:
        """Ajoute une preuve locale et déclenche éventuellement la propagation."""
        t = ev.timestamp
        before = self.projected(dio, t)
        self._touch(dio, before, t)
        self.evidence[dio].append(ev)
        after = self.projected(dio, t)
        self._touch(dio, after, t)

        if propagate:
            self._propagate(dio, before, after, t, depth=0, visited={dio})

    def _touch(self, dio: str, p: float, t: float) -> None:
        """Met à jour le niveau de référence d'une donnée.

        La référence est le plus haut niveau de confiance observé, éventuellement
        relâché au taux `ref_leak`. Une dégradation ne l'abaisse donc jamais :
        c'est ce qui permet de mesurer l'écart au niveau normal plutôt que la
        dernière variation.
        """
        if self.propagation_mode != "standing_state":
            return
        prev = self._ref.get(dio)
        if prev is None:
            self._ref[dio] = p
            self._ref_t[dio] = t
            return
        if self.ref_leak > 0.0:
            dt = max(0.0, t - self._ref_t.get(dio, t))
            prev = max(p, prev - self.ref_leak * dt)
        self._ref[dio] = max(prev, p)
        self._ref_t[dio] = t

    # ------------------------------------------------------------------
    # Propagation non transitive — coeur du modèle
    # ------------------------------------------------------------------

    def _propagate(self, src: str, p_before: float, p_after: float,
                   t: float, depth: int, visited: set[str]) -> None:
        """Convertit un changement amont en preuves locales aval bornées.

        Trois garde-fous garantissent la terminaison et la non-suffisance :
          - seuil theta : les micro-variations ne propagent pas
          - facteur gamma borné : le poids injecté reste petit devant W_PRIOR
          - max_depth + visited : terminaison sur graphe cyclique
        """
        delta = p_after - p_before
        if delta == 0.0 or depth >= self.max_depth:
            return

        state_mode = self.propagation_mode == "standing_state"
        if state_mode:
            p_now = self.projected(src, t)
            # Écart au niveau de référence. Positif quand l'amont est dégradé,
            # nul quand il est à son meilleur niveau connu.
            gap = max(0.0, self._ref.get(src, p_now) - p_now)
        else:
            gap = 0.0

        for edge in self.graph.successors(src):
            dst = edge.dst
            if dst in visited:
                continue                      # anti-cycle

            pol = edge.policy
            inject = True

            if state_mode:
                if gap >= pol.theta:
                    weight = pol.gamma_m * gap
                    polarity = NEGATIVE
                elif delta >= pol.theta:
                    weight = pol.gamma_p * delta
                    polarity = POSITIVE
                else:
                    # L'amont est revenu à son niveau de référence : la preuve
                    # tenue sur cette arête n'a plus d'objet et est retirée.
                    inject = False
                    weight, polarity = 0.0, POSITIVE
            else:
                if abs(delta) < pol.theta:
                    if self.propagation_mode == "standing_release":
                        self._release(src, dst, edge, delta, t, depth, visited)
                    continue                  # sous le seuil de déclenchement
                # Asymétrie de précaution : dégradation > amélioration.
                gamma = pol.gamma_m if delta < 0 else pol.gamma_p
                weight = gamma * abs(delta)
                polarity = NEGATIVE if delta < 0 else POSITIVE

            # Atténuation par distance au foyer (rho^depth).
            weight *= self.rho ** depth

            if inject and self.cap_ratio is not None:
                from .opinion import masses, W_PRIOR
                r_l, s_l = masses(self.evidence[dst], t, dedup=self.dedup,
                                  rho_corr=self.rho_corr)
                weight = min(weight, self.cap_ratio * (r_l + s_l + W_PRIOR))

            before = self.projected(dst, t)
            self._touch(dst, before, t)

            if self.propagation_mode in ("standing", "standing_state",
                                         "standing_release"):
                # Une seule preuve de propagation par arête (src → dst) :
                # on remplace la précédente au lieu de l'accumuler.
                self.evidence[dst] = [
                    e for e in self.evidence[dst]
                    if not (e.etype == "upstream_change" and e.origin == src)
                ]

            if inject:
                self.evidence[dst].append(Evidence(
                    etype="upstream_change",
                    polarity=polarity,
                    weight=weight,
                    timestamp=t,
                    kappa=1.0,
                    origin=src,
                    depth=depth + 1,
                ))

            after = self.projected(dst, t)
            self._touch(dst, after, t)

            self.audit.append(PropagationRecord(
                t=t, src=src, dst=dst, rel=edge.rel,
                delta=delta, weight=weight, depth=depth + 1))

            if state_mode and after == before:
                continue      # rien n'a changé en aval : pas de récursion

            # Récursion : le changement AVAL peut à son tour propager,
            # mais chaque étape ré-atténue depuis la variation LOCALE réelle.
            self._propagate(dst, before, after, t,
                            depth=depth + 1, visited=visited | {dst})

    def _release(self, src: str, dst: str, edge, delta: float, t: float,
                 depth: int, visited: set[str]) -> None:
        """Relâche la preuve tenue sur une arête, sous le seuil `theta`.

        Ferme l'hystérésis du mode `standing`. Un mouvement amont de signe
        opposé à la preuve tenue, mais d'amplitude inférieure à `theta`, ne
        déclenche aucun remplacement et laisse donc la preuve intacte : l'aval
        reste dégradé alors que l'amont est rétabli.

        Ici, un tel mouvement réduit la preuve tenue du même facteur `gamma`
        qui l'a produite, et la retire si le poids devient nul. Le mécanisme ne
        crée jamais de preuve : il ne peut qu'en diminuer une, ce qui laisse
        intactes les bornes des Propositions 1, 4 et 5.
        """
        held = next((e for e in self.evidence[dst]
                     if e.etype == "upstream_change" and e.origin == src), None)
        if held is None or delta == 0.0:
            return
        opposed = (delta > 0.0 and held.polarity == NEGATIVE) \
            or (delta < 0.0 and held.polarity == POSITIVE)
        if not opposed:
            return

        pol = edge.policy
        gamma = pol.gamma_m if held.polarity == NEGATIVE else pol.gamma_p
        new_w = held.weight - gamma * abs(delta) * (self.rho ** depth)

        before = self.projected(dst, t)
        self.evidence[dst] = [e for e in self.evidence[dst] if e is not held]
        if new_w > 0.0:
            self.evidence[dst].append(Evidence(
                etype="upstream_change", polarity=held.polarity,
                weight=new_w, timestamp=t, kappa=1.0,
                origin=src, depth=held.depth))
        after = self.projected(dst, t)

        self.audit.append(PropagationRecord(
            t=t, src=src, dst=dst, rel=edge.rel, delta=delta,
            weight=max(0.0, new_w), depth=depth + 1))

        if after != before:
            self._propagate(dst, before, after, t,
                            depth=depth + 1, visited=visited | {dst})

    # ------------------------------------------------------------------
    # Introspection / audit
    # ------------------------------------------------------------------

    def explain(self, dio: str, t: float) -> dict:
        """Décomposition auditable d'une évaluation."""
        evs = self.evidence[dio]
        op = self.opinion(dio, t)
        contribs = sorted(
            ({"type": e.etype,
              "polarity": e.polarity,
              "mass": round(e.mass_at(t), 4),
              "origin": e.origin,
              "depth": e.depth} for e in evs),
            key=lambda c: -c["mass"])
        return {
            "dio": dio,
            "opinion": {"b": round(op.b, 4), "d": round(op.d, 4),
                        "u": round(op.u, 4), "a": op.a},
            "P": round(op.projected, 4),
            "n_evidence": len(evs),
            "top_contributions": contribs[:8],
        }

    def local_evidence_only(self, dio: str) -> list[Evidence]:
        """Preuves propres (hors propagation) — utile pour tester P1."""
        return [e for e in self.evidence[dio] if e.etype != "upstream_change"]
