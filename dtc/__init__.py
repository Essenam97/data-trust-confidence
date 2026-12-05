"""
Data Trust Confidence — implémentation de référence.

Modèle d'évaluation dynamique de la confiance des données, fondé sur les
preuves, avec propagation non transitive sur un graphe de lignage.

Modules :
    evidence    modèle de preuve, types, décroissance temporelle typée
    opinion     opinion (b,d,u,a), mapping Beta, opérateur de discounting
    graph       graphe de relations et paramètres de politique
    engine      moteur DTC — propagation non transitive, plafonnements
    baselines   modèles de comparaison
    scenarios   générateurs de scénarios reproductibles
    importers   import de lignage réel (dbt manifest, OpenLineage)
    experiment  harnais et métriques

Propriétés démontrées : voir PROPRIETES.md
Vérification empirique : python3 proofs_check.py (P1 à P5),
                         python3 steady_state.py (P6)
Évaluation sur lignage réel : python3 real_lineage.py
"""

__version__ = "1.3.0"
