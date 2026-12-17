variable "project_id" {
  description = "ID du projet GCP (pas son nom)"
  type        = string
}

variable "region" {
  description = "Région par défaut du provider"
  type        = string
  default     = "europe-west1"
}

variable "location" {
  description = "Emplacement du bucket et du dataset (doit correspondre à BQ_LOCATION)"
  type        = string
  default     = "EU"
}

variable "bucket_name" {
  description = "Nom du bucket, unique au monde"
  type        = string
}

variable "bq_dataset_id" {
  description = "Dataset BigQuery (le même que dans le SQL et le DAG)"
  type        = string
  default     = "seismic_analytics"
}

variable "labels" {
  type = map(string)
  default = {
    project = "seismic-platform"
    env     = "dev"
  }
}
