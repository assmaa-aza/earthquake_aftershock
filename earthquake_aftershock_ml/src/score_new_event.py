import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from pyspark.ml import PipelineModel
from pyspark.sql import SparkSession

from .config import FEATURE_COLUMNS, MODEL_PATH, RAW_CATALOG_PATH, RESULTS_DIR
from .features import make_examples


def parse_event(payload):
    event_time = pd.to_datetime(payload["time"], utc=True)
    return {
        "id": str(payload["id"]),
        "event_time_ms": int(event_time.timestamp() * 1000),
        "magnitude": float(payload["magnitude"]),
        "latitude": float(payload["latitude"]),
        "longitude": float(payload["longitude"]),
        "depth_km": float(payload.get("depth_km", float("nan"))),
        "event_type": "earthquake",
    }


def main():
    parser = argparse.ArgumentParser(description="Estimer la probabilité pour un nouvel événement.")
    parser.add_argument("--event-json", required=True, help="Chemin du JSON de l'événement courant.")
    parser.add_argument("--catalog", default=str(RAW_CATALOG_PATH), help="Catalogue historique CSV.")
    parser.add_argument("--model", default=str(MODEL_PATH), help="Dossier PipelineModel Spark.")
    parser.add_argument("--output", default=str(RESULTS_DIR / "new_event_prediction.json"))
    args = parser.parse_args()

    event_payload = json.loads(Path(args.event_json).read_text(encoding="utf-8"))
    event = parse_event(event_payload)
    history = pd.read_csv(args.catalog)

    # On ajoute l'événement courant au catalogue. make_examples calcule les compteurs
    # uniquement sur les timestamps strictement antérieurs à cet événement.
    combined = pd.concat([history, pd.DataFrame([event])], ignore_index=True)
    combined = combined.drop_duplicates(subset=["id"]).sort_values("event_time_ms").reset_index(drop=True)
    current_index = int(combined.index[combined["id"].astype(str) == event["id"]][-1])

    feature_row = make_examples(combined, anchor_indices=[current_index], include_label=False)
    spark = SparkSession.builder.appName("USGS-Aftershock-Scoring").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    model = PipelineModel.load(args.model)
    scoring_df = spark.createDataFrame(feature_row[FEATURE_COLUMNS])
    result = model.transform(scoring_df).select("prediction", "probability").first()

    probability = float(result["probability"][1])
    output = {
        "event_id": event["id"],
        "event_time": pd.to_datetime(event["event_time_ms"], unit="ms", utc=True).isoformat(),
        "magnitude": event["magnitude"],
        "latitude": event["latitude"],
        "longitude": event["longitude"],
        "probability_event_24h_50km": probability,
        "predicted_label": int(result["prediction"]),
        "radius_km": 50.0,
        "horizon_hours": 24,
        "min_future_magnitude": 2.5,
        "model_version": "rf_v1",
        "scored_at": datetime.now(timezone.utc).isoformat(),
        "warning": "Prototype de recherche; probabilité non garantie comme calibrée."
    }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
    spark.stop()


if __name__ == "__main__":
    main()
