terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.0, < 8.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_project_service" "apis" {
  for_each           = toset(["storage.googleapis.com", "bigquery.googleapis.com"])
  service            = each.value
  disable_on_destroy = false
}

resource "google_storage_bucket" "seismic" {
  name                        = var.bucket_name
  location                    = var.location
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = var.labels

  versioning {
    enabled = true
  }

  # Supprime les anciennes versions après 30 jours
  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 30
    }
    action {
      type = "Delete"
    }
  }

  # Supprime les archives d'exécution après 90 jours
  lifecycle_rule {
    condition {
      age            = 90
      matches_prefix = ["runs/"]
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.apis]
}

resource "google_bigquery_dataset" "seismic" {
  dataset_id                 = var.bq_dataset_id
  friendly_name              = "Seismic analytics"
  location                   = var.location
  delete_contents_on_destroy = false
  labels                     = var.labels

  depends_on = [google_project_service.apis]
}

output "bucket_name" {
  value = google_storage_bucket.seismic.name
}

output "bq_dataset_id" {
  value = google_bigquery_dataset.seismic.dataset_id
}
