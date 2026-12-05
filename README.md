# Data Trust Confidence — implémentation de référence

Implémentation exécutable et reproductible du modèle DTC, avec trois modèles
de comparaison, un protocole de validation à jeux séparés, la vérification des
propriétés formelles et des scénarios adverses.

Aucune dépendance externe (bibliothèque standard Python uniquement).

```bash
python3 validate.py        # protocole principal — calibration / évaluation séparées
python3 proofs_check.py    # vérification empirique des propositions 1, 2, 3
python3 adversarial.py     # scénarios défavorables
python3 real_lineage.py    # évaluation sur trois lignages réels importés
python3 sensitivity.py     # sensibilité à θ, λ et au taux de base
python3 hysteresis.py      # hystérésis du mode standing, mise en évidence et correction
python3 steady_state.py    # régime permanent (P6) et crédibilité critique
python3 credibility.py     # effet du facteur kappa
python3 correlation.py     # sources partiellement corrélées
python3 partial_fp.py      # faux positifs en compromission partielle
python3 eigentrust_check.py # EigenTrust fidèle contre la baseline du dépôt
python3 run_experiment.py  # exécution rapide sur un jeu unique
python3 sweep.py           # balayage du facteur d'atténuation
```

---

## Ce que fait ce code

Le DTC évalue dynamiquement la confiance accordée à une donnée dans un graphe
de lignage. Sa particularité tient à un mécanisme unique : **la propagation non
transitive**.

Un changement de confiance amont ne modifie **jamais** l'opinion aval. Il
injecte une *preuve bornée* dans le flux d'évidence aval, qui est ensuite
fusionnée avec les preuves locales par le processus ordinaire. Il n'y a jamais
d'héritage d'opinion.

---

## Résultat principal

Deux propriétés sont recherchées simultanément :

- **Détection** — quand une source est compromise, la défiance atteint-elle sa
  descendance ? (AUC : probabilité qu'une donnée affectée reçoive un score
  inférieur à une donnée saine)
- **Résistance à l'injection** — une donnée fabriquée, sans aucune preuve
  propre, déclarée dérivée d'une source hautement fiable, gagne-t-elle de la
  confiance par sa seule ascendance ? (*uplift*)

**Résultats sur 20 graphes tenus à l'écart** — paramètres calibrés sur 10
graphes disjoints puis gelés :

```
modèle          détection (AUC ↑)   injection (↓)   diffamation (↓)   faux pos.
--------------------------------------------------------------------------------
static                    0.610           0.000              0 %        9.8 %
discounting               0.702           0.000              0 %        9.8 %
eigentrust                1.000           0.578              0 %        0.0 %
dtc                       0.957           0.009              0 %       13.1 %
```

Contrôle de surajustement : AUC 0.989 en calibration contre 0.957 en
évaluation, soit un écart de +0.032 — négligeable, sur des topologies (profondeur,
ramification, nombre de sources) tirées aléatoirement et jamais vues.

Les modèles non propagatifs sont immunisés contre l'injection mais détectent
mal. Le modèle transitif détecte parfaitement mais accorde 0.578 de confiance à
une donnée entièrement fabriquée — précisément le vecteur d'attaque que
l'architecture cherche à fermer.

La ligne `eigentrust` est une baseline transitive **renforcée**, pas
EigenTrust : la normalisation de Kamvar et al. écrase l'information négative,
donc l'algorithme original ne peut structurellement pas propager la défiance.
L'implémentation fidèle est dans `dtc/eigentrust.py` et mesure AUC 0.526
(écart-type 0.033) sur le même jeu d'évaluation, soit le niveau du hasard ;
avec pairs pré-approuvés, 0.500 exactement. Reproductible par
`python3 eigentrust_check.py`. Le nom `eigentrust` est conservé dans le code
pour la continuité des résultats, mais ne doit pas être employé tel quel dans
une publication.

**Le DTC atteint 96 % du pouvoir de détection du modèle transitif tout en
conservant une résistance à l'injection comparable aux modèles non
propagatifs.** Aucune baseline n'occupe ce point.

---

## Le mécanisme qui rend ce résultat possible

Principal enseignement de l'expérimentation, non anticipé lors de la
formalisation initiale.

Les deux facteurs d'atténuation gouvernent des propriétés **disjointes** :

| Facteur | Gouverne | Contrainte |
|---|---|---|
| `γ⁺` (propagation positive) | résistance à l'injection | **doit** rester petit devant `W = 2` |
| `γ⁻` (propagation négative) | pouvoir de détection | **peut** être grand sans effet sur l'injection |

Vérification (`proofs_check.py`) : `γ⁻` multiplié par **256** laisse la
confiance de la donnée fabriquée strictement inchangée — variation mesurée
`0.00e+00`. La démonstration figure en Proposition 3 de `PROPRIETES.md`.

L'asymétrie `γ⁻ ≫ γ⁺` n'est donc pas une heuristique de précaution ajoutée
après coup : c'est le mécanisme structurel qui rend les deux objectifs
simultanément atteignables. Les modèles transitifs ne peuvent pas l'exploiter,
leur opérateur de propagation étant symétrique en polarité.

---

## Propriétés démontrées

Démonstrations complètes dans `PROPRIETES.md`, corroborées empiriquement par
`proofs_check.py`.

| | Énoncé | Statut |
|---|---|---|
| **P1** | Une donnée sans preuve propre est bornée par `P ≤ (r + a·W)/(r + W)` | démontrée, borne vérifiée |
| **P2** | Terminaison sur graphe **cyclique**, en `O(Δ^δmax)` | démontrée, vérifiée jusqu'à n=500 |
| **P3** | `γ⁻` n'affecte pas la borne de P1 | démontrée, vérifiée à `γ⁻ ×256` |
| **P4** | Masse de propagation bornée par le degré entrant, **indépendamment du nombre d'attaques** | démontrée, vérifiée jusqu'à N=32 |
| **P5** | Non-suffisance **inconditionnelle** : borne indépendante du degré entrant **et** du nombre d'événements | démontrée, vérifiée jusqu'à k=500 |
| **P6** | Régime permanent : la masse d'un flux de preuves périssables converge de façon monotone vers `w·κ/(1 − e^{−λΔ})` | démontrée, vérifiée jusqu'à N=5000 |

La réserve qui pesait sur P1 est levée par P5. La borne est désormais
inconditionnelle : ni le nombre de relations déclarées, ni le nombre
d'événements amont ne permettent de la franchir.

Les deux polarités sont maintenant protégées symétriquement — P4 côté négatif
(diffamation), P5 côté positif (blanchiment) — sans que la protection d'un
côté n'affaiblisse la capacité de l'autre.

---

## Résultats négatifs

Documentés parce qu'ils font partie du travail, et parce qu'un lecteur qui les
découvre seul cesse de faire confiance au reste.

**Modulation par la distance au foyer — hypothèse réfutée.** Atténuer le poids
injecté par `ρ^depth` devait réduire les faux positifs. Le balayage montre que
`ρ` dégrade la détection bien plus vite qu'il ne réduit les faux positifs ; le
meilleur point admissible reste `ρ = 1.0`, sans modulation. Le paramètre est
conservé (valeur neutre) pour que le résultat reste reproductible.

**Diagnostic associé.** Les faux positifs ne viennent pas de la propagation :
`static` ne propage rien et en affiche déjà 9.8 %. C'est un plancher
intrinsèque aux preuves locales. Surtout, le 0 % d'EigenTrust n'est pas un
mérite indépendant — il porte les données saines à 0.695 alors que leurs
preuves propres n'en justifient que 0.612. Il les **gonfle** par héritage,
exactement le mécanisme qui lui donne 0.578 d'uplift d'injection.

> **Point important pour la rédaction.** L'avantage apparent d'EigenTrust sur
> les faux positifs et sa vulnérabilité à l'injection sont le *même phénomène*
> vu sous deux angles. La comparaison brute des taux de faux positifs est
> trompeuse et doit être présentée avec cette mise en garde.

---

## Évaluation sur lignage réel

Trois graphes importés sans retouche depuis des artefacts de plateformes de
données publiques : deux projets dbt (`manifest.json` produit par `dbt parse`)
et un flux d'événements OpenLineage. Provenance, commits et procédure de
régénération dans `lineage/README.md`. Détail des mesures dans
`RESULTATS_LIGNAGE_REEL.txt`.

Rien n'est saisi à la main. Les arêtes viennent du graphe de dépendances de la
plateforme. Les cinq types de relations, qui ne figurent dans aucun des deux
formats, sont inférés du SQL enregistré par la plateforme. La densité de preuve
locale vient des tests que les équipes ont réellement écrits : un modèle couvert
par six tests reçoit six preuves, un modèle sans test n'en reçoit aucune.

Topologie mesurée :

| | nœuds | arêtes | profondeur | entrées | preuves / nœud |
|---|---|---|---|---|---|
| jaffle shop (classique) | 8 | 8 | 2 | 3 | 3.62 |
| jaffle shop (3.0) | 19 | 17 | 4 | 7 | 2.58 |
| OpenLineage food delivery | 13 | 13 | 4 | 8 | 2.08 |

**Compromission** — chaque point d'entrée est compromis à son tour, 17 cas au
total, sa descendance servant de vérité terrain :

```
modèle          AUC moy.   écart-type     min   faux pos.   marge
-----------------------------------------------------------------
static             0.468        0.253   0.200       0.0 %   0.108
discounting        0.947        0.067   0.829       0.0 %   0.170
transitif          0.978        0.040   0.871       0.0 %   0.200
dtc                1.000        0.000   1.000       0.0 %   0.361
```

La marge est l'écart des moyennes de `P` entre population saine et population
affectée ; elle sépare des modèles que l'AUC ne distingue plus.

À noter : `static` descend à 0.228 sur le graphe OpenLineage, soit **sous le
hasard**. Les données dérivées y portent moins de preuves locales que les
entrées, donc un modèle qui ignore le lignage classe la descendance d'une source
compromise au-dessus des données saines. C'est un argument pour la propagation
qui ne pouvait pas apparaître sur les graphes synthétiques, où la densité de
preuve est homogène par construction.

**Injection** — une donnée fabriquée déclarée issue de toutes les données
réelles du graphe, sans aucune preuve propre. Le modèle transitif lui accorde
+0.226 de confiance par la seule ascendance, le DTC entre +0.016 et +0.044. Le
front de Pareto obtenu sur données synthétiques tient sur du lignage réel.

**Diffamation** — impulsions appariées sur l'entrée de plus fort rayonnement,
aucune donnée aval compromise. Le taux de blocage ne croît pas avec le nombre
d'impulsions : 0 % à 6, 20 et 50 impulsions sur les deux projets dbt, 8.3 % à 6
impulsions puis 0 % à 20 et 50 sur le graphe OpenLineage. C'est la Proposition 4
vérifiée hors du scénario qui l'a motivée.

**Ce que le lignage réel n'a pas confirmé.** Le typage des relations inféré du
SQL ne change pas le résultat : en forçant toutes les arêtes à `derivation`,
l'AUC est identique et la marge varie de +0.002. Ces graphes sont trop peu
profonds (2 à 4) pour que le barème à cinq niveaux ait un effet mesurable. Le
barème reste justifié par construction, pas par cette mesure.

**Ce que le lignage réel a révélé.** Le mode `standing` évalue le seuil `θ`
*avant* de remplacer la preuve tenue sur l'arête. Un retour à la normale
d'amplitude inférieure à `θ` ne remplace donc rien, et la preuve négative
précédente demeure alors que l'amont est rétabli. Une variante corrigeant ce
point a été implémentée (`propagation_mode="standing_state"`, poids négatif
indexé sur l'écart au plus haut niveau atteint) : elle est **plus mauvaise**,
11 % à 43 % des données aval restant bloquées, parce qu'une baisse durable de
l'amont y devient un blocage permanent de l'aval. Le mode est conservé dans le
code, désactivé, comme résultat négatif.

---

## Sensibilité aux paramètres

Le balayage couvrait `γ⁻`, `ρ` et `cap_ratio` ; θ, λ et le taux de base étaient
fixés sans justification mesurée. `sensitivity.py` comble ce trou sur les 20
graphes d'évaluation, `γ⁻` gelé à ×48. Détail dans
`RESULTATS_SENSIBILITE.txt`.

**θ — seuil de déclenchement.** Le résultat tient de ×0.25 à ×2 : AUC entre
0.949 et 0.957, faux positifs entre 12.7 % et 13.1 %. À ×4 l'AUC tombe à 0.785,
à ×8 à 0.643 — soit la valeur du modèle statique. L'explication est mécanique :
au-delà de θ ≈ 0.20 la plupart des variations amont ne franchissent plus le
seuil, rien ne se propage, et le DTC dégénère vers `static`. Le barème publié
dispose donc d'un facteur 2 de marge au-dessus et 4 en dessous.

**λ — décroissance temporelle.** Plat sur deux ordres de grandeur : AUC de
0.923 (λ ×10) à 0.958 (λ ×2), avec 0.939 à λ = 0. Sans décroissance, les faux
positifs montent à 17.6 %, les preuves négatives locales ne s'effaçant jamais.
Le meilleur point de la plage est λ ×2, à 0.958 contre 0.957 pour la valeur
publiée : l'écart est d'un millième et le réglage n'a pas été changé, le jeu
d'évaluation ne devant servir à aucun choix.

**a — taux de base.** L'AUC est insensible, de 0.952 à 0.958 pour un décalage
de −0.20 à +0.20. Les faux positifs, eux, vont de 47.6 % à 1.3 %. Autrement
dit, le taux de faux positifs du DTC est pour l'essentiel déterminé par la
position du seuil de décision relativement au prior, et non par le mécanisme de
propagation. C'est la confirmation quantitative du diagnostic déjà posé : à
13.1 %, ce chiffre mesure un choix de gouvernance, pas une faiblesse du modèle.

**Grille jointe θ × λ.** Vingt réglages, aucune interaction défavorable. Les
quatre pires points sont tous à θ ×4, qui échoue déjà seul (0.779 à 0.798) ;
partout ailleurs l'AUC reste entre 0.934 et 0.958.

**Diffamation.** 0 % de données légitimes bloquées à chacun des 20 réglages, y
compris à λ = 0 et θ ×8. La Proposition 4 ne dépend donc d'aucun de ces trois
paramètres.

---

## Scénarios adverses

**Compromission partielle** (seules 40 % des données issues de la source sont
touchées) — cas délibérément défavorable à toute propagation, le lignage ne
suffisant plus à discriminer.

Sans plafonnement, le DTC s'effondrait à AUC 0.543, *sous* `static` (0.788) :
la masse propagée écrasait le signal local, et la variation de `γ⁻` selon le
type de relation devenait la source dominante du classement — du bruit.

Correction retenue : plafonner la masse injectée à `cap_ratio × (r + s + W)` de
la cible. Avec `cap_ratio = 1.0`, sur seeds disjoints de la calibration :

```
modèle          AUC     faux positifs
static        0.779             0.0 %
discounting   0.779             0.0 %
eigentrust    0.779           100.0 %
dtc           0.783           100.0 %
```

Parité rétablie, et même un léger avantage. Les 100 % de faux positifs ont
longtemps été présentés comme une limite réelle ; la section sur les faux
positifs ci-dessus montre qu'ils mesuraient un seuil transposé d'un autre
régime d'incident, et qu'une règle de décision relative les ramène à 0 %.

**Diffamation** — un adversaire contrôle une source dont dérivent 30 données
légitimes, bien attestées, qu'il ne contrôle pas. Il alterne dégradations et
rétablissements pour accumuler de la défiance en aval.

C'est la surface d'attaque créée par l'amplification `γ⁻ ≫ 1`. Elle n'existe ni
dans Biba — niveaux discrets, propagation non amplifiée — ni dans EBSL, qui
interdit tout facteur supérieur à l'unité. **Elle est propre au DTC.**

Mesure : en accumulant une preuve par événement, **2 impulsions suffisent à
bloquer 100 % des données légitimes.** En maintenant une preuve unique par
arête (mode `standing`, défaut), aucune victime n'est bloquée, quel que soit le
nombre d'impulsions ou leur amplitude — la masse propagée décroît même avec le
nombre d'attaques (0.0305 → 0.0090 de N=1 à N=32).

Coût : 0.013 d'AUC de détection. Voir Proposition 4 dans `PROPRIETES.md`.

**Blanchiment** — un adversaire introduit une donnée sans aucune preuve propre
et la rattache à un nombre croissant de sources légitimes qu'il ne contrôle pas.
C'est le pendant exact de la diffamation, côté positif.

Sans plafond absolu, **50 relations déclarées suffisaient** à faire franchir le
seuil 0.45 à une donnée jamais validée ; 200 la portaient à 0.81. Avec
`r_cap = 0.5`, la confiance sature à 0.3200 — la valeur exacte prédite par la
borne — quel que soit le nombre de parents, testé jusqu'à 500.

Coût : nul. Détection, injection et compromission partielle inchangées.

*Résultat annexe :* l'attaque par **répétition** de validations amont échoue
d'elle-même, sans plafond. La concavité de `P`, le seuil `θ` et la décroissance
se conjuguent pour que le gain *décroisse* avec le nombre d'impulsions. Dès la
troisième validation, `ΔP` passe sous le seuil et plus rien ne se propage.

**Compromission révélée tardivement** — teste `λ = 0` sur `origin_compromise`.
La défiance ne s'érode pas avec le délai, y compris à t = 50 000. Sans cela,
attendre suffirait à blanchir une donnée compromise.

---

## Hystérésis du mode `standing`, et sa correction

Défaut trouvé en portant le modèle sur du lignage réel, pas sur les scénarios
synthétiques qui l'avaient motivé. Le seuil `θ` est évalué **avant** le retrait
de la preuve tenue sur l'arête : un rétablissement amont d'amplitude inférieure
à `θ` ne déclenche aucun remplacement et laisse la preuve négative en place.

Mesure directe — l'amont est dégradé d'un coup puis rétabli par douze pas tous
inférieurs à `θ` :

```
mode                              amont                      aval
standing            0.870 → 0.489 → 0.668     0.870 → 0.435 → 0.445
standing_release    0.870 → 0.489 → 0.668     0.870 → 0.435 → 0.657
standing_state      0.870 → 0.489 → 0.668     0.870 → 0.435 → 0.453
```

Le mode `standing_release`, désormais par défaut, fait réduire la preuve tenue
par tout mouvement amont de signe opposé, même sous `θ`. Il ne crée jamais de
preuve, il n'en retire que : l'invariant d'unicité par arête sur lequel repose
P4 est préservé, et les masses bornées par P1 et P5 ne peuvent que diminuer.
Sur les sept grandeurs publiées — détection, faux positifs, injection,
diffamation, blanchiment, compromission partielle — il est **identique** à
`standing`.

Effet de bord utile : le blocage de 5.6 % à 33.3 % des données aval observé
sous dégradation par preuves non appariées disparaît. Il venait de
l'hystérésis, pas de la dégradation.

Contrepartie mesurée. Dix preuves positives sous le seuil ramènent une donnée
aval au-dessus de 0.45. Mais le même décompte réhabilite aussi la source
elle-même, indépendamment du mode : la faille est qu'une preuve bon marché pèse
autant qu'une preuve coûteuse, et son remède est `kappa`, pas le mode de
propagation. Détail dans `RESULTATS_HYSTERESIS.txt`.

---

## Crédibilité des preuves

`kappa` pondère la masse d'une preuve. Toutes les expériences publiées le
laissaient à 1.0, c'est-à-dire accordaient la même force à toute preuve quelle
qu'en soit l'origine.

Coût de la réhabilitation d'une source compromise, en nombre de preuves
positives de poids 0.3 :

```
kappa      1.0   0.5   0.3   0.2   0.1   0.075   0.06   0.055   0.05
preuves      9    18    32    53   154     285    720   échec  échec
```

Le coût ne croît pas comme `1/κ` : il **diverge** sous une valeur critique
calculable (Proposition 6 et son corollaire). En dessous, aucune quantité de
preuves ne suffit.

En revanche, une décote **uniforme** n'est pas une défense : elle réduit les
deux polarités dans le même rapport, le poids d'ignorance `W = 2` ne se
décotant pas, et les faux positifs montent de 13.1 % à 20.1 %. `kappa` n'a
d'utilité que différencié par canal.

---

## Sources partiellement corrélées

La déduplication sur `source_ref` traitait la duplication exacte. Les preuves
portent maintenant un `cluster` optionnel, et au sein d'un groupe la k-ième
preuve compte pour `ρ_corr^(k−1)`. La masse d'un groupe est alors majorée par
`m_max/(1 − ρ_corr)` quel que soit le nombre de sources.

`P` d'une donnée co-attestée par un groupe de sources corrélées, poids 3.0
chacune :

```
sources     indép.   ρ=0.7   ρ=0.5   ρ=0.3    ρ=0
      1      0.780   0.780   0.780   0.780  0.780
     10      0.966   0.906   0.862   0.825  0.780
    500      0.999   0.908   0.862   0.825  0.780
```

Sans escompte, cinq cents sources corrélées portent une donnée à 0.999. Avec
`ρ_corr = 0.7`, elle sature à 0.908 dès la dixième. Coût sur la détection au
réglage le plus défavorable : AUC de 0.957 à 0.964, faux positifs de 13.1 % à
19.0 %.

`ρ_corr` est déclaré, pas estimé : le modèle suppose la cartographie des
groupes de sources fournie.

---

## Faux positifs en compromission partielle

C'était la limite la plus lourde : 100 % des données issues d'une source
compromise passaient sous le seuil alors que 40 % seulement étaient touchées.

Ce n'est pas le mécanisme de propagation. Les distributions de scores sont
séparées, mais autour de 0.30 :

```
graphe   affectées (min/méd/max)   saines (min/méd/max)
   101     0.265 / 0.271 / 0.304    0.301 / 0.303 / 0.305
```

Le seuil 0.45 est au-dessus des **deux** distributions, donc il déclenche sur
tout le monde, et sa précision y vaut 42 % — exactement la proportion de
données réellement touchées, c'est-à-dire aucune information. À 0.30 : 58.9 %
de rappel, 0 % de faux positifs, 100 % de précision.

Le plafond `cap_ratio` n'est pas le bon levier : à 0.25 les faux positifs
partiels tombent à 0 % mais l'AUC en compromission totale chute de 0.957 à
0.824. Aucune valeur ne satisfait les deux régimes.

Une règle relative, en revanche, tient dans les deux. Le régime d'incident
n'étant pas connu au moment de décider, c'est le critère qui compte :

```
règle                  partielle : rappel / FP / préc.   totale : rappel / FP
seuil 0.45                       100.0% / 100.0% / 42%          90.4% / 13.1%
seuil 0.30                         58.9% / 0.0% / 100%           19.9% /  0.2%
plus grand écart                   58.9% / 0.0% / 100%         100.0% / 94.8%
écart sous médiane                 58.9% / 0.0% / 100%          66.0% /  4.1%
```

Le DTC produit un classement ; la règle de décision est un objet séparé et doit
être relative au nuage de scores observé. Cette règle reste une heuristique :
elle suppose que le nuage contient à la fois des données dégradées et des
données saines, ce qui est faux si tout le périmètre est touché.

---

## Limites à reconnaître

À énoncer explicitement dans toute publication.

1. **L'AUC de 1.000 d'EigenTrust est un artefact du scénario principal.** Une
   racine compromise dont toute la descendance est affectée est exactement la
   structure que la propagation transitive est conçue pour trouver. Cela
   valorise la quasi-parité du DTC mais interdit toute conclusion générale.

2. **L'évaluation statistique reste synthétique.** Les trois lignages réels
   importés comptent 8 à 19 nœuds et donnent 17 cas de compromission ; les
   lignages de production de grande taille ne sont pas publiés. Ils établissent
   que le modèle fonctionne sur des topologies qu'il n'a pas choisies, pas une
   distribution de performance.

3. **`discounting` n'est pas vulnérable à l'injection** dans cette
   implémentation, l'opérateur étant multiplicatif. Le DTC ne le surpasse donc
   que sur la détection, pas sur les deux axes.

4. **La corrélation entre sources est déclarée, pas estimée.** Le mécanisme
   borne la masse d'un groupe par `m_max/(1 − ρ_corr)`, mais `ρ_corr` et la
   composition des groupes sont des paramètres fournis. Le modèle ne détecte
   pas qu'une attestation vient d'une infrastructure déjà représentée.

5. **Faux positifs à 13.1 %** en compromission totale, contre 0 % pour
   EigenTrust — voir la mise en garde ci-dessus sur l'interprétation de ce
   chiffre. La règle de décision relative les ramène à 4.1 %, au prix du
   rappel (90.4 % à 66.0 %).

6. **Nombreux paramètres** (`γ`, `θ`, `λ`, `a_base`, `cap_ratio`). Tous ont
   maintenant été balayés sauf les poids par défaut des types de preuve et
   `max_depth`. Les cinq valeurs de θ et les onze de λ du barème sont balayées
   par un facteur commun, pas indépendamment : la forme relative du barème
   n'est pas testée.

7. **Un adversaire qui peut déclarer des preuves dégrade l'amont pour de bon.**
   En compensant chaque échec de contrôle par une preuve d'un autre type, à
   décroissance plus lente, il abaisse durablement le niveau de l'entrée
   (0.795 → 0.613 mesuré sur lignage réel). Le blocage aval a disparu avec la
   correction de l'hystérésis, mais la dérive de l'entrée demeure : elle n'est
   pas un artefact, l'amont est réellement moins bien attesté qu'avant.
   `kappa` la réduit sans l'annuler (0.613 à κ = 1.0, 0.694 à κ = 0.1).

8. **La Proposition 6 ne borne qu'un flux à type unique.** Un adversaire qui
   alterne les types de preuve cumule une limite par type ; la somme n'est
   bornée que par le nombre de types du barème, et cette borne n'est pas
   démontrée.

9. **Les poids par défaut des types de preuve n'ont pas été balayés**, ni
   `max_depth`. Ce sont les deux derniers groupes de paramètres non testés.

---

## Décisions de conception à défendre

Trois choix seront attaqués en relecture. Ils sont délibérés :

- **`λ = 0` pour `origin_compromise`** — une compromission avérée ne s'efface
  jamais par écoulement du temps. Seule une remédiation attestée peut la
  contrebalancer. Ferme l'attaque « attendre l'expiration de la mauvaise
  réputation ».

- **`γ⁻ ≫ γ⁺`** — conséquence de la Proposition 3, pas un réglage arbitraire.

- **Plafonnement relatif plutôt qu'absolu** — la masse injectée est bornée par
  la masse locale déjà présente, ce qui préserve le signal propre de la donnée.

---

## Structure

```
dtc/
  evidence.py    modèle de preuve, types, décroissance temporelle typée
  opinion.py     opinion (b,d,u,a), mapping Beta, opérateur de discounting
  graph.py       graphe de relations, paramètres calibrés, index d'adjacence
  engine.py      moteur DTC — propagation non transitive, plafonnement
  baselines.py   static / discounting / eigentrust (mémoïsés)
  scenarios.py   6 générateurs de scénarios reproductibles
  importers.py   import dbt manifest / OpenLineage, typage des relations
  eigentrust.py  EigenTrust fidèle (Kamvar et al. 2003)
  experiment.py  harnais et métriques

lineage/            trois lignages réels importés, avec leur provenance

validate.py         protocole principal, jeux séparés
proofs_check.py     vérification des propositions 1 à 5
adversarial.py      compromission partielle, révélation tardive
real_lineage.py     évaluation sur lignage réel
sensitivity.py      sensibilité à θ, λ et au taux de base
hysteresis.py       hystérésis du mode standing, et sa correction
steady_state.py     régime permanent (P6) et crédibilité critique
credibility.py      effet du facteur kappa
correlation.py      sources partiellement corrélées
partial_fp.py       faux positifs en compromission partielle
eigentrust_check.py EigenTrust fidèle, mesuré
run_experiment.py   exécution rapide
sweep.py            balayage du facteur d'atténuation
PROPRIETES.md       démonstrations formelles
```

Chaque script écrit son propre `RESULTATS_*.txt`, régénéré à chaque exécution.

---

## Reste à faire

- [x] Séparer calibration et évaluation
- [x] Preuves formelles de P1, P2, P3
- [x] Scénarios adverses
- [x] Borne face à un adversaire contrôlant la fréquence des événements amont
      — fait, Proposition 4 (mode `standing`)
- [x] Borne inconditionnelle sur `r_x` côté **positif** — fait, Proposition 5
- [x] Validation sur un lignage réel — fait, `real_lineage.py` (dbt, OpenLineage)
- [x] Sensibilité à `θ`, `λ` et au taux de base — fait, `sensitivity.py`
- [x] Corriger l'hystérésis du mode `standing` — fait, mode `standing_release`,
      après réfutation mesurée de la variante `standing_state`
- [x] Effet de `kappa` — fait, `credibility.py`
- [x] Régime permanent sous flux continu — fait, Proposition 6
- [x] Corrélation partielle entre sources — fait, `correlation.py`
- [x] Réduire les faux positifs en compromission partielle — fait,
      `partial_fp.py` : règle de décision relative, 100 % → 0 %
- [ ] Sensibilité à la **forme** des barèmes θ et λ, pas seulement à leur
      facteur d'échelle commun
- [ ] Balayer les poids par défaut des types de preuve et `max_depth`
- [ ] Borner un adversaire qui alterne les types de preuve
- [ ] Estimer `ρ_corr` depuis l'historique au lieu de le déclarer
- [ ] Faire de la règle de décision relative un estimateur, et non une
      heuristique
- [ ] Lignage réel de taille production — les grands lignages d'entreprise ne
      sont pas publiés, ce point ne dépend pas du code
