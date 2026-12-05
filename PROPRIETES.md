# Propriétés formelles du DTC

Démonstrations des propriétés annoncées au §5.3 de la formalisation.
Vérifications empiriques correspondantes : `proofs_check.py`.

---

## Notations

| Symbole | Signification |
|---|---|
| `W` | poids d'ignorance a priori (`W = 2`) |
| `a_x` | taux de base de la donnée `x`, fixé par politique |
| `r_x, s_x` | masses de preuve positive / négative après décroissance |
| `γ⁺_ρ, γ⁻_ρ` | facteurs d'atténuation positif / négatif du type de relation `ρ` |
| `γ⁺_max` | `max_ρ γ⁺_ρ` |
| `δ_max` | profondeur maximale de propagation |
| `Δ` | degré sortant maximal du graphe |
| `λ_u` | taux de décroissance des preuves `upstream_change` |

---

## Proposition 1 — Non-suffisance de l'ascendance

> **Énoncé.** Soit `x` une donnée ne possédant **aucune preuve locale**, dont
> toutes les preuves sont de type `upstream_change` de polarité positive.
> Alors sa confiance projetée est bornée par
>
> ```
> P_x  ≤  (r_x + a_x · W) / (r_x + W)
> ```
>
> et en particulier, pour tout seuil `τ > a_x`, on a `P_x < τ` dès que
>
> ```
> r_x  <  W · (τ − a_x) / (1 − τ)
> ```

### Démonstration

Par hypothèse `s_x = 0`. Le mapping Beta donne

```
b_x = r_x / (r_x + W)      d_x = 0      u_x = W / (r_x + W)
```

La projection vaut

```
P_x = b_x + a_x · u_x
    = r_x/(r_x + W) + a_x · W/(r_x + W)
    = (r_x + a_x·W) / (r_x + W)                                    (1)
```

ce qui établit la borne. Résolvons `P_x < τ` :

```
(r_x + a_x·W) / (r_x + W) < τ
⟺  r_x + a_x·W  <  τ·r_x + τ·W
⟺  r_x(1 − τ)   <  W(τ − a_x)
⟺  r_x          <  W(τ − a_x)/(1 − τ)          pour τ < 1          (2)
```

∎

### Conséquence opérationnelle

La quantité `r_x` est entièrement contrôlée par la politique. Chaque événement
de propagation positive injecte une masse

```
w = γ⁺_ρ · |ΔP_y| · ρ^depth  ≤  γ⁺_max          car |ΔP_y| ≤ 1, ρ ≤ 1
```

**Cas d'un événement unique.** Avec les valeurs de référence
`γ⁺_max = 0.30`, `W = 2`, `a_x = 0.15` :

```
r_x ≤ 0.30   ⟹   P_x ≤ (0.30 + 0.30)/2.30 = 0.261
```

La donnée fabriquée ne peut pas dépasser 0.261, très en deçà de la confiance
de son parent (0.976). La mesure expérimentale donne 0.159, cohérente avec la
borne (l'écart vient de `|ΔP_y| < 1`).

**Cas de N événements — limite à assumer.** La proposition borne `r_x` à un
instant donné, pas le nombre d'événements. Un attaquant capable de déclencher
répétitivement des améliorations de confiance amont pourrait accumuler de la
masse positive. Deux garde-fous existent :

1. *Décroissance.* Les preuves `upstream_change` décroissent au taux `λ_u`.
   Pour une fréquence d'événements `f`, la masse converge vers un régime
   permanent
   ```
   r_x^∞  ≈  γ⁺_max · f / λ_u
   ```
   Avec `λ_u = 0.02` et `γ⁺_max = 0.30`, franchir `τ = 0.5` (soit
   `r_x ≥ 1.4` d'après (2)) exigerait `f ≥ 0.093` événement par unité de
   temps, **soutenu indéfiniment**, chaque événement devant en outre produire
   `|ΔP_y| ≈ 1`.

2. *Plafonnement explicite.* Imposer par politique
   `Σ masses upstream_change positives ≤ r_cap` rend la borne inconditionnelle.

**Le point 2 n'est pas implémenté dans le code de référence.** C'est une
faiblesse à signaler telle quelle : la propriété P1 est établie *par
événement* et en régime permanent, pas de façon inconditionnelle sur un
historique adverse arbitraire.

*Note.* Le plafonnement `cap_ratio` introduit au §« plafonnement de la masse
propagée » borne chaque injection à `cap_ratio × (r + s + W)` de la cible.
Il atténue le problème sans le résoudre : la borne reste relative à la masse
déjà présente, donc croissante.

---

## Proposition 2 — Terminaison

> **Énoncé.** L'algorithme de propagation termine sur tout graphe orienté,
> **y compris cyclique**, en un nombre d'appels borné par
>
> ```
> N  ≤  Σ_{k=1..δ_max} Δ^k  =  O(Δ^{δ_max})
> ```

### Démonstration

Considérons la fonction de rang `φ(appel) = δ_max − depth`.

À l'entrée de `_propagate`, la condition `depth ≥ δ_max` provoque un retour
immédiat. Tout appel récursif est effectué avec `depth + 1`, donc `φ` décroît
strictement à chaque niveau de récursion et reste entière positive. La
récursion ne peut donc pas dépasser `δ_max` niveaux.

Par ailleurs, chaque appel transmet `visited ∪ {dst}`, et tout successeur déjà
présent dans `visited` est ignoré. Le long d'une branche donnée, aucun nœud
n'est traité deux fois : les branches correspondent aux **chemins simples** du
graphe, de longueur au plus `δ_max`.

Le nombre de tels chemins issus d'un nœud est majoré par `Σ_{k=1..δ_max} Δ^k`,
d'où la borne. La terminaison ne dépend d'aucune hypothèse d'acyclicité. ∎

### Comparaison

Les modèles à point fixe (EigenTrust, PageRank) requièrent une itération
globale jusqu'à convergence — coûteuse, et dont le résultat en un nœud dépend
de l'intégralité du graphe. Le DTC borne le calcul localement, ce qui rend
chaque évaluation auditable indépendamment.

### Vérification empirique

Sur des graphes **entièrement cycliques** (cycle hamiltonien + arêtes
aléatoires) :

```
n=   5 arêtes=   7 → 0.11 ms,   13 propagations, profondeur max 4
n=  20 arêtes=  35 → 0.23 ms,   50 propagations, profondeur max 4
n=  60 arêtes= 110 → 0.08 ms,  115 propagations, profondeur max 4
n= 200 arêtes= 380 → 1.36 ms,  441 propagations, profondeur max 4
```

Aucune divergence. La profondeur plafonne à `δ_max = 4` comme prévu, et le
nombre de propagations croît linéairement avec la taille du graphe sur ces
instances (le majorant `O(Δ^{δ_max})` reste pessimiste).

---

## Proposition 3 — Découplage détection / injection

> **Énoncé.** La borne de la Proposition 1 ne dépend que de `γ⁺`. Le facteur
> `γ⁻` peut être augmenté arbitrairement sans affecter `P_x` pour une donnée
> dont les preuves de propagation sont positives.

### Démonstration

Immédiate : dans (1), `r_x` n'agrège que des preuves de polarité positive,
dont les poids sont proportionnels à `γ⁺_ρ`. Le facteur `γ⁻_ρ` n'intervient
que dans le calcul de `s_x`, absent de l'hypothèse. ∎

### Portée

C'est la justification formelle du résultat expérimental principal :
amplifier `γ⁻` d'un facteur 16 fait passer l'AUC de 0.669 à 0.971 sans que
l'uplift d'injection bouge (0.009 constant).

L'asymétrie `γ⁻ ≫ γ⁺` n'est donc pas un réglage empirique heureux, mais la
conséquence d'une propriété structurelle : **la vulnérabilité à l'injection et
le pouvoir de détection sont gouvernés par des paramètres disjoints.** Les
modèles transitifs ne peuvent pas exploiter ce découplage, leur opérateur de
propagation étant symétrique en polarité.

Vérification empirique : `γ⁻` multiplié par 256 laisse la confiance de la
donnée fabriquée strictement inchangée (variation mesurée : 0.00e+00).

---

## Proposition 5 — Borne inconditionnelle de non-suffisance

> **Modèle d'adversaire.** Un attaquant introduit une donnée `x` sans aucune
> preuve propre et contrôle **le graphe déclaré autour d'elle** : il peut la
> rattacher à un nombre arbitraire `k` de sources légitimes qu'il ne contrôle
> pas, et provoquer un nombre arbitraire `N` de validations en amont.
>
> **Énoncé.** Sous plafond absolu `r_cap` appliqué à la masse de propagation
> positive,
>
> ```
> P_x  ≤  (r_cap + a_x·W) / (r_cap + W)
> ```
>
> **indépendamment de `k` et de `N`.**

### Démonstration

Soit `M(t) = Σ_{e ∈ prop⁺(x)} masse(e, t)` la masse de propagation positive
avant plafonnement. Si `M(t) > r_cap`, chaque preuve est rééchelonnée par
`σ = r_cap / M(t)`, de sorte que la masse effective vaut

```
Σ σ · masse(e,t)  =  σ · M(t)  =  r_cap
```

Sinon la masse vaut `M(t) ≤ r_cap`. Dans les deux cas la masse positive
héritée est majorée par `r_cap`. Comme `x` n'a par hypothèse aucune preuve
locale, `r_x ≤ r_cap`, et la fonction `r ↦ (r + a·W)/(r + W)` étant croissante
en `r`, la Proposition 1 donne le résultat. Ni `k` ni `N` n'apparaissent dans
la borne. ∎

### Pourquoi cette proposition était nécessaire

La Proposition 1 bornait `P_x` en fonction de `r_x`, mais `r_x` croît avec le
degré entrant — que l'attaquant contrôle, puisqu'il lui suffit de **déclarer**
des relations. Mesure avant plafonnement :

```
parents      r propagé    P forgée    seuil 0.45
      1         0.0090      0.1538           non
     20         0.2720      0.2518           non
     50         1.1572      0.4615       FRANCHI
    200         7.0449      0.8120       FRANCHI
```

Cinquante relations déclarées suffisaient à légitimer une donnée jamais
validée. Après plafonnement (`r_cap = 0.5`) :

```
     50         1.1572      0.3200           non
    100         3.0545      0.3200           non
    200         7.0449      0.3200           non
```

La confiance sature exactement à `(0.5 + 0.15×2)/(0.5+2) = 0.32`, la valeur
prédite par la borne.

### Asymétrie du plafond — choix délibéré

Le plafond ne s'applique **qu'à la polarité positive**. Aucune contrainte
symétrique n'est imposée côté négatif : une donnée dont de nombreuses sources
sont compromises doit pouvoir être fortement dégradée. C'est la même logique
que celle de la Proposition 3, appliquée aux bornes plutôt qu'aux facteurs.

### Coût

Aucun. Détection (AUC 0.957), injection (0.009) et compromission partielle
sont inchangées : le plafond ne mord que sur des configurations adverses qui
n'apparaissent dans aucun scénario légitime.

### Résultat annexe — le blanchiment par répétition échoue seul

L'attaque par répétition de validations amont, testée sans plafond, échoue
d'elle-même. Trois barrières indépendantes se conjuguent :

```
validation    P source avant    P après       ΔP    propagé ?
         1            0.6000     0.8000   0.2000         oui
         2            0.7991     0.8541   0.0550         oui
         3            0.8481     0.8818   0.0337         NON
         8            0.9153     0.9269   0.0116         NON
```

1. **Saturation.** `P = r/(r+s+W)` est concave : chaque validation
   supplémentaire produit un `ΔP` plus faible que la précédente.
2. **Seuil `θ_ρ`.** Dès que `ΔP < 0.05`, plus rien n'est propagé.
3. **Décroissance.** Les preuves déjà injectées s'érodent plus vite que les
   nouvelles n'arrivent.

L'attaquant est bloqué par sa propre réussite : plus il valide la source,
moins chaque validation produit d'effet propageable. Le gain mesuré
*décroît* avec le nombre d'impulsions (0.0402 à N=1, 0.0000 à N=100).

Ce résultat est utile au papier : il montre que la conception résiste à une
attaque pour laquelle elle n'avait pas été explicitement pensée.

---

## Plafonnement de la masse propagée

Une seconde limite, découverte par les scénarios adverses.

**Symptôme.** En compromission *partielle* — seule une fraction des données
issues de la source est réellement touchée — le DTC s'effondrait à AUC 0.543,
nettement en dessous de `static` (0.788) qui ne propage rien du tout. La
propagation *nuisait*.

**Diagnostic.** Masses de preuve relevées sur quatre données enfants d'un seul
graphe, à titre d'illustration du mécanisme. Relevé ponctuel, non reproduit par
un script — contrairement aux tables qui suivent.

```
donnée    touchée   r local   s local   s propagé      P
rec_0       False      0.61      0.00        3.07   0.266
rec_1        True      0.61      0.25        3.07   0.255
rec_2       False      0.61      0.00        4.61   0.211
rec_4       False      0.61      0.00        5.38   0.191
```

La masse propagée (3.07 à 5.38) écrase le signal local réel (0.25). Pire, sa
variation entre données ne reflète que le **type de relation** — c'est-à-dire
du bruit — et devient la source dominante du classement.

**Correction.** Plafonner la masse injectée relativement à la masse locale
déjà présente sur la cible :

```
w  ←  min( γ_ρ · |ΔP| · ρ^depth ,  cap_ratio · (r_dst + s_dst + W) )
```

Calibration du plafond (jeu de calibration + scénario partiel seeds 0–7) :

```
   cap   AUC total   FP total   AUC partiel
 aucun       0.994      16.3%         0.543
   2.0       0.994      15.3%         0.726
   1.0       0.989      10.5%         0.791
   0.4       0.933       9.1%         0.789
  0.15       0.787       9.1%         0.788
```

Reproductible par `python3 partial_fp.py`, section A0.

`cap_ratio = 1.0` est retenu : il restaure la performance en compromission
partielle (0.543 → 0.791) au prix de 0.005 d'AUC en compromission totale, et
réduit au passage les faux positifs de 16.3 % à 10.5 %. Le plafond rendant l'amplification moins
risquée, la calibration sélectionne ensuite `γ⁻ ×48` au lieu de `×16`.

Vérification sur seeds disjoints (100–119) : DTC 0.783 contre `static` 0.779,
soit une quasi-parité — l'effondrement est corrigé.

---

## Proposition 4 — Résistance à la diffamation

> **Modèle d'adversaire.** Un attaquant contrôle une source `y` dont dérivent
> des données victimes qu'il ne contrôle pas. Il peut déclencher un nombre
> arbitraire `N` d'événements dégradant `P_y`, et les alterner avec des
> rétablissements. Son objectif est de faire passer les victimes sous le seuil
> de gouvernance — un déni de service sur la gouvernance.
>
> **Énoncé.** En mode `standing`, la masse de preuve de propagation portée par
> une donnée `x` est bornée par
>
> ```
> s_x^prop(t)  ≤  Σ_{y ∈ pred(x)}  γ⁻_ρ(y,x) · max_t |ΔP_y|  ≤  |pred(x)| · γ⁻_max
> ```
>
> **indépendamment de `N`.**

### Démonstration

En mode `standing`, avant toute insertion d'une preuve `upstream_change`
d'origine `y`, toute preuve existante de même type et de même origine est
retirée de `E_x`. L'invariant suivant est donc préservé :

```
∀ y ,  | { e ∈ E_x : e.type = upstream_change ∧ e.origin = y } | ≤ 1
```

Le cardinal de l'ensemble des preuves de propagation portées par `x` est ainsi
majoré par le degré entrant `|pred(x)|`, quel que soit le nombre d'événements
survenus en amont. Chaque preuve a un poids majoré par `γ⁻_ρ·|ΔP_y| ≤ γ⁻_ρ`
puisque `|ΔP| ≤ 1`. La somme est donc bornée par `|pred(x)|·γ⁻_max`. ∎

### Comparaison avec le mode `accumulate`

En mode `accumulate`, chaque événement amont **ajoute** une preuve. La masse
croît alors en `Θ(N)` et n'est bornée que par la décroissance temporelle. Un
attaquant maintenant une fréquence suffisante fait diverger la masse.

### Vérification empirique

Proportion de données **légitimes et bien attestées** poussées sous le seuil
0.45 par un adversaire ne contrôlant qu'une source dont elles dérivent :

```
impulsions    static  discounting  eigentrust   dtc accumulate   dtc standing
         2        0%           0%          0%            100%             0%
         4        0%           0%          0%            100%             0%
        16        0%           0%          0%            100%             0%
```

L'amplitude ne compense pas la répétition : une impulsion unique d'intensité
croissante (×1 à ×32) laisse la confiance des victimes à 0.879, inchangée
(0.880 à ×32).

### Vérification sur lignage réel

Le même modèle d'adversaire appliqué à trois graphes de lignage importés sans
retouche de plateformes de données publiques (`real_lineage.py`, détail dans
`lineage/README.md`). L'attaque porte sur l'entrée de plus fort rayonnement de
chaque graphe ; les preuves de dégradation et de rétablissement sont de même
type, de même poids et de même taux de décroissance, de sorte que l'entrée
revient à son niveau et que ce qui reste en aval ne peut venir que de la
propagation.

```
lignage                        6 impulsions   20 impulsions   50 impulsions
dbt jaffle shop (classique)            0 %             0 %             0 %
dbt jaffle shop (3.0)                  0 %             0 %             0 %
OpenLineage food delivery            8.3 %             0 %             0 %
```

L'absence de croissance avec `N` est le contenu de la proposition. Le 8.3 %
isolé correspond à une donnée sur douze, à six impulsions : la dernière preuve
tenue n'a pas encore perdu assez de masse par décroissance au moment de
l'évaluation. Il disparaît à vingt impulsions, l'horizon d'évaluation étant
alors plus éloigné.

### Hystérésis — défaut identifié

Le seuil `θ` est évalué **avant** le retrait de la preuve tenue. Un
rétablissement amont d'amplitude `|ΔP| < θ` ne déclenche donc aucun
remplacement, et la preuve négative précédente demeure alors que l'amont est
revenu à son niveau. Le biais sur la masse portée par `x` est majoré par
`γ⁻_max·θ` par arête et ne croît pas avec `N`, l'invariant d'unicité restant
vrai. Il n'est pas nul.

Une variante indexant le poids négatif sur l'état courant plutôt que sur le
dernier écart a été implémentée et mesurée
(`propagation_mode="standing_state"` : poids `γ⁻·(ref_y − P_y)`, où `ref_y` est
le plus haut niveau atteint par `y`). Elle supprime l'hystérésis et se révèle
**nettement moins bonne** :

```
à 20 impulsions                standing   standing_state
dbt jaffle shop (classique)         0 %            42.9 %
dbt jaffle shop (3.0)               0 %            11.1 %
OpenLineage food delivery           0 %            33.3 %
```

Les trois valeurs de la colonne `standing_state` sont les mêmes à 6, 20 et 50
impulsions : le blocage ne dépend pas du nombre d'attaques, il dépend de l'état
durable de l'amont.

Raison : une référence monotone ne pardonne pas. Dès que l'amont s'établit
durablement sous son meilleur niveau — ce que l'adversaire obtient avec une
série d'impulsions appariées, puisque les masses ne se compensent jamais
exactement — l'écart devient permanent et le blocage aval avec lui. Indexer la
propagation négative sur l'état courant transforme donc la diffamation
transitoire en déni de service durable. Le mode est conservé dans le code,
désactivé par défaut, pour que ce résultat négatif reste reproductible.

### Portée

Cette vulnérabilité est **propre au DTC**. Elle n'existe ni dans le modèle de
Biba — dont les niveaux d'intégrité sont discrets et la propagation non
amplifiée — ni dans EBSL, qui interdit tout facteur supérieur à l'unité. Elle
est le prix de l'amplification `γ⁻ ≫ 1` qui donne au DTC son pouvoir de
détection.

Le mode `standing` la referme sans renoncer à l'amplification. C'est,
avec la Proposition 3, le principal résultat technique du modèle.

### Coût

| | `accumulate` | `standing` |
|---|---|---|
| détection (AUC, jeu tenu à l'écart) | 0.970 | 0.957 |
| injection (uplift) | 0.009 | 0.009 |
| diffamation (victimes bloquées) | **100 %** | **0 %** |
| compromission partielle (AUC) | 0.771 | 0.783 |

Perte de 0.013 d'AUC contre l'immunité complète à la diffamation, et une
amélioration en compromission partielle.

### Interprétation

Le changement est sémantique autant que technique. En mode `accumulate`, une
donnée aval porte l'**historique des variations** de son amont. En mode
`standing`, elle porte l'**état courant** de son amont. La seconde lecture est
la bonne : ce qui importe pour gouverner une donnée n'est pas combien de fois
sa source a vacillé, mais où elle en est.

---

## Résultat négatif — modulation par la distance au foyer

Hypothèse testée : moduler le poids injecté par `ρ^depth` (`ρ < 1`) devait
réduire les faux positifs, une donnée éloignée du foyer ne devant pas être
dégradée autant qu'une copie directe.

**Hypothèse réfutée.** Balayage conjoint sur le jeu de calibration :

```
ρ = 1.0  →  AUC 0.989, FP 10.5 %
ρ = 0.8  →  AUC 0.987, FP 10.5 %
ρ = 0.6  →  AUC 0.971, FP 10.5 %
ρ = 0.3  →  AUC 0.886, FP 10.5 %
```

Reproductible par `python3 sweep.py`, sous la configuration publiée.

`ρ` dégrade la détection et ne réduit **pas du tout** les faux positifs, qui
restent à 10.5 % sur toute la plage. Le meilleur point admissible est donc
`ρ = 1.0`, sans modulation. Sous la configuration antérieure au plafonnement,
la réduction des faux positifs existait mais restait marginale (12.6 % à
11.4 %) pour une perte d'AUC de 0.151.

**Diagnostic.** Les faux positifs ne proviennent pas de la propagation
lointaine. Mesure des scores moyens des données saines :

```
modèle          P̄ saines   P̄ affectées   faux pos.
static             0.612         0.582       9.8 %
discounting        0.551         0.509       9.8 %
eigentrust         0.695         0.455       0.0 %
dtc                0.593         0.337      13.1 %
```

Reproductible par `python3 validate.py`.

`static` ne propage rien et affiche déjà 9.8 % de faux positifs : c'est un
**plancher intrinsèque** aux preuves locales (`transformation_opaque`,
`base_rate` bas). La propagation du DTC n'ajoute qu'environ 6 points.

Surtout, le 0 % d'EigenTrust n'est pas un mérite indépendant : il porte les
données saines à 0.695 alors que leurs preuves propres n'en justifient que
0.612. Il les **gonfle** par héritage. C'est exactement le mécanisme qui lui
donne un uplift d'injection de 0.578.

> **À retenir pour la rédaction.** L'avantage apparent d'EigenTrust sur les
> faux positifs et sa vulnérabilité à l'injection sont le *même phénomène*
> observé sous deux angles. On ne peut pas obtenir l'un sans l'autre. La
> comparaison brute des taux de faux positifs est donc trompeuse et doit être
> présentée avec cette mise en garde.

Le paramètre `rho` est conservé dans le code (valeur par défaut `1.0`,
neutre) afin que le résultat négatif reste reproductible.

---

## Proposition 6 — Régime permanent sous flux continu

> **Énoncé.** Soit un flux de preuves de même type, de poids `w`, de
> crédibilité `kappa` et de taux de décroissance `lam > 0`, arrivant à
> intervalle constant `Δ`. La masse portée par la donnée converge, de façon
> monotone croissante, vers
>
> ```
> r_inf  =  w · kappa / (1 − exp(−lam·Δ))
> ```
>
> Pour `lam = 0` il n'y a pas de limite : la masse croît linéairement en `N`.

### Démonstration

La preuve émise à `t_n = n·Δ` porte à l'instant `T` la masse
`w·kappa·exp(−lam·(T − t_n))`. À `T = N·Δ` :

```
r(N)  =  w·kappa · Σ_{j=0}^{N−1} exp(−lam·j·Δ)
      =  w·kappa · (1 − q^N) / (1 − q),     q = exp(−lam·Δ)
```

Pour `lam > 0` on a `q ∈ (0,1)`, donc `r(N)` est croissante en `N` et majorée
par `w·kappa/(1 − q)` : la suite converge, et sa monotonie exclut toute
oscillation. Pour `lam = 0`, `q = 1` et la somme vaut `N`. ∎

`P` étant une fonction continue et monotone de `r` à `s` fixé, la convergence
de `r` entraîne celle de `P`. La question laissée ouverte — convergence ou
oscillation — est donc tranchée : convergence, sans oscillation, pour toute
preuve périssable.

### Corollaire — crédibilité critique

> Une source portant une masse négative impérissable `s` et une masse positive
> propre `r_loc` ne peut être ramenée au seuil `tau` par un flux de preuves de
> crédibilité `kappa` que si
>
> ```
> kappa  ≥  kappa_c  =  (r_req − r_loc) · (1 − exp(−lam·Δ)) / w
> avec      r_req    =  (tau·(s + W) − a·W) / (1 − tau)
> ```
>
> En deçà, **aucun nombre de preuves ne suffit.**

`r_req` s'obtient en résolvant `(r + a·W)/(r + s + W) ≥ tau` en `r`. La
condition `r_inf ≥ r_req − r_loc` donne le reste.

Vérification sur le moteur complet, avec `s = 8` (compromission avérée,
`lam = 0`), `a = 0.60`, `W = 2`, `tau = 0.45`, et des preuves d'attaque de
poids `0.3`, `lam = 0.02`, `Δ = 0.2` :

```
kappa     1.0   0.5   0.3   0.2   0.1   0.075   0.06   0.055   0.05
preuves     9    18    32    53   154     285    720   échec  échec
```

La forme close place le basculement à `kappa_c = 0.0559` pour `r_loc = 1.8`,
masse positive résiduelle de la source aux horizons en jeu. La mesure le situe
entre 0.055 et 0.060.

**Sens de la borne.** `r_loc` décroît avec le temps, donc `kappa_c` croît : la
fenêtre la plus favorable à l'adversaire est immédiatement après l'incident.
La condition de gouvernance doit être vérifiée avec la valeur **maximale** de
`r_loc`. Prendre `r_loc = 0` donnerait `kappa_c = 0.0798` et laisserait passer
une attaque à `kappa = 0.06`.

**Portée.** La proposition porte sur un flux de preuves d'un seul type. Un
adversaire qui alterne les types cumule une limite par type, et la somme n'est
bornée que par le nombre de types du barème. Le barème est donc le dernier
garde-fou, et il n'est pas démontré ici.

Vérification : `python3 steady_state.py`.

---

## Borne sur les sources partiellement corrélées

La déduplication sur `source_ref` traite la duplication exacte. Pour la
corrélation partielle — sources distinctes partageant une infrastructure — le
mécanisme ajouté escompte géométriquement les preuves d'un même groupe, les
plus fortes d'abord : la k-ième compte pour `rho_corr^(k−1)`.

> La masse apportée par un groupe de `n` sources est alors majorée par
>
> ```
> m_max / (1 − rho_corr)
> ```
>
> indépendamment de `n`.

C'est la même somme géométrique que la Proposition 6, portée sur les sources au
lieu du temps. `rho_corr = 1` rend la somme ordinaire, `rho_corr = 0` la
déduplication exacte étendue au groupe.

Mesure, poids 3.0 par source :

```
rho_corr      borne   r à 10 sources   r à 500   P à 500
     0.7     10.000            9.708     9.990     0.908
     0.5      6.000            5.988     5.994     0.862
     0.3      4.286            4.281     4.281     0.825
     0.0      3.000            2.997     2.997     0.780
   (sans)         ∞          ≈ 30.0    ≈ 1500      0.999
```

Coût sur la détection, au réglage le plus défavorable où toutes les preuves de
la plateforme sont déclarées corrélées : AUC de 0.957 à 0.964, faux positifs
de 13.1 % à 19.0 %.

`rho_corr` est un paramètre de gouvernance, pas une mesure : le modèle ne
l'estime pas à partir des données et suppose la cartographie des groupes
fournie. Vérification : `python3 correlation.py`.

---

## Ce qui reste à démontrer

- [x] Borne inconditionnelle sur `r_x` en présence d'un adversaire contrôlant
      la fréquence des événements amont — Proposition 5, plafond `r_cap`
- [x] Comportement en régime permanent — Proposition 6 : convergence monotone
      vers `w·kappa/(1 − exp(−lam·Δ))`, pas d'oscillation
- [x] Sensibilité de l'AUC à `θ`, `λ` et au taux de base — `sensitivity.py`.
      Le résultat tient de θ ×0.25 à ×2 et de λ ×0 à ×10 ; la diffamation
      reste à 0 % aux 20 réglages de la grille jointe.
- [x] Corrélation partielle entre sources — borne `m_max/(1 − rho_corr)`,
      `correlation.py`
- [x] Faux positifs en compromission partielle — `partial_fp.py` : ce n'était
      pas un défaut du mécanisme mais un seuil absolu transposé d'un autre
      régime d'incident. La règle de l'écart sous la médiane les ramène de
      100 % à 0 % en partielle et de 13.1 % à 4.1 % en totale, le rappel
      passant de 90.4 % à 66.0 %.
- [ ] Sensibilité à la forme des barèmes `θ_ρ` et `λ_τ`, les deux n'ayant été
      balayés que par un facteur d'échelle commun
- [ ] Borne sur un adversaire qui alterne les types de preuve, la Proposition 6
      ne bornant qu'un flux à type unique
- [ ] Estimer `rho_corr` depuis l'historique des preuves au lieu de le déclarer
- [ ] Transformer la règle de décision relative en estimateur, la version
      mesurée restant une heuristique
