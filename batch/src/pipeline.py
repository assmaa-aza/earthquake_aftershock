"""Lance l'ingestion USGS -> Snowflake (schéma RAW_USGS) avec dlt.

Usage :  python src/pipeline.py
"""
import dlt

from config import RAW_SCHEMA, export_dlt_env
from usgs_source import usgs_source


def main() -> None:
    export_dlt_env()
    pipeline = dlt.pipeline(
        pipeline_name="usgs_earthquakes",
        destination="snowflake",
        dataset_name=RAW_SCHEMA,
    )
    info = pipeline.run(usgs_source())
    print(info)


if __name__ == "__main__":
    main()
