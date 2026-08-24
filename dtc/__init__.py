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
    experiment  harnais et métriques

Propriétés démontrées : voir PROPRIETES.md
Vérification empirique : python3 proofs_check.py
"""

__version__ = "1.1.0"
