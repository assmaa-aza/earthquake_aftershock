"""
DAG d'orchestration (hors streaming) de la plateforme sismique.

    update_catalog >> prepare_dataset >> train_model >> publish_results

BRANCHER LES SCRIPTS DES COÉQUIPIERS : définir ces variables d'environnement.
Les {accolades} sont remplacées automatiquement par les chemins.

  CATALOG_CMD="python /chemin/fetch.py --output {catalog}"
  PREPARE_CMD="python /chemin/prepare.py --input {catalog} --output {dataset}"
  TRAIN_CMD="spark-submit /chemin/train.py --input {dataset} --model-dir {model_dir} --metrics {metrics}"
  SCORE_CMD="spark-submit /chemin/score_new_event.py --input {dataset} --model-dir {model_dir} --output {predictions}"

Contrats attendus :
  catalog     : CSV avec les colonnes CATALOG_FIELDS
  dataset     : CSV avec au minimum les colonnes DATASET_FIELDS (label vide = pas encore connu)
  metrics     : JSON contenant au moins {"pr_auc": 0.xx}
  predictions : CSV event_id,probability_24h,model_version

Sans ces variables, des fonctions intégrées prennent le relais (baseline statistique,
PAS le Random Forest) afin que le DAG tourne de bout en bout dès maintenant.
TRAIN_CMD et SCORE_CMD doivent être définies ensemble.
"""
from __future__ import annotations

import csv
import json
import logging
import math
import os
import shlex
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:  # Airflow 3
    from airflow.sdk import DAG
    from airflow.providers.standard.operators.python import PythonOperator
    from airflow.sdk.exceptions import AirflowSkipException
except ImportError:  # Airflow 2
    from airflow import DAG
    from airflow.operators.python import PythonOperator
    from airflow.exceptions import AirflowSkipException

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- Configuration
DATA_DIR = Path(os.getenv("SEISMIC_DATA_DIR", str(Path.home() / "seismic_data")))
PATHS = {
    "catalog": DATA_DIR / "catalog.csv",
    "dataset": DATA_DIR / "dataset.csv",
    "model_dir": DATA_DIR / "models" / "candidate",
    "metrics": DATA_DIR / "metrics.json",
    "predictions": DATA_DIR / "predictions.csv",
}
CURRENT_MODEL_DIR = DATA_DIR / "models" / "current"

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "")
GCS_BUCKET = os.getenv("GCS_BUCKET", "")
BQ_DATASET = os.getenv("BQ_DATASET", "seismic_analytics")
BQ_TABLE = os.getenv("BQ_TABLE", "earthquake_dashboard")
BQ_LOCATION = os.getenv("BQ_LOCATION", "EU")

MIN_PR_AUC = float(os.getenv("MIN_PR_AUC", "0.50"))
HISTORY_DAYS = int(os.getenv("HISTORY_DAYS", "730"))   # 2 ans
PUBLISH_DAYS = int(os.getenv("PUBLISH_DAYS", "90"))

# Définition du problème (présentation du projet)
MIN_CATALOG_MAG = 2.5
MIN_REFERENCE_MAG = 4.0
RADIUS_KM = 50.0

CATALOG_FIELDS = ["event_id", "event_time", "place", "latitude", "longitude",
                  "depth_km", "magnitude"]
DATASET_FIELDS = CATALOG_FIELDS + ["count_1h", "count_24h", "count_7d", "label"]


# ---------------------------------------------------------------- Utilitaires
def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    """Écriture atomique : un échec ne laisse pas un fichier à moitié écrit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def run_external(env_name: str) -> bool:
    """Exécute la commande d'un coéquipier si elle est configurée."""
    template = os.getenv(env_name)
    if not template:
        return False
    cmd = [part.format(**{k: str(v) for k, v in PATHS.items()})
           for part in shlex.split(template)]
    log.info("Exécution de %s : %s", env_name, cmd)
    subprocess.run(cmd, check=True)  # un code retour != 0 fait échouer la tâche
    return True


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


# ---------------------------------------------------------------- 1. Catalogue
def fetch_usgs(start: datetime, end: datetime) -> list[dict]:
    query = urllib.parse.urlencode({
        "format": "geojson", "eventtype": "earthquake",
        "minmagnitude": MIN_CATALOG_MAG, "orderby": "time-asc",
        "starttime": start.strftime("%Y-%m-%dT%H:%M:%S"),
        "endtime": end.strftime("%Y-%m-%dT%H:%M:%S"),
    })
    url = f"https://earthquake.usgs.gov/fdsnws/event/1/query?{query}"
    with urllib.request.urlopen(url, timeout=120) as response:
        features = json.load(response)["features"]

    rows = []
    for feature in features:
        props, coords = feature["properties"], feature["geometry"]["coordinates"]
        if props.get("mag") is None:
            continue
        event_time = datetime.fromtimestamp(props["time"] / 1000, tz=timezone.utc)
        rows.append({
            "event_id": feature["id"], "event_time": event_time.isoformat(),
            "place": props.get("place") or "Inconnu",
            "latitude": coords[1], "longitude": coords[0],
            "depth_km": coords[2], "magnitude": props["mag"],
        })
    return rows


def update_catalog() -> None:
    """Chargement initial de 2 ans, puis rafraîchissement des 30 derniers jours."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if run_external("CATALOG_CMD"):  # <-- script d'ingestion du coéquipier (batch)
        return

    now = datetime.now(timezone.utc)
    oldest = now - timedelta(days=HISTORY_DAYS)
    events, start = {}, oldest
    if PATHS["catalog"].exists():
        events = {r["event_id"]: r for r in read_csv(PATHS["catalog"])}
        if events:
            latest = max(parse_time(r["event_time"]) for r in events.values())
            start = max(oldest, latest - timedelta(days=30))  # USGS révise ses données
            # La période rechargée est remplacée (événements supprimés par l'USGS inclus)
            events = {k: r for k, r in events.items()
                      if parse_time(r["event_time"]) < start}

    while start < now:  # par tranches : l'API limite la taille d'une réponse
        end = min(start + timedelta(days=30), now)
        for row in fetch_usgs(start, end):
            events[row["event_id"]] = row
        start = end
        time.sleep(1)

    rows = sorted((r for r in events.values() if parse_time(r["event_time"]) >= oldest),
                  key=lambda r: parse_time(r["event_time"]))
    if not rows:
        raise ValueError("Catalogue vide")
    write_csv(PATHS["catalog"], rows, CATALOG_FIELDS)
    log.info("Catalogue : %d événements", len(rows))


# ---------------------------------------------------------------- 2. Dataset
def prepare_dataset() -> None:
    if run_external("PREPARE_CMD"):  # <-- script de préparation / features
        return

    events = sorted(read_csv(PATHS["catalog"]), key=lambda r: parse_time(r["event_time"]))
    times = [parse_time(r["event_time"]).timestamp() for r in events]
    coords = [(float(r["latitude"]), float(r["longitude"])) for r in events]
    data_end = times[-1]

    def neighbours(i: int, lo: int, hi: int) -> list[int]:
        lat, lon = coords[i]
        return [j for j in range(lo, hi)
                if j != i and abs(coords[j][0] - lat) < 0.5  # pré-filtre rapide
                and distance_km(lat, lon, *coords[j]) < RADIUS_KM]

    rows = []
    for i, event in enumerate(events):
        if float(event["magnitude"]) < MIN_REFERENCE_MAG:
            continue
        t = times[i]
        before = neighbours(i, bisect_left(times, t - 7 * 86400), bisect_left(times, t))
        row = dict(event)
        for name, seconds in (("count_1h", 3600), ("count_24h", 86400), ("count_7d", 604800)):
            row[name] = sum(1 for j in before if times[j] >= t - seconds)
        after = neighbours(i, bisect_right(times, t), bisect_right(times, t + 86400))
        # label inconnu tant que la fenêtre de 24 h n'est pas terminée
        row["label"] = 1 if after else ("" if t + 86400 > data_end else 0)
        rows.append(row)

    if not rows:
        raise ValueError("Aucun événement de référence dans le catalogue")
    write_csv(PATHS["dataset"], rows, DATASET_FIELDS)
    log.info("Dataset : %d lignes", len(rows))


# ---------------------------------------------------------------- 3. Modèle
def bucket(count_24h: str) -> str:
    n = int(float(count_24h))
    return "0" if n == 0 else "1-2" if n <= 2 else "3-9" if n <= 9 else "10+"


def train_baseline() -> None:
    """Fréquence historique de label=1 selon l'activité des 24 h (split temporel)."""
    rows = [r for r in read_csv(PATHS["dataset"]) if r["label"] != ""]
    rows.sort(key=lambda r: parse_time(r["event_time"]))
    cut = int(len(rows) * 0.70)
    train, test = rows[:cut], rows[int(len(rows) * 0.85):]
    if not train or not test:
        raise ValueError("Pas assez de données pour entraîner la baseline")
    global_rate = sum(int(r["label"]) for r in train) / len(train)
    rates = {}
    for name in ("0", "1-2", "3-9", "10+"):
        labels = [int(r["label"]) for r in train if bucket(r["count_24h"]) == name]
        rates[name] = sum(labels) / len(labels) if labels else global_rate
    brier = sum((rates[bucket(r["count_24h"])] - int(r["label"])) ** 2 for r in test) / len(test)

    PATHS["model_dir"].mkdir(parents=True, exist_ok=True)
    (PATHS["model_dir"] / "baseline.json").write_text(json.dumps(rates))
    PATHS["metrics"].write_text(json.dumps({"brier": brier, "model": "baseline_v1"}))


def train_model() -> None:
    external = bool(os.getenv("TRAIN_CMD"))
    if external != bool(os.getenv("SCORE_CMD")):
        raise ValueError("Définir TRAIN_CMD et SCORE_CMD ensemble")

    shutil.rmtree(PATHS["model_dir"], ignore_errors=True)
    PATHS["metrics"].unlink(missing_ok=True)
    if not run_external("TRAIN_CMD"):  # <-- entraînement Spark MLlib
        train_baseline()

    metrics = json.loads(PATHS["metrics"].read_text())
    log.info("Métriques : %s", metrics)
    # Contrôle qualité : un mauvais modèle ne remplace pas le modèle en service
    if external and float(metrics["pr_auc"]) < MIN_PR_AUC:
        raise ValueError(f"PR-AUC {metrics['pr_auc']} < seuil {MIN_PR_AUC}")
    shutil.rmtree(CURRENT_MODEL_DIR, ignore_errors=True)
    shutil.copytree(PATHS["model_dir"], CURRENT_MODEL_DIR)


# ---------------------------------------------------------------- 4. Publication
def magnitude_class(mag: float) -> str:
    for limit, name in ((2, "Micro"), (4, "Minor"), (5, "Light"),
                        (6, "Moderate"), (7, "Strong"), (8, "Major")):
        if mag < limit:
            return name
    return "Great"


def risk_level(probability: float) -> str:
    # Seuils d'affichage à valider avec le responsable ML
    return "Faible" if probability < 0.30 else "Modéré" if probability < 0.60 else "Élevé"


def score() -> dict[str, tuple[float, str]]:
    PATHS["predictions"].unlink(missing_ok=True)
    PATHS["model_dir"] = CURRENT_MODEL_DIR  # on score avec le modèle validé
    if run_external("SCORE_CMD"):  # <-- score_new_event.py
        return {r["event_id"]: (float(r["probability_24h"]), r["model_version"])
                for r in read_csv(PATHS["predictions"])}
    rates = json.loads((CURRENT_MODEL_DIR / "baseline.json").read_text())
    return {r["event_id"]: (rates[bucket(r["count_24h"])], "baseline_v1")
            for r in read_csv(PATHS["dataset"])}


def build_dashboard_rows() -> list[dict]:
    predictions = score()
    now = datetime.now(timezone.utc)
    source = "model" if os.getenv("SCORE_CMD") else "baseline"
    rows = []
    for r in read_csv(PATHS["dataset"]):
        if parse_time(r["event_time"]) < now - timedelta(days=PUBLISH_DAYS):
            continue
        if r["event_id"] not in predictions:
            continue
        probability, version = predictions[r["event_id"]]
        if not 0 <= probability <= 1:
            raise ValueError(f"Probabilité invalide pour {r['event_id']} : {probability}")
        rows.append({
            "event_id": r["event_id"],
            "event_time": parse_time(r["event_time"]).isoformat(),
            "place": r["place"],
            "latitude": float(r["latitude"]), "longitude": float(r["longitude"]),
            "depth_km": float(r["depth_km"]) if r["depth_km"] else None,
            "magnitude": float(r["magnitude"]),
            "magnitude_class": magnitude_class(float(r["magnitude"])),
            "count_1h": int(float(r["count_1h"])),
            "count_24h": int(float(r["count_24h"])),
            "count_7d": int(float(r["count_7d"])),
            "probability_24h": round(probability, 4),
            "risk_level": risk_level(probability),
            "label": int(float(r["label"])) if r["label"] != "" else None,
            "model_version": version, "data_source": source,
            "updated_at": now.isoformat(),
        })
    return rows


def publish_results() -> None:
    if not GCP_PROJECT_ID or not GCS_BUCKET:
        raise AirflowSkipException("GCP_PROJECT_ID / GCS_BUCKET non définis : publication ignorée")

    from google.cloud import bigquery, storage  # import tardif : parsing du DAG rapide

    rows = build_dashboard_rows()
    if not rows:
        raise ValueError("Aucune ligne à publier")

    # Archivage des artefacts dans Cloud Storage
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bucket_ref = storage.Client(project=GCP_PROJECT_ID).bucket(GCS_BUCKET)
    files = [PATHS["dataset"], PATHS["metrics"]]
    files += [p for p in CURRENT_MODEL_DIR.rglob("*") if p.is_file()]
    for path in files:
        bucket_ref.blob(f"runs/{run_stamp}/{path.relative_to(DATA_DIR)}").upload_from_filename(str(path))

    # Staging puis MERGE : relancer la tâche ne crée aucun doublon
    client = bigquery.Client(project=GCP_PROJECT_ID, location=BQ_LOCATION)
    target = f"{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_TABLE}"
    staging = f"{target}_staging"
    schema = client.get_table(target).schema  # table créée par le fichier SQL
    client.load_table_from_json(
        rows, staging,
        job_config=bigquery.LoadJobConfig(schema=schema, write_disposition="WRITE_TRUNCATE"),
    ).result()

    columns = [field.name for field in schema]
    # La 1re probabilité publiée est conservée (évite de réécrire une prévision après coup),
    # sauf quand on passe de la baseline au vrai modèle.
    frozen = {"probability_24h", "risk_level", "model_version"}
    updates = ",\n".join(
        f"{c} = IF(T.data_source != S.data_source, S.{c}, T.{c})" if c in frozen else f"{c} = S.{c}"
        for c in columns if c != "event_id"
    )
    client.query(f"""
        MERGE `{target}` T
        USING `{staging}` S ON T.event_id = S.event_id
        WHEN MATCHED THEN UPDATE SET {updates}
        WHEN NOT MATCHED THEN INSERT ({", ".join(columns)})
             VALUES ({", ".join("S." + c for c in columns)})
    """).result()
    client.query(f"DELETE FROM `{target}` WHERE data_source = 'demo'").result()
    log.info("%d lignes publiées dans %s", len(rows), target)


# ---------------------------------------------------------------- DAG
with DAG(
    dag_id="seismic_orchestration",
    description="Catalogue -> dataset -> modèle -> BigQuery",
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "orchestration", "retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["seismic", "batch", "ml"],
) as dag:
    t_catalog = PythonOperator(task_id="update_catalog", python_callable=update_catalog,
                               execution_timeout=timedelta(minutes=30))
    t_dataset = PythonOperator(task_id="prepare_dataset", python_callable=prepare_dataset,
                               execution_timeout=timedelta(hours=1))
    t_train = PythonOperator(task_id="train_model", python_callable=train_model,
                             execution_timeout=timedelta(hours=2))
    t_publish = PythonOperator(task_id="publish_results", python_callable=publish_results,
                               execution_timeout=timedelta(hours=1))

    t_catalog >> t_dataset >> t_train >> t_publish
