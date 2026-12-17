-- Prérequis : dataset seismic_analytics créé par Terraform, facturation activée.
CREATE TABLE IF NOT EXISTS seismic_analytics.earthquake_dashboard (
  event_id        STRING    NOT NULL,
  event_time      TIMESTAMP NOT NULL,
  place           STRING,
  latitude        FLOAT64,
  longitude       FLOAT64,
  depth_km        FLOAT64,
  magnitude       FLOAT64,
  magnitude_class STRING,
  count_1h        INT64,
  count_24h       INT64,
  count_7d        INT64,
  probability_24h FLOAT64,
  risk_level      STRING,
  label           INT64,      -- 1 observé, 0 non observé, NULL pas encore connu
  model_version   STRING,
  data_source     STRING,     -- demo | baseline | model
  updated_at      TIMESTAMP
)
PARTITION BY DATE(event_time)
CLUSTER BY risk_level;

-- Données FICTIVES pour construire le dashboard (rejouable sans doublons)
DELETE FROM seismic_analytics.earthquake_dashboard WHERE data_source = 'demo';

INSERT INTO seismic_analytics.earthquake_dashboard
SELECT
  id, TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL hours_ago HOUR), place,
  lat, lon, depth, mag,
  CASE WHEN mag < 5 THEN 'Light' WHEN mag < 6 THEN 'Moderate'
       WHEN mag < 7 THEN 'Strong' ELSE 'Major' END,
  c1, c24, c7, p,
  CASE WHEN p < 0.30 THEN 'Faible' WHEN p < 0.60 THEN 'Modéré' ELSE 'Élevé' END,
  IF(hours_ago < 24, NULL, lbl), 'demo', 'demo', CURRENT_TIMESTAMP()
FROM UNNEST([
  STRUCT<id STRING, hours_ago INT64, place STRING, lat FLOAT64, lon FLOAT64,
         depth FLOAT64, mag FLOAT64, c1 INT64, c24 INT64, c7 INT64, p FLOAT64, lbl INT64>
  ('demo_01',   2, 'DEMO - Japon',          38.30,  142.40, 35.0, 5.8, 2,  9, 21, 0.82, 1),
  ('demo_02',   8, 'DEMO - Chili',         -30.10,  -71.60, 40.0, 4.6, 0,  2,  5, 0.41, 1),
  ('demo_03',  15, 'DEMO - Maroc',          31.10,   -8.40, 12.0, 4.2, 0,  0,  1, 0.14, 0),
  ('demo_04',  30, 'DEMO - Indonésie',      -2.50,  128.90, 60.0, 5.1, 1,  4, 12, 0.55, 1),
  ('demo_05',  52, 'DEMO - Alaska',         54.80, -160.20, 25.0, 4.9, 1,  6, 18, 0.66, 1),
  ('demo_06',  75, 'DEMO - Turquie',        38.00,   37.20, 10.0, 6.3, 3, 14, 30, 0.91, 1),
  ('demo_07', 100, 'DEMO - Mexique',        16.20,  -98.00, 20.0, 4.4, 0,  1,  3, 0.27, 0),
  ('demo_08', 140, 'DEMO - Grèce',          36.50,   25.60,  8.0, 4.1, 0,  3, 16, 0.58, 0),
  ('demo_09', 200, 'DEMO - Tonga',         -20.40, -174.10,110.0, 5.4, 0,  1,  4, 0.22, 0),
  ('demo_10', 290, 'DEMO - Népal',          28.20,   84.70, 15.0, 4.7, 0,  0,  2, 0.19, 0),
  ('demo_11', 400, 'DEMO - Nouvelle-Zélande',-38.00, 177.80, 30.0, 5.0, 0, 2,  7, 0.38, 1),
  ('demo_12', 550, 'DEMO - Pérou',         -15.60,  -74.60, 45.0, 7.1, 1,  5,  8, 0.73, 1)
]);

-- Vue lue par Data Studio (ex-Looker Studio)
CREATE OR REPLACE VIEW seismic_analytics.v_earthquake_dashboard AS
SELECT
  *,
  DATE(event_time) AS event_date,
  CONCAT(CAST(latitude AS STRING), ',', CAST(longitude AS STRING)) AS location,
  CASE label WHEN 1 THEN 'Observé' WHEN 0 THEN 'Non observé' ELSE 'En attente' END AS outcome
FROM seismic_analytics.earthquake_dashboard;
