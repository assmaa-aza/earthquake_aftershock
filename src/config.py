"""Configuration centrale : lit .env et prépare les variables attendues par dlt."""
import os
from dotenv import load_dotenv

load_dotenv()

USGS_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
USGS_START_DATE = os.getenv("USGS_START_DATE", "2024-01-01")
USGS_MIN_MAGNITUDE = float(os.getenv("USGS_MIN_MAGNITUDE", "2.5"))
RAW_SCHEMA = "RAW_USGS"


def export_dlt_env() -> None:
    """dlt lit ses credentials Snowflake dans des variables d'environnement
    DESTINATION__SNOWFLAKE__CREDENTIALS__*. On les construit depuis .env
    pour n'avoir qu'un seul fichier de configuration."""
    mapping = {
        "DESTINATION__SNOWFLAKE__CREDENTIALS__HOST": "SNOWFLAKE_ACCOUNT",
        "DESTINATION__SNOWFLAKE__CREDENTIALS__USERNAME": "SNOWFLAKE_USER",
        "DESTINATION__SNOWFLAKE__CREDENTIALS__PASSWORD": "SNOWFLAKE_PASSWORD",
        "DESTINATION__SNOWFLAKE__CREDENTIALS__ROLE": "SNOWFLAKE_ROLE",
        "DESTINATION__SNOWFLAKE__CREDENTIALS__WAREHOUSE": "SNOWFLAKE_WAREHOUSE",
        "DESTINATION__SNOWFLAKE__CREDENTIALS__DATABASE": "SNOWFLAKE_DATABASE",
    }
    missing = []
    for dlt_key, env_key in mapping.items():
        value = os.getenv(env_key)
        if not value:
            missing.append(env_key)
        else:
            os.environ[dlt_key] = value
    if missing:
        raise RuntimeError(f"Variables manquantes dans .env : {', '.join(missing)}")
