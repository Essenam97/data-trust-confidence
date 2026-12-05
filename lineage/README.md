# Lignages réels

Trois graphes de lignage provenant de plateformes de données publiques. Aucun
n'a été construit pour cette évaluation : chacun est lu tel que l'outil qui
l'a produit l'a écrit. Le module `dtc/importers.py` en dérive le Data
Relationship Graph, les types de relations et les preuves locales.

Les résultats obtenus sur ces trois graphes sont dans
`../RESULTATS_LIGNAGE_REEL.txt` et se reproduisent par :

    python3 real_lineage.py

## dbt-jaffle-shop-classic.manifest.json

Artefact `target/manifest.json` du projet dbt `dbt-labs/jaffle-shop-classic`,
produit par `dbt parse`.

| | |
|---|---|
| dépôt | https://github.com/dbt-labs/jaffle-shop-classic |
| commit | `fd7bfacae4f497ff044a6a0275268676bf1b64c3` (2024-04-18) |
| licence amont | Apache License 2.0 |
| outil | dbt-core 1.12.8, adaptateur duckdb 1.11.1, Python 3.13 |
| graphe obtenu | 8 nœuds, 8 arêtes, profondeur 2, 3 entrées |

Régénération :

    git clone --depth 1 https://github.com/dbt-labs/jaffle-shop-classic.git
    cd jaffle-shop-classic
    DBT_PROFILES_DIR=<dossier contenant profiles.yml> dbt parse
    cp target/manifest.json <ici>/dbt-jaffle-shop-classic.manifest.json

Le `profiles.yml` utilisé déclare une cible duckdb locale ; aucun entrepôt de
données n'est nécessaire, `dbt parse` ne lit aucune table.

## dbt-jaffle-shop-3.0.bundle.json

Même nature, mais pour le projet `dbt-labs/jaffle-shop` (version 3.0, modèles
avec couche sémantique). Ce dépôt ne porte pas de fichier de licence : son
`manifest.json`, qui contient le code SQL des modèles, n'est donc pas
redistribué ici. À sa place figure le **graphe dérivé** produit par
`dtc.importers.export_bundle` : noms des données, arêtes typées, preuves. Ni
SQL, ni code, ni schéma de colonnes.

| | |
|---|---|
| dépôt | https://github.com/dbt-labs/jaffle-shop |
| commit | `5beb145b00f5465ec759cfcdd9745e858818cf95` (2026-09-15) |
| licence amont | non déclarée dans le dépôt |
| outil | dbt-core 1.12.8, adaptateur duckdb 1.11.1, Python 3.13 |
| graphe obtenu | 19 nœuds, 17 arêtes, profondeur 4, 7 entrées |

Le bundle a été vérifié équivalent au manifest : les statistiques de
topologie, les types d'arêtes et la liste des preuves sont identiques, et les
résultats de `real_lineage.py` sont inchangés lorsqu'on substitue l'un à
l'autre.

Régénération :

    git clone --depth 1 https://github.com/dbt-labs/jaffle-shop.git
    cd jaffle-shop
    mkdir -p dbt_packages
    git clone --depth 1 https://github.com/dbt-labs/dbt-utils.git dbt_packages/dbt_utils
    git clone --depth 1 https://github.com/dbt-labs/dbt-audit-helper.git dbt_packages/audit_helper
    DBT_PROFILES_DIR=<dossier contenant profiles.yml> dbt parse --no-version-check

puis, depuis la racine du dépôt DTC :

    python3 -c "import json; from dtc.importers import from_dbt_manifest, export_bundle; \
      print(json.dumps(export_bundle(from_dbt_manifest('<chemin>/target/manifest.json')), indent=1))"

Le profil attendu par ce projet s'appelle `default`.

## openlineage-marquez-food-delivery.json

Flux d'événements OpenLineage du jeu de démonstration de Marquez, implémentation
de référence de la spécification OpenLineage. 26 événements, 13 jobs, 13 jeux
de données ; chaque job porte une facette `sql` dont la requête sert au typage
des relations.

| | |
|---|---|
| dépôt | https://github.com/MarquezProject/marquez |
| fichier amont | `docker/metadata.template.json` |
| commit | `180f37b22387146187af1ef0279e3ee1d1ccd789` (2026-04-12) |
| licence amont | Apache License 2.0 |
| graphe obtenu | 13 nœuds, 13 arêtes, profondeur 4, 8 entrées |

Régénération :

    git clone --depth 1 https://github.com/MarquezProject/marquez.git
    cp marquez/docker/metadata.template.json <ici>/openlineage-marquez-food-delivery.json

## Ce que ces graphes permettent et ce qu'ils ne permettent pas

Ils permettent de vérifier que le modèle fonctionne sur des topologies qu'il
n'a pas choisies, avec une densité de preuve dictée par les tests réellement
écrits par les équipes. Ils ferment la critique « le graphe a été dessiné pour
que le résultat sorte ».

Ils ne permettent pas d'évaluation statistique : 8 à 19 nœuds, profondeur 2 à
4, 17 cas de compromission au total. Les lignages de production de grande
taille ne sont pas publiés. L'évaluation sur 20 graphes tenus à l'écart
(`validate.py`) reste donc synthétique, et les mesures de topologie faites ici
servent à vérifier que ses paramètres de génération ne sont pas hors de portée
du réel.

Aucun des deux formats ne contient les types de relations du barème DTC : ils
sont inférés du SQL. `real_lineage.py` publie l'écart entre le typage inféré
et un typage uniforme, qui est de +0,002 sur la marge — autrement dit, sur ces
graphes, le barème ne change pas le résultat.
