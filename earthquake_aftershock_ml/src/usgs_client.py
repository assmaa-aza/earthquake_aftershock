import argparse
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from .config import (
    CATALOG_MIN_MAGNITUDE,
    RAW_CATALOG_PATH,
    REQUEST_LIMIT,
    REQUEST_PAUSE_SECONDS,
    USGS_QUERY_URL,
)


def to_usgs_time(value):
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def fetch_catalog(years=2, min_magnitude=2.5, start_time=None, end_time=None):
    end = end_time or datetime.now(timezone.utc)
    start = start_time or (end - timedelta(days=365 * years))

    params_base = {
        "format": "geojson",
        "starttime": to_usgs_time(start),
        "endtime": to_usgs_time(end),
        "minmagnitude": min_magnitude,
        "orderby": "time-asc",
        "limit": REQUEST_LIMIT,
    }

    session = requests.Session()
    all_rows = []
    offset = 1

    while True:
        params = dict(params_base)
        params["offset"] = offset
        response = session.get(USGS_QUERY_URL, params=params, timeout=90)
        response.raise_for_status()
        payload = response.json()
        features = payload.get("features", [])

        if not features:
            break

        for feature in features:
            props = feature.get("properties") or {}
            geometry = feature.get("geometry") or {}
            coords = geometry.get("coordinates") or []
            if len(coords) < 3:
                continue

            event_time = props.get("time")
            if event_time is None:
                continue

            all_rows.append({
                "id": feature.get("id"),
                "event_time_ms": int(event_time),
                "magnitude": props.get("mag"),
                "place": props.get("place"),
                "event_type": props.get("type"),
                "longitude": coords[0],
                "latitude": coords[1],
                "depth_km": coords[2],
                "nst": props.get("nst"),
                "gap": props.get("gap"),
                "dmin": props.get("dmin"),
                "rms": props.get("rms"),
                "mag_type": props.get("magType"),
                "status": props.get("status"),
                "source": props.get("net"),
            })

        print(f"Page offset={offset}: {len(features)} events; total={len(all_rows)}")
        if len(features) < REQUEST_LIMIT:
            break
        offset += len(features)
        time.sleep(REQUEST_PAUSE_SECONDS)

    df = pd.DataFrame(all_rows)
    if df.empty:
        raise RuntimeError("L'USGS n'a retourné aucun événement pour cette période.")

    df = df.dropna(subset=["id", "event_time_ms", "magnitude", "latitude", "longitude"])
    df = df[df["event_type"].eq("earthquake")]
    df = df[pd.to_numeric(df["magnitude"], errors="coerce") >= min_magnitude]
    df = df.drop_duplicates(subset=["id"]).sort_values("event_time_ms")
    df["event_time"] = pd.to_datetime(df["event_time_ms"], unit="ms", utc=True)
    # La borne de fin de requête définit la couverture du catalogue.
    df["catalog_end_time_ms"] = int(end.timestamp() * 1000)
    df = df.reset_index(drop=True)

    RAW_CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(RAW_CATALOG_PATH, index=False)
    print(f"Catalogue sauvegardé : {RAW_CATALOG_PATH}")
    print(f"Nombre d'événements conservés : {len(df):,}")
    print(f"Période : {df['event_time'].min()} → {df['event_time'].max()}")
    return df


def main():
    parser = argparse.ArgumentParser(description="Télécharger le catalogue historique USGS.")
    parser.add_argument("--years", type=int, default=2)
    parser.add_argument("--min-magnitude", type=float, default=CATALOG_MIN_MAGNITUDE)
    args = parser.parse_args()
    fetch_catalog(years=args.years, min_magnitude=args.min_magnitude)


if __name__ == "__main__":
    main()
