# İstanbul Trafik Dijital İkizi — Google Cloud altyapısı
#
# Hepsi "her zaman ücretsiz" kotalar içinde kalacak şekilde ayarlı:
#   Cloud Run: ölçek 0'a iner (istek yokken ücret yok), en fazla 2 kopya
#   Artifact Registry: yalnızca son 2 imaj tutulur (0,5 GB ücretsiz kota)
#   İsteğe bağlı bütçe alarmı: 1 $'a yaklaşınca e-posta
#
# Kullanım: bkz. README → "Buluta kurulum"

terraform {
  required_version = ">= 1.6"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 6.0" }
  }
}

provider "google" {
  project = var.proje_id
  region  = var.bolge
}

locals {
  servisler = ["run.googleapis.com", "artifactregistry.googleapis.com", "cloudbuild.googleapis.com"]
}

resource "google_project_service" "api" {
  for_each           = toset(local.servisler)
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "ikiz" {
  repository_id = "ikiz"
  location      = var.bolge
  format        = "DOCKER"
  description   = "Dijital ikiz sunucu imajları"

  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "son-2-imaji-tut"
    action = "KEEP"
    most_recent_versions { keep_count = 2 }
  }
  cleanup_policies {
    id     = "eskileri-sil"
    action = "DELETE"
    condition { older_than = "86400s" }
  }
  depends_on = [google_project_service.api]
}

resource "google_cloud_run_v2_service" "api" {
  count               = var.imaj == "" ? 0 : 1 # imaj henüz yüklenmediyse servisi atla
  name                = "istanbul-dijital-ikiz"
  location            = var.bolge
  deletion_protection = false
  ingress             = "INGRESS_TRAFFIC_ALL"

  template {
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    max_instance_request_concurrency = 20
    timeout                          = "120s"

    containers {
      image = var.imaj
      resources {
        limits            = { cpu = "1", memory = "1Gi" }
        cpu_idle          = true # yalnızca istek işlerken CPU ücreti
        startup_cpu_boost = true
      }
      env {
        name  = "IKIZ_LLM"
        value = var.llm
      }
      startup_probe {
        http_get { path = "/saglik" }
        initial_delay_seconds = 2
        period_seconds        = 3
        failure_threshold     = 20
      }
    }
  }
  depends_on = [google_project_service.api]
}

resource "google_cloud_run_v2_service_iam_member" "herkese_acik" {
  count    = var.imaj == "" ? 0 : 1
  name     = google_cloud_run_v2_service.api[0].name
  location = var.bolge
  role     = "roles/run.invoker"
  member   = "allUsers"
}

resource "google_billing_budget" "alarm" {
  count           = var.faturalama_hesabi == "" ? 0 : 1
  billing_account = var.faturalama_hesabi
  display_name    = "ikiz-butce-alarmi"
  amount {
    specified_amount {
      currency_code = "USD"
      units         = "1"
    }
  }
  threshold_rules { threshold_percent = 0.5 }
  threshold_rules { threshold_percent = 1.0 }
}
