# Lance tout le batch sous Windows : ingestion dlt puis dbt build.
# Usage (depuis la racine du projet, .venv activé) :  .\run_batch.ps1
$ErrorActionPreference = "Stop"

# Charge .env dans l'environnement (pour dbt)
Get-Content .env | Where-Object { $_ -match '^\s*[^#].*=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2
    [Environment]::SetEnvironmentVariable($k.Trim(), $v.Trim())
}

Write-Host ">>> 1/2 Ingestion USGS -> Snowflake (dlt)"
python src/pipeline.py

Write-Host ">>> 2/2 Transformations + tests (dbt)"
Push-Location dbt_earthquake
dbt build --profiles-dir .
Pop-Location
