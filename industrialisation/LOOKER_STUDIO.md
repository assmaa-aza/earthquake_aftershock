# Plan du dashboard (Data Studio, ex-Looker Studio)

**Source** : connecteur BigQuery > projet > `seismic_analytics` > `v_earthquake_dashboard`

## Réglages de la source
- `location` : type **Géo > Latitude, Longitude**
- `probability_24h` : **Nombre > Pourcentage**, agrégation Moyenne
- `event_date` : **Date**
- Champ calculé `Alertes élevées` : `SUM(CASE WHEN risk_level = "Élevé" THEN 1 ELSE 0 END)`
- Champ calculé `Taux observé` : `AVG(label)` (format pourcentage ; les valeurs vides sont ignorées)
- Plage de dates du rapport : `event_date`, 90 derniers jours

## Page unique « Surveillance sismique » (canevas 1200 x 900)

| Zone (x, y, l, h) | Nom | Type | Dimension | Métrique | Filtre / tri |
|---|---|---|---|---|---|
| 20,10,700,50 | Surveillance sismique : probabilité d'activité à 24 h | Texte | - | - | - |
| 20,70,280,40 | Période | Contrôle de période | event_date | - | - |
| 310,70,280,40 | Niveau de risque | Liste déroulante | risk_level | - | - |
| 600,70,280,40 | Classe de magnitude | Liste déroulante | magnitude_class | - | - |
| 890,70,290,40 | Source | Liste déroulante | data_source | - | - |
| 20,125,280,100 | Événements de référence | Tableau de données | - | Record Count | - |
| 310,125,280,100 | Probabilité moyenne 24 h | Tableau de données | - | probability_24h (AVG) | - |
| 600,125,280,100 | Alertes élevées | Tableau de données | - | Alertes élevées | - |
| 890,125,290,100 | Magnitude maximale | Tableau de données | - | magnitude (MAX) | - |
| 20,240,760,330 | Carte des séismes | Google Maps à bulles (Lieu = location, info-bulle = place) | couleur : risk_level | taille : magnitude (MAX) | - |
| 800,240,380,330 | Répartition du risque | Anneau | risk_level | Record Count | - |
| 20,585,500,140 | Événements par jour | Série temporelle | event_date | Record Count | - |
| 530,585,300,140 | Magnitudes | Histogramme à barres | magnitude_class | Record Count | - |
| 840,585,340,140 | Probabilité vs observé | Barres groupées | risk_level | probability_24h (AVG), Taux observé | outcome différent de « En attente » |
| 20,740,1160,130 | Derniers événements à surveiller | Tableau | event_time (ajouter l'heure), place, magnitude, depth_km, risk_level, outcome | probability_24h (MAX) | tri : event_time décroissant |
| 20,875,1160,20 | Estimation expérimentale, ne remplace pas une alerte officielle. | Texte | - | - | - |

## Finitions
- Couleurs de `risk_level` (Gérer les couleurs des dimensions) : Faible vert, Modéré orange, Élevé rouge.
- Activer le filtrage croisé sur la carte et l'anneau.
- Actualisation des données de la source : 1 heure.
- « Probabilité vs observé » est indicatif : l'évaluation officielle du modèle reste le jeu de test (PR-AUC, ROC-AUC, Brier).
