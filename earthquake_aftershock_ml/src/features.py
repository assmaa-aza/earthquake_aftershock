import argparse
import math

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

from .config import (
    CATALOG_MIN_MAGNITUDE,
    ANCHOR_MIN_MAGNITUDE,
    FUTURE_MIN_MAGNITUDE,
    HORIZON_HOURS,
    RADIUS_KM,
    RAW_CATALOG_PATH,
    TRAINING_DATASET_PATH,
)

EARTH_RADIUS_KM = 6371.0088


def load_catalog(path=RAW_CATALOG_PATH):
    df = pd.read_csv(path)
    required = {"id", "event_time_ms", "magnitude", "latitude", "longitude", "depth_km"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Colonnes manquantes dans le catalogue : {sorted(missing)}")

    for col in ["event_time_ms", "magnitude", "latitude", "longitude", "depth_km"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["id", "event_time_ms", "magnitude", "latitude", "longitude"])
    if "event_type" in df.columns:
        df = df[df["event_type"].eq("earthquake")]
    df = df.drop_duplicates(subset=["id"]).sort_values("event_time_ms").reset_index(drop=True)
    return df


def make_examples(catalog, anchor_indices=None, include_label=True):
    """
    Construit les features en n'utilisant que les événements antérieurs à l'ancre.
    Pour l'entraînement, label=1 si au moins un événement futur répond aux critères.
    Pour le scoring, include_label=False et on ne calcule pas de target.
    """
    if catalog.empty:
        raise ValueError("Catalogue vide.")

    df = catalog.copy().reset_index(drop=True)
    times = df["event_time_ms"].to_numpy(dtype=np.int64)
    mags = df["magnitude"].to_numpy(dtype=float)
    coords_rad = np.radians(df[["latitude", "longitude"]].to_numpy(dtype=float))
    tree = BallTree(coords_rad, metric="haversine")
    radius_rad = RADIUS_KM / EARTH_RADIUS_KM
    horizon_ms = HORIZON_HOURS * 60 * 60 * 1000
    one_hour_ms = 60 * 60 * 1000
    one_day_ms = 24 * one_hour_ms
    seven_days_ms = 7 * one_day_ms

    if anchor_indices is None:
        if "catalog_end_time_ms" in df.columns and df["catalog_end_time_ms"].notna().any():
            catalog_end = int(pd.to_numeric(df["catalog_end_time_ms"], errors="coerce").dropna().max())
        else:
            # Fallback prudent pour un catalogue créé manuellement.
            catalog_end = int(times.max())
        valid_end = catalog_end - horizon_ms
        anchor_indices = [
            i for i in range(len(df))
            if mags[i] >= ANCHOR_MIN_MAGNITUDE and times[i] <= valid_end
        ]

    rows = []
    for i in anchor_indices:
        t = int(times[i])
        neighbor_idx = tree.query_radius(coords_rad[i:i+1], r=radius_rad)[0]
        neighbor_idx = neighbor_idx[neighbor_idx != i]
        neighbor_times = times[neighbor_idx]
        neighbor_mags = mags[neighbor_idx]

        past_mask = neighbor_times < t
        past_times = neighbor_times[past_mask]
        past_mags = neighbor_mags[past_mask]

        # Compteurs strictement historiques : aucune donnée postérieure à l'ancre.
        recent_count_1h = int(np.sum((past_times >= t - one_hour_ms) & (past_mags >= CATALOG_MIN_MAGNITUDE)))
        recent_count_24h = int(np.sum((past_times >= t - one_day_ms) & (past_mags >= CATALOG_MIN_MAGNITUDE)))
        recent_count_7d = int(np.sum((past_times >= t - seven_days_ms) & (past_mags >= CATALOG_MIN_MAGNITUDE)))

        event_dt = pd.to_datetime(t, unit="ms", utc=True)
        hour = event_dt.hour + event_dt.minute / 60.0
        day_of_year = event_dt.dayofyear
        hour_angle = 2.0 * math.pi * hour / 24.0
        doy_angle = 2.0 * math.pi * day_of_year / 365.25

        row = {
            "event_id": str(df.iloc[i]["id"]),
            "event_time_ms": t,
            "event_time": event_dt.isoformat(),
            "magnitude": float(mags[i]),
            "depth_km": float(df.iloc[i]["depth_km"]) if pd.notna(df.iloc[i]["depth_km"]) else np.nan,
            "latitude": float(df.iloc[i]["latitude"]),
            "longitude": float(df.iloc[i]["longitude"]),
            "hour_sin": math.sin(hour_angle),
            "hour_cos": math.cos(hour_angle),
            "doy_sin": math.sin(doy_angle),
            "doy_cos": math.cos(doy_angle),
            "recent_count_1h": recent_count_1h,
            "recent_count_24h": recent_count_24h,
            "recent_count_7d": recent_count_7d,
        }

        if include_label:
            future_mask = (
                (neighbor_times > t)
                & (neighbor_times <= t + horizon_ms)
                & (neighbor_mags >= FUTURE_MIN_MAGNITUDE)
            )
            row["label"] = int(np.any(future_mask))

        rows.append(row)

    result = pd.DataFrame(rows)
    if result.empty:
        raise ValueError(
            "Aucun exemple créé. Augmentez la période historique ou vérifiez les seuils "
            "de magnitude et la couverture du catalogue."
        )
    return result


def main():
    parser = argparse.ArgumentParser(description="Construire le dataset ML des événements ultérieurs.")
    parser.add_argument("--catalog", default=str(RAW_CATALOG_PATH))
    parser.add_argument("--output", default=str(TRAINING_DATASET_PATH))
    args = parser.parse_args()

    catalog = load_catalog(args.catalog)
    dataset = make_examples(catalog, include_label=True)
    from pathlib import Path
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    dataset.to_csv(output, index=False)

    positives = int(dataset["label"].sum())
    total = len(dataset)
    print(f"Dataset sauvegardé : {output}")
    print(f"Exemples : {total:,}")
    print(f"Positifs : {positives:,} ({positives/total:.2%})")
    print(f"Négatifs : {total-positives:,} ({(total-positives)/total:.2%})")


if __name__ == "__main__":
    main()
