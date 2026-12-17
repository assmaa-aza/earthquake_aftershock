"""Source dlt : événements sismiques USGS (GeoJSON) -> lignes plates.

- Extraction par fenêtres mensuelles (l'API limite à 20 000 événements/requête).
- Chargement incrémental sur le champ `updated_ms` (USGS révise des événements
  après coup : on re-récupère ceux modifiés depuis le dernier run).
- Déduplication via merge sur la clé primaire `id`.
"""
from datetime import datetime, timedelta, timezone
from typing import Iterator

import dlt
import requests

from config import USGS_MIN_MAGNITUDE, USGS_START_DATE, USGS_URL


def _month_windows(start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime]]:
    cur = start
    while cur < end:
        nxt = (cur.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield cur, min(nxt, end)
        cur = nxt


def _flatten(feature: dict) -> dict:
    p = feature["properties"]
    lon, lat, depth = (feature["geometry"]["coordinates"] + [None, None, None])[:3]
    return {
        "id": feature["id"],
        "magnitude": p.get("mag"),
        "mag_type": p.get("magType"),
        "place": p.get("place"),
        "title": p.get("title"),
        "event_time_ms": p.get("time"),
        "updated_ms": p.get("updated"),
        "longitude": lon,
        "latitude": lat,
        "depth_km": depth,
        "alert": p.get("alert"),
        "tsunami": p.get("tsunami"),
        "status": p.get("status"),
        "sig": p.get("sig"),
        "felt": p.get("felt"),
        "cdi": p.get("cdi"),
        "mmi": p.get("mmi"),
        "nst": p.get("nst"),
        "gap": p.get("gap"),
        "rms": p.get("rms"),
        "dmin": p.get("dmin"),
        "net": p.get("net"),
        "event_type": p.get("type"),
        "url": p.get("url"),
    }


@dlt.resource(name="earthquakes", primary_key="id", write_disposition="merge")
def earthquakes(
    updated_ms=dlt.sources.incremental("updated_ms", initial_value=0),
):
    start = datetime.fromisoformat(USGS_START_DATE).replace(tzinfo=timezone.utc)
    end = datetime.now(timezone.utc)

    updated_after = None
    if updated_ms.last_value:
        updated_after = datetime.fromtimestamp(
            updated_ms.last_value / 1000, tz=timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%S")

    session = requests.Session()
    for w_start, w_end in _month_windows(start, end):
        params = {
            "format": "geojson",
            "starttime": w_start.strftime("%Y-%m-%dT%H:%M:%S"),
            "endtime": w_end.strftime("%Y-%m-%dT%H:%M:%S"),
            "minmagnitude": USGS_MIN_MAGNITUDE,
            "orderby": "time-asc",
        }
        if updated_after:
            params["updatedafter"] = updated_after

        resp = session.get(USGS_URL, params=params, timeout=60)
        if resp.status_code == 204:  # aucun événement
            continue
        resp.raise_for_status()
        features = resp.json().get("features", [])
        print(f"[usgs] {params['starttime'][:10]} -> {params['endtime'][:10]} : {len(features)} événements")
        for f in features:
            yield _flatten(f)


@dlt.source(name="usgs")
def usgs_source():
    return earthquakes
