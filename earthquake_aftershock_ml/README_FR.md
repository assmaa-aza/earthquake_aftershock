# Brique ML — Prévision probabiliste d'événements sismiques ultérieurs

Ce dossier est une brique autonome à ajouter au dépôt `DTC-Final-Project`, dans `USGS-Earthquakes/ml/` (ou à exécuter séparément avant intégration).

## 1. Ce que fait exactement cette première version

Le modèle estime, pour un événement de référence de magnitude au moins 4.0, la probabilité qu'au moins un **autre événement sismique de magnitude au moins 2.5** soit enregistré :

- dans un rayon de 50 km autour de l'événement de référence ;
- pendant les 24 heures qui suivent son heure d'origine.

C'est un **problème de classification binaire supervisée** avec `RandomForestClassifier` de Spark MLlib.

- `label = 1` : au moins un événement futur répond aux critères.
- `label = 0` : aucun événement futur répond aux critères dans la fenêtre observée.

### Limite scientifique importante

Cette première version construit un proxy reproductible à partir du catalogue USGS : « événement ultérieur à proximité ». Elle ne garantit pas que chaque événement futur est une réplique sismologique attribuée au séisme initial. L'attribution formelle des répliques exige une méthode de regroupement/association de séquences et une validation sismologique.

Le modèle ne prédit pas l'heure exacte, la position exacte ou la magnitude exacte d'un futur séisme. Il estime une probabilité pour une fenêtre et un rayon définis. Il ne doit pas être présenté comme un système d'alerte ou un outil opérationnel de sécurité civile.

## 2. Pourquoi ces seuils ?

Valeurs initiales configurables dans `src/config.py` :

| Paramètre | Valeur initiale | Interprétation |
|---|---:|---|
| Magnitude minimale de l'événement de référence | 4.0 | On conditionne la prévision à un séisme de référence suffisamment notable |
| Magnitude minimale d'un événement futur | 2.5 | Seuil de catalogue choisi pour limiter les événements très faibles et cadrer le dataset |
| Rayon | 50 km | Distance horizontale entre l'événement de référence et l'événement ultérieur |
| Horizon | 24 h | Fenêtre de prévision après l'événement de référence |
| Historique | 2 ans | Période initiale configurable pour constituer le catalogue |

Ces seuils sont des choix expérimentaux, pas des seuils universels. Vérifier la couverture et le nombre de positifs avant de conclure.

## 3. Données utilisées

Source : USGS FDSN Event Web Service, format GeoJSON.

Endpoint :
`https://earthquake.usgs.gov/fdsnws/event/1/query`

Champs utilisés :

- `id` : identifiant unique USGS ;
- `properties.time` : timestamp UTC en millisecondes ;
- `properties.mag` : magnitude ;
- `properties.type` : type d'événement ;
- `geometry.coordinates` : longitude, latitude, profondeur (km).

Features construites sans utiliser le futur :

- magnitude, profondeur, latitude, longitude de l'événement de référence ;
- heure cyclique (`hour_sin`, `hour_cos`) ;
- jour de l'année cyclique (`doy_sin`, `doy_cos`) ;
- nombre d'événements antérieurs dans les 50 km pendant les 1 h, 24 h et 7 jours précédant l'événement.

Target :

- `label` calculé en regardant les événements postérieurs dans `[event_time, event_time + 24h]`, à moins de 50 km et de magnitude >= 2.5.

**Prévention de fuite temporelle :** les features de compteurs ne regardent que les événements dont le timestamp est strictement antérieur à l'événement de référence. Les exemples dont l'horizon futur n'est pas entièrement couvert à la fin du catalogue sont écartés.

## 4. Arborescence

```text
earthquake_aftershock_ml/
├── README_FR.md
├── requirements.txt
├── .gitignore
├── src/
│   ├── config.py
│   ├── usgs_client.py
│   ├── features.py
│   ├── train.py
│   └── score_new_event.py
├── tests/
│   └── test_features.py
├── data/
│   ├── raw/
│   └── processed/
├── models/
└── results/
```

## 5. Installation (Windows / VS Code)

Prérequis :
- Python 3.10 ou 3.11 recommandé ;
- Java 11 ou 17 configuré (`JAVA_HOME`) pour Spark ;
- connexion Internet pour télécharger le catalogue USGS.

Depuis le dossier `earthquake_aftershock_ml` :

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Si l'activation PowerShell est bloquée, ouvrir `cmd.exe` et utiliser :
```bat
.venv\Scripts\activate.bat
```

## 6. Exécution complète

### Étape A — Télécharger le catalogue USGS

```bash
python -m src.usgs_client
```

Par défaut : deux années jusqu'à la date actuelle, magnitude >= 2.5. Le script pagine les résultats pour respecter la limite de l'API et sauvegarde :
`data/raw/usgs_earthquakes.csv`.

Options :
```bash
python -m src.usgs_client --years 3 --min-magnitude 2.5
```

### Étape B — Construire le dataset supervisé

```bash
python -m src.features
```

Produit :
`data/processed/aftershock_training_dataset.csv`.

### Étape C — Entraîner et évaluer Spark MLlib

```bash
python -m src.train
```

Produit :
- `models/aftershock_random_forest/` : PipelineModel Spark sauvegardé ;
- `results/metrics.json` : métriques de test ;
- `results/test_predictions.csv` : prédictions de test.

Le split est chronologique : les exemples les plus anciens pour l'entraînement, puis validation, puis test. Les scores de test sont calculés sur la période la plus récente.

### Étape D — Scorer un nouvel événement (batch)

Créer un fichier JSON d'événement, par exemple `new_event.json` :

```json
{
  "id": "event-demo-001",
  "time": "2026-11-24T12:00:00Z",
  "magnitude": 4.8,
  "latitude": 35.7,
  "longitude": -117.5,
  "depth_km": 12.0
}
```

Le catalogue historique doit être disponible dans `data/raw/usgs_earthquakes.csv`. Exécuter :

```bash
python -m src.score_new_event --event-json new_event.json
```

Le résultat est écrit dans `results/new_event_prediction.json`.

Important : en production, l'événement doit être scoré avec un historique disponible **au moment de son arrivée**. Ne pas utiliser des événements ultérieurs dans les features.

## 7. Modèle et évaluation

Pipeline Spark ML :
1. `Imputer(strategy="median")` : imputation des features numériques à partir du jeu d'entraînement ;
2. `VectorAssembler` : assemblage dans la colonne `features` ;
3. `RandomForestClassifier` : classification binaire avec pondération des classes calculée sur le train.

Métriques :
- Precision, Recall, F1 ;
- PR-AUC et ROC-AUC ;
- Brier score (erreur quadratique des probabilités) ;
- matrice de confusion ;
- prévalence de la classe positive (baseline).

Ne pas se limiter à l'accuracy : la classe positive peut être minoritaire. Une probabilité produite par Random Forest n'est pas automatiquement calibrée. Le Brier score donne une première indication de la qualité probabiliste, mais une calibration dédiée peut être étudiée ultérieurement si le volume de données le permet.

## 8. Contrat d'intégration avec le pipeline Streaming

Le modèle est sauvegardé séparément. Pour l'intégration Kafka → Spark Structured Streaming, le consommateur doit fournir les mêmes features calculées à partir de l'événement courant et de l'historique déjà connu.

Sortie conseillée vers BigQuery, table `earthquake_predictions` :

| Champ | Type BigQuery | Description |
|---|---|---|
| `event_id` | STRING | ID USGS de l'événement de référence |
| `event_time` | TIMESTAMP | Heure UTC de l'événement |
| `magnitude` | FLOAT64 | Magnitude de référence |
| `latitude` | FLOAT64 | Latitude |
| `longitude` | FLOAT64 | Longitude |
| `probability_event_24h_50km` | FLOAT64 | Probabilité estimée |
| `predicted_label` | INT64 | Classe prédite au seuil 0.5 |
| `radius_km` | FLOAT64 | 50 |
| `horizon_hours` | INT64 | 24 |
| `min_future_magnitude` | FLOAT64 | 2.5 |
| `model_version` | STRING | Version identifiée du modèle |
| `scored_at` | TIMESTAMP | Heure de calcul |

Une intégration streaming complète nécessite une stratégie d'état/historique (par exemple table d'événements récents dans BigQuery ou state store Spark). Le présent dossier fournit le modèle et un script de scoring batch ; il ne modifie pas automatiquement `stream/spark_consumer.py` ni les ressources GCP du projet.

## 9. Airflow

Pour le premier rendu, lancer les scripts manuellement est plus simple et plus facile à déboguer. Une fois validés, le membre Infrastructure/Orchestration pourra planifier :
1. extraction catalogue ;
2. création dataset ;
3. entraînement/évaluation ;
4. publication de l'artefact du modèle.

Ne pas entraîner un modèle à chaque micro-batch Kafka.

## 10. Contrôles avant présentation

- Vérifier le nombre total d'événements téléchargés.
- Vérifier le nombre d'exemples et le taux de positifs/négatifs.
- Vérifier que chaque split contient les deux classes.
- Comparer le modèle à la baseline.
- Examiner les faux positifs et faux négatifs.
- Présenter les limites : définition proxy de la réplique, couverture USGS, seuils, dépendance géographique/temporelle, absence de calibration garantie.

## 11. Références

- USGS FDSN Event Web Service : https://earthquake.usgs.gov/fdsnws/event/1/
- Documentation API : https://earthquake.usgs.gov/fdsnws/event/1/swagger.json
- USGS Aftershock Forecasting : https://www.usgs.gov/programs/earthquake-hazards/science/aftershock-forecasting

