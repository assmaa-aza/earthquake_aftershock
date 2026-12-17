-- Schéma conseillé pour une table BigQuery séparée : usgs_data.earthquake_predictions
CREATE TABLE IF NOT EXISTS `YOUR_GCP_PROJECT.usgs_data.earthquake_predictions` (
  event_id STRING NOT NULL,
  event_time TIMESTAMP,
  magnitude FLOAT64,
  latitude FLOAT64,
  longitude FLOAT64,
  probability_event_24h_50km FLOAT64,
  predicted_label INT64,
  radius_km FLOAT64,
  horizon_hours INT64,
  min_future_magnitude FLOAT64,
  model_version STRING,
  scored_at TIMESTAMP
)
PARTITION BY DATE(event_time)
CLUSTER BY event_id;
