output "depo" {
  description = "İmajın yükleneceği adres"
  value       = "${var.bolge}-docker.pkg.dev/${var.proje_id}/${google_artifact_registry_repository.ikiz.repository_id}"
}

output "url" {
  description = "Canlı servis adresi"
  value       = var.imaj == "" ? "(henüz imaj yok)" : google_cloud_run_v2_service.api[0].uri
}
