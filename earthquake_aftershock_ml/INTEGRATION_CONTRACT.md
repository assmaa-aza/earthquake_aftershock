# Contrat d'intégration avec les autres membres

## Ce que la partie ML livre

1. Catalogue historique USGS normalisé (`id`, `event_time_ms`, `magnitude`, `latitude`, `longitude`, `depth_km`).
2. Dataset supervisé avec features et `label`.
3. PipelineModel Spark MLlib sauvegardé.
4. Métriques de test chronologique.
5. Script de scoring batch pour vérifier qu'un nouvel événement peut être scoré.
6. Contrat de sortie destiné à BigQuery.

## Ce que le membre Streaming doit fournir

Pour chaque événement reçu de Kafka :
- son identifiant USGS ;
- son timestamp UTC ;
- magnitude, latitude, longitude, profondeur ;
- les événements précédents disponibles dans le rayon de 50 km pour calculer les compteurs 1h/24h/7j.

Les mêmes règles de features que dans `src/features.py` doivent être appliquées. Ne pas calculer les features à partir d'événements futurs.

## Sortie à écrire dans BigQuery

Table suggérée : `usgs_data.earthquake_predictions`.

Le SQL de création est dans `bigquery_output_schema.sql`.

## Important pour Spark Structured Streaming

Ne pas charger/entraîner le modèle pour chaque ligne et ne pas lancer l'entraînement dans `foreachBatch`. Charger le PipelineModel une fois dans le processus de scoring ou gérer son chargement à l'échelle du batch, puis réutiliser le modèle.

Le calcul des compteurs historiques en streaming nécessite une stratégie d'état : mémoire structurée Spark avec watermark/stateful aggregation, ou interrogation d'un stockage d'événements récents. Cette partie doit être convenue avec le responsable du consumer avant de modifier `spark_consumer.py`.

## Airflow

Le DAG existant du dépôt orchestre actuellement DLT puis dbt. L'entraînement ML peut être ajouté comme branche/tâche séparée après l'actualisation du catalogue historique, mais il ne faut pas coupler le scoring de chaque micro-batch à un entraînement.
