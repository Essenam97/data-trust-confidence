**[▶ Voir la démonstration](https://essenam97.github.io/data-trust-confidence/demo/)** — le modèle sur une architecture d'entreprise, en trois actes.

# Data Trust Confidence — implémentation de référence

Implémentation exécutable et reproductible du modèle DTC, avec trois modèles
de comparaison, un protocole de validation à jeux séparés, la vérification des
propriétés formelles et des scénarios adverses.

Aucune dépendance externe (bibliothèque standard Python uniquement).

```bash
python3 validate.py        # protocole principal — calibration / évaluation séparées
python3 proofs_check.py    # vérification empirique des propositions 1, 2, 3
python3 adversarial.py     # scénarios défavorables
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
dtc                       0.957           0.009              0 %       14.7 %
```

Contrôle de surajustement : écart calibration/évaluation +0.017 — négligeable, sur des topologies (profondeur,
ramification, nombre de sources) tirées aléatoirement et jamais vues.

Les modèles non propagatifs sont immunisés contre l'injection mais détectent
mal. Le modèle transitif détecte parfaitement mais accorde 0.578 de confiance à
une donnée entièrement fabriquée — précisément le vecteur d'attaque que
l'architecture cherche à fermer.

**Le DTC atteint 97 % du pouvoir de détection du modèle transitif tout en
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
mérite indépendant — il porte les données saines à 0.696 alors que leurs
preuves propres n'en justifient que 0.611. Il les **gonfle** par héritage,
exactement le mécanisme qui lui donne 0.578 d'uplift d'injection.

> **Point important pour la rédaction.** L'avantage apparent d'EigenTrust sur
> les faux positifs et sa vulnérabilité à l'injection sont le *même phénomène*
> vu sous deux angles. La comparaison brute des taux de faux positifs est
> trompeuse et doit être présentée avec cette mise en garde.

---

## Scénarios adverses

**Compromission partielle** (seules 40 % des données issues de la source sont
touchées) — cas délibérément défavorable à toute propagation, le lignage ne
suffisant plus à discriminer.

Sans plafonnement, le DTC s'effondrait à AUC 0.555, *sous* `static` (0.788) :
la masse propagée écrasait le signal local, et la variation de `γ⁻` selon le
type de relation devenait la source dominante du classement — du bruit.

Correction retenue : plafonner la masse injectée à `cap_ratio × (r + s + W)` de
la cible. Avec `cap_ratio = 1.0`, sur seeds disjoints de la calibration :

```
modèle          AUC     faux positifs
static        0.779             0.0 %
eigentrust    0.779           100.0 %
dtc           0.771           100.0 %
```

Quasi-parité rétablie. Les 100 % de faux positifs restent une limite réelle :
toutes les données de la source passent sous le seuil, même si leur
*classement* demeure correct.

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

## Limites à reconnaître

À énoncer explicitement dans toute publication.

1. **L'AUC de 1.000 d'EigenTrust est un artefact du scénario principal.** Une
   racine compromise dont toute la descendance est affectée est exactement la
   structure que la propagation transitive est conçue pour trouver. Cela
   valorise la quasi-parité du DTC mais interdit toute conclusion générale.

2. **Données entièrement synthétiques.** Aucune validation sur un lignage réel.

3. **`discounting` n'est pas vulnérable à l'injection** dans cette
   implémentation, l'opérateur étant multiplicatif. Le DTC ne le surpasse donc
   que sur la détection, pas sur les deux axes.

4. **La corrélation partielle entre sources n'est pas traitée** — seule la
   duplication exacte l'est, par déduplication sur `source_ref`.

5. **Faux positifs à 14.7 %** en compromission totale, contre 0 % pour
   EigenTrust — voir la mise en garde ci-dessus sur l'interprétation de ce
   chiffre.

6. **Nombreux paramètres** (`γ`, `θ`, `λ`, `a_base`, `cap_ratio`). Seuls `γ⁻`,
   `ρ` et `cap_ratio` ont fait l'objet d'un balayage.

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
  scenarios.py   4 générateurs de scénarios reproductibles
  experiment.py  harnais et métriques

validate.py         protocole principal, jeux séparés
proofs_check.py     vérification des propositions 1, 2, 3
adversarial.py      compromission partielle, révélation tardive
run_experiment.py   exécution rapide
sweep.py            balayage du facteur d'atténuation
PROPRIETES.md       démonstrations formelles
```

---

## Reste à faire

- [x] Séparer calibration et évaluation
- [x] Preuves formelles de P1, P2, P3
- [x] Scénarios adverses
- [x] Borne face à un adversaire contrôlant la fréquence des événements amont
      — fait, Proposition 4 (mode `standing`)
- [x] Borne inconditionnelle sur `r_x` côté **positif** — fait, Proposition 5
- [ ] Réduire les faux positifs en compromission partielle
- [ ] Sensibilité à `θ_ρ` et `λ_τ`
- [ ] Validation sur un lignage réel (Apache Atlas, OpenLineage)
