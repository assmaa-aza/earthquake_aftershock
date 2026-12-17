from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
MODELS_DIR = PROJECT_ROOT / "models"
RESULTS_DIR = PROJECT_ROOT / "results"

RAW_CATALOG_PATH = RAW_DIR / "usgs_earthquakes.csv"
TRAINING_DATASET_PATH = PROCESSED_DIR / "aftershock_training_dataset.csv"
MODEL_PATH = MODELS_DIR / "aftershock_random_forest"
METRICS_PATH = RESULTS_DIR / "metrics.json"
TEST_PREDICTIONS_PATH = RESULTS_DIR / "test_predictions.csv"

USGS_QUERY_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
DEFAULT_YEARS = 2
CATALOG_MIN_MAGNITUDE = 2.5
ANCHOR_MIN_MAGNITUDE = 4.0
FUTURE_MIN_MAGNITUDE = 2.5
RADIUS_KM = 50.0
HORIZON_HOURS = 24
REQUEST_LIMIT = 20000
REQUEST_PAUSE_SECONDS = 0.15

FEATURE_COLUMNS = [
    "magnitude",
    "depth_km",
    "latitude",
    "longitude",
    "hour_sin",
    "hour_cos",
    "doy_sin",
    "doy_cos",
    "recent_count_1h",
    "recent_count_24h",
    "recent_count_7d",
]
LABEL_COLUMN = "label"

RANDOM_FOREST_TREES = 100
RANDOM_FOREST_MAX_DEPTH = 8
RANDOM_FOREST_MAX_BINS = 32
RANDOM_SEED = 42
