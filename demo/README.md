# Démonstration — le DTC sur une architecture d'entreprise

**[Ouvrir la démonstration](index.html)**

Une facture traverse sept systèmes d'entreprise : ERP, Data Lake, export Excel,
pièce jointe, jeu d'entraînement IA, archive légale, tableau de bord. Une
branche CRM indépendante partage la même infrastructure sans filiation.

Trois actes :

1. **L'ERP est déclaré compromis.** Aucune donnée dérivée n'est inspectée —
   seule une preuve est attachée à la source. La défiance descend le lignage
   (−0.28 à −0.45) et épargne la branche CRM (−0.004).
2. **Une facture jamais validée se déclare fille de six sources fiables.**
   Un modèle transitif lui accorde 65 % de confiance. Le DTC, 17 %.
3. **Les deux propriétés ensemble.** Le modèle transitif accorde davantage à la
   facture fabriquée (65 %) qu'à l'actif légitime qu'il vient de dégrader
   (60 %). Le DTC détecte au moins aussi bien sans ouvrir cette porte.

## Reproduire

```bash
python3 demo_enterprise.py     # régénère demo/index.html
```

Chaque valeur affichée est calculée à l'exécution par le moteur de référence,
à partir du graphe décrit dans `demo_enterprise.py`. Aucun chiffre n'est écrit
en dur — modifier le graphe change la page.

## Portée

Cette démonstration illustre le comportement du modèle sur un scénario
reconnaissable. Elle ne constitue **pas** une validation empirique : le graphe
est construit à la main. L'évaluation avec protocole de calibration et
d'évaluation séparées se trouve dans `validate.py`, les démonstrations
formelles dans `PROPRIETES.md`, et les limites connues dans `README.md`.
