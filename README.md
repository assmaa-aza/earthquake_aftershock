# Earthquake Batch Pipeline

USGS API → **dlt** → **Snowflake** (`RAW_USGS`) → **dbt** (`ANALYTICS`)

```
src/                 extraction + ingestion dlt
snowflake/           scripts SQL (setup, vérifications)
dbt_earthquake/      projet dbt (staging, marts, tests)
run_batch.ps1        lance tout en local (Windows)
.github/workflows/   exécution quotidienne automatique
```

## Lancer
```powershell
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # puis remplir
# exécuter snowflake/00_setup.sql dans Snowsight (une fois)
.\run_batch.ps1
```

## Modèles dbt
| Modèle | Rôle |
|---|---|
| `stg_earthquakes` | typage, dédoublonnage, timestamps lisibles |
| `fct_earthquakes` | faits enrichis (classe de magnitude/profondeur, région) |
| `agg_earthquakes_daily` | agrégats journaliers |
| `agg_earthquakes_by_region` | agrégats par région |

## Choix techniques
- Chargement **incrémental** sur `updated_ms` (`updatedafter` de l'API) + **merge** sur `id` : pas de doublons, les révisions USGS sont prises en compte.
- Extraction par fenêtres mensuelles (limite API de 20 000 événements).
