# Orchestration, infrastructure et visualisation (sans Docker)

    API USGS -> [Airflow : catalogue -> dataset -> modèle -> publication] -> Cloud Storage + BigQuery -> Data Studio

## Prérequis
- Linux, macOS ou **WSL2** (Airflow ne tourne pas nativement sous Windows : `wsl --install`, puis Ubuntu).
- Python 3.12, Terraform, Google Cloud CLI (`gcloud`, `bq`).
- Un projet GCP **avec facturation activée** (le bac à sable BigQuery refuse `INSERT` et `MERGE`).

## 1. Authentification
```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project VOTRE_PROJECT_ID
```

## 2. Infrastructure
```bash
cd terraform
terraform init
terraform plan  -var="project_id=VOTRE_PROJECT_ID" -var="bucket_name=seismic-VOTRE_PROJECT_ID"
terraform apply -var="project_id=VOTRE_PROJECT_ID" -var="bucket_name=seismic-VOTRE_PROJECT_ID"
cd ..
```

## 3. Table de test (le dashboard peut commencer ici)
```bash
bq query --use_legacy_sql=false --location=EU < sql/create_dashboard_table.sql
```

## 4. Airflow (depuis la racine du projet)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install "apache-airflow==3.3.2" google-cloud-bigquery google-cloud-storage \
  --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.3.2/constraints-3.12.txt"

export AIRFLOW_HOME="$HOME/airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export GCP_PROJECT_ID="VOTRE_PROJECT_ID"
export GCS_BUCKET="seismic-VOTRE_PROJECT_ID"
export BQ_LOCATION="EU"

airflow standalone     # http://localhost:8080 (identifiants affichés au démarrage)
```
Dans l'interface : activer `seismic_orchestration`, puis **Trigger**.
Test sans interface : `airflow db migrate && airflow dags test seismic_orchestration`.

Le 1er lancement télécharge 2 ans de séismes, il prend donc plus de temps.
Sans `GCP_PROJECT_ID`, la publication est ignorée (tâche « skipped ») et le reste s'exécute.
Dès la 1re publication réussie, les lignes de démo sont supprimées.

## 5. Déploiement permanent (option)
`airflow standalone` sert au développement et à la démo, et ne planifie que si la machine est allumée.
Pour un fonctionnement continu : une VM Compute Engine Ubuntu, les mêmes commandes, un service `systemd`,
et un compte de service limité (BigQuery Job User + Data Editor sur le dataset, Storage Object Admin sur le bucket).

## Pour la soutenance
1. `terraform plan` : « l'infrastructure est décrite en code et reproductible ».
2. Graphe du DAG : 4 tâches, reprises automatiques, contrôle qualité avant de remplacer le modèle.
3. MERGE par `event_id` : relancer ne crée pas de doublon.
4. Dashboard : préciser que c'est une estimation expérimentale, pas une alerte officielle.
